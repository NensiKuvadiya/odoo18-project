from odoo import models, fields, api
import logging

_logger = logging.getLogger(__name__)


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def button_validate(self):
        """
        Intercept validate on RETURN pickings that belong to a Time & Material SO.
        Show a confirmation wizard asking whether to update sale.order.line quantities.
        Skip the wizard if context flag is already set (called from the wizard itself).
        """
        self.ensure_one()

        # Only intercept if NOT already coming from the wizard
        if not self.env.context.get('skip_return_wizard_check'):
            # Check: is this a return picking (incoming with origin_returned_move_id)?
            is_return = (
                self.picking_type_id.code == 'incoming'
                and any(
                    m.origin_returned_move_id
                    for m in self.move_ids
                    if m.state not in ('cancel', 'draft')
                )
            )

            if is_return:
                # Check: is the linked SO a Time & Material order?
                sale_orders = self.move_ids.mapped('sale_line_id.order_id')
                if not sale_orders:
                    sale_orders = self.move_ids.mapped(
                        'origin_returned_move_id.sale_line_id.order_id'
                    )

                is_tm = any(
                    so.x_studio_job_type == 'Nacalculatie'
                    for so in sale_orders
                )

                # Do NOT show wizard if SO already has a posted invoice
                is_invoiced = any(
                    so.invoice_ids.filtered(lambda inv: inv.state == 'posted')
                    for so in sale_orders
                )

                if is_tm and not is_invoiced:
                    wizard = self.env['stock.return.confirm.wizard'].create({
                        'picking_id': self.id,
                    })
                    return {
                        'type': 'ir.actions.act_window',
                        'name': 'Return Confirmation',
                        'res_model': 'stock.return.confirm.wizard',
                        'res_id': wizard.id,
                        'view_mode': 'form',
                        'target': 'new',
                        'context': self.env.context,
                    }

        return super().button_validate()

    def _action_done_wrapper(self):
        """Called by the wizard after optional qty update. Delegates to standard validate."""
        return super().button_validate()

    def _action_done(self):
        res = super()._action_done()

        # ─── FIX: For Fixed Price returns, revert qty_delivered changes ───
        # When a return happens for Fixed Price, we want the return to affect
        # COST only, NOT REVENUE. So we need to restore qty_delivered to
        # its original value after the return is validated.

        for picking in self:
            # Check if this is a return picking
            is_return = (
                    picking.picking_type_id.code == 'incoming'
                    and any(
                m.origin_returned_move_id
                for m in picking.move_ids
                if m.state not in ('cancel', 'draft')
            )
            )

            if is_return:
                # Check if linked SO is Fixed Price
                sale_orders = picking.move_ids.mapped('sale_line_id.order_id')
                if not sale_orders:
                    sale_orders = picking.move_ids.mapped(
                        'origin_returned_move_id.sale_line_id.order_id'
                    )

                is_fixed_price = any(
                    so.x_studio_job_type != 'Nacalculatie'  # Not Time & Material
                    for so in sale_orders
                )

                if is_fixed_price:
                    # For Fixed Price: Revert qty_delivered changes
                    # The return should only affect COST, not REVENUE
                    for move in picking.move_ids.filtered(
                            lambda m: m.state == 'done' and m.origin_returned_move_id
                    ):
                        sale_line = move.sale_line_id or move.origin_returned_move_id.sale_line_id
                        if sale_line:
                            # Get the original delivered quantity before the return
                            # We need to restore it to what it was
                            original_qty_delivered = sale_line.qty_delivered + move.product_uom_qty
                            sale_line.sudo().write({'qty_delivered': original_qty_delivered})
                            _logger.info(
                                "[FIXED_PRICE] Restored qty_delivered for line %s: %s (return qty: %s)",
                                sale_line.id, original_qty_delivered, move.product_uom_qty
                            )

            try:
                move_lines = picking.move_ids.move_line_ids

                if move_lines:
                    analytic_lines = self.env['account.analytic.line'].search([
                        ('move_line_id', 'in', move_lines.ids),
                        '|',
                        ('name', 'ilike', 'Materials'),
                        ('name', 'ilike', 'WH/OUT'),
                    ])
                    analytic_lines.unlink()

                    if analytic_lines:
                        _logger.info(f"Deleted {len(analytic_lines)} analytic lines for picking {picking.name}")

            except Exception as e:
                _logger.warning(f"Error deleting analytic lines for {picking.name}: {str(e)}")

        # ─── Process outgoing deliveries ──────────────────────────────────
        outgoing = self.filtered(
            lambda p: (
                    p.picking_type_id.code == 'outgoing' and
                    p.picking_type_id.sequence_code != 'PICK' and
                    p.project_id
            )
        )
        for picking in outgoing:
            picking._create_or_update_delivery_cost_temp()

        # Process incoming returns (adjust temp record)
        incoming = self.filtered(lambda p: p.picking_type_id.code == 'incoming')
        for picking in incoming:
            picking._adjust_delivery_cost_temp_for_return()

        return res

    def _create_or_update_delivery_cost_temp(self):
        """Create or update temp cost record for GOODS products when delivery is validated."""
        DeliveryCostTemp = self.env['delivery.cost.temp']

        moves = self.move_ids.filtered(
            lambda m: m.state == 'done' and m.product_id.type in ('product', 'consu')
        )
        if not moves:
            return

        total_cost = 0.0
        total_qty = 0.0
        first_product = None
        first_sale_line = None
        total_po_price = 0.0

        for move in moves:
            sale_line = move.sale_line_id
            qty = float(move.product_qty)

            # Store first product and sale line for the record
            if not first_product:
                first_product = move.product_id
                first_sale_line = sale_line

            # Check if sale line has minus discount
            discount = sale_line.discount or 0.0 if sale_line else 0.0

            if discount < 0.0:
                line_cost = sale_line.price_unit * qty if sale_line else 0.0
                # sales_price = move.product_id.list_price
                # line_cost = sales_price * qty
            else:
                standard_price = move.product_id.standard_price
                if standard_price and standard_price > 0.0:
                    line_cost = standard_price * qty
                else:
                    line_cost = 0.000001

            total_cost += line_cost
            total_qty += qty

        # Search ALL existing records for this picking (could be multiple from old code)
        all_existing = DeliveryCostTemp.search([
            ('picking_id', '=', self.id),
            ('move_id', '=', False),  # Only outgoing records, not return move records
        ])

        vals = {
            'name': f"{self.name}",
            'project_id': self.project_id.id,
            'picking_id': self.id,
            'move_id': False,
            'product_id': first_product.id if first_product else False,
            'quantity': total_qty,
            'cost': total_cost,
            'sale_line_id': first_sale_line.id if first_sale_line else False,
        }

        if all_existing:
            # Keep only the first, delete extras (cleanup from old multi-record code)
            to_keep = all_existing[0]
            extras = all_existing[1:]
            if extras:
                extras.unlink()
                _logger.info(
                    "Deleted %s extra cost temp records for picking %s",
                    len(extras), self.name
                )
            to_keep.write(vals)
            _logger.info(
                "Updated goods cost temp for picking %s: cost=%s qty=%s",
                self.name, total_cost, total_qty
            )
        else:
            DeliveryCostTemp.create(vals)
            _logger.info(
                "Created goods cost temp for picking %s: cost=%s qty=%s",
                self.name, total_cost, total_qty
            )

    def _get_return_cost_per_unit(self, original_move):
        """
        Determine the per-unit cost to use for a RETURN, based on the
        Job Type of the sale order linked to the original outgoing move.

        - Free to Use (sale_line.x_studio_free_to_use): ALWAYS use the product's
          standard_price (cost price), regardless of job type. The client paid 0
          for this line, but the dashboard must still show the real cost impact
          of the returned quantity.
        - Fixed Price ('Offerte'):     price_subtotal / qty  (selling price after discount,
                                        i.e. the margin-adjusted line subtotal per unit)
        - Time & Material ('Nacalculatie'): price_unit       (the line's unit price, no discount applied)
        - Anything else / no sale line: returns None so the caller can decide how to
          handle it (currently: skip creating a return record).
        """
        sale_line = original_move.sale_line_id
        if not sale_line:
            return None, None

        job_type = sale_line.order_id.x_studio_job_type

        if sale_line.x_studio_free_to_use:
            standard_price = original_move.product_id.standard_price
            cost_per_unit = standard_price if standard_price and standard_price > 0.0 else 0.000001
            return cost_per_unit, job_type

        qty = float(sale_line.product_uom_qty) or 0.0

        if job_type == 'Offerte':  # Fixed Price
            cost_per_unit = (float(sale_line.price_subtotal) / qty) if qty > 0.0 else 0.0
        elif job_type == 'Nacalculatie':  # Time & Material
            cost_per_unit = float(sale_line.price_unit)
        else:
            return None, job_type

        return cost_per_unit, job_type

    def _adjust_delivery_cost_temp_for_return(self):
        """When a return is validated, create a SEPARATE, independent dashboard
        record for the returned quantity. The original delivery's temp record
        (standard_price based) is left completely untouched.

        The per-unit cost for the return record depends on the sale order's
        Job Type (x_studio_job_type):
          - Fixed Price ('Offerte'): price_subtotal / qty (selling price, margin-adjusted)
          - Time & Material ('Nacalculatie'): price_unit (unit price)
          - Otherwise: no sale line / unrecognized job type -> skip (logged, no record created)

        The new record is linked to THIS (return) picking via picking_id, so
        normal cleanup on action_cancel/unlink continues to work for it without
        touching the original delivery's record.
        """
        DeliveryCostTemp = self.env['delivery.cost.temp']

        for return_move in self.move_ids.filtered(
                lambda m: m.state == 'done' and m.origin_returned_move_id
        ):
            original_move = return_move.origin_returned_move_id
            if not original_move:
                continue

            original_picking = original_move.picking_id
            if not original_picking:
                continue

            returned_qty = float(return_move.product_qty)
            if returned_qty <= 0:
                continue

            cost_per_unit, job_type = self._get_return_cost_per_unit(original_move)
            if cost_per_unit is None:
                _logger.info(
                    "Skipping return cost record for picking %s -> no sale line or "
                    "unrecognized job_type (%s); nothing created",
                    self.name, job_type
                )
                continue

            returned_cost = cost_per_unit * returned_qty

            # Look for an existing return record for THIS return move, so re-running
            # (e.g. wizard re-validation) updates it instead of duplicating it.
            existing_return_temp = DeliveryCostTemp.search([
                ('picking_id', '=', self.id),
                ('move_id', '=', return_move.id),
            ], limit=1)

            vals = {
                'name': f"Return {original_picking.name} (qty {returned_qty})",
                'project_id': self.project_id.id or original_picking.project_id.id,
                'picking_id': self.id,
                'move_id': return_move.id,
                'product_id': return_move.product_id.id,
                'quantity': -returned_qty,
                'cost': -returned_cost,
                'sale_line_id': original_move.sale_line_id.id,
            }

            if existing_return_temp:
                existing_return_temp.write(vals)
                _logger.info(
                    "Updated separate return cost record for return on picking %s "
                    "(original delivery %s, job_type=%s, cost_per_unit=%.6f): cost=%s qty=%s",
                    self.name, original_picking.name, job_type, cost_per_unit,
                    -returned_cost, -returned_qty
                )
            else:
                DeliveryCostTemp.create(vals)
                _logger.info(
                    "Created separate return cost record for return on picking %s "
                    "(original delivery %s, job_type=%s, cost_per_unit=%.6f): cost=%s qty=%s",
                    self.name, original_picking.name, job_type, cost_per_unit,
                    -returned_cost, -returned_qty
                )

    def action_cancel(self):
        """Delete temporary cost records when delivery is cancelled."""
        res = super().action_cancel()
        # Only delete records that have NOT been invoiced — invoiced ones stay for history
        temps = self.env['delivery.cost.temp'].search([
            ('picking_id', 'in', self.ids),
            ('invoice_id', '=', False),
        ])
        temps.unlink()
        _logger.info(
            "Deleted %s goods cost temp records for cancelled pickings",
            len(temps)
        )
        return res


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _action_cancel(self):
        """Delete temporary cost records when a stock move is cancelled."""
        res = super()._action_cancel()
        outgoing_moves = self.filtered(lambda m: m.picking_type_id.code == 'outgoing')
        if outgoing_moves:
            temps = self.env['delivery.cost.temp'].search([
                ('move_id', 'in', outgoing_moves.ids),
                ('invoice_id', '=', False),
            ])
            temps.unlink()
        return res