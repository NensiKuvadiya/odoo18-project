from odoo import models, fields, api
import logging

_logger = logging.getLogger(__name__)


class StockReturnConfirmWizard(models.TransientModel):
    _name = 'stock.return.confirm.wizard'
    _description = 'Return Quantity Update Confirmation (Time & Material)'

    picking_id = fields.Many2one('stock.picking', string='Return Picking', required=True)

    # Informational fields shown in the wizard
    return_lines_info = fields.Text(
        string='Return Details',
        compute='_compute_return_lines_info',
    )

    @api.depends('picking_id')
    def _compute_return_lines_info(self):
        for wiz in self:
            lines = []
            picking = wiz.picking_id
            for move in picking.move_ids.filtered(
                lambda m: m.state not in ('cancel', 'draft') and m.origin_returned_move_id
            ):
                sale_line = move.sale_line_id or move.origin_returned_move_id.sale_line_id
                if not sale_line:
                    continue
                current_qty = sale_line.product_uom_qty
                returned_qty = move.product_uom_qty
                new_qty = current_qty - returned_qty
                lines.append(
                    f"• {sale_line.product_id.name}: "
                    f"{current_qty} → {max(new_qty, 0)} "
                    f"(return: {returned_qty})"
                )
            wiz.return_lines_info = '\n'.join(lines) if lines else 'No linked sale order lines found.'

    def action_confirm_and_validate(self):
        """Validate the return picking first (so qty_delivered drops), then
        lower product_uom_qty on the sale.order.line to match."""
        self.ensure_one()
        picking = self.picking_id

        # Collect lines + target quantities AND preserve discount
        updates = []
        for move in picking.move_ids.filtered(
                lambda m: m.state not in ('cancel', 'draft') and m.origin_returned_move_id
        ):
            sale_line = move.sale_line_id or move.origin_returned_move_id.sale_line_id
            if not sale_line:
                continue
            returned_qty = move.product_uom_qty
            new_qty = max(sale_line.product_uom_qty - returned_qty, 0)

            updates.append({
                'sale_line': sale_line,
                'new_qty': new_qty,
                'discount': sale_line.discount,  # Preserve discount
                'price_unit': sale_line.price_unit,  # Preserve price
            })

        # Step 1: Validate the picking
        picking.with_context(skip_return_wizard_check=True)._action_done_wrapper()

        # Step 2: Update sale.order.line quantities while preserving discount
        for update in updates:
            sale_line = update['sale_line']
            new_qty = update['new_qty']
            original_qty = sale_line.product_uom_qty
            original_discount = update['discount']
            original_price = update['price_unit']

            # Write with context to prevent onchange triggers
            sale_line.sudo().with_context(
                skip_return_wizard_check=True,
                tracking_disable=True,
            ).write({
                'product_uom_qty': new_qty,
                'discount': original_discount,  # Explicitly write discount
                'price_unit': original_price,  # Explicitly write price
            })

            # Safety check: If discount got lost somehow, restore it
            if sale_line.discount != original_discount:
                sale_line.sudo().write({'discount': original_discount})
                _logger.warning(
                    "[ReturnWizard] Discount was reset for line %s, restored to %s%%",
                    sale_line.id, original_discount
                )

            _logger.info(
                "[ReturnWizard] Updated line %s: qty %s -> %s, discount: %s%%",
                sale_line.id, original_qty, new_qty, original_discount
            )

        return {'type': 'ir.actions.act_window_close'}

    def action_cancel_and_validate(self):
        """Skip qty update, just validate the picking as-is."""
        self.ensure_one()
        self.picking_id.with_context(skip_return_wizard_check=True)._action_done_wrapper()
        return {'type': 'ir.actions.act_window_close'}
