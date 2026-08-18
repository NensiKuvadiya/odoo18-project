# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import  UserError

class StockMoveExt(models.Model):
    _name = 'stock.move'
    _inherit = ['stock.move', 'analytic.mixin']

    delivery_analytic_distribution =fields.Json(string="Analytic Distribution")



    def create(self, vals):
        """Override create to check delivery access"""
        res = super(StockMoveExt, self).create(vals)
        pickings = []
        if res.picking_id:
            pickings = self.env['stock.move'].search([('picking_id', '=', res.picking_id.id)])
        if not pickings:
            return res
        else:
            if len(vals) == len(pickings):
                return res
            elif len(pickings) !=  len(vals):
                return res
            else:
                if self.env.user.is_delivery_access == True:
                    return res
                elif  pickings[0].state  in ['confirmed','draft','assigned','partically_available']:
                    return res
                else:
                    raise UserError(
                        "You don't have access to modify delivery records. Please contact your administrator.")

    def unlink(self):
        """Override unlink to check delivery access"""
        for record in self:
            if not record.id:
                return super(StockMoveExt, self).unlink()
            elif not record.env.user.is_delivery_access:
                moves_with_sale_line = record.picking_id.move_ids_without_package.filtered(lambda m: m.sale_line_id)
                if any(m.sale_line_id.id == record.sale_line_id.id for m in moves_with_sale_line):
                    raise UserError(
                        "You don't have access to modify delivery records. Please contact your administrator."
                    )
                else:
                    return super(StockMoveExt, self).unlink()
            else:  # User has delivery access
                return super(StockMoveExt, self).unlink()
        return super(StockMoveExt, self).unlink()

