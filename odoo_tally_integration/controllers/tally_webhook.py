# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request
import json
import logging
import xml.etree.ElementTree as ET

_logger = logging.getLogger(__name__)


class TallyWebhookController(http.Controller):
    """
    Controller to receive push notifications from Tally (if configured).
    Tally can be configured to POST data to Odoo on voucher creation.
    Endpoint: POST /tally/webhook
    """

    @http.route('/tally/webhook', type='http', auth='public', methods=['POST'], csrf=False)
    def receive_tally_data(self, **kwargs):
        try:
            body = request.httprequest.get_data(as_text=True)
            content_type = request.httprequest.content_type or ''

            if 'xml' in content_type:
                return self._handle_xml(body)
            elif 'json' in content_type:
                return self._handle_json(body)
            else:
                # Try XML first
                try:
                    return self._handle_xml(body)
                except Exception:
                    return request.make_response(
                        json.dumps({'status': 'error', 'message': 'Unsupported content type'}),
                        headers=[('Content-Type', 'application/json')],
                        status=400
                    )
        except Exception as e:
            _logger.error("Tally webhook error: %s", str(e))
            return request.make_response(
                json.dumps({'status': 'error', 'message': str(e)}),
                headers=[('Content-Type', 'application/json')],
                status=500
            )

    def _handle_xml(self, body):
        root = ET.fromstring(body)
        voucher_elem = root.find('.//VOUCHER')
        if voucher_elem is None:
            return request.make_response(
                json.dumps({'status': 'error', 'message': 'No VOUCHER element found'}),
                headers=[('Content-Type', 'application/json')],
                status=400
            )

        vtype_elem = voucher_elem.find('VOUCHERTYPENAME')
        vtype = vtype_elem.text if vtype_elem is not None else 'Sales'

        config = request.env['tally.config'].sudo().search([('active', '=', True)], limit=1)

        # Log the incoming webhook
        request.env['tally.log'].sudo().create({
            'name': f'Webhook: Tally {vtype} Voucher',
            'sync_type': 'tally_to_odoo',
            'record_type': 'invoice' if 'Sales' in vtype else 'vendor_bill',
            'state': 'success',
            'message': 'Received via webhook',
            'xml_request': body,
        })

        return request.make_response(
            json.dumps({'status': 'success', 'message': 'Webhook received and logged'}),
            headers=[('Content-Type', 'application/json')]
        )

    def _handle_json(self, body):
        data = json.loads(body)
        _logger.info("Tally JSON webhook received: %s", data)
        return request.make_response(
            json.dumps({'status': 'success', 'message': 'JSON data received'}),
            headers=[('Content-Type', 'application/json')]
        )

    @http.route('/tally/status', type='http', auth='public', methods=['GET'], csrf=False)
    def tally_status(self):
        """Health check endpoint."""
        config = request.env['tally.config'].sudo().search([('active', '=', True)], limit=1)
        return request.make_response(
            json.dumps({
                'status': 'active',
                'tally_configured': bool(config),
                'tally_host': config.tally_host if config else None,
                'tally_state': config.state if config else None,
            }),
            headers=[('Content-Type', 'application/json')]
        )
