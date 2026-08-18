# -*- coding: utf-8 -*-

from odoo import models, fields


class shSaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    sh_containers  = fields.Char("Containers")

    def _prepare_invoice_line(self, **optional_values):
        res = super()._prepare_invoice_line(**optional_values)
        res.update({
            'sh_containers': self.sh_containers,
        })
        return res
    
class shSaleOrder(models.Model):
    _inherit = "sale.order"

    sh_note = fields.Text(string="Note")
    sh_reference_number  = fields.Char("Reference Number")
    sh_bl_number  = fields.Char("BL Number")
    sh_fob  = fields.Char("FOB")
    sh_destination_location_id = fields.Many2one('stock.location', string="Destination Location")

    def _prepare_invoice(self):
        res = super()._prepare_invoice()
        res.update({
            'sh_reference_number': self.sh_reference_number,
            'sh_bl_number': self.sh_bl_number,
            'sh_fob': self.sh_fob,
            'sh_destination_location_id': self.sh_destination_location_id.id if self.sh_destination_location_id else False,
        })
        return res
