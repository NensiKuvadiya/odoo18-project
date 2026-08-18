# -*- coding: utf-8 -*-
from odoo import models, fields, api
from datetime import date
import logging

_logger = logging.getLogger(__name__)


class TallySyncWizard(models.TransientModel):
    _name = 'tally.sync.wizard'
    _description = 'Tally Sync Wizard'

    sync_direction = fields.Selection([
        ('odoo_to_tally', 'Odoo → Tally Prime (Push)'),
        ('tally_to_odoo', 'Tally Prime → Odoo (Pull)'),
        ('both', 'Both Ways'),
    ], string='Sync Direction', required=True, default='odoo_to_tally')

    sync_what = fields.Selection([
        ('all', 'Everything'),
        ('customers', 'Customers / Ledgers Only'),
        ('invoices', 'Invoices / Vouchers Only'),
    ], string='Sync What', required=True, default='all')

    date_from = fields.Date(
        string='Date From',
        default=lambda self: date(date.today().year, 4, 1)
    )
    date_to = fields.Date(
        string='Date To',
        default=lambda self: date.today()
    )

    def action_sync(self):
        """Execute Tally Prime sync."""
        sync_obj = self.env['tally.sync']
        messages = []

        try:
            # ── Odoo → Tally Prime ────────────────────────────────
            if self.sync_direction in ('odoo_to_tally', 'both'):
                if self.sync_what in ('all', 'customers'):
                    res = sync_obj.push_customers_to_tally()
                    messages.append(f"Customers → Tally: {res.get('message', '')}")

                if self.sync_what in ('all', 'invoices'):
                    res = sync_obj.push_invoices_to_tally(
                        date_from=self.date_from,
                        date_to=self.date_to
                    )
                    messages.append(f"Invoices → Tally: {res.get('message', '')}")

            # ── Tally Prime → Odoo ────────────────────────────────
            if self.sync_direction in ('tally_to_odoo', 'both'):
                if self.sync_what in ('all', 'customers'):
                    res = sync_obj.pull_ledgers_from_tally()
                    messages.append(f"Tally Ledgers → Odoo: {res.get('message', '')}")

                if self.sync_what in ('all', 'invoices'):
                    res = sync_obj.pull_sales_orders_from_tally(
                        from_date=self.date_from,
                        to_date=self.date_to
                    )
                    messages.append(f"Tally Sales → Odoo Sale Orders: {res.get('message', '')}")

            result_text = '\n'.join(messages) if messages else 'Sync complete.'

        except Exception as e:
            result_text = f"Error: {str(e)}"
            _logger.error(f"Tally Prime sync error: {str(e)}")

        is_error = 'Error' in result_text or 'failed' in result_text.lower()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Tally Prime Sync Complete',
                'message': result_text,
                'type': 'danger' if is_error else 'success',
                'sticky': True,
            }
        }
