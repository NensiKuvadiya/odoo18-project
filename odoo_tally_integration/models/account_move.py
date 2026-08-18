# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError
from .tally_connector import TallyConnector
import logging

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = 'account.move'

    tally_sync_status = fields.Selection([
        ('not_synced', 'Not Synced'),
        ('synced', 'Synced to Tally'),
        ('error', 'Sync Error'),
    ], string='Tally Status', default='not_synced', readonly=True, copy=False,
       tracking=True)

    tally_voucher_number = fields.Char(
        string='Tally Voucher No.', readonly=True, copy=False)
    tally_sync_date = fields.Datetime(
        string='Tally Sync Date', readonly=True, copy=False)
    tally_error_message = fields.Text(
        string='Tally Error', readonly=True, copy=False)
    tally_log_ids = fields.One2many(
        'tally.log', 'move_id', string='Tally Logs')
    tally_log_count = fields.Integer(
        compute='_compute_tally_log_count', string='Tally Log Count')

    @api.depends('tally_log_ids')
    def _compute_tally_log_count(self):
        for rec in self:
            rec.tally_log_count = len(rec.tally_log_ids)

    def action_view_tally_logs(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Tally Sync Logs'),
            'res_model': 'tally.log',
            'view_mode': 'list,form',
            'domain': [('move_id', '=', self.id)],
        }

    def action_push_to_tally(self):
        """Push selected invoice(s) to Tally as XML vouchers."""
        records = self.filtered(lambda m: m.move_type in ('out_invoice', 'in_invoice'))
        if not records:
            raise UserError(_('Only Customer Invoices and Vendor Bills can be pushed to Tally.'))

        posted = records.filtered(lambda m: m.state == 'posted')
        if len(posted) != len(records):
            raise UserError(_('Only confirmed (posted) invoices can be pushed to Tally. Please confirm all selected invoices first.'))

        config = self.env['tally.config'].get_active_config()
        connector = TallyConnector(config.tally_host, config.tally_port, config.tally_company)

        success_count = error_count = 0
        for move in posted:
            success, message, xml_req, xml_res = connector.push_invoice_to_tally(move, config)
            self.env['tally.log'].create({
                'name': move.name or 'Unknown',
                'sync_type': 'odoo_to_tally',
                'record_type': 'invoice' if move.move_type == 'out_invoice' else 'vendor_bill',
                'state': 'success' if success else 'error',
                'message': message,
                'xml_request': xml_req,
                'xml_response': xml_res,
                'move_id': move.id,
            })
            if success:
                move.write({
                    'tally_sync_status': 'synced',
                    'tally_sync_date': fields.Datetime.now(),
                    'tally_error_message': False,
                })
                success_count += 1
            else:
                move.write({
                    'tally_sync_status': 'error',
                    'tally_error_message': message,
                })
                error_count += 1

        config.write({'last_sync_date': fields.Datetime.now()})
        notif_type = 'success' if error_count == 0 else 'warning'
        msg = _('Tally Sync: %d pushed successfully, %d failed.') % (success_count, error_count)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Tally Sync Complete'),
                'message': msg,
                'type': notif_type,
                'sticky': error_count > 0,
            }
        }

    @api.model
    def _cron_push_to_tally(self):
        """Scheduled action: auto-push all unsynced posted invoices to Tally."""
        try:
            config = self.env['tally.config'].get_active_config()
        except Exception as e:
            _logger.error("Tally Cron: %s", e)
            return

        invoices = self.search([
            ('state', '=', 'posted'),
            ('tally_sync_status', '!=', 'synced'),
            ('move_type', 'in', ['out_invoice', 'in_invoice']),
        ])
        if invoices:
            _logger.info("Tally Cron: pushing %d invoice(s) to Tally", len(invoices))
            invoices.action_push_to_tally()
        else:
            _logger.info("Tally Cron: nothing to push.")
