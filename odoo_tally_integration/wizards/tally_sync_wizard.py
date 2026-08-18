# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError
from ..models.tally_connector import TallyConnector
import xml.etree.ElementTree as ET
from datetime import datetime, date
import logging

_logger = logging.getLogger(__name__)


class TallySyncWizard(models.TransientModel):
    _name = 'tally.sync.wizard'
    _description = 'Tally Sync Wizard'

    sync_direction = fields.Selection([
        ('odoo_to_tally', 'Push: Odoo Invoices  →  Tally'),
        ('tally_to_odoo', 'Pull: Tally Vouchers  →  Odoo'),
    ], string='Sync Direction', required=True, default='odoo_to_tally')

    # Odoo → Tally
    sync_all_pending = fields.Boolean(
        string='Sync All Pending (unsynced posted invoices)', default=True)

    # Tally → Odoo
    from_date = fields.Date(
        string='From Date',
        default=lambda self: date.today().replace(day=1))
    to_date = fields.Date(
        string='To Date',
        default=fields.Date.today)
    voucher_type = fields.Selection([
        ('Sales', 'Sales Vouchers (Customer Invoices)'),
        ('Purchase', 'Purchase Vouchers (Vendor Bills)'),
        ('Both', 'Both'),
    ], string='Voucher Type', default='Both')
    create_partners = fields.Boolean(
        string='Auto-Create Missing Partners', default=True)
    create_products = fields.Boolean(
        string='Auto-Create Missing Products', default=False)

    result_message = fields.Text(string='Result', readonly=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('done', 'Done'),
    ], default='draft')

    def action_sync(self):
        self.ensure_one()
        config = self.env['tally.config'].get_active_config()
        connector = TallyConnector(
            config.tally_host, config.tally_port, config.tally_company)

        if self.sync_direction == 'odoo_to_tally':
            self._push_odoo_to_tally(connector, config)
        else:
            self._pull_tally_to_odoo(connector, config)

        self.state = 'done'
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'tally.sync.wizard',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
        }

    def _push_odoo_to_tally(self, connector, config):
        domain = [
            ('state', '=', 'posted'),
            ('move_type', 'in', ['out_invoice', 'in_invoice']),
        ]
        if self.sync_all_pending:
            domain.append(('tally_sync_status', '!=', 'synced'))

        invoices = self.env['account.move'].search(domain)
        if not invoices:
            self.result_message = "No pending invoices found to push to Tally."
            return

        success = error = 0
        for inv in invoices:
            ok, msg, req, res = connector.push_invoice_to_tally(inv, config)
            self.env['tally.log'].create({
                'name': inv.name or 'Unknown',
                'sync_type': 'odoo_to_tally',
                'record_type': 'invoice' if inv.move_type == 'out_invoice' else 'vendor_bill',
                'state': 'success' if ok else 'error',
                'message': msg,
                'xml_request': req,
                'xml_response': res,
                'move_id': inv.id,
            })
            if ok:
                inv.write({
                    'tally_sync_status': 'synced',
                    'tally_sync_date': fields.Datetime.now(),
                    'tally_error_message': False,
                })
                success += 1
            else:
                inv.write({
                    'tally_sync_status': 'error',
                    'tally_error_message': msg,
                })
                error += 1

        self.result_message = (
            f"Push Complete!\n"
            f"Successful : {success}\n"
            f"Failed     : {error}"
        )

    def _pull_tally_to_odoo(self, connector, config):
        created = skipped = error = 0
        from_dt = datetime.combine(self.from_date, datetime.min.time())
        to_dt = datetime.combine(self.to_date, datetime.max.time())
        types = ['Sales', 'Purchase'] if self.voucher_type == 'Both' else [self.voucher_type]

        for vtype in types:
            try:
                root, raw_xml = connector.fetch_vouchers_xml(from_dt, to_dt, vtype)
                self.env['tally.log'].create({
                    'name': f'Pull {vtype} | {self.from_date} to {self.to_date}',
                    'sync_type': 'tally_to_odoo',
                    'record_type': 'invoice' if vtype == 'Sales' else 'vendor_bill',
                    'state': 'success',
                    'message': 'Vouchers fetched from Tally',
                    'xml_response': raw_xml,
                })
                for voucher in root.findall('.//VOUCHER'):
                    try:
                        result = self._process_tally_voucher(voucher, vtype)
                        if result == 'created':
                            created += 1
                        else:
                            skipped += 1
                    except Exception as e:
                        error += 1
                        _logger.error("Voucher processing error: %s", e)
            except Exception as e:
                error += 1
                _logger.error("Tally pull error (%s): %s", vtype, e)

        self.result_message = (
            f"Pull Complete!\n"
            f"Created  : {created}\n"
            f"Skipped  : {skipped} (already exist)\n"
            f"Errors   : {error}"
        )

    def _process_tally_voucher(self, voucher_elem, vtype):
        date_elem = voucher_elem.find('DATE')
        number_elem = voucher_elem.find('VOUCHERNUMBER')
        party_elem = voucher_elem.find('PARTYNAME')
        amount_elem = voucher_elem.find('AMOUNT')

        if date_elem is None or number_elem is None:
            return 'skipped'

        voucher_number = (number_elem.text or '').strip()
        voucher_date_str = (date_elem.text or '').strip()
        party_name = (party_elem.text or 'Unknown').strip() if party_elem is not None else 'Unknown'

        try:
            voucher_date = datetime.strptime(voucher_date_str, '%Y%m%d').date()
        except ValueError:
            return 'skipped'

        move_type = 'out_invoice' if vtype == 'Sales' else 'in_invoice'

        # Skip duplicates
        existing = self.env['account.move'].search([
            ('tally_voucher_number', '=', voucher_number),
            ('move_type', '=', move_type),
        ], limit=1)
        if existing:
            return 'skipped'

        # Find / create partner
        partner = self.env['res.partner'].search(
            [('name', 'ilike', party_name)], limit=1)
        if not partner and self.create_partners:
            partner = self.env['res.partner'].create({
                'name': party_name,
                'customer_rank': 1 if vtype == 'Sales' else 0,
                'supplier_rank': 1 if vtype == 'Purchase' else 0,
            })
        if not partner:
            return 'skipped'

        # Parse amount
        amount = 0.0
        if amount_elem is not None:
            try:
                amount = abs(float(amount_elem.text or '0'))
            except ValueError:
                pass

        # Get a default account (Odoo 18: account_type values unchanged)
        acc_type = 'income' if vtype == 'Sales' else 'expense'
        account = self.env['account.account'].search([
            ('account_type', '=', acc_type),
            ('company_id', '=', self.env.company.id),
            ('deprecated', '=', False),
        ], limit=1)
        if not account:
            return 'skipped'

        self.env['account.move'].create({
            'move_type': move_type,
            'partner_id': partner.id,
            'invoice_date': voucher_date,
            'ref': voucher_number,
            'tally_voucher_number': voucher_number,
            'tally_sync_status': 'synced',
            'tally_sync_date': fields.Datetime.now(),
            'invoice_line_ids': [(0, 0, {
                'name': f'Imported from Tally – {voucher_number}',
                'account_id': account.id,
                'price_unit': amount,
                'quantity': 1,
            })],
        })
        return 'created'

    def action_close(self):
        return {'type': 'ir.actions.act_window_close'}
