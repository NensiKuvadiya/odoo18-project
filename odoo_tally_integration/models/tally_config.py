# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError
import requests
import logging

_logger = logging.getLogger(__name__)


class TallyConfig(models.Model):
    _name = 'tally.config'
    _description = 'Tally Integration Configuration'
    _rec_name = 'name'

    name = fields.Char(string='Configuration Name', required=True, default='Tally Config')
    tally_host = fields.Char(
        string='Tally Host / IP', required=True, default='localhost',
        help='IP address or hostname of the machine running Tally')
    tally_port = fields.Integer(
        string='Tally Port', required=True, default=9000,
        help='Tally XML Server port (default: 9000)')
    tally_company = fields.Char(
        string='Tally Company Name', required=True,
        help='Exact company name as shown in Tally (case-sensitive)')
    active = fields.Boolean(string='Active', default=True)
    state = fields.Selection([
        ('draft', 'Not Tested'),
        ('connected', 'Connected'),
        ('error', 'Connection Error'),
    ], string='Status', default='draft', readonly=True)

    # Sync Options
    sync_invoices = fields.Boolean(string='Sync Customer Invoices', default=True)
    sync_vendor_bills = fields.Boolean(string='Sync Vendor Bills', default=True)
    sync_customers = fields.Boolean(string='Sync Customers/Vendors', default=True)
    sync_products = fields.Boolean(string='Sync Products', default=False)
    auto_sync = fields.Boolean(string='Enable Auto Sync (Cron)', default=False)
    sync_interval = fields.Selection([
        ('hourly', 'Every Hour'),
        ('daily', 'Every Day'),
        ('manual', 'Manual Only'),
    ], string='Sync Interval', default='manual')

    # Ledger Mappings
    sales_ledger = fields.Char(string='Sales Ledger (Tally)', default='Sales Account')
    purchase_ledger = fields.Char(string='Purchase Ledger (Tally)', default='Purchase Account')
    tax_ledger = fields.Char(string='Tax Ledger (Tally)', default='Output GST')
    roundoff_ledger = fields.Char(string='Round Off Ledger (Tally)', default='Round Off')

    # Last Sync
    last_sync_date = fields.Datetime(string='Last Sync Date', readonly=True)
    last_sync_status = fields.Char(string='Last Sync Status', readonly=True)

    @api.constrains('tally_port')
    def _check_port(self):
        for rec in self:
            if not (1 <= rec.tally_port <= 65535):
                raise UserError(_('Port number must be between 1 and 65535.'))

    def get_tally_url(self):
        self.ensure_one()
        return f"http://{self.tally_host}:{self.tally_port}"

    def test_connection(self):
        self.ensure_one()
        xml_request = """<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>List of Companies</REPORTNAME>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""
        try:
            response = requests.post(
                self.get_tally_url(),
                data=xml_request.encode('utf-8'),
                headers={'Content-Type': 'application/xml'},
                timeout=10,
            )
            if response.status_code == 200:
                self.write({'state': 'connected'})
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Connection Successful'),
                        'message': _('Successfully connected to Tally at %s:%s') % (self.tally_host, self.tally_port),
                        'type': 'success',
                        'sticky': False,
                    }
                }
            else:
                self.write({'state': 'error'})
                raise UserError(_('Connection failed. HTTP Status: %s') % response.status_code)
        except requests.exceptions.ConnectionError:
            self.write({'state': 'error'})
            raise UserError(_(
                'Cannot connect to Tally at %s:%s\n\n'
                'Please verify:\n'
                '  1. Tally is open and running\n'
                '  2. XML Server is enabled (F12 > Advanced Config > Enable XML Server)\n'
                '  3. The Host IP and Port match your Tally settings\n'
                '  4. Firewall allows TCP on port %s'
            ) % (self.tally_host, self.tally_port, self.tally_port))
        except requests.exceptions.Timeout:
            self.write({'state': 'error'})
            raise UserError(_('Connection timed out. Tally may be busy or unreachable.'))
        except Exception as e:
            self.write({'state': 'error'})
            raise UserError(_('Unexpected error: %s') % str(e))

    @api.model
    def get_active_config(self):
        """Return the active connected config, or raise a user-friendly error."""
        config = self.search([('active', '=', True), ('state', '=', 'connected')], limit=1)
        if not config:
            config = self.search([('active', '=', True)], limit=1)
        if not config:
            raise UserError(_(
                'No Tally configuration found.\n'
                'Go to Accounting > Tally Integration > Tally Configuration to set it up.'
            ))
        return config

    def sync_ledgers_to_tally(self):
        """
        Manually sync all sales/purchase/tax ledgers AND all customers/vendors
        to Tally. Creates missing ledgers automatically.
        Only creates each unique ledger name once (first occurrence wins).
        """
        self.ensure_one()
        from ..models.tally_connector import TallyConnector
        connector = TallyConnector(self.tally_host, self.tally_port, self.tally_company)

        created = []
        errors = []
        processed = set()  # track ledger names already created

        # --- Sales ledger ---
        sales = (self.sales_ledger or '').strip()
        if sales and sales.lower() not in processed:
            ok, msg = connector.ensure_sales_ledger(sales)
            (created if ok else errors).append(f"{sales}: {msg}")
            processed.add(sales.lower())

        # --- Purchase ledger ---
        purchase = (self.purchase_ledger or '').strip()
        if purchase and purchase.lower() not in processed:
            ok, msg = connector.ensure_purchase_ledger(purchase)
            (created if ok else errors).append(f"{purchase}: {msg}")
            processed.add(purchase.lower())

        # --- Tax ledger (only if different name from sales/purchase) ---
        tax = (self.tax_ledger or '').strip()
        if tax and tax.lower() not in processed:
            ok, msg = connector.ensure_tax_ledger(tax, is_output=True)
            (created if ok else errors).append(f"{tax}: {msg}")
            processed.add(tax.lower())

        # --- Round-off ledger (only if different name) ---
        roundoff = (self.roundoff_ledger or '').strip()
        if roundoff and roundoff.lower() not in processed:
            ok, msg = connector.ensure_ledger(roundoff, 'Indirect Expenses')
            (created if ok else errors).append(f"{roundoff}: {msg}")
            processed.add(roundoff.lower())

        # --- Customers ---
        if self.sync_customers:
            customers = self.env['res.partner'].search([
                ('customer_rank', '>', 0), ('active', '=', True)
            ])
            for partner in customers:
                if partner.name and partner.name.strip().lower() not in processed:
                    ok, msg = connector.ensure_party_ledger(partner, is_customer=True)
                    (created if ok else errors).append(f"Customer {partner.name}: {msg}")
                    processed.add(partner.name.strip().lower())

            vendors = self.env['res.partner'].search([
                ('supplier_rank', '>', 0), ('active', '=', True)
            ])
            for partner in vendors:
                if partner.name and partner.name.strip().lower() not in processed:
                    ok, msg = connector.ensure_party_ledger(partner, is_customer=False)
                    (created if ok else errors).append(f"Vendor {partner.name}: {msg}")
                    processed.add(partner.name.strip().lower())

        summary = f"Synced {len(created)} ledgers to Tally."
        if errors:
            summary += f" {len(errors)} warnings (check logs)."
        _logger.info("Tally Ledger Sync: %s", summary)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Ledger Sync Complete'),
                'message': summary,
                'type': 'success' if not errors else 'warning',
                'sticky': False,
            }
        }

