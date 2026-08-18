# -*- coding: utf-8 -*-
"""
Webhook controller – receives real-time push events from marketplaces.
"""

import json
import hmac
import hashlib
import logging

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class MarketplaceWebhookController(http.Controller):

    @http.route('/marketplace/webhook/<string:marketplace>/<int:account_id>',
                type='http', auth='none', methods=['POST'], csrf=False, cors='*')
    def receive_webhook(self, marketplace, account_id, **kw):
        """
        Universal webhook endpoint.
        URL format: /marketplace/webhook/<marketplace>/<account_id>
        e.g. /marketplace/webhook/amazon/3
        """
        try:
            body = json.loads(request.httprequest.data or '{}')
        except Exception:
            return request.make_response(
                json.dumps({'error': 'Invalid JSON'}), status=400,
                headers=[('Content-Type', 'application/json')])

        # Find account
        account = request.env['marketplace.account'].sudo().browse(account_id)
        if not account.exists() or account.marketplace_type != marketplace:
            return request.make_response(
                json.dumps({'error': 'Account not found'}), status=404,
                headers=[('Content-Type', 'application/json')])

        # Validate webhook signature
        if account.webhook_secret:
            signature = request.httprequest.headers.get('X-Webhook-Signature', '')
            expected = hmac.new(
                account.webhook_secret.encode(),
                request.httprequest.data,
                hashlib.sha256
            ).hexdigest()
            if not hmac.compare_digest(signature, expected):
                account._log('webhook', 'warning', 'Invalid webhook signature')
                return request.make_response(
                    json.dumps({'error': 'Invalid signature'}), status=403,
                    headers=[('Content-Type', 'application/json')])

        # Log
        account._log('webhook', 'info',
                      f'Webhook received: {body.get("event_type", "unknown")}',
                      json.dumps(body, default=str)[:4096])

        # Route by event type
        event_type = body.get('event_type') or body.get('type') or body.get('topic', '')

        try:
            if 'order' in event_type.lower():
                self._handle_order_event(account, body)
            elif 'inventory' in event_type.lower() or 'stock' in event_type.lower():
                self._handle_stock_event(account, body)
            elif 'return' in event_type.lower():
                self._handle_return_event(account, body)
            else:
                _logger.info("Unhandled webhook event type: %s for %s", event_type, account.name)
        except Exception as e:
            account._log('webhook', 'error', f'Webhook processing failed: {e}')
            _logger.exception("Webhook error for %s", account.name)

        return request.make_response(
            json.dumps({'status': 'ok'}),
            headers=[('Content-Type', 'application/json')])

    def _handle_order_event(self, account, data):
        """Process order-related webhook events."""
        order_id = (data.get('order_id') or data.get('marketplace_order_id') or
                    data.get('payload', {}).get('order_id', ''))
        status = data.get('status') or data.get('order_status', '')

        if not order_id:
            return

        # Check if order exists
        existing = request.env['marketplace.order'].sudo().search([
            ('account_id', '=', account.id),
            ('marketplace_order_id', '=', str(order_id)),
        ], limit=1)

        if existing:
            vals = {}
            if status:
                vals['marketplace_status'] = status
                if status.lower() in ('cancelled', 'canceled'):
                    vals['sync_state'] = 'cancelled'
                elif status.lower() in ('returned', 'refunded'):
                    vals['sync_state'] = 'returned'
            tracking = data.get('tracking_number') or data.get('tracking_id', '')
            if tracking:
                vals['marketplace_tracking_number'] = tracking
            if vals:
                existing.write(vals)
        else:
            # Trigger a sync to import this order
            try:
                service = account._get_service()
                service.sync_orders()
            except Exception as e:
                account._log('webhook', 'error', f'Order sync triggered by webhook failed: {e}')

    def _handle_stock_event(self, account, data):
        """Process stock/inventory webhook events."""
        sku = data.get('sku') or data.get('seller_sku', '')
        if sku:
            mapping = request.env['marketplace.product.map'].sudo().search([
                ('account_id', '=', account.id),
                ('marketplace_sku', '=', sku),
            ], limit=1)
            if mapping:
                mapping.action_sync_stock()

    def _handle_return_event(self, account, data):
        """Process return/refund webhook events."""
        order_id = data.get('order_id') or data.get('marketplace_order_id', '')
        if order_id:
            existing = request.env['marketplace.order'].sudo().search([
                ('account_id', '=', account.id),
                ('marketplace_order_id', '=', str(order_id)),
            ], limit=1)
            if existing:
                existing.write({
                    'sync_state': 'returned',
                    'marketplace_status': 'Returned',
                })

    # ----------------------------------------------------------------
    # Marketplace-specific webhook endpoints
    # ----------------------------------------------------------------
    @http.route('/marketplace/webhook/amazon/sns', type='http', auth='none',
                methods=['POST'], csrf=False)
    def amazon_sns_webhook(self, **kw):
        """Amazon SNS subscription confirmation + notifications."""
        try:
            body = json.loads(request.httprequest.data or '{}')
        except Exception:
            return request.make_response('Invalid JSON', status=400)

        # Handle SNS subscription confirmation
        if body.get('Type') == 'SubscriptionConfirmation':
            subscribe_url = body.get('SubscribeURL')
            if subscribe_url:
                import requests as req
                req.get(subscribe_url, timeout=10)
            return request.make_response('OK')

        # Handle notification
        if body.get('Type') == 'Notification':
            message = json.loads(body.get('Message', '{}'))
            _logger.info("Amazon SNS notification: %s", message.get('NotificationType', 'unknown'))

        return request.make_response('OK')
