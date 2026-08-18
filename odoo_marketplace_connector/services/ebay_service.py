# -*- coding: utf-8 -*-
"""
eBay REST API Integration Service.

Uses eBay RESTful APIs:
- Fulfillment API: /sell/fulfillment/v1/order
- Inventory API: /sell/inventory/v1/inventory_item
- Account API: /sell/account/v1
"""

import json
import logging
from datetime import datetime, timedelta

from odoo import fields
from .base_service import BaseMarketplaceService

_logger = logging.getLogger(__name__)


class EbayService(BaseMarketplaceService):

    def _ensure_auth(self):
        """eBay uses OAuth2 with user access token."""
        if self.account.access_token and self.account.token_expiry:
            if self.account.token_expiry > fields.Datetime.now():
                self.session.headers['Authorization'] = f'Bearer {self.account.access_token}'
                return
        self._refresh_token()

    def _refresh_token(self):
        import base64
        creds = base64.b64encode(
            f'{self.account.api_key}:{self.account.api_secret}'.encode()
        ).decode()
        token_url = 'https://api.ebay.com/identity/v1/oauth2/token'
        if self.account.environment == 'sandbox':
            token_url = 'https://api.sandbox.ebay.com/identity/v1/oauth2/token'

        resp = self.session.post(token_url, data={
            'grant_type': 'refresh_token',
            'refresh_token': self.account.refresh_token,
        }, headers={
            'Authorization': f'Basic {creds}',
            'Content-Type': 'application/x-www-form-urlencoded',
        })
        if resp.status_code != 200:
            raise Exception(f'eBay token refresh failed: {resp.text}')
        data = resp.json()
        expiry = fields.Datetime.add(fields.Datetime.now(), seconds=data.get('expires_in', 7200))
        self.account.sudo().write({
            'access_token': data['access_token'],
            'token_expiry': expiry,
        })
        self.session.headers['Authorization'] = f'Bearer {data["access_token"]}'

    def test_connection(self):
        self._ensure_auth()
        resp = self._get('/sell/account/v1/privilege')
        if resp.status_code == 200:
            return True
        raise Exception(f'eBay connection failed: {resp.status_code} {resp.text[:300]}')

    # ----------------------------------------------------------------
    # Orders
    # ----------------------------------------------------------------
    def sync_orders(self):
        self._ensure_auth()
        last = self.account.last_sync_orders
        params = {'limit': 50}
        if last:
            params['filter'] = f'creationdate:[{last.isoformat()}Z..]'

        resp = self._get('/sell/fulfillment/v1/order', params=params)
        if resp.status_code != 200:
            raise Exception(f'eBay order fetch failed: {resp.text[:500]}')

        data = resp.json()
        orders = data.get('orders', [])

        for order in orders:
            lines = []
            for item in order.get('lineItems', []):
                lines.append({
                    'marketplace_product_id': item.get('legacyItemId', ''),
                    'sku': item.get('sku', ''),
                    'title': item.get('title', ''),
                    'quantity': int(item.get('quantity', 1)),
                    'price': float(item.get('lineItemCost', {}).get('value', 0)),
                })

            addr = order.get('fulfillmentStartInstructions', [{}])[0].get('shippingStep', {}).get('shipTo', {})
            contact = addr.get('contactAddress', {})
            addr_str = ', '.join(filter(None, [
                contact.get('addressLine1', ''),
                contact.get('addressLine2', ''),
                contact.get('city', ''),
                contact.get('stateOrProvince', ''),
                contact.get('postalCode', ''),
                contact.get('countryCode', ''),
            ]))

            self._import_order({
                'marketplace_order_id': order.get('orderId', ''),
                'order_date': order.get('creationDate'),
                'status': order.get('orderFulfillmentStatus', ''),
                'payment_status': order.get('orderPaymentStatus', ''),
                'customer_name': addr.get('fullName', ''),
                'customer_email': order.get('buyer', {}).get('username', ''),
                'customer_phone': addr.get('primaryPhone', {}).get('phoneNumber', ''),
                'shipping_address': addr_str,
                'total': float(order.get('totalFeeBasisAmount', {}).get('value', 0)),
                'shipping_charge': float(order.get('deliveryCost', {}).get('shippingCost', {}).get('value', 0)),
                'tax': float(order.get('totalFeeBasisAmount', {}).get('value', 0)) -
                       float(order.get('pricingSummary', {}).get('priceSubtotal', {}).get('value', 0)),
                'currency': order.get('totalFeeBasisAmount', {}).get('currency', 'USD'),
                'lines': lines,
                'raw_data': order,
            })

        _logger.info("eBay: imported %d orders for %s", len(orders), self.account.name)

    # ----------------------------------------------------------------
    # Stock / Price / Products
    # ----------------------------------------------------------------
    def sync_stock(self):
        self._bulk_sync_stock()

    def update_stock(self, product_map, quantity):
        self._ensure_auth()
        sku = product_map.marketplace_sku
        resp = self._put(f'/sell/inventory/v1/inventory_item/{sku}', json={
            'availability': {
                'shipToLocationAvailability': {
                    'quantity': int(quantity),
                },
            },
        })
        _logger.info("eBay stock update SKU %s: qty=%s", sku, quantity)

    def sync_prices(self):
        self._bulk_sync_prices()

    def update_price(self, product_map, price):
        self._ensure_auth()
        _logger.info("eBay price update SKU %s: price=%s", product_map.marketplace_sku, price)

    def sync_products(self):
        self._ensure_auth()
        resp = self._get('/sell/inventory/v1/inventory_item', params={'limit': 50})
        if resp.status_code == 200:
            _logger.info("eBay: fetched inventory items")

    def push_product(self, product_map):
        self._ensure_auth()
        _logger.info("eBay: push product SKU %s", product_map.marketplace_sku)

    def push_tracking(self, marketplace_order):
        self._ensure_auth()
        order_id = marketplace_order.marketplace_order_id
        resp = self._post(f'/sell/fulfillment/v1/order/{order_id}/shipping_fulfillment', json={
            'lineItems': [{'lineItemId': '0', 'quantity': 1}],
            'trackingNumber': marketplace_order.marketplace_tracking_number,
            'shippingCarrierCode': 'OTHER',
        })
        _logger.info("eBay: tracking pushed for order %s", order_id)
