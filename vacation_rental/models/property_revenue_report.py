from odoo import models, fields, api


class PropertyRevenueReport(models.TransientModel):
    _name = 'vacation.property.revenue.report'
    _description = 'Revenue Report by Property'

    date_from = fields.Date(string='Date From', required=True, default=fields.Date.today)
    date_to = fields.Date(string='Date To', required=True, default=fields.Date.today)
    property_id = fields.Many2one('vacation.house', string='Property', required=True)

    # Currency field for monetary display
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id,
        readonly=True
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
    )
    # Computed fields
    booking_count = fields.Integer(string='Number of Bookings', compute='_compute_revenue_data')
    total_revenue = fields.Float(string='Total Revenue', compute='_compute_revenue_data')
    average_booking_value = fields.Float(string='Average Booking Value', compute='_compute_revenue_data')
    total_duration = fields.Float(string='Total Duration (Days)', compute='_compute_revenue_data',
                                  digits=(16, 1),
                                  help='Sum of all reservation duration multipliers (1 Day = 1.0, 1.5 Days = 1.5, etc.)')
    duration_label = fields.Char(
        string='Duration Summary',
        compute='_compute_revenue_data',
        help='Human-readable total stay duration across all bookings (e.g. "3.5 Days")',
    )

    # Refund computed fields
    refund_count = fields.Integer(string='Number of Refunds', compute='_compute_revenue_data')
    total_refunded = fields.Float(string='Total Refunded', compute='_compute_revenue_data')
    net_revenue = fields.Float(string='Net Revenue (after refunds)', compute='_compute_revenue_data')

    reservation_line_ids = fields.One2many(
        'vacation.property.revenue.line',
        'report_id',
        string='Reservations',
        compute='_compute_reservation_lines'
    )

    refund_line_ids = fields.One2many(
        'vacation.property.refund.line',
        'report_id',
        string='Refunds',
        compute='_compute_refund_lines'
    )

    def _get_reservations(self, report):
        from datetime import datetime, time as dtime

        dt_from = fields.Datetime.to_string(
            datetime.combine(report.date_from, dtime.min)
        )
        dt_to = fields.Datetime.to_string(
            datetime.combine(report.date_to, dtime.max)
        )

        domain = [
            ('date_from', '<=', dt_to),
            ('date_to', '>=', dt_from),
            ('state', 'in', ['reserved', 'deposit_paid', 'paid', 'cancelled'])
        ]

        # Handle different property types
        if report.property_id.property_type == 'house':
            domain.append(('house_id', 'in', [report.property_id.id]))
        elif report.property_id.property_type == 'camping':
            domain.append(('camping_id', 'in', [report.property_id.id]))
        elif report.property_id.property_type == 'walk_in':
            domain.append(('walk_in_id', 'in', [report.property_id.id]))
        else:
            # Fallback for any other type
            domain.append(('booking_type', '=', report.property_id.property_type))

        return self.env['vacation.reservation'].search(domain)

    def _get_refunds(self, reservations, date_from, date_to):
        """
        Helper: get all confirmed/paid refunds for these reservations in date range.
        """
        return self.env['vacation.refund'].search([
            ('reservation_id', 'in', reservations.ids),
            ('state', 'in', ('confirmed', 'paid')),
            ('refund_date', '>=', date_from),
            ('refund_date', '<=', date_to),
        ], order='refund_date')

    @api.depends('property_id', 'date_from', 'date_to')
    def _compute_revenue_data(self):
        for report in self:
            report.booking_count = 0
            report.total_revenue = 0.0
            report.total_duration = 0.0
            report.duration_label = ''
            report.average_booking_value = 0.0
            report.refund_count = 0
            report.total_refunded = 0.0
            report.net_revenue = 0.0

            if not report.property_id:
                continue

            reservations = self._get_reservations(report)
            report.booking_count = len(reservations)
            report.total_duration = sum(reservations.mapped('duration_multiplier'))

            # Build human-readable duration label for the whole report
            td = report.total_duration
            if td == int(td):
                report.duration_label = '%d Day%s' % (int(td), 's' if td != 1 else '')
            else:
                report.duration_label = '%.1f Days' % td

            # Total Revenue = actual payments received (amount_paid)
            report.total_revenue = sum(reservations.mapped('amount_paid'))

            report.average_booking_value = (
                report.total_revenue / report.booking_count
                if report.booking_count > 0 else 0
            )

            refunds = self._get_refunds(reservations, report.date_from, report.date_to)
            report.refund_count = len(refunds)
            report.total_refunded = sum(refunds.mapped('total_refund_amount'))
            report.net_revenue = report.total_revenue - report.total_refunded

    @api.depends('property_id', 'date_from', 'date_to')
    def _compute_reservation_lines(self):
        for report in self:
            report.reservation_line_ids = [(5, 0, 0)]
            if not report.property_id:
                continue

            lines = []
            reservations = self._get_reservations(report)

            for res in reservations:
                lines.append((0, 0, {
                    'reservation_id': res.id,
                    'guest_name': res.guest_name.name if res.guest_name else '',
                    'date_from': res.date_from,
                    'date_to': res.date_to,
                    'duration_label': res.duration_label or '',
                    'total_amount': res.total_amount,
                    'amount_paid': res.amount_paid,
                }))

            if lines:
                report.reservation_line_ids = lines

    @api.depends('property_id', 'date_from', 'date_to')
    def _compute_refund_lines(self):
        """
        Compute refund lines for the report.
        Shows a summary of each refund with 75/25 split information.
        """
        for report in self:
            report.refund_line_ids = [(5, 0, 0)]
            if not report.property_id:
                continue

            reservations = self._get_reservations(report)
            refunds = self._get_refunds(reservations, report.date_from, report.date_to)

            lines = []
            for refund in refunds:
                # Build a summary of what was refunded
                items_summary = []

                # Add information about the refund (75/25 split)
                if refund.refund_amount_to_customer > 0:
                    items_summary.append(
                        'Refund: %.2f (75%% of %.2f paid)' % (
                            refund.refund_amount_to_customer,
                            refund.amount_paid_by_customer
                        )
                    )

                # Also add admin cost kept for information
                if refund.admin_cost_kept > 0:
                    items_summary.append(
                        'Admin fee: %.2f (25%%)' % refund.admin_cost_kept
                    )

                items_summary_text = ', '.join(items_summary) if items_summary else 'Full refund (75/25 split)'

                lines.append((0, 0, {
                    'refund_id': refund.id,
                    'refund_name': refund.name,
                    'reservation_name': refund.reservation_id.name if refund.reservation_id else '',
                    'guest_name': refund.guest_name.name if refund.guest_name else '',
                    'refund_date': refund.refund_date,
                    'reason': refund.reason or 'No reason provided',
                    'total_refund_amount': refund.total_refund_amount,
                    'items_summary': items_summary_text,
                    'state': refund.state,
                    # Additional fields for detailed view
                    'amount_paid_by_customer': refund.amount_paid_by_customer,
                    'refund_percentage': refund.refund_percentage,
                    'admin_percentage': refund.admin_percentage,
                    'admin_cost_kept': refund.admin_cost_kept,
                }))

            if lines:
                report.refund_line_ids = lines

    def action_print_report(self):
        return self.env.ref('vacation_rental.action_report_property_revenue').report_action(self)


class PropertyRevenueReportLine(models.TransientModel):
    _name = 'vacation.property.revenue.line'
    _description = 'Property Revenue Report Line'

    report_id = fields.Many2one('vacation.property.revenue.report', string='Report', ondelete='cascade')
    reservation_id = fields.Many2one('vacation.reservation', string='Reservation')
    guest_name = fields.Char(string='Guest Name')
    date_from = fields.Datetime(string='Check-in')
    date_to = fields.Datetime(string='Check-out')
    duration_label = fields.Char(string='Stay Duration')
    total_amount = fields.Float(string='Total Amount')
    amount_paid = fields.Float(string='Amount Paid')


class PropertyRefundReportLine(models.TransientModel):
    _name = 'vacation.property.refund.line'
    _description = 'Property Refund Report Line'

    report_id = fields.Many2one('vacation.property.revenue.report', string='Report', ondelete='cascade')
    refund_id = fields.Many2one('vacation.refund', string='Refund')
    refund_name = fields.Char(string='Refund #')
    reservation_name = fields.Char(string='Reservation #')
    guest_name = fields.Char(string='Guest Name')
    refund_date = fields.Date(string='Refund Date')
    reason = fields.Char(string='Reason')
    total_refund_amount = fields.Float(string='Refund Amount')
    items_summary = fields.Char(string='Refunded Items')
    state = fields.Char(string='Status')

    # Additional fields for detailed refund information
    amount_paid_by_customer = fields.Float(string='Amount Paid by Customer')
    refund_percentage = fields.Float(string='Refund Percentage')
    admin_percentage = fields.Float(string='Admin Percentage')
    admin_cost_kept = fields.Float(string='Admin Cost Kept')