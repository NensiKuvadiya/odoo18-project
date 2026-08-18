from odoo import models, fields, api, exceptions
from odoo.exceptions import ValidationError
import logging

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    x_studio_job_type = fields.Selection(
        [('Offerte', 'Fixed Price'), ('Nacalculatie', 'Time & Material'), ('Inschrijving', 'Inschrijving')])
    po_number = fields.Many2one(
        'purchase.order',
        string='PO Number',
        help='Purchase Order reference for this sale order',
        ondelete='restrict',
        required=False,
    )

    @api.onchange('po_number')
    def _onchange_po_number_update_lines(self):
        if self.order_line:
            for line in self.order_line:
                line.x_studio_po_number = self.po_number

    def _get_profitability_items(self, with_action=True):
        res = super()._get_profitability_items(with_action)
        # Remove Odoo's native 'materials' cost to avoid double-counting
        # Goods cost is already tracked via delivery.cost.temp (WH/OUT entries)
        if 'costs' in res:
            res['costs']['data'] = [
                d for d in res['costs']['data']
                if d.get('id') != 'materials'
            ]
        return res

    def action_confirm(self):
        res = super().action_confirm()
        for order in self:
            if not order.project_id:
                continue
            self._create_service_cost_temp(order)

            sale_orders = self.env['sale.order'].search([
                ('project_id', '=', order.project_id.id),
            ])
            total_hours = sum(
                l.product_uom_qty
                for so in sale_orders
                for l in so.order_line
                if not l.display_type
                and l.product_id
                and l.product_id.product_tmpl_id.type == 'service'
            )
            order.project_id.sudo().write({'allocated_hours': total_hours})
            _logger.info(
                "Updated allocated_hours for project %s: %s hours (on SO confirm)",
                order.project_id.name, total_hours
            )
        return res

    def _create_service_cost_temp(self, order):
        """Create delivery.cost.temp records for service type products on SO confirm."""
        DeliveryCostTemp = self.env['delivery.cost.temp']

        for line in order.order_line:
            # Check product type
            if line.product_id and line.product_id.product_tmpl_id:
                if line.product_id.product_tmpl_id.type != 'service':
                    continue
            else:
                continue

            # Skip section/note lines
            if line.display_type:
                continue

            # Cost calculation (job-type aware)
            qty = line.product_uom_qty
            cost = line._dcsd_compute_service_cost()

            _logger.info(
                f"Creating temp record for line {line.id}: product={line.product_id.name}, cost={cost}, qty={qty}")

            # Search for existing record
            existing = DeliveryCostTemp.search([
                ('sale_line_id', '=', line.id),
                ('picking_id', '=', False),
            ], limit=1)

            if existing:
                existing.write({
                    'cost': cost,
                    'quantity': qty,
                    'name': f"Service: {line.product_id.name} ({order.name})",
                })
                _logger.info(f"UPDATED existing service cost temp: ID={existing.id}, cost={cost}")
            else:
                new_record = DeliveryCostTemp.create({
                    'name': f"Service: {line.product_id.name} ({order.name})",
                    'project_id': order.project_id.id,
                    'picking_id': False,
                    'move_id': False,
                    'product_id': line.product_id.id,
                    'quantity': qty,
                    'cost': cost,
                    'sale_line_id': line.id,
                })
                _logger.info(f"CREATED new service cost temp: ID={new_record.id}, cost={cost}")

    def action_cancel(self):
        """Delete service cost temp records when SO is cancelled."""
        res = super().action_cancel()
        for order in self:
            service_line_ids = []
            for line in order.order_line:
                if line.display_type:
                    continue
                if line.product_id and line.product_id.product_tmpl_id:
                    if line.product_id.product_tmpl_id.type == 'service':
                        service_line_ids.append(line.id)

            if service_line_ids:
                # Only delete records that have NOT been invoiced
                temps = self.env['delivery.cost.temp'].search([
                    ('sale_line_id', 'in', service_line_ids),
                    ('invoice_id', '=', False),
                    ('picking_id', '=', False),
                ])
                temps.unlink()
                _logger.info(
                    "Deleted %s service cost temp records for cancelled SO %s",
                    len(temps), order.name
                )
        return res


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    x_studio_free_to_use = fields.Boolean(
        string='Free to Use',
        help='When checked, this line is provided to the client at no charge '
             '(Unit Price is forced to 0). The Project Dashboard will still show '
             'the real cost for this line, based on the product\'s Cost (standard_price), '
             'regardless of Job Type.',
    )

    # IMPORTANT: Set required=False to avoid the '_unknown' error
    x_studio_po_number = fields.Many2one(
        'purchase.order',
        string='PO Number',
        help='Purchase Order reference for this sale order line',
        ondelete='restrict',
        required=False,  # ← CRITICAL: Must be False to avoid the error
    )

    @api.depends('order_id.po_number', 'x_studio_po_number')
    def _compute_po_display_name(self):
        """Compute display name for PO field."""
        for line in self:
            if line.x_studio_po_number:
                line.x_studio_po_display = line.x_studio_po_number.name
            else:
                line.x_studio_po_display = False

    x_studio_po_display = fields.Char(
        string='PO Reference',
        compute='_compute_po_display_name',
        store=True,
    )

    @api.onchange('order_id')
    def _onchange_order_id_set_po(self):
        """Auto-set PO number from sale order when order_id changes."""
        for line in self:
            if line.order_id and line.order_id.po_number:
                line.x_studio_po_number = line.order_id.po_number

    @api.onchange('x_studio_free_to_use')
    def _onchange_free_to_use(self):
        for line in self:
            if line.x_studio_free_to_use:
                line.price_unit = 0.0

    def _dcsd_compute_service_cost(self):
        """
        Service cost stored in delivery.cost.temp for this SERVICE line, by job type.

        ========================================================================
        LOGIC BY JOB TYPE:
        ========================================================================

        FREE TO USE (x_studio_free_to_use = True):
          Cost = standard_price × qty
          (Always show real cost, client pays $0)

        FIXED PRICE (Offerte):
          Cost = unit_price × qty
          (Dashboard shows selling price as cost baseline, margin is revealed in profit row)
          Always create record (shows on dashboard even if qty=0)

        TIME & MATERIAL (Nacalculatie):
          Cost = unit_price × qty
          BUT: When timesheet entries exist for this sale line, they will
               automatically replace this value via timesheet sync in
               account_analytic_line._sync_projects_timesheet_costs()
          Dashboard: Service Cost subtotal becomes 0 if all service products
                     are fully covered by timesheet costs

        FALLBACK:
          If cost is exactly 0, return 0.000001 (sentinel) so dashboard row
          is always visible. BUT for T&M, if timesheet will replace it anyway,
          this sentinel is temporary.
        ========================================================================
        """
        self.ensure_one()
        qty = self.product_uom_qty or 0.0
        standard_cost = self.product_id.standard_price or 0.0
        price_unit = self.price_unit or 0.0
        job_type = self.order_id.x_studio_job_type

        if self.x_studio_free_to_use:
            # Free to Use: Always use standard_price (real cost)
            cost = standard_cost * qty
        elif job_type == 'Offerte':
            # Fixed Price: Use unit_price × qty
            # Shows selling price as cost; margin appears in Service Profit row
            cost = abs(price_unit) * qty
        elif job_type == 'Nacalculatie':
            # Time & Material: Use unit_price × qty initially
            # BUT: timesheet sync will recalculate based on actual hours logged
            cost = abs(price_unit) * qty
            if not cost:
                # If no unit_price, fallback to standard_price
                cost = standard_cost * qty
        elif (self.discount or 0.0) < 0.0:
            # Negative discount (markup): use price_unit
            cost = price_unit * qty
        elif standard_cost > 0.0:
            # Default fallback: use standard_price
            cost = standard_cost * qty
        else:
            cost = 0.0

        # Sentinel: Always keep row visible on dashboard
        # For T&M, this is temporary; timesheet sync will replace it
        return cost if cost else 0.000001

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('x_studio_free_to_use'):
                vals['price_unit'] = 0.0

        lines = super().create(vals_list)

        # Recalculate allocated_hours for projects affected by newly added lines
        projects = lines.filtered(
            lambda l: l.order_id.project_id
                      and l.product_id
                      and not l.display_type
                      and l.product_id.product_tmpl_id.type == 'service'
        ).mapped('order_id.project_id')

        for project in projects:
            sale_orders = self.env['sale.order'].search([
                ('project_id', '=', project.id),
            ])
            total_hours = sum(
                l.product_uom_qty
                for so in sale_orders
                for l in so.order_line
                if not l.display_type
                and l.product_id
                and l.product_id.product_tmpl_id.type == 'service'
            )
            project.sudo().write({'allocated_hours': total_hours})
            _logger.info(
                "Updated allocated_hours for project %s: %s hours (new line added)",
                project.name, total_hours
            )

        return lines

    def write(self, vals):
        """Update service cost temp when qty or price changes on confirmed SO."""
        # If Free to Use is being checked in this write, force price_unit to 0
        # in the same call so the two never get out of sync.

        # ONLY apply for T&M returns
        if (self.env.context.get('skip_return_wizard_check') and
                vals.get('product_uom_qty') and
                not vals.get('discount')):

            for line in self:
                # Only for T&M lines
                if line.order_id and line.order_id.x_studio_job_type == 'Nacalculatie':
                    # Preserve existing discount if not being explicitly changed
                    if line.discount:
                        vals['discount'] = line.discount
                        _logger.debug(
                            "[DCSD] Preserved discount %s%% for T&M line %s during return",
                            line.discount, line.id
                        )

        if vals.get('x_studio_free_to_use'):
            vals['price_unit'] = 0.0

        res = super().write(vals)

        # Only re-sync if qty or price related fields changed
        trigger_fields = {'product_uom_qty', 'price_unit', 'discount', 'product_id', 'x_studio_free_to_use'}
        if not trigger_fields.intersection(vals.keys()):
            return res

        DeliveryCostTemp = self.env['delivery.cost.temp']

        for line in self:
            # Only service lines on confirmed orders with a project
            if line.display_type:
                continue
            if not line.product_id or not line.product_id.product_tmpl_id:
                continue
            if line.product_id.product_tmpl_id.type != 'service':
                continue
            if line.order_id.state not in ('sale', 'done'):
                continue
            if not line.order_id.project_id:
                continue

            qty = line.product_uom_qty
            cost = line._dcsd_compute_service_cost()

            # Search regardless of invoice status — always update the existing record
            existing = DeliveryCostTemp.search([
                ('sale_line_id', '=', line.id),
                ('picking_id', '=', False),
            ], limit=1)

            if existing:
                existing.write({
                    'cost': cost,
                    'quantity': qty,
                    'name': f"Service: {line.product_id.name} ({line.order_id.name})",
                })
                _logger.info(
                    "Updated service cost temp for line %s: cost=%s (job_type=%s)",
                    line.id, cost, line.order_id.x_studio_job_type
                )

            # --- Recalculate allocated_hours for affected projects ---
            projects = self.filtered(
                lambda l: l.order_id.project_id
            ).mapped('order_id.project_id')

            for project in projects:
                # Query SOs linked to this project from the sale.order side
                sale_orders = self.env['sale.order'].search([
                    ('project_id', '=', project.id),
                ])
                total_hours = sum(
                    l.product_uom_qty
                    for so in sale_orders
                    for l in so.order_line
                    if not l.display_type
                    and l.product_id
                    and l.product_id.product_tmpl_id.type == 'service'
                )
                project.sudo().write({'allocated_hours': total_hours})
                _logger.info(
                    "Updated allocated_hours for project %s: %s hours",
                    project.name, total_hours
                )

        return res

    def unlink(self):
        # Capture project + hours BEFORE deletion since line data gone after unlink
        project_updates = {}
        for line in self:
            if (
                    line.order_id.project_id
                    and line.product_id
                    and not line.display_type
                    and line.product_id.product_tmpl_id.type == 'service'
            ):
                project_updates[line.order_id.project_id.id] = line.order_id.project_id

        res = super().unlink()

        # Recalculate after deletion
        for project in project_updates.values():
            sale_orders = self.env['sale.order'].search([
                ('project_id', '=', project.id),
            ])
            total_hours = sum(
                l.product_uom_qty
                for so in sale_orders
                for l in so.order_line
                if not l.display_type
                and l.product_id
                and l.product_id.product_tmpl_id.type == 'service'
            )
            project.sudo().write({'allocated_hours': total_hours})
            _logger.info(
                "Updated allocated_hours for project %s: %s hours (line removed)",
                project.name, total_hours
            )

        return res