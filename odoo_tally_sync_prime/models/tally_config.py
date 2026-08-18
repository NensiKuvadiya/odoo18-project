# -*- coding: utf-8 -*-
"""
TALLY CONFIG MODEL - ODOO 18 + TALLY PRIME COMPATIBLE
=======================================================
Tally Prime Setup:
  Gateway of Tally → F12 → Advanced Configuration → Enable ODBC Server → YES
  Default Port: 9000
"""

from odoo import models, fields, api
import requests
import logging

_logger = logging.getLogger(__name__)


class TallyConfig(models.Model):
    _name = 'tally.config'
    _description = 'Tally Connection Configuration'
    _rec_name = 'name'

    name = fields.Char(string='Config Name', required=True, default='Default Tally Config')

    tally_host = fields.Char(
        string='Tally Host/IP', default='localhost', required=True,
        help='Same PC = localhost | Network PC = 192.168.1.10'
    )
    tally_port = fields.Integer(
        string='Tally Port', default=9000, required=True,
        help='Tally Prime Gateway port - Default 9000'
    )
    tally_company = fields.Char(
        string='Tally Company Name',
        help='Enter the exact company name as it appears in Tally Prime (copy-paste recommended)'
    )

    sync_customers = fields.Boolean(string='Sync Customers/Ledgers', default=True)
    sync_invoices  = fields.Boolean(string='Sync Invoices/Vouchers', default=True)
    sync_products  = fields.Boolean(string='Sync Products/Stock Items', default=True)
    sync_payments  = fields.Boolean(string='Sync Payments', default=True)

    auto_sync = fields.Boolean(string='Enable Auto Sync', default=False)
    sync_interval = fields.Selection([
        ('hourly', 'Every Hour'),
        ('daily', 'Daily'),
        ('manual', 'Manual Only'),
    ], string='Sync Interval', default='daily')

    last_sync_date   = fields.Datetime(string='Last Sync Date', readonly=True)
    last_sync_status = fields.Selection([
        ('success', 'Success'),
        ('failed', 'Failed'),
        ('partial', 'Partial'),
    ], string='Last Sync Status', readonly=True)
    last_sync_log = fields.Text(string='Last Sync Log', readonly=True)
    active = fields.Boolean(default=True)

    @api.model
    def get_active_config(self):
        config = self.search([('active', '=', True)], limit=1)
        if not config:
            raise Exception(
                "No Tally configuration found! "
                "Please go to Accounting → Tally Sync → Tally Configuration and create one."
            )
        return config

    def get_tally_url(self):
        return f"http://{self.tally_host}:{self.tally_port}"

    def test_connection(self):
        self.ensure_one()
        # Tally Prime company list request
        xml_request = """<ENVELOPE>
    <HEADER>
        <VERSION>1</VERSION>
        <TALLYREQUEST>Export Data</TALLYREQUEST>
        <TYPE>Collection</TYPE>
        <ID>List of Companies</ID>
    </HEADER>
    <BODY>
        <DESC>
            <STATICVARIABLES>
                <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
            </STATICVARIABLES>
            <TDL><TDLMESSAGE>
                <COLLECTION NAME="List of Companies" ISMODIFY="No">
                    <TYPE>Company</TYPE>
                    <NATIVEMETHOD>Name</NATIVEMETHOD>
                </COLLECTION>
            </TDLMESSAGE></TDL>
        </DESC>
    </BODY>
</ENVELOPE>"""
        try:
            response = requests.post(
                self.get_tally_url(),
                data=xml_request.encode('utf-8'),
                headers={'Content-Type': 'text/xml'},
                timeout=10
            )
            if response.status_code == 200:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Connection Successful!',
                        'message': (
                            f'Connected to Tally Prime successfully! '
                            f'Port {self.tally_port} is working.'
                        ),
                        'type': 'success',
                        'sticky': False,
                    }
                }
        except requests.exceptions.ConnectionError:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Connection Failed!',
                    'message': (
                        f'Cannot connect to Tally Prime.\n'
                        f'Check: (1) Is Tally Prime open? '
                        f'(2) Is Gateway of Tally enabled (F12 → Advanced Config → ODBC Server = Yes)? '
                        f'(3) Is port {self.tally_port} allowed by firewall?'
                    ),
                    'type': 'danger',
                    'sticky': True,
                }
            }
        except Exception as e:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Connection Error',
                    'message': str(e),
                    'type': 'danger',
                    'sticky': True,
                }
            }
