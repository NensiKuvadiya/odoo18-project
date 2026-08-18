from odoo import models, fields, api, _
from odoo.exceptions import UserError


class VacationDailyReport(models.Model):
    _name = 'vacation.daily.report'
    _description = 'Daily Cash Register Report'
    _order = 'report_date desc'

    name = fields.Char(string='Report Number', required=True, copy=False,
                       readonly=True, default=lambda self: _('New'))
    report_date = fields.Date(string='Report Date', required=True,
                              default=fields.Date.today)

    # Revenue
    amount_collected = fields.Float(string='Amount Collected',
                                    compute='_compute_daily_revenue')
    amount_refunded_today = fields.Float(string='Refunds Paid',
                                         compute='_compute_daily_revenue')
    total_change_today = fields.Float(
        string='Total Change Returned',
        compute='_compute_daily_revenue',
        help='Total change returned to customers today',
    )
    daily_revenue = fields.Float(string='Net Daily Revenue',
                                 compute='_compute_daily_revenue')

    # Expenses - NOW AUTO-CALCULATED
    total_expenses = fields.Float(
        string='Total Daily Expenses',
        compute='_compute_total_expenses'
    )
    expense_line_ids = fields.One2many('vacation.expense.line', 'daily_report_id',
                                       string='Expense Lines')

    # Cash Management
    cash_balance = fields.Float(string='Cash Balance',
                                compute='_compute_cash_balance')
    cash_to_leave = fields.Float(string='Cash to Leave for Register')
    cash_to_close = fields.Float(string='Cash to Close/Deposit',
                                 compute='_compute_cash_to_close')

    # Reservations for the day
    reservation_ids = fields.Many2many('vacation.reservation',
                                       string='Reservations',
                                       compute='_compute_reservations')
    reservation_count = fields.Integer(string='Reservation Count',
                                       compute='_compute_reservations')

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('closed', 'Closed')
    ], string='Status', default='draft', required=True)

    notes = fields.Text(string='Notes')
    company_id = fields.Many2one('res.company', string='Company',
                                 default=lambda self: self.env.company)

    @api.model
    def create(self, vals):
        if vals.get('name', _('New')) == _('New'):
            vals['name'] = self.env['ir.sequence'].next_by_code('vacation.daily.report') or _('New')
        return super(VacationDailyReport, self).create(vals)

    @api.depends('expense_line_ids.amount')
    def _compute_total_expenses(self):
        """AUTO-CALCULATE total expenses from expense lines"""
        for rec in self:
            rec.total_expenses = sum(rec.expense_line_ids.mapped('amount'))

    @api.depends('report_date')
    def _compute_reservations(self):
        is_manager = self.env.user.has_group('vacation_rental.group_vacation_rental_manager')
        for report in self:
            if not report.report_date:
                report.reservation_ids = False
                report.reservation_count = 0
                continue

            # Payment reservations
            payment_domain = [
                ('payment_ids.payment_date', '=', report.report_date),
                ('payment_ids.state', '=', 'posted'),
            ]
            if not is_manager:
                payment_domain.append(('payment_ids.cashier_id', '=', self.env.uid))

            payment_reservations = self.env['vacation.reservation'].search(payment_domain)

            # Refund reservations
            refund_domain = [
                ('refund_ids.refund_date', '=', report.report_date),
                ('refund_ids.state', 'in', ['confirmed', 'paid']),
            ]
            if not is_manager:
                refund_domain.append(('refund_ids.cashier_id', '=', self.env.uid))

            refund_reservations = self.env['vacation.reservation'].search(refund_domain)

            all_reservations = (payment_reservations | refund_reservations).sorted(
                key=lambda r: r.date_from or r.date_reservation or fields.Date.today(),
                reverse=True
            )
            report.reservation_ids = all_reservations
            report.reservation_count = len(all_reservations)
    # @api.depends('report_date')
    # def _compute_reservations(self):
    #     """
    #     Find reservations for the daily report based on user role:
    #     - Admin/Manager → ALL reservations that had payments or refunds on this date.
    #     - Regular User  → ONLY reservations where the logged-in user (cashier_id)
    #                       made at least one payment or refund on this date.
    #     """
    #     is_manager = self.env.user.has_group('vacation_rental.group_vacation_rental_manager')
    #
    #     for report in self:
    #         if not report.report_date:
    #             report.reservation_ids = False
    #             report.reservation_count = 0
    #             continue
    #
    #         if is_manager:
    #             # Manager sees ALL reservations that had payments or refunds today
    #             payment_reservations = self.env['vacation.reservation'].search([
    #                 ('payment_ids.payment_date', '=', report.report_date),
    #                 ('payment_ids.state', '=', 'posted')
    #             ])
    #             refund_reservations = self.env['vacation.reservation'].search([
    #                 ('refund_ids.refund_date', '=', report.report_date),
    #                 ('refund_ids.state', 'in', ['confirmed', 'paid'])
    #             ])
    #         else:
    #             # Regular user: only reservations where THIS user collected payment/refund
    #             payment_reservations = self.env['vacation.reservation'].search([
    #                 ('payment_ids.payment_date', '=', report.report_date),
    #                 ('payment_ids.state', '=', 'posted'),
    #                 ('payment_ids.cashier_id', '=', self.env.uid),
    #             ])
    #             refund_reservations = self.env['vacation.reservation'].search([
    #                 ('refund_ids.refund_date', '=', report.report_date),
    #                 ('refund_ids.state', 'in', ['confirmed', 'paid']),
    #                 ('refund_ids.cashier_id', '=', self.env.uid),
    #             ])
    #
    #         all_reservations = payment_reservations | refund_reservations
    #         all_reservations = all_reservations.sorted(
    #             key=lambda r: r.date_from or r.date_reservation or fields.Date.today(),
    #             reverse=True
    #         )
    #
    #         report.reservation_ids = all_reservations
    #         report.reservation_count = len(all_reservations)
    #
    # @api.depends('reservation_ids', 'reservation_ids.total_amount',
    #              'reservation_ids.payment_ids', 'report_date')
    # def _compute_daily_revenue(self):
    #     """
    #     Daily Revenue Calculation.
    #
    #     - Manager (group_vacation_rental_manager) → sees ALL transactions for the day.
    #     - Regular User (group_vacation_rental_user) → sees ONLY their own transactions
    #       (where cashier_id = current user).
    #     """
    #     is_manager = self.env.user.has_group('vacation_rental.group_vacation_rental_manager')
    #
    #     for report in self:
    #         report.amount_collected = 0.0
    #         report.amount_refunded_today = 0.0
    #         report.total_change_today = 0.0
    #         report.daily_revenue = 0.0
    #
    #         if not report.report_date:
    #             continue
    #
    #         # ── Payments received today (customer → company) ─────────────────
    #         payment_domain = [
    #             ('payment_date', '=', report.report_date),
    #             ('state', '=', 'posted'),
    #             ('amount', '>', 0),
    #         ]
    #         if not is_manager:
    #             payment_domain.append(('cashier_id', '=', self.env.uid))
    #
    #         payments = self.env['vacation.payment'].search(payment_domain)
    #         collected = sum(payments.mapped('amount'))
    #
    #         # ── Refunds paid today (company → customer) ───────────────────────
    #         refund_domain = [
    #             ('refund_date', '=', report.report_date),
    #             ('state', 'in', ('confirmed', 'paid')),
    #         ]
    #         if not is_manager:
    #             refund_domain.append(('cashier_id', '=', self.env.uid))
    #
    #         refunds = self.env['vacation.refund'].search(refund_domain)
    #         refunded = sum(refunds.mapped('total_refund_amount'))
    #
    #         # ── Change returned to customers today ──
    #         change_domain = [
    #             ('payment_date', '=', report.report_date),
    #             ('state', '=', 'posted'),
    #             ('change_amount', '>', 0),
    #         ]
    #         if not is_manager:
    #             change_domain.append(('cashier_id', '=', self.env.uid))
    #
    #         change_payments = self.env['vacation.payment'].search(change_domain)
    #         total_change = sum(change_payments.mapped('change_amount'))
    #
    #         report.amount_collected = collected
    #         report.amount_refunded_today = refunded
    #         report.total_change_today = total_change
    #         report.daily_revenue = collected - refunded - total_change

    @api.depends('report_date')  # no need to depend on reservations etc. because not stored
    def _compute_daily_revenue(self):
        is_manager = self.env.user.has_group('vacation_rental.group_vacation_rental_manager')
        for report in self:
            report.amount_collected = 0.0
            report.amount_refunded_today = 0.0
            report.total_change_today = 0.0
            report.daily_revenue = 0.0

            if not report.report_date:
                continue

            # ── Payments (customer → company) ──
            payment_domain = [
                ('payment_date', '=', report.report_date),
                ('state', '=', 'posted'),
                ('amount', '>', 0),
            ]
            if not is_manager:
                payment_domain.append(('cashier_id', '=', self.env.uid))

            payments = self.env['vacation.payment'].search(payment_domain)
            collected = sum(payments.mapped('amount'))

            # ── Refunds (company → customer) ──
            refund_domain = [
                ('refund_date', '=', report.report_date),
                ('state', 'in', ('confirmed', 'paid')),
            ]
            if not is_manager:
                refund_domain.append(('cashier_id', '=', self.env.uid))

            refunds = self.env['vacation.refund'].search(refund_domain)
            refunded = sum(refunds.mapped('total_refund_amount'))

            # ── Change returned ──
            change_domain = [
                ('payment_date', '=', report.report_date),
                ('state', '=', 'posted'),
                ('change_amount', '>', 0),
            ]
            if not is_manager:
                change_domain.append(('cashier_id', '=', self.env.uid))

            change_payments = self.env['vacation.payment'].search(change_domain)
            total_change = sum(change_payments.mapped('change_amount'))

            report.amount_collected = collected
            report.amount_refunded_today = refunded
            report.total_change_today = total_change
            report.daily_revenue = collected - refunded - total_change

    @api.depends('daily_revenue', 'total_expenses')
    def _compute_cash_balance(self):
        for report in self:
            report.cash_balance = report.daily_revenue - report.total_expenses

    @api.depends('cash_balance', 'cash_to_leave')
    def _compute_cash_to_close(self):
        for report in self:
            report.cash_to_close = report.cash_balance - report.cash_to_leave

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_close(self):
        self.write({'state': 'closed'})

    def action_print_report(self):
        return self.env.ref('vacation_rental.action_report_daily_cash').report_action(self)

    def action_print_receipt(self):
        """Print Daily Receipt - Thermal 80mm format."""
        self.ensure_one()

        auto_print = False
        if 'pos.config' in self.env:
            pos_config = self.env['pos.config'].search(
                [('company_id', '=', self.env.company.id)], limit=1
            )
            auto_print = pos_config.iface_print_auto if pos_config else False

        report = self.env.ref('vacation_rental.action_report_daily_receipt')

        if auto_print:
            return {
                'type': 'ir.actions.client',
                'tag': 'vacation_auto_print',
                'params': {
                    'report_name': report.report_name,
                    'record_id': self.id,
                    'do_print': True,
                },
            }
        return report.report_action(self)

    def action_view_reservations(self):
        self.ensure_one()
        return {
            'name': _('Reservations for %s') % self.report_date,
            'type': 'ir.actions.act_window',
            'res_model': 'vacation.reservation',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.reservation_ids.ids)],
            'context': {'default_date_from': self.report_date}
        }

    def get_reservation_user_received(self, reservation_id):
        """
        Return the amount collected by the current user (or all users if manager)
        for a specific reservation on the report date.
        Used in the reservations tab to show user-specific received amount.
        """
        self.ensure_one()
        is_manager = self.env.user.has_group('vacation_rental.group_vacation_rental_manager')

        payment_domain = [
            ('reservation_id', '=', reservation_id),
            ('payment_date', '=', self.report_date),
            ('state', '=', 'posted'),
            ('amount', '>', 0),
        ]
        if not is_manager:
            payment_domain.append(('cashier_id', '=', self.env.uid))

        payments = self.env['vacation.payment'].search(payment_domain)
        return sum(payments.mapped('amount'))


class VacationExpenseLine(models.Model):
    _name = 'vacation.expense.line'
    _description = 'Daily Expense Line'

    daily_report_id = fields.Many2one('vacation.daily.report', string='Daily Report',
                                      required=True, ondelete='cascade')
    description = fields.Char(string='Description', required=True)
    amount = fields.Float(string='Amount', required=True)
    category = fields.Many2one('expense.category', required=True, string='Category')
    notes = fields.Char(string='Notes')

    # NEW FIELDS FOR PROPERTY TRACKING
    booking_type = fields.Selection([
        ('house', 'House'),
        ('camping', 'Camping'),
        ('walk_in', 'Walk-in')
    ], string='Booking Type')

    property_id = fields.Many2one(
        'vacation.house',
        string='Property',
        help='Which property this expense is for'
    )

    property_display = fields.Char(
        string='Property Used',
        compute='_compute_property_display',
    )

    @api.depends('booking_type', 'property_id')
    def _compute_property_display(self):
        for line in self:
            if line.property_id:
                line.property_display = f"[{line.property_id.code}] {line.property_id.name}"
            else:
                line.property_display = "Not Specified"