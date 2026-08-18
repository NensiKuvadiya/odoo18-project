# -*- coding: utf-8 -*-
"""
Meesho Partner API Integration Service.

Endpoints:
- /supplier/orders – order fetch
- /supplier/inventory – stock update
- /supplier/orders/accept – auto-accept
"""

import json
import logging
from datetime import datetime, timedelta

from odoo import fields
from .base_service import BaseMarketplaceService

_logger = logging.getLogger(__name__)


class MeeshoService(BaseMarketplaceService):

    def _ensure_auth(self):
        """Meesho uses API key in header."""
        self.session.headers['Authorization'] = f'Token {self.account.api_key}'

    def test_connection(self):
        self._ensure_auth()
        resp = self._get('/supplier/profile')
        if resp.status_code == 200:
            return True
        raise Exception(f'Meesho connection failed: {resp.status_code} {resp.text[:300]}')

    # ----------------------------------------------------------------
    # Orders
    # ----------------------------------------------------------------
    def sync_orders(self):
        self._ensure_auth()
        params = {'status': 'pending'}
        resp = self._get('/supplier/orders', params=params)
        if resp.status_code != 200:
            raise Exception(f'Meesho order fetch failed: {resp.text[:500]}')

        data = resp.json()
        orders = data.get('orders', [])

        for order in orders:
            lines = []
            for item in order.get('items', []):
                lines.append({
                    'sku': item.get('sku', ''),
                    'title': item.get('product_name', ''),
                    'quantity': int(item.get('quantity', 1)),
                    'price': float(item.get('supplier_price', 0)),
                    'marketplace_product_id': str(item.get('product_id', '')),
                })

            addr = order.get('shipping_address', {})
            addr_str = ', '.join(filter(None, [
                addr.get('address_line1', ''),
                addr.get('address_line2', ''),
                addr.get('city', ''),
                addr.get('state', ''),
                addr.get('pincode', ''),
            ]))

            self._import_order({
                'marketplace_order_id': str(order.get('order_id', '')),
                'order_date': order.get('created_at'),
                'status': order.get('status', ''),
                'customer_name': addr.get('name', ''),
                'customer_phone': addr.get('phone', ''),
                'shipping_address': addr_str,
                'total': float(order.get('total_amount', 0)),
                'shipping_charge': float(order.get('shipping_charge', 0)),
                'currency': 'INR',
                'lines': lines,
                'raw_data': order,
            })

        _logger.info("Meesho: imported %d orders for %s", len(orders), self.account.name)

        # Auto-accept pending orders
        self._auto_accept_orders(orders)

    def _auto_accept_orders(self, orders):
        """Auto-accept pending orders on Meesho."""
        for order in orders:
            if order.get('status') == 'pending':
                try:
                    self._post('/supplier/orders/accept', json={
                        'order_id': order.get('order_id'),
                    })
                except Exception:
                    _logger.warning("Meesho: failed to auto-accept order %s", order.get('order_id'))

    # ----------------------------------------------------------------
    # Stock / Price / Products
    # ----------------------------------------------------------------
    def sync_stock(self):
        self._bulk_sync_stock()

    def update_stock(self, product_map, quantity):
        self._ensure_auth()
        resp = self._post('/supplier/inventory/update', json={
            'sku': product_map.marketplace_sku,
            'available_quantity': int(quantity),
        })
        _logger.info("Meesho stock update SKU %s: qty=%s", product_map.marketplace_sku, quantity)

    def sync_prices(self):
        self._bulk_sync_prices()

    def update_price(self, product_map, price):
        self._ensure_auth()
        _logger.info("Meesho price update SKU %s: price=%s", product_map.marketplace_sku, price)

    def sync_products(self):
        self._ensure_auth()
        resp = self._get('/supplier/products')
        if resp.status_code == 200:
            _logger.info("Meesho: fetched product catalog")

    def push_product(self, product_map):
        self._ensure_auth()
        _logger.info("Meesho: push product SKU %s", product_map.marketplace_sku)

    def push_tracking(self, marketplace_order):
        self._ensure_auth()
        resp = self._post('/supplier/orders/shipment', json={
            'order_id': marketplace_order.marketplace_order_id,
            'tracking_number': marketplace_order.marketplace_tracking_number,
        })
        _logger.info("Meesho: tracking pushed for %s", marketplace_order.marketplace_order_id)
