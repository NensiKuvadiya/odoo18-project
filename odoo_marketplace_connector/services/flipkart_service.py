# -*- coding: utf-8 -*-
"""
Flipkart Seller API Integration Service.

Endpoints:
- /orders/search – fetch orders
- /skus/{sku}/inventory – update stock
- /listings/update – price/product updates
"""

import json
import logging
from datetime import datetime, timedelta

from odoo import fields
from .base_service import BaseMarketplaceService

_logger = logging.getLogger(__name__)


class FlipkartService(BaseMarketplaceService):

    def _ensure_auth(self):
        """Flipkart uses OAuth2 client_credentials grant."""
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
        resp = self.session.post(
            'https://api.flipkart.net/oauth-service/oauth/token',
            params={'grant_type': 'client_credentials', 'scope': 'Seller_Api'},
            headers={'Authorization': f'Basic {creds}'},
        )
        if resp.status_code != 200:
            raise Exception(f'Flipkart auth failed: {resp.text}')
        data = resp.json()
        expiry = fields.Datetime.add(fields.Datetime.now(), seconds=data.get('expires_in', 86400))
        self.account.sudo().write({
            'access_token': data['access_token'],
            'token_expiry': expiry,
        })
        self.session.headers['Authorization'] = f'Bearer {data["access_token"]}'

    def test_connection(self):
        self._ensure_auth()
        resp = self._get('/listings/v3/search', params={'status': 'ACTIVE', 'pageSize': 1})
        if resp.status_code in (200, 204):
            return True
        raise Exception(f'Flipkart connection failed: {resp.status_code} {resp.text[:300]}')

    # ----------------------------------------------------------------
    # Orders
    # ----------------------------------------------------------------
    def sync_orders(self):
        self._ensure_auth()
        last = self.account.last_sync_orders
        params = {'status': 'APPROVED'}
        if last:
            params['fromDate'] = last.strftime('%Y-%m-%dT%H:%M:%S.000Z')

        resp = self._post('/orders/search', json={'filter': params})
        if resp.status_code != 200:
            raise Exception(f'Flipkart order fetch failed: {resp.text[:500]}')

        data = resp.json()
        order_items = data.get('orderItems', [])

        # Group by orderId
        grouped = {}
        for item in order_items:
            oid = item.get('orderId', '')
            grouped.setdefault(oid, []).append(item)

        for oid, items in grouped.items():
            first = items[0]
            lines = []
            total = 0.0
            for item in items:
                price = float(item.get('priceComponents', {}).get('sellingPrice', 0))
                qty = int(item.get('quantity', 1))
                total += price * qty
                lines.append({
                    'sku': item.get('sku', ''),
                    'title': item.get('title', ''),
                    'quantity': qty,
                    'price': price,
                    'marketplace_product_id': item.get('listingId', ''),
                })

            shipping_addr = first.get('shipmentAddress', {})
            addr_str = ', '.join(filter(None, [
                shipping_addr.get('addressLine1', ''),
                shipping_addr.get('addressLine2', ''),
                shipping_addr.get('city', ''),
                shipping_addr.get('state', ''),
                shipping_addr.get('pincode', ''),
            ]))

            self._import_order({
                'marketplace_order_id': oid,
                'order_date': first.get('orderDate'),
                'status': first.get('status', ''),
                'customer_name': shipping_addr.get('name', ''),
                'customer_phone': shipping_addr.get('contactNumber', ''),
                'shipping_address': addr_str,
                'total': total,
                'currency': 'INR',
                'lines': lines,
                'raw_data': items,
            })

        _logger.info("Flipkart: imported %d orders for %s", len(grouped), self.account.name)

    # ----------------------------------------------------------------
    # Stock / Price / Products
    # ----------------------------------------------------------------
    def sync_stock(self):
        self._bulk_sync_stock()

    def update_stock(self, product_map, quantity):
        self._ensure_auth()
        resp = self._put(f'/listings/v3/update/inventory', json={
            'skuId': product_map.marketplace_sku,
            'inventory': [{'count': int(quantity)}],
        })
        _logger.info("Flipkart stock update SKU %s: qty=%s, status=%s",
                     product_map.marketplace_sku, quantity, resp.status_code)

    def sync_prices(self):
        self._bulk_sync_prices()

    def update_price(self, product_map, price):
        self._ensure_auth()
        resp = self._put('/listings/v3/update/price', json={
            'skuId': product_map.marketplace_sku,
            'mrp': price,
            'sellingPrice': price,
        })
        _logger.info("Flipkart price update SKU %s: price=%s", product_map.marketplace_sku, price)

    def sync_products(self):
        self._ensure_auth()
        resp = self._get('/listings/v3/search', params={'status': 'ACTIVE', 'pageSize': 50})
        if resp.status_code == 200:
            _logger.info("Flipkart: fetched product listings")

    def push_product(self, product_map):
        self._ensure_auth()
        _logger.info("Flipkart: push product SKU %s", product_map.marketplace_sku)

    def push_tracking(self, marketplace_order):
        self._ensure_auth()
        resp = self._post('/orders/v2/shipments', json={
            'orderId': marketplace_order.marketplace_order_id,
            'trackingId': marketplace_order.marketplace_tracking_number,
        })
        _logger.info("Flipkart: tracking pushed for %s", marketplace_order.marketplace_order_id)
