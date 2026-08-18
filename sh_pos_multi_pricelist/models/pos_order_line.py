# -*- coding: utf-8 -*-
# Copyright (C) Softhealer Technologies.
from odoo import models, api, _, fields
from odoo.exceptions import UserError
from odoo.tools import float_is_zero


class PosOrderLine(models.Model):
    _inherit = 'pos.order.line'
    
    # Fields for storing amounts in POS currency (for reference)
    sh_currency_id = fields.Many2one('res.currency', related='order_id.sh_currency_id')
    price_unit = fields.Float(string='Unit Price (POS Currency)', digits=0, currency_field='sh_currency_id',
                              help='Unit Price in POS currency')
    price_subtotal_pos_currency = fields.Monetary(
        string='Subtotal (POS Currency)', currency_field='sh_currency_id', help='Subtotal amount in POS currency')
    price_tax_pos_currency = fields.Monetary(
        string='Tax Amount (POS Currency)', currency_field='sh_currency_id', help='Tax amount in POS currency')
    price_total_pos_currency = fields.Monetary(
        string='Total Price (POS Currency)', currency_field='sh_currency_id', help='Total price in POS currency')
