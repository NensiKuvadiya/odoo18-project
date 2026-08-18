from odoo import models, fields, api, _


class ProfitLossReport(models.TransientModel):
    _name = 'vacation.profit.loss.report'
    _description = 'Profit and Loss Report'

    date_from = fields.Date(string='Date From')
    date_to = fields.Date(string='Date To')
    daily_report_ids = fields.Many2many(
        'vacation.daily.report',
        string='Daily Reports',
        help='Selected daily reports for P&L calculation'
    )

    # ── Revenue breakdown ──
    gross_revenue = fields.Float(
        string='Gross Revenue (Payments Collected)',
        compute='_compute_totals', store=True
    )
    total_refunds = fields.Float(
        string='Total Refunds Paid',
        compute='_compute_totals', store=True
    )
    total_revenue = fields.Float(
        string='Net Revenue (after Refunds)',
        compute='_compute_totals', store=True
    )

    total_expenses = fields.Float(
        string='Total Expenses',
        compute='_compute_totals', store=True
    )
    net_profit = fields.Float(
        string='Net Profit/Loss',
        compute='_compute_totals', store=True
    )
    profit_status = fields.Char(
        string='Status',
        compute='_compute_totals', store=True
    )

    total_change_given = fields.Float(
        string='Total Change Given to Customers',
        compute='_compute_totals', store=True
    )

    expense_by_category_ids = fields.Many2many(
        'vacation.profit.loss.category.line',
        'vac_pl_category_rel',
        'report_id', 'category_line_id',
        string='Expenses by Category',
        compute='_compute_category_lines', store=True
    )

    reservation_ids = fields.Many2many(
        'vacation.reservation',
        'vac_pl_reservation_rel',
        'report_id', 'reservation_id',
        string='Reservations',
        compute='_compute_reservations', store=True
    )
    reservation_count = fields.Integer(
        string='Reservation Count',
        compute='_compute_reservations', store=True
    )

    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        compute='_compute_currency', store=True
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        default=lambda self: self.env.company
    )

    @api.depends('company_id')
    def _compute_currency(self):
        for rec in self:
            rec.currency_id = rec.company_id.currency_id if rec.company_id else False

    @api.depends('date_from', 'date_to', 'daily_report_ids')
    def _compute_reservations(self):
        for report in self:
            reservations = self.env['vacation.reservation']
            if report.daily_report_ids:
                for dr in report.daily_report_ids:
                    reservations |= dr.reservation_ids
            elif report.date_from and report.date_to:
                reservations = self.env['vacation.reservation'].search([
                    ('date_from', '<=', report.date_to),
                    ('date_to', '>=', report.date_from),
                    ('state', 'in', ['reserved', 'deposit_paid', 'paid','cancelled'])
                ])
            report.reservation_ids = reservations
            report.reservation_count = len(reservations)

    @api.depends('date_from', 'date_to', 'daily_report_ids')
    def _compute_totals(self):
        for report in self:
            gross_revenue = 0.0
            total_refunds = 0.0
            total_expenses = 0.0
            total_change_given = 0.0

            # ── Mode 1: via selected Daily Reports ───────────────────────
            if report.daily_report_ids:
                # daily_report.amount_collected = gross payments for that day
                # daily_report.amount_refunded_today = refunds paid that day
                # daily_report.daily_revenue = amount_collected - amount_refunded_today
                # daily_report.total_expenses = expense lines for that day
                gross_revenue = sum(
                    report.daily_report_ids.mapped('amount_collected')
                )
                total_refunds = sum(
                    report.daily_report_ids.mapped('amount_refunded_today')
                )
                total_expenses = sum(
                    report.daily_report_ids.mapped('total_expenses')
                )
                total_change_given = sum(
                    report.daily_report_ids.mapped('total_change_today')
                )


            # ── Mode 2: via date range ────────────────────────────────────
            elif report.date_from and report.date_to:
                # Gross = all posted vacation.payment in range
                payments = self.env['vacation.payment'].search([
                    ('payment_date', '>=', report.date_from),
                    ('payment_date', '<=', report.date_to),
                    ('state', '=', 'posted'),
                    ('amount', '>', 0),
                ])
                gross_revenue = sum(payments.mapped('amount'))

                # Refunds = confirmed/paid vacation.refund in range
                refunds = self.env['vacation.refund'].search([
                    ('refund_date', '>=', report.date_from),
                    ('refund_date', '<=', report.date_to),
                    ('state', 'in', ('confirmed', 'paid')),
                ])
                total_refunds = sum(refunds.mapped('total_refund_amount'))

                change_payments = self.env['vacation.payment'].search([
                    ('payment_date', '>=', report.date_from),
                    ('payment_date', '<=', report.date_to),
                    ('state', '=', 'posted'),
                    ('change_amount', '>', 0),
                ])
                total_change_given = sum(change_payments.mapped('change_amount'))

                # Expenses = expense lines in range
                expense_lines = self.env['vacation.expense.line'].search([
                    ('daily_report_id.report_date', '>=', report.date_from),
                    ('daily_report_id.report_date', '<=', report.date_to),
                ])
                total_expenses = sum(expense_lines.mapped('amount'))

            net_revenue = gross_revenue - total_refunds - total_change_given

            report.gross_revenue = gross_revenue
            report.total_refunds = total_refunds
            report.total_revenue = net_revenue
            report.total_expenses = total_expenses
            report.net_profit = net_revenue - total_expenses
            report.total_change_given = total_change_given

            if report.net_profit > 0:
                report.profit_status = 'PROFIT'
            elif report.net_profit < 0:
                report.profit_status = 'LOSS'
            else:
                report.profit_status = 'BREAK EVEN'

    @api.depends('date_from', 'date_to', 'daily_report_ids')
    def _compute_category_lines(self):
        CategoryLine = self.env['vacation.profit.loss.category.line']
        for report in self:
            report.expense_by_category_ids.unlink()
            categories = self.env['expense.category'].search([])
            category_lines = CategoryLine

            for category in categories:
                expense_amount = 0.0
                if report.daily_report_ids:
                    lines = self.env['vacation.expense.line'].search([
                        ('daily_report_id', 'in', report.daily_report_ids.ids),
                        ('category', '=', category.id),
                    ])
                    expense_amount = sum(lines.mapped('amount'))
                elif report.date_from and report.date_to:
                    lines = self.env['vacation.expense.line'].search([
                        ('daily_report_id.report_date', '>=', report.date_from),
                        ('daily_report_id.report_date', '<=', report.date_to),
                        ('category', '=', category.id),
                    ])
                    expense_amount = sum(lines.mapped('amount'))

                if expense_amount > 0:
                    cl = CategoryLine.create({
                        'category_id': category.id,
                        'category_name': category.name,
                        'amount': expense_amount,
                    })
                    category_lines |= cl

            report.expense_by_category_ids = category_lines

    def action_print_report(self):
        self.ensure_one()
        return self.env.ref('vacation_rental.action_report_profit_loss').report_action(self)

    def action_view_reservations(self):
        self.ensure_one()
        return {
            'name': _('Reservations in Period'),
            'type': 'ir.actions.act_window',
            'res_model': 'vacation.reservation',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.reservation_ids.ids)],
        }


class ProfitLossCategoryLine(models.TransientModel):
    _name = 'vacation.profit.loss.category.line'
    _description = 'P&L Category Line'

    report_id = fields.Many2one('vacation.profit.loss.report', string='Report', ondelete='cascade')
    category_id = fields.Many2one('expense.category', string='Category')
    category_name = fields.Char(string='Category Name')
    amount = fields.Float(string='Amount')
