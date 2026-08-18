# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError
from .tally_connector import TallyConnector
import logging

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    tally_sync_status = fields.Selection([
        ('not_synced', 'Not Synced'),
        ('synced', 'Synced to Tally'),
        ('error', 'Sync Error'),
    ], string='Tally Status', default='not_synced', readonly=True, copy=False,
       tracking=True)

    tally_sync_date = fields.Datetime(
        string='Tally Sync Date', readonly=True, copy=False)
    tally_error_message = fields.Text(
        string='Tally Error', readonly=True, copy=False)

    def action_push_sale_order_to_tally(self):
        """Push Sale Order to Tally as Sales Voucher (Order Voucher)."""
        records = self.filtered(lambda o: o.state in ('sale', 'done'))
        if not records:
            raise UserError(_('Only confirmed Sale Orders can be pushed to Tally.'))

        config = self.env['tally.config'].get_active_config()
        connector = TallyConnector(config.tally_host, config.tally_port, config.tally_company)

        success_count = error_count = 0
        for order in records:
            success, message, xml_req, xml_res = connector.push_sale_order_to_tally(order, config)

            # Log entry (reuse tally.log — move_id optional, so we store in message)
            self.env['tally.log'].create({
                'name': order.name or 'Unknown',
                'sync_type': 'odoo_to_tally',
                'record_type': 'invoice',  # closest available type
                'state': 'success' if success else 'error',
                'message': f"[Sale Order] {message}",
                'xml_request': xml_req,
                'xml_response': xml_res,
                'move_id': False,
            })

            if success:
                order.write({
                    'tally_sync_status': 'synced',
                    'tally_sync_date': fields.Datetime.now(),
                    'tally_error_message': False,
                })
                success_count += 1
            else:
                order.write({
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