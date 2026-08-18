from odoo import models, fields, api


class SaleOrderExt(models.Model):
    _inherit = 'sale.order'

    def action_confirm(self):
        result = super(SaleOrderExt, self).action_confirm()
        for order in self:
            for picking in order.picking_ids:
                for move in picking.move_ids_without_package:
                    sale_line = move.sale_line_id
                    if sale_line and sale_line.analytic_distribution:
                        move.delivery_analytic_distribution = sale_line.analytic_distribution
        return result

