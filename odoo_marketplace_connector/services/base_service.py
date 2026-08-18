# -*- coding: utf-8 -*-
"""
Abstract base class for all marketplace service integrations.
Every marketplace adapter must subclass this and implement the abstract methods.
"""

import json
import time
import logging
import requests

from odoo import fields

_logger = logging.getLogger(__name__)


class BaseMarketplaceService:
    """
    Base class providing common HTTP helpers, logging, and the contract
    that each marketplace adapter must fulfill.
    """

    def __init__(self, account):
        """
        :param account: marketplace.account recordset (single record)
        """
        self.account = account
        self.env = account.env
        self.base_url = account.base_url or ''
        self.session = requests.Session()
        self.session.headers.update({
            'Accept': 'application/json',
            'Content-Type': 'application/json',
        })

    # ----------------------------------------------------------------
    # HTTP helpers
    # ----------------------------------------------------------------
    def _request(self, method, endpoint, **kwargs):
        """Execute an HTTP request and log it."""
        url = f"{self.base_url.rstrip('/')}/{endpoint.lstrip('/')}"
        start = time.time()
        response = None
        try:
            response = self.session.request(method, url, timeout=30, **kwargs)
            elapsed = round((time.time() - start) * 1000, 2)

            self._log_api_call(method, endpoint, kwargs.get('json') or kwargs.get('data'),
                               response.text[:4096], response.status_code, elapsed)

            if response.status_code >= 400:
                _logger.warning("Marketplace API error %s %s: %s %s",
                                method, url, response.status_code, response.text[:500])
            return response
        except Exception as e:
            elapsed = round((time.time() - start) * 1000, 2)
            self._log_api_call(method, endpoint, kwargs.get('json'),
                               str(e), 0, elapsed, level='error')
            raise

    def _get(self, endpoint, **kwargs):
        return self._request('GET', endpoint, **kwargs)

    def _post(self, endpoint, **kwargs):
        return self._request('POST', endpoint, **kwargs)

    def _put(self, endpoint, **kwargs):
        return self._request('PUT', endpoint, **kwargs)

    def _patch(self, endpoint, **kwargs):
        return self._request('PATCH', endpoint, **kwargs)

    def _delete(self, endpoint, **kwargs):
        return self._request('DELETE', endpoint, **kwargs)

    def _log_api_call(self, method, endpoint, request_data, response_data,
                      status, duration, level='info'):
        try:
            self.env['marketplace.log'].sudo().create({
                'account_id': self.account.id,
                'operation': 'other',
                'level': level,
                'message': f'{method} {endpoint}',
                'request_data': json.dumps(request_data, default=str)[:4096] if request_data else '',
                'response_data': str(response_data)[:4096] if response_data else '',
                'http_status': status,
                'duration_ms': duration,
            })
        except Exception:
            _logger.warning("Failed to log marketplace API call", exc_info=True)

    # ----------------------------------------------------------------
    # Auth helpers
    # ----------------------------------------------------------------
    def _ensure_auth(self):
        """Refresh tokens if expired. Subclasses should override."""
        pass

    # ----------------------------------------------------------------
    # Abstract contract – subclasses MUST implement
    # ----------------------------------------------------------------
    def test_connection(self):
        """Test the API connection. Return True or raise."""
        raise NotImplementedError

    def sync_orders(self):
        """Fetch new orders from the marketplace and create marketplace.order records."""
        raise NotImplementedError

    def sync_products(self):
        """Fetch product catalog from the marketplace."""
        raise NotImplementedError

    def sync_stock(self):
        """Push Odoo stock levels to the marketplace."""
        raise NotImplementedError

    def sync_prices(self):
        """Push computed prices to the marketplace."""
        raise NotImplementedError

    def push_product(self, product_map):
        """Push a single product listing to the marketplace."""
        raise NotImplementedError

    def update_stock(self, product_map, quantity):
        """Update stock for a single product on the marketplace."""
        raise NotImplementedError

    def update_price(self, product_map, price):
        """Update price for a single product on the marketplace."""
        raise NotImplementedError

    def push_tracking(self, marketplace_order):
        """Push shipment tracking info to the marketplace."""
        raise NotImplementedError

    # ----------------------------------------------------------------
    # Common order import helper
    # ----------------------------------------------------------------
    def _import_order(self, order_data):
        """
        Create a marketplace.order record from normalized order data.

        Expected keys in order_data:
            marketplace_order_id, order_date, status, customer_name,
            customer_email, customer_phone, shipping_address,
            total, shipping_charge, tax, discount, commission,
            currency, lines (list of dicts), raw_data
        """
        MpOrder = self.env['marketplace.order'].sudo()

        existing = MpOrder.search([
            ('account_id', '=', self.account.id),
            ('marketplace_order_id', '=', order_data['marketplace_order_id']),
        ], limit=1)

        if existing:
            # Update status only
            existing.write({
                'marketplace_status': order_data.get('status', existing.marketplace_status),
            })
            return existing

        vals = {
            'account_id': self.account.id,
            'marketplace_order_id': order_data['marketplace_order_id'],
            'marketplace_order_date': order_data.get('order_date', fields.Datetime.now()),
            'marketplace_status': order_data.get('status', ''),
            'marketplace_payment_status': order_data.get('payment_status', ''),
            'marketplace_shipping_method': order_data.get('shipping_method', ''),
            'customer_name': order_data.get('customer_name', ''),
            'customer_email': order_data.get('customer_email', ''),
            'customer_phone': order_data.get('customer_phone', ''),
            'shipping_address': order_data.get('shipping_address', ''),
            'billing_address': order_data.get('billing_address', ''),
            'marketplace_total': order_data.get('total', 0),
            'marketplace_shipping_charge': order_data.get('shipping_charge', 0),
            'marketplace_tax': order_data.get('tax', 0),
            'marketplace_discount': order_data.get('discount', 0),
            'marketplace_commission': order_data.get('commission', 0),
            'marketplace_currency': order_data.get('currency', 'INR'),
            'order_lines_json': json.dumps(order_data.get('lines', []), default=str),
            'raw_data': json.dumps(order_data.get('raw_data', {}), default=str)[:16000],
            'sync_state': 'pending',
        }
        record = MpOrder.create(vals)
        return record

    def _bulk_sync_stock(self):
        """Common stock sync: find all mapped products, push stock with buffer."""
        mappings = self.env['marketplace.product.map'].sudo().search([
            ('account_id', '=', self.account.id),
            ('active', '=', True),
            ('product_id', '!=', False),
        ])
        StockSync = self.env['marketplace.stock.sync'].sudo()
        buffer = self.account.buffer_stock or 0

        for mp in mappings:
            odoo_stock = mp.product_id.qty_available
            pushed = max(odoo_stock - buffer, 0)
            try:
                self.update_stock(mp, pushed)
                mp.write({'marketplace_stock': pushed, 'last_synced': fields.Datetime.now()})
                StockSync._record_sync(
                    self.account, mp.product_id, mp,
                    odoo_stock, mp.marketplace_stock, pushed, buffer, 'success')
            except Exception as e:
                StockSync._record_sync(
                    self.account, mp.product_id, mp,
                    odoo_stock, mp.marketplace_stock, 0, buffer, 'error', str(e))

    def _bulk_sync_prices(self):
        """Common price sync: compute price rules and push."""
        PriceRule = self.env['marketplace.price.rule']
        mappings = self.env['marketplace.product.map'].sudo().search([
            ('account_id', '=', self.account.id),
            ('active', '=', True),
            ('product_id', '!=', False),
        ])
        for mp in mappings:
            price = PriceRule._compute_marketplace_price(mp.product_id, self.account)
            try:
                self.update_price(mp, price)
                mp.write({'marketplace_price': price, 'last_synced': fields.Datetime.now()})
            except Exception as e:
                _logger.warning("Price sync failed for %s: %s", mp.marketplace_sku, e)
