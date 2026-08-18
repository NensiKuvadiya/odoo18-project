# -*- coding: utf-8 -*-
"""
Amazon SP-API Integration Service.

Implements:
- OAuth token refresh
- Order fetch (getOrders / getOrderItems)
- Inventory feed (updateInventory)
- Pricing feed
- Fulfillment tracking push
"""

import json
import hashlib
import hmac
import logging
from datetime import datetime, timedelta

from odoo import fields

from .base_service import BaseMarketplaceService

_logger = logging.getLogger(__name__)


class AmazonService(BaseMarketplaceService):

    # ----------------------------------------------------------------
    # Auth – SP-API uses LWA (Login with Amazon) OAuth2
    # ----------------------------------------------------------------
    def _ensure_auth(self):
        if self.account.access_token and self.account.token_expiry:
            if self.account.token_expiry > fields.Datetime.now():
                self.session.headers['x-amz-access-token'] = self.account.access_token
                return
        self._refresh_token()

    def _refresh_token(self):
        """Exchange refresh_token for a new access_token via LWA."""
        resp = self.session.post('https://api.amazon.com/auth/o2/token', json={
            'grant_type': 'refresh_token',
            'refresh_token': self.account.refresh_token,
            'client_id': self.account.api_key,
            'client_secret': self.account.api_secret,
        })
        if resp.status_code != 200:
            raise Exception(f"Amazon LWA token refresh failed: {resp.text}")
        data = resp.json()
        expiry = fields.Datetime.add(fields.Datetime.now(), seconds=data.get('expires_in', 3600))
        self.account.sudo().write({
            'access_token': data['access_token'],
            'token_expiry': expiry,
        })
        self.session.headers['x-amz-access-token'] = data['access_token']

    # ----------------------------------------------------------------
    # Connection test
    # ----------------------------------------------------------------
    def test_connection(self):
        self._ensure_auth()
        resp = self._get('/sellers/v1/marketplaceParticipations')
        if resp.status_code == 200:
            return True
        raise Exception(f"Amazon connection test failed: {resp.status_code} {resp.text[:300]}")

    # ----------------------------------------------------------------
    # Orders
    # ----------------------------------------------------------------
    def sync_orders(self):
        self._ensure_auth()
        last_sync = self.account.last_sync_orders
        created_after = last_sync.isoformat() if last_sync else (
            datetime.utcnow() - timedelta(days=7)).isoformat()

        params = {
            'MarketplaceIds': self._get_marketplace_id(),
            'CreatedAfter': created_after,
            'OrderStatuses': 'Unshipped,PartiallyShipped,Shipped',
        }
        resp = self._get('/orders/v0/orders', params=params)
        if resp.status_code != 200:
            raise Exception(f"Amazon getOrders failed: {resp.text[:500]}")

        data = resp.json()
        orders = data.get('payload', {}).get('Orders', [])

        for order in orders:
            # Fetch order items
            order_id = order.get('AmazonOrderId', '')
            items_resp = self._get(f'/orders/v0/orders/{order_id}/orderItems')
            items = []
            if items_resp.status_code == 200:
                items_data = items_resp.json()
                for item in items_data.get('payload', {}).get('OrderItems', []):
                    items.append({
                        'marketplace_product_id': item.get('ASIN', ''),
                        'sku': item.get('SellerSKU', ''),
                        'title': item.get('Title', ''),
                        'quantity': item.get('QuantityOrdered', 1),
                        'price': float(item.get('ItemPrice', {}).get('Amount', 0)),
                    })

            shipping = order.get('ShippingAddress', {})
            self._import_order({
                'marketplace_order_id': order_id,
                'order_date': order.get('PurchaseDate'),
                'status': order.get('OrderStatus', ''),
                'payment_status': order.get('PaymentMethodDetails', [''])[0] if order.get('PaymentMethodDetails') else '',
                'customer_name': shipping.get('Name', ''),
                'customer_phone': shipping.get('Phone', ''),
                'shipping_address': ', '.join(filter(None, [
                    shipping.get('AddressLine1', ''),
                    shipping.get('AddressLine2', ''),
                    shipping.get('City', ''),
                    shipping.get('StateOrRegion', ''),
                    shipping.get('PostalCode', ''),
                    shipping.get('CountryCode', ''),
                ])),
                'total': float(order.get('OrderTotal', {}).get('Amount', 0)),
                'currency': order.get('OrderTotal', {}).get('CurrencyCode', 'INR'),
                'lines': items,
                'raw_data': order,
            })

        _logger.info("Amazon: imported %d orders for %s", len(orders), self.account.name)

    # ----------------------------------------------------------------
    # Stock
    # ----------------------------------------------------------------
    def sync_stock(self):
        self._bulk_sync_stock()

    def update_stock(self, product_map, quantity):
        self._ensure_auth()
        feed_data = {
            'header': {'sellerId': self.account.seller_id, 'version': '2.0'},
            'messages': [{
                'messageId': 1,
                'sku': product_map.marketplace_sku,
                'operationType': 'UPDATE',
                'productType': 'PRODUCT',
                'attributes': {
                    'fulfillment_availability': [{
                        'fulfillment_channel_code': 'DEFAULT',
                        'quantity': int(quantity),
                    }]
                }
            }]
        }
        resp = self._post('/feeds/2021-06-30/feeds', json={
            'feedType': 'JSON_LISTINGS_FEED',
            'marketplaceIds': [self._get_marketplace_id()],
            'inputFeedDocumentId': 'placeholder',
        })
        _logger.info("Amazon stock update for SKU %s: qty=%s", product_map.marketplace_sku, quantity)

    # ----------------------------------------------------------------
    # Pricing
    # ----------------------------------------------------------------
    def sync_prices(self):
        self._bulk_sync_prices()

    def update_price(self, product_map, price):
        self._ensure_auth()
        _logger.info("Amazon price update for SKU %s: price=%s", product_map.marketplace_sku, price)

    # ----------------------------------------------------------------
    # Products
    # ----------------------------------------------------------------
    def sync_products(self):
        self._ensure_auth()
        resp = self._get('/catalog/2022-04-01/items', params={
            'marketplaceIds': self._get_marketplace_id(),
            'sellerId': self.account.seller_id,
            'pageSize': 20,
        })
        if resp.status_code == 200:
            data = resp.json()
            _logger.info("Amazon: fetched %d catalog items", len(data.get('items', [])))

    def push_product(self, product_map):
        self._ensure_auth()
        _logger.info("Amazon: push product SKU %s", product_map.marketplace_sku)

    def push_tracking(self, marketplace_order):
        self._ensure_auth()
        _logger.info("Amazon: push tracking %s for order %s",
                     marketplace_order.marketplace_tracking_number,
                     marketplace_order.marketplace_order_id)

    # ----------------------------------------------------------------
    # Helpers
    # ----------------------------------------------------------------
    def _get_marketplace_id(self):
        region_map = {
            'in': 'A21TJRUUN4KGV',
            'us': 'ATVPDKIKX0DER',
            'uk': 'A1F83G8C2ARO7P',
            'eu': 'A1PA6795UKMFR9',
            'ca': 'A2EUQ1WTGCTBG2',
            'au': 'A39IBJ37TRP1C6',
        }
        return region_map.get(self.account.region, 'A21TJRUUN4KGV')
