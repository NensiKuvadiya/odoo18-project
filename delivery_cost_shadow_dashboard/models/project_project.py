from odoo import _, fields, models
import logging

_logger = logging.getLogger(__name__)

# Only strip 'other_costs' from costs section (keep 'materials' in revenues)
STRIP_IDS_COSTS = {'other_costs'}
SUBTOTAL_PREFIX = '__subtotal__'
PROFIT_PREFIX = '__profit__'

# Stable, never-translated ids of the rows this module injects. The visible
# label is served through `profitability_labels` (see
# `_get_profitability_labels`) so it can be translated without breaking any
# lookup — every match, in Python and in JS, is done on these ids.
GOODS_SUBTOTAL_ID = f'{SUBTOTAL_PREFIX}goods'
SERVICE_SUBTOTAL_ID = f'{SUBTOTAL_PREFIX}service'
GOODS_PROFIT_ID = f'{PROFIT_PREFIX}goods'
SERVICE_PROFIT_ID = f'{PROFIT_PREFIX}service'

# Keys of `profitability_items` that hold a monetary amount and therefore have
# to follow the dashboard currency. Everything else (percentages, ids, labels)
# must be left untouched.
MONETARY_KEYS = frozenset({
    'invoiced', 'to_invoice', 'billed', 'to_bill',
    'po_margin', '_rev_po_margin', '_cost_po_margin',
})


def _strip_materials(profitability):
    """Remove ONLY material COSTS from dashboard, keep material REVENUES."""
    section = profitability.get('costs')
    if section and isinstance(section.get('data'), list):
        removed = [r for r in section['data'] if r.get('id') in STRIP_IDS_COSTS]
        if removed:
            section['data'] = [r for r in section['data'] if r.get('id') not in STRIP_IDS_COSTS]
            total = section.get('total')
            if isinstance(total, dict):
                for r in removed:
                    total['billed'] = total.get('billed', 0.0) - r.get('billed', 0.0)
                    total['to_bill'] = total.get('to_bill', 0.0) - r.get('to_bill', 0.0)
            _logger.info("[DCSD] stripped material costs: %s", [r['id'] for r in removed])


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def project_update_all_action(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('project.project_update_all_action')
        action['view_mode'] = 'kanban,list,form'
        action['domain'] = [('project_id', '=', self.id)]
        action['context'] = {
            'active_id': self.id,
            'hide_empty_list_help': True,
            'default_project_id': self.id,
        }
        return action

    def _get_profitability_items(self, with_action=True):
        profitability = super()._get_profitability_items(with_action)
        _logger.info("[DCSD] === _get_profitability_items START for project %s ===", self.id)

        # ==============================================================
        # FIX: Get job type and pass to JavaScript
        # ==============================================================
        job_type = self._get_job_type()
        _logger.info("[DCSD] Job Type for JavaScript: %s", job_type)

        # Add job type to profitability data so JS can access it
        profitability['_jobType'] = job_type

        _strip_materials(profitability)
        self._inject_temp_costs(profitability)
        self._inject_po_margin(profitability)
        self._convert_revenues_only(profitability)
        self._inject_profit_rows(profitability)

        _logger.info("[DCSD] === _get_profitability_items END for project %s ===", self.id)
        return profitability

    def _convert_revenues_only(self, profitability):
        sale_orders = self.env['sale.order'].search([
            ('project_id', '=', self.id),
            ('state', 'in', ('sale', 'done')),
        ])

        if not sale_orders:
            return
        target_currency = None
        for order in sale_orders:
            if order.pricelist_id and order.pricelist_id.currency_id:
                target_currency = order.pricelist_id.currency_id
                break

        if not target_currency:
            return

        # Company currency
        company_currency = self.env.company.currency_id

        if target_currency == company_currency:
            _logger.info("[DCSD] No conversion needed - same currency: %s", target_currency.name)
            return

        _logger.info(
            "[DCSD] Converting REVENUES ONLY from %s to %s for project %s",
            company_currency.name, target_currency.name, self.name
        )

        conversion_date = fields.Date.today()
        monetary_keys = ['billed', 'to_bill', 'invoiced', 'to_invoice', 'po_margin']

        revenues = profitability.get('revenues', {})
        if revenues:
            _logger.info("[DCSD] Converting REVENUES section to %s", target_currency.name)

            for row_idx, row in enumerate(revenues.get('data', [])):
                row_id = row.get('id', f'row_{row_idx}')
                for key in monetary_keys:
                    if key in row and row[key] is not None and row[key] != 0:
                        try:
                            original_value = float(row[key])
                            converted_value = company_currency._convert(
                                original_value,
                                target_currency,
                                self.env.company,
                                conversion_date
                            )
                            row[key] = converted_value
                            row['currency_id'] = target_currency.id
                            _logger.info(
                                "[DCSD] Converted revenues.%s[%s]: %s -> %s %s",
                                key, row_id, original_value,
                                converted_value, target_currency.symbol
                            )
                        except Exception as e:
                            _logger.warning("[DCSD] Conversion error for revenues.%s: %s", key, str(e))

            if revenues.get('total'):
                if isinstance(revenues['total'], dict):
                    for key in monetary_keys:
                        if key in revenues['total'] and revenues['total'][key] is not None and revenues['total'][
                            key] != 0:
                            try:
                                original_value = float(revenues['total'][key])
                                converted_value = company_currency._convert(
                                    original_value,
                                    target_currency,
                                    self.env.company,
                                    conversion_date
                                )
                                revenues['total'][key] = converted_value
                                _logger.info(
                                    "[DCSD] Converted revenues.total.%s: %s -> %s %s",
                                    key, original_value, converted_value, target_currency.symbol
                                )
                            except Exception as e:
                                _logger.warning("[DCSD] Conversion error for revenues.total.%s: %s", key, str(e))
                elif isinstance(revenues['total'], (int, float)):
                    try:
                        original_value = float(revenues['total'])
                        converted_value = company_currency._convert(
                            original_value,
                            target_currency,
                            self.env.company,
                            conversion_date
                        )
                        revenues['total'] = converted_value
                    except Exception as e:
                        _logger.warning("[DCSD] Conversion error for revenues.total: %s", str(e))

        grand_total = profitability.get('total')
        if grand_total:
            _logger.info("[DCSD] Converting GRAND TOTAL revenue part to %s", target_currency.name)
            if isinstance(grand_total, dict):
                rev_keys = ['to_invoice', 'invoiced']
                for key in rev_keys:
                    if key in grand_total and grand_total[key] is not None and grand_total[key] != 0:
                        try:
                            original_value = float(grand_total[key])
                            converted_value = company_currency._convert(
                                original_value,
                                target_currency,
                                self.env.company,
                                conversion_date
                            )
                            grand_total[key] = converted_value
                            _logger.info(
                                "[DCSD] Converted total.%s: %s -> %s %s",
                                key, original_value, converted_value, target_currency.symbol
                            )
                        except Exception as e:
                            _logger.warning("[DCSD] Conversion error for total.%s: %s", key, str(e))
    def _get_stat_buttons(self):
        res = super()._get_stat_buttons()
        res = [button for button in res if button.get('name') != 'status']
        return res

    def _inject_temp_costs(self, profitability):
        """
        Inject temporary costs into the profitability dashboard.

        For TIME & MATERIAL:
          - Service items rows show quotation costs (unchanged)
          - Service Cost subtotal = 0 before timesheet, timesheet costs after (NEGATIVE)
          - Service product costs are REPLACED in subtotal calculation only

        For FIXED PRICE:
          - Service Cost = service product costs + timesheet costs
        """
        costs = profitability.setdefault('costs', {})
        costs.setdefault('data', [])
        costs.setdefault('total', {'billed': 0.0, 'to_bill': 0.0})
        if not isinstance(costs['total'], dict):
            costs['total'] = {'billed': float(costs['total']), 'to_bill': 0.0}
        costs['total'].setdefault('billed', 0.0)
        costs['total'].setdefault('to_bill', 0.0)

        temps = self.env['delivery.cost.temp'].search([
            ('project_id', '=', self.id),
        ])

        _logger.info("[DCSD] Found %s temp records for project %s", len(temps), self.id)

        currency_id = False
        if temps and temps[0].currency_id:
            currency_id = temps[0].currency_id.id

        goods_total = 0.0
        service_total = 0.0
        seen_ids = {}

        # Get existing data and filter out old service rows
        existing_data = costs.get('data', [])
        TIMESHEET_IDS = {'billable_fixed', 'billable_time', 'non_billable'}

        # Keep timesheet rows and other non-service rows
        rows_to_keep = []
        timesheet_cost = 0.0
        has_timesheets = False

        # ==============================================================
        # FIX: Check timesheets DIRECTLY from database
        # ==============================================================
        # Search for actual timesheet entries for this project
        timesheet_lines = self.env['account.analytic.line'].search([
            ('project_id', '=', self.id),
            ('unit_amount', '!=', 0.0),  # Only lines with hours
        ])

        if timesheet_lines:
            has_timesheets = True
            _logger.info("[DCSD] Found %s timesheet entries directly from database", len(timesheet_lines))

            # Calculate timesheet cost
            for ts_line in timesheet_lines:
                hours = ts_line.unit_amount or 0.0
                if ts_line.employee_id and ts_line.employee_id.hourly_cost:
                    hourly_cost = ts_line.employee_id.hourly_cost
                else:
                    # Try to get from product
                    product = ts_line.product_id
                    if product:
                        hourly_cost = product.standard_price or 0.0
                    else:
                        hourly_cost = 0.0

                line_cost = hours * hourly_cost

                # ==============================================================
                # FIX: Timesheet cost should be NEGATIVE (it's a cost)
                # ==============================================================
                timesheet_cost -= line_cost  # ← NEGATIVE

                _logger.info(
                    "[DCSD] Timesheet line: hours=%.2f, hourly_cost=%.2f, line_cost=%.2f, cumulative=%.2f",
                    hours, hourly_cost, line_cost, timesheet_cost
                )

            _logger.info("[DCSD] Total timesheet cost from DB (NEGATIVE): %.6f", timesheet_cost)
        else:
            _logger.info("[DCSD] No timesheet entries found directly from database")

        # ==============================================================
        # Get job type from sale order
        # ==============================================================
        job_type = self._get_job_type()
        is_time_material = (job_type == 'Nacalculatie')

        _logger.info("[DCSD] Job Type: %s, Is Time & Material: %s", job_type, is_time_material)

        # ==============================================================
        # Process existing data rows (keep timesheet rows if they exist)
        # ==============================================================
        for row in existing_data:
            row_id = str(row.get('id', ''))
            if row_id in TIMESHEET_IDS:
                # Keep timesheet rows and track their cost
                rows_to_keep.append(row)
                # If we already found timesheets from DB, we don't need to track here
                # But keep for backward compatibility
                if not has_timesheets:
                    has_timesheets = True
                    # Timesheet costs from existing data should already be negative
                    timesheet_cost += row.get('billed', 0.0)
                _logger.info("[DCSD] Keeping timesheet row from existing data: %s, billed=%.6f", row_id,
                             row.get('billed', 0.0))
            elif row_id.startswith('Service:') or row_id.startswith(SUBTOTAL_PREFIX) or row_id.startswith('__profit__'):
                # Skip existing service rows (we will re-add them from temps)
                _logger.info("[DCSD] Skipping existing service/subtotal/profit row: %s", row_id)
                continue
            else:
                rows_to_keep.append(row)

        # ==============================================================
        # Process temp records for GOODS only (goods items)
        # ==============================================================
        goods_items = []
        service_items = []  # Will store service items from quotation

        for temp in temps:
            cost_value = float(temp.cost)
            product_type = temp.product_type or 'goods'

            if product_type == 'service':
                sale_line = temp.sale_line_id
                if sale_line:
                    cost_value = sale_line._dcsd_compute_service_cost()
                    _logger.info("[DCSD] Service cost for line %s: %.6f", sale_line.id, cost_value)

                base_id = temp.name
                if base_id not in seen_ids:
                    seen_ids[base_id] = 1
                    unique_id = base_id
                else:
                    seen_ids[base_id] += 1
                    unique_id = f"{base_id} (#{seen_ids[base_id]})"

                item = {
                    'id': unique_id,
                    'name': unique_id,
                    'model': 'delivery.cost.temp',
                    'billed': cost_value,  # Keep original quotation cost (positive)
                    'to_bill': 0.0,
                    'currency_id': currency_id,
                }
                service_items.append(item)
                service_total += cost_value
            else:
                # Goods items
                base_id = temp.name
                if base_id not in seen_ids:
                    seen_ids[base_id] = 1
                    unique_id = base_id
                else:
                    seen_ids[base_id] += 1
                    unique_id = f"{base_id} (#{seen_ids[base_id]})"

                item = {
                    'id': unique_id,
                    'name': unique_id,
                    'model': 'delivery.cost.temp',
                    'billed': cost_value,
                    # Goods costs should be positive (they become negative via Material Cost subtotal)
                    'to_bill': 0.0,
                    'currency_id': currency_id,
                }
                goods_items.append(item)
                goods_total += cost_value

        # ==============================================================
        # Service Cost Subtotal Calculation based on Job Type
        # ==============================================================
        if is_time_material:
            # TIME & MATERIAL: Service Cost subtotal uses timesheet costs ONLY
            if has_timesheets:
                # Timesheets exist → Service Cost = timesheet_cost (ALREADY NEGATIVE)
                service_subtotal_billed = timesheet_cost
                _logger.info(
                    "[DCSD] T&M WITH timesheets: service_subtotal_billed = timesheet_cost = %.6f",
                    service_subtotal_billed
                )
            else:
                # NO timesheets → Service Cost = 0
                service_subtotal_billed = 0.0
                _logger.info(
                    "[DCSD] T&M WITHOUT timesheets: service_subtotal_billed = 0"
                )
        else:
            # FIXED PRICE: service_total (positive) + timesheet_cost (negative)
            service_subtotal_billed = service_total + timesheet_cost
            _logger.info(
                "[DCSD] Fixed Price: service_subtotal_billed = service_total + timesheet_cost = %.6f",
                service_subtotal_billed
            )

        _logger.info(
            "[DCSD] Service Cost Calculation:"
            "\n  Job Type: %s"
            "\n  Is Time & Material: %s"
            "\n  Has Timesheets: %s"
            "\n  Timesheet Cost: %.6f"
            "\n  Service Products (quotation): %.6f"
            "\n  Service Items count: %s"
            "\n  Service Subtotal to Display: %.6f",
            job_type, is_time_material, has_timesheets,
            timesheet_cost, service_total,
            len(service_items),
            service_subtotal_billed
        )

        # ==============================================================
        # Build final data
        # ==============================================================
        new_data = []
        sequence = 100

        # Add kept rows (timesheets, etc.)
        for row in rows_to_keep:
            if 'sequence' not in row:
                row['sequence'] = sequence
                sequence += 1
            new_data.append(row)

        # Add goods items
        for item in goods_items:
            item['sequence'] = sequence
            new_data.append(item)
            sequence += 1

        # Add Material Cost subtotal
        if goods_items:
            display_goods_total = -goods_total if goods_total != 0 else 0.000001

            new_data.append({
                'id': f'{SUBTOTAL_PREFIX}goods',
                'sequence': sequence,
                'name': 'Material Cost',
                'model': False,
                'billed': display_goods_total,  # Negative because it's a cost
                'to_bill': 0.0,
                'currency_id': False,
                'is_subtotal': True,
            })
            sequence += 1

        # ==============================================================
        # Add service items (ALWAYS show quotation costs - unchanged)
        # ==============================================================
        for item in service_items:
            item['sequence'] = sequence
            new_data.append(item)
            sequence += 1

        # ==============================================================
        # ALWAYS add Service Cost subtotal row
        # ==============================================================
        display_billed = service_subtotal_billed if service_subtotal_billed != 0 else 0.000001

        new_data.append({
            'id': f'{SUBTOTAL_PREFIX}service',
            'sequence': sequence,
            'name': 'Service Cost',
            'model': False,
            'billed': display_billed,  # This should be NEGATIVE for costs
            'to_bill': 0.0,
            'currency_id': False,
            'is_subtotal': True,
        })
        sequence += 1

        costs['data'] = new_data

        # Update total
        total_billed = sum(
            row.get('billed', 0.0) for row in new_data if not str(row.get('id', '')).startswith(SUBTOTAL_PREFIX))
        costs['total']['billed'] = costs['total'].get('billed', 0.0) + total_billed

    def _get_job_type(self):
        """Get job type from sale order linked to this project."""
        sale_orders = self.env['sale.order'].search([
            ('project_id', '=', self.id),
            ('state', 'in', ('sale', 'done')),
        ], limit=1)

        if sale_orders:
            return sale_orders.x_studio_job_type or 'Offerte'
        return 'Offerte'

    def _inject_profit_rows(self, profitability):
        """
        Insert Margin Profit and Service Profit rows.
        """

        # ==============================================================
        # FIX: Get job type
        # ==============================================================
        job_type = self._get_job_type()
        is_time_material = (job_type == 'Nacalculatie')

        TIMESHEET_IDS = {'billable_fixed', 'billable_time', 'non_billable'}
        GOODS_REVENUE_ID = 'materials'
        currency_id = False
        temps = self.env['delivery.cost.temp'].search([
            ('project_id', '=', self.id),
        ])
        if temps and temps[0].currency_id:
            currency_id = temps[0].currency_id.id
            _logger.info("[DCSD] Profit rows using currency_id: %s", currency_id)

        # ── Revenue ─
        revenues = profitability.get('revenues', {})
        revenue_data = revenues.get('data', [])

        goods_revenue = 0.0
        service_revenue = 0.0
        goods_rev_po = 0.0
        service_rev_po = 0.0

        for section in revenue_data:
            sid = str(section.get('id', ''))
            expected = section.get('to_invoice', 0.0) + section.get('invoiced', 0.0)
            po = section.get('po_margin', 0.0)

            if sid == GOODS_REVENUE_ID:
                goods_revenue += expected
                goods_rev_po += po
            elif sid in TIMESHEET_IDS:
                service_revenue += expected
                service_rev_po += po

        # ── Costs ─
        costs = profitability.get('costs', {})
        cost_data = costs.get('data', [])

        goods_cost_billed = 0.0
        goods_cost_po = 0.0
        service_cost_subtotal = 0.0
        service_cost_subtotal_po = 0.0
        margin_profit = 0.0
        service_profit = 0.0
        margin_profit_po = 0.0
        service_profit_po = 0.0

        # ==============================================================
        # FIX: Check timesheets DIRECTLY from database
        # ==============================================================
        has_timesheet_costs = False
        timesheet_cost_total = 0.0

        # Search for actual timesheet entries for this project
        timesheet_lines = self.env['account.analytic.line'].search([
            ('project_id', '=', self.id),
            ('unit_amount', '!=', 0.0),
        ])

        if timesheet_lines:
            has_timesheet_costs = True
            for ts_line in timesheet_lines:
                hours = ts_line.unit_amount or 0.0
                if ts_line.employee_id and ts_line.employee_id.hourly_cost:
                    hourly_cost = ts_line.employee_id.hourly_cost
                else:
                    product = ts_line.product_id
                    if product:
                        hourly_cost = product.standard_price or 0.0
                    else:
                        hourly_cost = 0.0
                # Timesheet cost should be NEGATIVE
                timesheet_cost_total -= hours * hourly_cost
            _logger.info("[DCSD] Found %s timesheet entries from DB for profit calculation", len(timesheet_lines))

        for row in cost_data:
            rid = str(row.get('id', ''))

            if rid == f'{SUBTOTAL_PREFIX}goods':
                goods_cost_billed = row.get('billed', 0.0)  # This should be negative
                goods_cost_po = row.get('po_margin', 0.0)
            elif rid == f'{SUBTOTAL_PREFIX}service':
                service_cost_subtotal = row.get('billed', 0.0)  # This should be negative for T&M
                service_cost_subtotal_po = row.get('po_margin', 0.0)

        # ==============================================================
        # CORRECTED PROFIT CALCULATIONS:
        # ==============================================================
        # Margin Profit = Goods Revenue + Goods Cost (cost is negative)
        margin_profit = goods_revenue + goods_cost_billed
        margin_profit_po = goods_rev_po + goods_cost_po

        # ==============================================================
        # FIX: Service Profit based on job type
        # ==============================================================
        if is_time_material:
            # TIME & MATERIAL
            if has_timesheet_costs:
                # With timesheets: Service Profit = Service Revenue + Service Cost (cost is negative)
                service_profit = service_revenue + service_cost_subtotal
                service_profit_po = service_rev_po + service_cost_subtotal_po
                _logger.info(
                    "[DCSD] T&M WITH timesheets: service_revenue=%.2f, service_cost=%.2f, profit=%.2f",
                    service_revenue, service_cost_subtotal, service_profit
                )
            else:
                # NO timesheets: Service Profit = Service Revenue (full quotation)
                service_profit = service_revenue
                service_profit_po = service_rev_po
                _logger.info(
                    "[DCSD] T&M WITHOUT timesheets: service_profit = service_revenue = %.2f",
                    service_profit
                )
        else:
            # FIXED PRICE
            if has_timesheet_costs:
                service_profit = service_revenue + service_cost_subtotal
                service_profit_po = service_rev_po + service_cost_subtotal_po
            else:
                service_profit = service_cost_subtotal
                service_profit_po = service_cost_subtotal_po

        _logger.info(
            "[DCSD] Profit Calculation (FIXED):"
            "\n  Goods Revenue: %.2f"
            "\n  Goods Cost: %.2f"
            "\n  Margin Profit: %.2f"
            "\n  Service Revenue: %.2f"
            "\n  Service Cost Subtotal: %.2f"
            "\n  Has Timesheet COSTS: %s"
            "\n  Timesheet Cost Total: %.2f"
            "\n  Service Profit: %.2f",
            goods_revenue, goods_cost_billed, margin_profit,
            service_revenue, service_cost_subtotal, has_timesheet_costs,
            timesheet_cost_total, service_profit
        )

        # ── Insert profit rows ─
        new_data = []
        for row in cost_data:
            new_data.append(row)
            rid = str(row.get('id', ''))

            if rid == f'{SUBTOTAL_PREFIX}goods':
                display_margin = margin_profit if margin_profit != 0 else 0.000001

                new_data.append({
                    'id': '__profit__goods',
                    'sequence': row.get('sequence', 0) + 0.5,
                    'name': 'Margin Profit',
                    'model': False,
                    'billed': display_margin,
                    'to_bill': 0.0,
                    'po_margin': margin_profit_po,
                    'currency_id': currency_id,
                    'is_profit': True,
                })
            elif rid == f'{SUBTOTAL_PREFIX}service':
                # ALWAYS add Service Profit row when Service Cost row exists
                display_profit = service_profit if service_profit != 0 else 0.000001

                new_data.append({
                    'id': '__profit__service',
                    'sequence': row.get('sequence', 0) + 0.5,
                    'name': 'Service Profit',
                    'model': False,
                    'billed': display_profit,
                    'to_bill': 0.0,
                    'po_margin': service_profit_po,
                    'currency_id': currency_id,
                    'is_profit': True,
                })

        costs['data'] = new_data

    def _get_po_margin_data(self):
        """Get PO margin data for all temp records, converted to Sale Order currency."""
        self.ensure_one()
        result = {}

        temps = self.env['delivery.cost.temp'].search([
            ('project_id', '=', self.id),
        ])

        # Get the target currency from the sale order
        sale_orders = self.env['sale.order'].search([
            ('project_id', '=', self.id),
            ('state', 'in', ('sale', 'done')),
        ])

        target_currency = None
        for order in sale_orders:
            if order.pricelist_id and order.pricelist_id.currency_id:
                target_currency = order.pricelist_id.currency_id
                break

        # If no pricelist currency, use company currency
        if not target_currency:
            target_currency = self.env.company.currency_id

        company_currency = self.env.company.currency_id
        conversion_date = fields.Date.today()

        for temp in temps:
            # Return records
            if temp.quantity < 0 or temp.name.startswith('Return '):
                sale_line_r = temp.sale_line_id
                po_r = sale_line_r.x_studio_po_number if sale_line_r else False
                if not po_r or not temp.picking_id:
                    result[temp.id] = 0.0
                    continue

                po_price_map_r = {pol.product_id.id: pol.price_unit for pol in po_r.order_line if pol.product_id}
                return_moves = temp.picking_id.move_ids.filtered(
                    lambda m: m.state == 'done' and m.origin_returned_move_id
                )
                total_return_po = sum(
                    po_price_map_r.get(rm.product_id.id, 0.0) * float(rm.product_qty)
                    for rm in return_moves
                )

                # Convert from PO currency to Sale Order currency
                if po_r.currency_id and po_r.currency_id != target_currency:
                    total_return_po = po_r.currency_id._convert(
                        total_return_po,
                        target_currency,
                        self.env.company,
                        conversion_date
                    )

                result[temp.id] = total_return_po
                continue

            sale_line = temp.sale_line_id
            if not sale_line:
                result[temp.id] = 0.0
                continue

            product = temp.product_id
            if not product:
                product = sale_line.product_id
                if not product:
                    result[temp.id] = 0.0
                    continue

            po = sale_line.x_studio_po_number
            if not po:
                result[temp.id] = 0.0
                continue

            po_price_map = {}
            for pol in po.order_line:
                if pol.product_id and pol.product_id.id not in po_price_map:
                    po_price_map[pol.product_id.id] = pol.price_unit

            # Service products - check their own PO
            if product.type == 'service' or product.product_tmpl_id.type == 'service':
                unit_price = po_price_map.get(product.id, 0.0)
                qty = temp.quantity or 0.0
                total_value = unit_price * qty

                # Convert from PO currency to Sale Order currency
                if po.currency_id and po.currency_id != target_currency:
                    total_value = po.currency_id._convert(
                        total_value,
                        target_currency,
                        self.env.company,
                        conversion_date
                    )

                result[temp.id] = total_value
                continue

            # Goods products
            if temp.picking_id:
                moves = temp.picking_id.move_ids.filtered(
                    lambda m: m.state == 'done' and m.product_id.type in ('product', 'consu')
                )
                total_po_price = 0.0
                for move in moves:
                    move_product = move.product_id
                    move_qty = float(move.product_qty)
                    move_sale_line = move.sale_line_id

                    if move_sale_line and move_sale_line.x_studio_free_to_use:
                        # Free to Use: use product standard_price
                        unit_price = move_product.standard_price or 0.0
                        # standard_price is in company currency, convert to target
                        if company_currency != target_currency:
                            unit_price = company_currency._convert(
                                unit_price,
                                target_currency,
                                self.env.company,
                                conversion_date
                            )
                    else:
                        move_po = move_sale_line.x_studio_po_number if move_sale_line else False

                        if move_po:
                            move_po_price_map = {}
                            for pol in move_po.order_line:
                                if pol.product_id and pol.product_id.id not in move_po_price_map:
                                    move_po_price_map[pol.product_id.id] = pol.price_unit
                            unit_price = move_po_price_map.get(move_product.id, 0.0)
                            # Convert from PO currency to Sale Order currency
                            if move_po.currency_id and move_po.currency_id != target_currency:
                                unit_price = move_po.currency_id._convert(
                                    unit_price,
                                    target_currency,
                                    self.env.company,
                                    conversion_date
                                )
                        else:
                            unit_price = po_price_map.get(move_product.id, 0.0)
                            # Convert from PO currency to Sale Order currency
                            if po.currency_id and po.currency_id != target_currency:
                                unit_price = po.currency_id._convert(
                                    unit_price,
                                    target_currency,
                                    self.env.company,
                                    conversion_date
                                )

                    total_po_price += unit_price * move_qty
                result[temp.id] = total_po_price
            else:
                unit_price = po_price_map.get(product.id, 0.0)
                qty = temp.quantity or 0.0
                total_value = unit_price * qty

                # Convert from PO currency to Sale Order currency
                if po.currency_id and po.currency_id != target_currency:
                    total_value = po.currency_id._convert(
                        total_value,
                        target_currency,
                        self.env.company,
                        conversion_date
                    )

                result[temp.id] = total_value

        return result

    def _inject_po_margin(self, profitability):
        """Inject PO margin into rows."""
        _logger.info("[DCSD] === _inject_po_margin START for project %s ===", self.id)

        po_map = self._get_po_margin_data()

        temps = self.env['delivery.cost.temp'].search([
            ('project_id', '=', self.id),
        ])

        seen_ids = {}
        name_to_po = {}
        name_to_type = {}

        for temp in temps:
            base_id = temp.name
            if base_id not in seen_ids:
                seen_ids[base_id] = 1
                unique_id = base_id
            else:
                seen_ids[base_id] += 1
                unique_id = f"{base_id} (#{seen_ids[base_id]})"

            name_to_po[unique_id] = po_map.get(temp.id, 0.0)
            name_to_type[unique_id] = temp.product_type or 'goods'

        # ── REVENUES ─
        revenues = profitability.get('revenues', {})
        rev_total_po = 0.0

        for section in revenues.get('data', []):
            expected = section.get('to_invoice', 0.0) + section.get('invoiced', 0.0)
            section['po_margin'] = expected
            rev_total_po += expected

        rev_total = revenues.get('total')
        if isinstance(rev_total, dict):
            rev_total['po_margin'] = rev_total_po

        # ── COSTS ─
        costs = profitability.get('costs', {})
        cost_total_po = 0.0
        goods_po_total = 0.0
        service_po_total = 0.0

        for row in costs.get('data', []):
            row_id = str(row.get('id', ''))

            if row_id.startswith(SUBTOTAL_PREFIX):
                continue

            row_name = row.get('name') or row_id
            po_price = name_to_po.get(row_name, 0.0)
            ptype = name_to_type.get(row_name, 'goods')

            is_return_row = row_name.startswith('Return ')

            if ptype == 'service':
                # PO Margin of a service row mirrors its Expected (billed) value.
                # Kept out of the goods / cost PO totals so the grand total is
                # unaffected — only the Service Cost subtotal sums these.
                row['po_margin'] = row.get('billed', 0.0)
                service_po_total += row['po_margin']
                continue

            if is_return_row:
                row['po_margin'] = po_price
            else:
                row['po_margin'] = -po_price

            goods_po_total += po_price if not is_return_row else -po_price
            cost_total_po += po_price if not is_return_row else -po_price

        # Fill subtotal rows
        for row in costs.get('data', []):
            row_id = str(row.get('id', ''))
            if row_id == f'{SUBTOTAL_PREFIX}goods':
                row['po_margin'] = -goods_po_total
            elif row_id == f'{SUBTOTAL_PREFIX}service':
                # Sum of the service products' PO Margins (their Expected values)
                row['po_margin'] = service_po_total

        cost_total = costs.get('total')
        if isinstance(cost_total, dict):
            cost_total['po_margin'] = -cost_total_po

        # ── GRAND TOTAL ─
        grand_total = profitability.get('total')
        if isinstance(grand_total, dict):
            net_po_margin = rev_total_po - cost_total_po
            grand_total['po_margin'] = net_po_margin
            grand_total['_rev_po_margin'] = rev_total_po
            grand_total['_cost_po_margin'] = cost_total_po

            if rev_total_po > 0:
                grand_total['_po_margin_percentage'] = (net_po_margin / rev_total_po) * 100
            else:
                grand_total['_po_margin_percentage'] = 0.0

        _logger.info("[DCSD] === _inject_po_margin END for project %s ===", self.id)