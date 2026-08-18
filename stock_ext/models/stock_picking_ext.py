# -*- coding: utf-8 -*-

from odoo import models, fields, api

class StockPickingExt(models.Model):
    _inherit = 'stock.picking'

    @api.onchange('project_id')
    def _onchange_project_id_update_analytic(self):
        """Update analytic distribution in move lines when project changes"""
        if self.project_id and self.project_id.account_id:
            analytic_distribution = {
                str(self.project_id.account_id.id): 100,
                str(self.project_id.x_plan2_id.id): 100,
            }
            for move in self.move_ids_without_package:
                move.delivery_analytic_distribution = analytic_distribution
            self.env.context = dict(self.env.context, default_delivery_analytic_distribution=analytic_distribution)

    def button_validate(self):
        result = super(StockPickingExt, self).button_validate()

        # Get all invoice lines from related account moves
        account_move_lines = self.move_ids.account_move_ids.invoice_line_ids

        # Get all stock moves in this picking
        stock_moves = self.move_ids_without_package

        # For each stock move
        for stock_move in stock_moves:
            product_id = stock_move.product_id.id
            for line in account_move_lines:
                if line.product_id.id == product_id:
                    line.analytic_distribution = stock_move.delivery_analytic_distribution

        return result

