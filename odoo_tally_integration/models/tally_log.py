# -*- coding: utf-8 -*-
from odoo import models, fields, api


class TallyLog(models.Model):
    _name = 'tally.log'
    _description = 'Tally Sync Log'
    _order = 'create_date desc'

    name = fields.Char(string='Reference', required=True)
    sync_type = fields.Selection([
        ('odoo_to_tally', 'Odoo → Tally'),
        ('tally_to_odoo', 'Tally → Odoo'),
    ], string='Sync Direction', required=True)
    record_type = fields.Selection([
        ('invoice', 'Customer Invoice'),
        ('vendor_bill', 'Vendor Bill'),
        ('customer', 'Customer'),
        ('product', 'Product'),
    ], string='Record Type')
    state = fields.Selection([
        ('success', 'Success'),
        ('error', 'Error'),
        ('warning', 'Warning'),
    ], string='Status', required=True)
    message = fields.Text(string='Message')
    xml_request = fields.Text(string='XML Request Sent')
    xml_response = fields.Text(string='XML Response Received')
    move_id = fields.Many2one('account.move', string='Related Invoice')
    sync_date = fields.Datetime(string='Sync Date', default=fields.Datetime.now)

    def action_view_invoice(self):
        self.ensure_one()
        if self.move_id:
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'account.move',
                'view_mode': 'form',
                'res_id': self.move_id.id,
            }
