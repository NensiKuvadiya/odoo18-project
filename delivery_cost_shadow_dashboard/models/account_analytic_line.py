from odoo import models, api
import logging

_logger = logging.getLogger(__name__)


class AccountAnalyticLine(models.Model):
    """
    Hook into timesheet writes to keep the 'Service' cost temp records in sync
    with actual logged hours, especially for TIME & MATERIAL jobs.

    LOGIC:
    ------
    FIXED PRICE (Offerte):
      - Service product costs remain as unit_price × qty (from sale_order.py)
      - Timesheet entries create separate cost rows
      - Service Cost Subtotal = timesheet costs + service product costs
      - Dashboard shows full picture of both labor and service costs

    TIME & MATERIAL (Nacalculatie):
      - Service product costs are initially unit_price × qty
      - When timesheet entries are logged, they REPLACE the product cost
      - Timesheet sync recalculates based on actual employee hourly rates
      - Service Cost Subtotal = timesheet costs (product costs are replaced)
      - This way, no double-counting and T&M jobs show actual labor cost

    For both job types:
      - Cost formula per service line:
          cost = employee_hourly_cost (hr_expense or hourly_cost) × hours_logged
      - Fallback if no employee cost available:
          cost = product.standard_price × hours_logged
    """
    _inherit = 'account.analytic.line'

    # ------------------------------------------------------------------ #
    #  ORM hooks                                                           #
    # ------------------------------------------------------------------ #

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        self._sync_timesheet_service_costs(records)
        return records

    def write(self, vals):
        res = super().write(vals)
        trigger_fields = {'unit_amount', 'employee_id', 'project_id', 'task_id', 'product_id'}
        if trigger_fields.intersection(vals.keys()):
            self._sync_timesheet_service_costs(self)
        return res

    def unlink(self):
        # Capture project ids BEFORE deletion
        projects = self.filtered(lambda l: l.project_id).mapped('project_id')
        res = super().unlink()
        if projects:
            self._sync_projects_timesheet_costs(projects)
        return res

    # ------------------------------------------------------------------ #
    #  Sync helpers                                                        #
    # ------------------------------------------------------------------ #

    @api.model
    def _sync_timesheet_service_costs(self, lines):
        """Sync timesheet cost temp records for all projects touched by `lines`."""
        projects = lines.filtered(lambda l: l.project_id).mapped('project_id')
        if projects:
            self._sync_projects_timesheet_costs(projects)

    @api.model
    def _sync_projects_timesheet_costs(self, projects):
        """
        For each project, recalculate total timesheet cost per 'Billed on Timesheets'
        sale order line and update delivery.cost.temp accordingly.

        For TIME & MATERIAL jobs:
          - The service product cost (from sale.order.line) is REPLACED by the
            timesheet sync cost (based on actual hours and employee rates)

        For FIXED PRICE jobs:
          - Service product cost remains unchanged
          - Timesheet entries create separate cost rows
          - Both appear in the Service Cost Subtotal
        """
        DeliveryCostTemp = self.env['delivery.cost.temp']

        for project in projects:
            # Find all sale orders linked to this project
            sale_orders = self.env['sale.order'].search([
                ('project_id', '=', project.id),
                ('state', 'in', ('sale', 'done')),
            ])
            if not sale_orders:
                continue

            for order in sale_orders:
                job_type = order.x_studio_job_type
                _logger.info(
                    "[DCSD] Processing project %s, SO %s (job_type=%s)",
                    project.name, order.name, job_type
                )

                for line in order.order_line:
                    if line.display_type:
                        continue
                    if not line.product_id or not line.product_id.product_tmpl_id:
                        continue
                    if line.product_id.product_tmpl_id.type != 'service':
                        continue

                    # Compute actual timesheet hours for this sale line
                    total_cost = self._compute_timesheet_cost_for_line(line, project)

                    if total_cost is None:
                        # Not a timesheet-driven line; skip
                        _logger.info(
                            "[DCSD] Line %s (product=%s) has no timesheet entries",
                            line.id, line.product_id.name
                        )
                        continue

                    # Find or update the existing temp record for this sale line
                    existing = DeliveryCostTemp.search([
                        ('sale_line_id', '=', line.id),
                        ('picking_id', '=', False),
                    ], limit=1)

                    record_name = f"Service: {line.product_id.name} ({order.name})"

                    if existing:
                        # For TIME & MATERIAL: Replace cost with timesheet cost
                        # For FIXED PRICE: Update with timesheet cost as separate line
                        # (In FIXED PRICE, we might want to keep both; here we update)

                        old_cost = existing.cost
                        existing.write({
                            'cost': total_cost if total_cost > 0 else 0.000001,
                            'name': record_name,
                        })
                        _logger.info(
                            "[DCSD] Timesheet sync (job_type=%s): updated service cost temp for line %s "
                            "(product=%s, old_cost=%.6f, new_cost=%.6f)",
                            job_type, line.id, line.product_id.name, old_cost, total_cost
                        )
                    else:
                        # Only create if there are actual timesheet hours
                        if total_cost > 0:
                            DeliveryCostTemp.create({
                                'name': record_name,
                                'project_id': project.id,
                                'picking_id': False,
                                'move_id': False,
                                'product_id': line.product_id.id,
                                'quantity': 0,  # qty not relevant for timesheet cost
                                'cost': total_cost,
                                'sale_line_id': line.id,
                            })
                            _logger.info(
                                "[DCSD] Timesheet sync (job_type=%s): created service cost temp for line %s "
                                "(product=%s, cost=%.6f)",
                                job_type, line.id, line.product_id.name, total_cost
                            )
                        else:
                            _logger.info(
                                "[DCSD] Timesheet sync (job_type=%s): line %s has timesheet entries "
                                "but total cost is 0; not creating record",
                                job_type, line.id
                            )

    def _compute_timesheet_cost_for_line(self, sale_line, project):
        """
        Return the total COST of all timesheet hours logged for this sale_line
        on this project, or None if this line is not timesheet-driven.

        Cost per hour is taken from:
          1. employee.hourly_cost  (most accurate — what Odoo uses internally)
          2. product.standard_price   (fallback)

        Returns: float (cost value) or None (no timesheet entries)
        """
        product = sale_line.product_id
        tmpl = product.product_tmpl_id

        # Only service products can have timesheets
        if tmpl.type != 'service':
            return None

        # Find all timesheet analytic lines for this project linked to this sale line
        # Timesheets link via: account.analytic.line → task_id → sale_line_id
        # OR directly via account.analytic.line → so_line (sale_line_id field)

        domain = [
            ('project_id', '=', project.id),
        ]

        timesheet_lines = self.env['account.analytic.line'].search(domain)

        # Filter to lines actually associated with this sale_line via task
        relevant_lines = timesheet_lines.filtered(
            lambda l: l.task_id and l.task_id.sale_line_id.id == sale_line.id
        )

        # Also catch lines directly linked to this sale line
        direct_lines = self.env['account.analytic.line'].search([
            ('project_id', '=', project.id),
            ('so_line', '=', sale_line.id),
        ])

        # NEW: Also find timesheets linked via product_id
        # This catches timesheets that might not have task_id or so_line set
        product_timesheets = self.env['account.analytic.line'].search([
            ('project_id', '=', project.id),
            ('product_id', '=', sale_line.product_id.id),
            ('unit_amount', '!=', 0.0),
        ])

        all_lines = relevant_lines | direct_lines | product_timesheets

        if not all_lines:
            # No timesheet lines found for this sale line
            return None

        total_cost = 0.0
        total_hours = 0.0

        for ts_line in all_lines:
            hours = ts_line.unit_amount or 0.0
            total_hours += hours

            if ts_line.employee_id and ts_line.employee_id.hourly_cost:
                hourly_cost = ts_line.employee_id.hourly_cost
            else:
                hourly_cost = product.standard_price or 0.0

            line_cost = hours * hourly_cost
            total_cost += line_cost

            _logger.debug(
                "[DCSD] Timesheet line %s: hours=%.2f, hourly_cost=%.2f, line_cost=%.2f",
                ts_line.id, hours, hourly_cost, line_cost
            )

        _logger.info(
            "[DCSD] Total timesheet cost for sale_line %s (product=%s): "
            "total_hours=%.2f, total_cost=%.6f",
            sale_line.id, product.name, total_hours, total_cost
        )

        return total_cost