# -*- coding: utf-8 -*-
"""
Etsy Open API v3 Integration Service.

Endpoints:
- /application/shops/{shop_id}/receipts – orders
- /application/listings – products
- /application/listings/{listing_id}/inventory – stock
"""

import json
import logging
from datetime import datetime, timedelta

from odoo import fields
from .base_service import BaseMarketplaceService

_logger = logging.getLogger(__name__)


class EtsyService(BaseMarketplaceService):

    def _ensure_auth(self):
        """Etsy uses OAuth2 with Bearer token."""
        if self.account.access_token and self.account.token_expiry:
            if self.account.token_expiry > fields.Datetime.now():
                self.session.headers['Authorization'] = f'Bearer {self.account.access_token}'
                self.session.headers['x-api-key'] = self.account.api_key
                return
        self._refresh_token()

    def _refresh_token(self):
        resp = self.session.post('https://api.etsy.com/v3/public/oauth/token', json={
            'grant_type': 'refresh_token',
            'client_id': self.account.api_key,
            'refresh_token': self.account.refresh_token,
        })
        if resp.status_code != 200:
            raise Exception(f'Etsy token refresh failed: {resp.text}')
        data = resp.json()
        expiry = fields.Datetime.add(fields.Datetime.now(), seconds=data.get('expires_in', 3600))
        self.account.sudo().write({
            'access_token': data['access_token'],
            'refresh_token': data.get('refresh_token', self.account.refresh_token),
            'token_expiry': expiry,
        })
        self.session.headers['Authorization'] = f'Bearer {data["access_token"]}'
        self.session.headers['x-api-key'] = self.account.api_key

    def test_connection(self):
        self._ensure_auth()
        shop_id = self.account.seller_id
        resp = self._get(f'/application/shops/{shop_id}')
        if resp.status_code == 200:
            return True
        raise Exception(f'Etsy connection failed: {resp.status_code} {resp.text[:300]}')

    # ----------------------------------------------------------------
    # Orders (Receipts)
    # ----------------------------------------------------------------
    def sync_orders(self):
        self._ensure_auth()
        shop_id = self.account.seller_id
        params = {'was_paid': True, 'was_shipped': False, 'limit': 50}
        resp = self._get(f'/application/shops/{shop_id}/receipts', params=params)
        if resp.status_code != 200:
            raise Exception(f'Etsy receipt fetch failed: {resp.text[:500]}')

        data = resp.json()
        receipts = data.get('results', [])

        for receipt in receipts:
            lines = []
            for txn in receipt.get('transactions', []):
                lines.append({
                    'marketplace_product_id': str(txn.get('listing_id', '')),
                    'sku': txn.get('sku', '') or str(txn.get('listing_id', '')),
                    'title': txn.get('title', ''),
                    'quantity': int(txn.get('quantity', 1)),
                    'price': float(txn.get('price', {}).get('amount', 0)) / 100,
                })

            addr = receipt.get('shipping_address', {}) or {}
            self._import_order({
                'marketplace_order_id': str(receipt.get('receipt_id', '')),
                'order_date': receipt.get('create_timestamp'),
                'status': 'paid' if receipt.get('was_paid') else 'pending',
                'customer_name': receipt.get('name', ''),
                'customer_email': receipt.get('buyer_email', ''),
                'shipping_address': ', '.join(filter(None, [
                    addr.get('first_line', ''),
                    addr.get('second_line', ''),
                    addr.get('city', ''),
                    addr.get('state', ''),
                    addr.get('zip', ''),
                    addr.get('country_iso', ''),
                ])),
                'total': float(receipt.get('grandtotal', {}).get('amount', 0)) / 100,
                'shipping_charge': float(receipt.get('total_shipping_cost', {}).get('amount', 0)) / 100,
                'tax': float(receipt.get('total_tax_cost', {}).get('amount', 0)) / 100,
                'discount': float(receipt.get('discount_amt', {}).get('amount', 0)) / 100 if receipt.get('discount_amt') else 0,
                'currency': receipt.get('grandtotal', {}).get('currency_code', 'USD'),
                'lines': lines,
                'raw_data': receipt,
            })

        _logger.info("Etsy: imported %d orders for %s", len(receipts), self.account.name)

    # ----------------------------------------------------------------
    # Stock / Price / Products
    # ----------------------------------------------------------------
    def sync_stock(self):
        self._bulk_sync_stock()

    def update_stock(self, product_map, quantity):
        self._ensure_auth()
        listing_id = product_map.marketplace_product_id
        resp = self._put(f'/application/listings/{listing_id}/inventory', json={
            'products': [{'offerings': [{'quantity': int(quantity)}]}],
        })
        _logger.info("Etsy stock update listing %s: qty=%s", listing_id, quantity)

    def sync_prices(self):
        self._bulk_sync_prices()

    def update_price(self, product_map, price):
        self._ensure_auth()
        listing_id = product_map.marketplace_product_id
        # Price in cents for Etsy
        price_cents = int(price * 100)
        resp = self._put(f'/application/listings/{listing_id}/inventory', json={
            'products': [{'offerings': [{'price': {'amount': price_cents, 'divisor': 100}}]}],
        })
        _logger.info("Etsy price update listing %s: price=%s", listing_id, price)

    def sync_products(self):
        self._ensure_auth()
        shop_id = self.account.seller_id
        resp = self._get(f'/application/shops/{shop_id}/listings/active', params={'limit': 50})
        if resp.status_code == 200:
            _logger.info("Etsy: fetched active listings")

    def push_product(self, product_map):
        self._ensure_auth()
        _logger.info("Etsy: push product listing %s", product_map.marketplace_product_id)

    def push_tracking(self, marketplace_order):
        self._ensure_auth()
        shop_id = self.account.seller_id
        receipt_id = marketplace_order.marketplace_order_id
        resp = self._post(f'/application/shops/{shop_id}/receipts/{receipt_id}/tracking', json={
            'tracking_code': marketplace_order.marketplace_tracking_number,
        })
        _logger.info("Etsy: tracking pushed for order %s", receipt_id)
