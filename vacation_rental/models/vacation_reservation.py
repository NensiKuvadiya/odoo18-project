from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
import logging

_logger = logging.getLogger(__name__)

class VacationReservation(models.Model):
    _name = 'vacation.reservation'
    _description = 'Vacation Reservation'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'booking_sort_order asc, date_from desc, id desc'

    name = fields.Char(string='Reservation Number', required=True, copy=False,
                       readonly=True, default=lambda self: _('New'))
    active = fields.Boolean(string='Active', default=True, help="Archive instead of delete")
    booking_sort_order = fields.Integer(
        string='Sort Order',
        compute='_compute_booking_sort_order',
        store=True
    )

    @api.depends('booking_type')
    def _compute_booking_sort_order(self):
        order_map = {
            'house': 1,
            'walk_in': 2,
            'camping': 3,
        }
        for rec in self:
            rec.booking_sort_order = order_map.get(rec.booking_type, 99)

    # Guest Information
    guest_name = fields.Many2one(
        'res.partner',
        string='Guest Name',
        required=True,
        domain=[('is_company', '=', False)],
        tracking=True,
        help='Select guest from customer database'
    )
    phone = fields.Char(string='Phone/Mobile', tracking=True)
    email = fields.Char(string='Email')
    partner_id = fields.Many2one('res.partner', string='Customer', tracking=True)

    # Booking Type
    booking_type = fields.Selection([
        ('house', 'House'),
        ('camping', 'Camping'),
        ('walk_in', 'Walk-in (No Camping)')
    ], string='Booking Type', required=True, default='house', tracking=True)

    # house_id = fields.Many2one(
    #     'vacation.house',
    #     string='Property',
    # )

    # camping_id = fields.Many2one(
    #     'vacation.house',
    #     string='Property',
    #     domain="[('property_type', '=', 'camping')]",
    # )

    # walk_in_id = fields.Many2one(
    #     'vacation.house',
    #     string='Property',
    #     domain="[('property_type', '=', 'walk_in')]",
    # )
    house_id = fields.Many2many(
        'vacation.house',
        'vacation_reservation_house_rel',
        'reservation_id', 'house_id',
        string='Houses',
        domain="[('property_type', '=', 'house')]",
        tracking=True
    )
    camping_id = fields.Many2many(
        'vacation.house',
        'vacation_reservation_camping_rel',
        'reservation_id', 'camping_id',
        string='Camping Spots',
        domain="[('property_type', '=', 'camping')]",
        tracking=True
    )
    walk_in_id = fields.Many2many(
        'vacation.house',
        'vacation_reservation_walkin_rel',
        'reservation_id', 'walk_in_id',
        string='Walk-in Spots',
        domain="[('property_type', '=', 'walk_in')]",
    )
    # Add property_type as a related/computed field for view filtering
    property_type = fields.Selection(
        related='house_id.property_type',
        string='Property Type',
        store=True,
        readonly=True
    )

    # Add display_name for calendar and form views
    display_name = fields.Char(
        string='Display Name',
        compute='_compute_display_name',
        store=True
    )

    # Add this field after walk_in_id
    property_name = fields.Char(
        string='Property Name',
        compute='_compute_property_name',
        store=True
    )
    early_late_type = fields.Selection([
        ('early_checkin', 'Early Check-in'),
        ('late_checkout', 'Late Check-out'),
        ('both', 'Both'),
    ], string='Early/Late Type', tracking=True)

    early_checkin_datetime = fields.Datetime(string='Early Check-in Time', tracking=True)
    late_checkout_datetime = fields.Datetime(string='Late Check-out Time', tracking=True)
    early_checkin_price = fields.Float(string='Early Check-in Price', tracking=True)
    late_checkout_price = fields.Float(string='Late Check-out Price', tracking=True)
    total_late_price = fields.Float(string='Total Late Price', compute='_compute_total_late_price')
    # Add this computed method
    @api.depends('house_id', 'camping_id', 'walk_in_id', 'booking_type')
    def _compute_property_name(self):
        """Get property name based on booking type"""
        for rec in self:
            if rec.booking_type == 'house' and rec.house_id:
                rec.property_name = ', '.join(rec.house_id.mapped('name'))
            elif rec.booking_type == 'camping' and rec.camping_id:
                rec.property_name = ', '.join(rec.camping_id.mapped('name'))
            elif rec.booking_type == 'walk_in' and rec.walk_in_id:
                rec.property_name = ', '.join(rec.walk_in_id.mapped('name'))
            else:
                rec.property_name = ''

    # Add this field in your VacationReservation class
    property_display = fields.Char(
        string='Property',
        compute='_compute_property_display',
        store=True,
        help='Dynamic property display for list view'
    )

    @api.depends('booking_type', 'house_id', 'camping_id', 'walk_in_id')
    def _compute_property_display(self):
        for rec in self:
            if rec.booking_type == 'house':
                names = rec.house_id.mapped('name')
                if len(names) > 2:
                    rec.property_display = f"{', '.join(names[:2])} + {len(names) - 2} more"
                else:
                    rec.property_display = ', '.join(names)
            elif rec.booking_type == 'camping':
                names = rec.camping_id.mapped('name')
                if len(names) > 2:
                    rec.property_display = f"{', '.join(names[:2])} + {len(names) - 2} more"
                else:
                    rec.property_display = ', '.join(names)
            elif rec.booking_type == 'walk_in':
                names = rec.walk_in_id.mapped('name')
                if len(names) > 2:
                    rec.property_display = f"{', '.join(names[:2])} + {len(names) - 2} more"
                else:
                    rec.property_display = ', '.join(names)
            else:
                rec.property_display = ''
    # Dates
    date_reservation = fields.Date(string='Due Date', required=False, tracking=True)
    date_from = fields.Datetime(
        string='Check-in Date',
        required=True,
        tracking=True,
        default=lambda self: self._default_date_from())

    date_to = fields.Datetime(string='Check-out Date', required=True, tracking=True,
                              default=lambda self: self._default_date_to())

    def _default_date_from(self):
        import pytz
        from datetime import datetime, timedelta
        from dateutil.parser import parse as dt_parse

        tz_name = self.env.user.tz or 'America/Paramaribo'
        user_tz = pytz.timezone(tz_name)
        utc = pytz.utc

        # Calendar view ma clicked date context ma hoy to te use karo
        ctx_date = self.env.context.get('default_date_from')
        if ctx_date:
            try:
                local_dt = dt_parse(str(ctx_date))
                if local_dt.hour == 0 and local_dt.minute == 0:
                    local_dt = local_dt.replace(hour=18, minute=0, second=0, microsecond=0)
                if local_dt.tzinfo is None:
                    local_dt = user_tz.localize(local_dt)
                return local_dt.astimezone(utc).replace(tzinfo=None)
            except Exception:
                pass  # fallback to today logic below

        # Default: today/tomorrow 18:00
        now_utc = datetime.utcnow().replace(tzinfo=utc)
        now_local = now_utc.astimezone(user_tz)

        if now_local.hour >= 18:
            checkin_local = (now_local + timedelta(days=1)).replace(
                hour=18, minute=0, second=0, microsecond=0
            )
        else:
            checkin_local = now_local.replace(
                hour=18, minute=0, second=0, microsecond=0
            )

        return checkin_local.astimezone(utc).replace(tzinfo=None)

    def _default_date_to(self):
        import pytz
        from datetime import timedelta

        tz_name = self.env.user.tz or 'America/Paramaribo'
        user_tz = pytz.timezone(tz_name)
        utc = pytz.utc

        # Get the default check-in first
        checkin_utc = utc.localize(self._default_date_from())
        checkin_local = checkin_utc.astimezone(user_tz)

        # Default uses House rules (next day 16:00)
        checkout_local = (checkin_local + timedelta(days=1)).replace(
            hour=16, minute=0, second=0, microsecond=0
        )

        return checkout_local.astimezone(utc).replace(tzinfo=None)

    @api.onchange('booking_type')
    def _onchange_booking_type_set_walkin(self):
        """
        HOUSE   → check-in 18:00, check-out next day 16:00
        CAMPING → check-in same as house (18:00), check-out next day 16:00
        WALK-IN → set Walk-in partner + same as camping
        """
        import pytz
        from datetime import datetime, timedelta

        tz_name = self.env.user.tz or 'America/Paramaribo'
        user_tz = pytz.timezone(tz_name)
        utc = pytz.utc

        # Get the current date from date_from if it exists
        clicked_date = None
        if self.date_from:
            try:
                date_from_local = utc.localize(self.date_from).astimezone(user_tz)
                clicked_date = date_from_local.date()
            except:
                pass

        if self.booking_type == 'walk_in':
            self._set_walkin_partner()

        if self.booking_type == 'house':
            # For house: use clicked date if available, otherwise use current time
            if clicked_date:
                # Use the existing date_from's date
                checkin_local = user_tz.localize(
                    datetime.combine(clicked_date, datetime.min.time()).replace(hour=18, minute=0, second=0))
                checkout_local = user_tz.localize(
                    datetime.combine(clicked_date + timedelta(days=1), datetime.min.time()).replace(hour=16, minute=0,
                                                                                                    second=0))
            else:
                # No existing date, use current time
                now_utc = datetime.utcnow().replace(tzinfo=utc)
                now_local = now_utc.astimezone(user_tz)
                if now_local.hour >= 18:
                    checkin_local = (now_local + timedelta(days=1)).replace(hour=18, minute=0, second=0)
                else:
                    checkin_local = now_local.replace(hour=18, minute=0, second=0)
                checkout_local = (checkin_local + timedelta(days=1)).replace(hour=16, minute=0, second=0)

            self.date_from = checkin_local.astimezone(utc).replace(tzinfo=None)
            self.date_to = checkout_local.astimezone(utc).replace(tzinfo=None)

        elif self.booking_type in ('camping', 'walk_in'):
            if clicked_date:
                checkin_local = user_tz.localize(
                    datetime.combine(clicked_date, datetime.min.time()).replace(
                        hour=8, minute=0, second=0))
                checkout_local = user_tz.localize(
                    datetime.combine(clicked_date, datetime.min.time()).replace(
                        hour=18, minute=0, second=0))
            else:
                now_utc = datetime.utcnow().replace(tzinfo=utc)
                now_local = now_utc.astimezone(user_tz)
                checkin_local = now_local.replace(hour=8, minute=0, second=0, microsecond=0)
                checkout_local = now_local.replace(hour=18, minute=0, second=0, microsecond=0)

            self.date_from = checkin_local.astimezone(utc).replace(tzinfo=None)
            self.date_to = checkout_local.astimezone(utc).replace(tzinfo=None)

    @api.onchange('date_from')
    def _onchange_date_from_set_checkout(self):
        """
        HOUSE   → check-out always next day 16:00
        CAMPING/WALK-IN → check-out next day 18:00 (always, regardless of check-in time)
        """
        if not self.date_from:
            return

        import pytz
        from datetime import timedelta

        tz_name = self.env.user.tz or 'America/Paramaribo'
        user_tz = pytz.timezone(tz_name)
        utc = pytz.utc

        date_from_local = utc.localize(self.date_from).astimezone(user_tz)

        if self.booking_type == 'house':
            # House: checkout next day at 16:00
            checkout_local = (date_from_local + timedelta(days=1)).replace(
                hour=16, minute=0, second=0, microsecond=0
            )
            self.date_to = checkout_local.astimezone(utc).replace(tzinfo=None)

        elif self.booking_type in ('camping', 'walk_in'):
            # Camping/Walk-in: checkout always NEXT DAY 18:00
            checkout_local = date_from_local.replace(
                hour=18, minute=0, second=0, microsecond=0
            )
            self.date_to = checkout_local.astimezone(utc).replace(tzinfo=None)

    # Auto-computed from check-in / check-out datetime
    duration_type = fields.Selection([
        ('half_day', 'Half Day'),
        ('full_day', 'Full Day'),
        ('nights',   'Nights'),
    ], string='Duration Type', compute='_compute_duration', store=True, readonly=True)

    duration_label = fields.Char(
        string='Stay Duration',
        compute='_compute_duration',
        store=True,
        help='Stay duration: "Half Day", "Full Day", "2 Nights", etc.'
    )

    duration_multiplier = fields.Float(
        string='Duration Multiplier',
        compute='_compute_duration',
        store=True,
        digits=(16, 2),
        help='0.5 = Half Day | 1.0 = Full Day | N = N Nights'
    )

    nights = fields.Integer(string='Number of Nights', compute='_compute_duration', store=True)

    # Guests
    adults = fields.Integer(string='Adults', default=0, tracking=True)
    children = fields.Integer(string='Children (2-11 yr)', default=0, tracking=True)
    total_guests = fields.Integer(string='Total Guests', compute='_compute_total_guests', store=True)
    total_person = fields.Char(
        string='Total Person',
        compute='_compute_total_person',
        store=True,
        help='Shows total guests vs property capacity (e.g., "11 / 8 persons")'
    )
    # Additional Services
    parking_car = fields.Integer(string='Car Parking', default=0, tracking=True)
    parking_bus = fields.Integer(string='Bus Parking', default=0, tracking=True)
    rental_table = fields.Integer(string='Table Rental', default=0, tracking=True)
    rental_chairs = fields.Integer(string='Chair Rental', default=0, tracking=True)
    rental_bbq_small = fields.Integer(string='BBQ Set Small', default=0, tracking=True)
    rental_bbq_large = fields.Integer(string='BBQ Set Large', default=0, tracking=True)
    other_services = fields.Float(string='Other Services at Counter', tracking=True)

    # Pricing
    line_ids = fields.One2many('vacation.reservation.line', 'reservation_id',
                               string='Reservation Lines')

    house_price = fields.Float(string='House/Camping Base Price', compute='_compute_prices', store=True)
    adult_price = fields.Float(string='Adults Price', compute='_compute_prices', store=True)
    children_price = fields.Float(string='Children Price', compute='_compute_prices', store=True)
    services_price = fields.Float(string='Services Price', compute='_compute_prices', store=True)

    subtotal = fields.Float(string='Subtotal', compute='_compute_total', store=True)
    total_amount = fields.Float(string='Total Amount', compute='_compute_total', store=True)

    # Payment & Accounting
    state = fields.Selection([
        ('draft', 'Draft'),
        ('reserved', 'Reserved (Not Paid)'),
        ('deposit_paid', 'Deposit Paid'),
        ('paid', 'Fully Paid'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', required=True, tracking=True)

    payment_state = fields.Selection([
        ('not_paid', 'Not Paid'),
        ('partial', 'Partially Paid'),
        ('paid', 'Paid'),
        ('overpaid', 'Overpaid'),
    ], string='Payment Status', compute='_compute_payment_state', store=True)

    deposit_amount = fields.Float(string='Deposit Amount')
    amount_paid = fields.Float(string='Amount Paid', compute='_compute_amounts', store=True)
    amount_residual = fields.Float(string='Amount Due', compute='_compute_amounts', store=True)
    amount_refunded = fields.Float(string='Total Refunded', compute='_compute_amounts', store=True)
    user_received_amount = fields.Float(
        string='Received (You)',
        compute='_compute_user_received_amount',
        help='Amount received by the logged-in user for this reservation on the daily report date.'
    )

    def _compute_user_received_amount(self):
        """
        Compute the amount received for this reservation, filtered by current user & report date.

        Context keys used:
          - daily_report_date  (date)  : the date of the daily report being viewed.
                                         If absent, uses today.

        Logic:
          - Admin / Manager → sum of ALL posted payments for this reservation on the date.
          - Regular User    → sum of only the payments where cashier_id = env.uid on the date.

        This makes the "Received" column in the daily report reservations tab
        show each user only their own collected portion.
        """
        is_manager = self.env.user.has_group('vacation_rental.group_vacation_rental_manager')
        report_date = self.env.context.get('daily_report_date') or fields.Date.today()

        for rec in self:
            payments = rec.payment_ids.filtered(
                lambda p: p.state == 'posted'
                          and p.amount > 0
                          and p.payment_date == report_date
            )
            if not is_manager:
                payments = payments.filtered(lambda p: p.cashier_id.id == self.env.uid)
            rec.user_received_amount = sum(payments.mapped('amount'))
    # Payment tracking
    payment_ids = fields.One2many('vacation.payment', 'reservation_id', string='Payments')
    payment_count = fields.Integer(string='Payment Count', compute='_compute_payment_count', store=True)

    # Refund tracking
    refund_ids = fields.One2many('vacation.refund', 'reservation_id', string='Refunds')
    refund_count = fields.Integer(string='Refund Count', compute='_compute_refund_count', store=True)
    refund_payment_count = fields.Integer(
        string='Refund Payments',
        compute='_compute_refund_payment_count',
        store=False
    )

    # Total change returned to customers across all posted payments
    total_change_given = fields.Float(
        string='Total Change Given',
        compute='_compute_total_change_given',
        store=True,
        help='Sum of change returned to customer across all posted payments',
    )
    net_amount_after_refund = fields.Float(
        string='Net Amount After Refund',
        compute='_compute_net_amount_after_refund',
        store=True,
        help='Customer Paid Amount - Refund Amount (Shows how much admin has after refunds)'
    )

    @api.depends('amount_paid', 'amount_refunded')
    def _compute_net_amount_after_refund(self):
        """
        Calculate net amount after refunds:
        Net Amount = Amount Paid by Customer - Amount Refunded to Customer

        This shows how much money the admin/company has after processing refunds.
        """
        for rec in self:
            rec.net_amount_after_refund = rec.amount_paid - rec.amount_refunded

    # Additional Info
    notes = fields.Text(string='Notes')
    color = fields.Integer(string='Color Index')
    company_id = fields.Many2one('res.company', string='Company',
                                 default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', string='Currency',
                                  compute='_compute_currency', store=True)
    # In vacation_reservation.py, replace these fields:
    available_house_ids = fields.Many2many(
        'vacation.house',
        compute='_compute_available_properties',
        store=False,
        string='Available Houses'
    )
    available_camping_ids = fields.Many2many(
        'vacation.house',  # Changed from 'vacation.camping' to 'vacation.house'
        compute='_compute_available_properties',
        store=False,
        string='Available Camping Spots'
    )

    @api.depends('date_from', 'date_to')
    def _compute_available_properties(self):
        """Compute available properties based on date range"""
        for rec in self:
            if not rec.date_from or not rec.date_to:
                # If no dates, show all active properties
                rec.available_house_ids = self.env['vacation.house'].search([
                    ('property_type', '=', 'house'),
                    ('active', '=', True)
                ])
                rec.available_camping_ids = self.env['vacation.house'].search([
                    ('property_type', '=', 'camping'),
                    ('active', '=', True)
                ])
                continue

            # Find occupied house IDs
            occupied_house_ids = self.search([
                ('id', '!=', rec.id or 0),
                ('state', 'not in', ['cancelled', 'draft']),
                ('date_from', '<', rec.date_to),
                ('date_to', '>', rec.date_from),
                ('booking_type', '=', 'house'),
            ]).mapped('house_id').ids

            # Find occupied camping IDs
            occupied_camping_ids = self.search([
                ('id', '!=', rec.id or 0),
                ('state', 'not in', ['cancelled', 'draft']),
                ('date_from', '<', rec.date_to),
                ('date_to', '>', rec.date_from),
                ('booking_type', '=', 'camping'),
            ]).mapped('camping_id').ids

            # Available houses (not occupied)
            rec.available_house_ids = self.env['vacation.house'].search([
                ('property_type', '=', 'house'),
                ('active', '=', True),
                ('id', 'not in', occupied_house_ids)
            ])

            # Available camping spots (not occupied)
            rec.available_camping_ids = self.env['vacation.house'].search([
                ('property_type', '=', 'camping'),
                ('active', '=', True),
                ('id', 'not in', occupied_camping_ids)
            ])
    @api.depends('name', 'booking_type', 'house_id', 'camping_id', 'walk_in_id', 'guest_name')
    def _compute_display_name(self):
        """Compute display name for calendar and tree views.
        Only shows the property that matches the CURRENT booking_type.
        This prevents stale property names showing after a booking type change.
        """
        for rec in self:
            property_names = []
            if rec.booking_type == 'house' and rec.house_id:
                property_names.extend(rec.house_id.mapped('name'))
            elif rec.booking_type == 'camping' and rec.camping_id:
                property_names.extend(rec.camping_id.mapped('name'))
            elif rec.booking_type == 'walk_in' and rec.walk_in_id:
                property_names.extend(rec.walk_in_id.mapped('name'))

            if property_names:
                rec.display_name = f"{rec.name} - {', '.join(property_names)}"
            else:
                rec.display_name = rec.name or 'New Reservation'

    @api.model
    def default_get(self, fields_list):
        """Override default_get to properly handle many2many fields for house/camping/walk_in."""
        # Strip raw Many2many defaults from context BEFORE calling super(),
        # because super() crashes if it sees a plain integer for an M2M field.
        ctx = dict(self.env.context)
        raw_house = ctx.pop('default_house_id', None)
        raw_camping = ctx.pop('default_camping_id', None)
        raw_walk_in = ctx.pop('default_walk_in_id', None)

        res = super(VacationReservation, self.with_context(ctx)).default_get(fields_list)

        # Helper: convert any shape (int, str, list, ORM commands) to a list of int IDs
        def _to_ids(value):
            if not value:
                return []
            if isinstance(value, (int, str)):
                return [int(value)]
            if isinstance(value, (list, tuple)):
                if value and isinstance(value[0], (list, tuple)):
                    # Already ORM command format e.g. [(6, 0, [1, 2])]
                    return value[0][2] if len(value[0]) > 2 else []
                return [int(v) for v in value]
            return []

        # Handle house_id (Many2many)
        if raw_house and 'house_id' in fields_list:
            ids = _to_ids(raw_house)
            if ids:
                res['house_id'] = [(6, 0, ids)]

        # Handle camping_id (Many2many)
        if raw_camping and 'camping_id' in fields_list:
            ids = _to_ids(raw_camping)
            if ids:
                res['camping_id'] = [(6, 0, ids)]

        # Handle walk_in_id (Many2many)
        if raw_walk_in and 'walk_in_id' in fields_list:
            ids = _to_ids(raw_walk_in)
            if ids:
                res['walk_in_id'] = [(6, 0, ids)]

        # Handle booking_type from context
        if self.env.context.get('default_booking_type') and 'booking_type' in fields_list:
            res['booking_type'] = self.env.context['default_booking_type']

        # Handle walk-in partner if needed
        if res.get('booking_type') == 'walk_in' and not res.get('guest_name'):
            walkin_partner = self._get_or_create_walkin_partner()
            res['guest_name'] = walkin_partner.id
            res['partner_id'] = walkin_partner.id

        # Handle clicked date from calendar (keep existing logic)
        ctx_date_from = self.env.context.get('default_date_from') or self.env.context.get('clicked_date')
        ctx_booking_type = self.env.context.get('default_booking_type') or 'house'

        if ctx_date_from and 'date_from' in fields_list:
            import pytz
            from datetime import datetime, timedelta

            tz_name = self.env.user.tz or 'America/Paramaribo'
            user_tz = pytz.timezone(tz_name)
            utc = pytz.utc

            try:
                date_str = str(ctx_date_from).split(' ')[0]
                local_date = datetime.strptime(date_str, '%Y-%m-%d')

                if ctx_booking_type in ['camping', 'walk_in']:
                    checkin_local = user_tz.localize(local_date.replace(hour=8, minute=0, second=0))
                    checkout_local = user_tz.localize(local_date.replace(hour=18, minute=0, second=0))
                else:
                    checkin_local = user_tz.localize(local_date.replace(hour=18, minute=0, second=0))
                    checkout_local = user_tz.localize(
                        (local_date + timedelta(days=1)).replace(hour=16, minute=0, second=0)
                    )

                res['date_from'] = checkin_local.astimezone(utc).replace(tzinfo=None)
                res['date_to'] = checkout_local.astimezone(utc).replace(tzinfo=None)
                if 'booking_type' in fields_list:
                    res['booking_type'] = ctx_booking_type
            except Exception as e:
                _logger.warning(f"Error in default_get date handling: {e}")
        else:
            if 'date_from' in fields_list and not res.get('date_from'):
                res['date_from'] = self._default_date_from()
            if 'date_to' in fields_list and not res.get('date_to'):
                res['date_to'] = self._default_date_to()

        return res

    # ========================================
    # WALK-IN HELPER METHODS
    # ========================================
    def _get_or_create_walkin_partner(self):
        """Find or create Walk-in partner - Helper method"""
        walkin_partner = self.env['res.partner'].search(
            [('name', '=', 'Walk-in')], limit=1
        )

        if not walkin_partner:
            walkin_partner = self.env['res.partner'].create({
                'name': 'Walk-in',
                'customer_rank': 1,
                'is_company': False,
            })

        return walkin_partner

    def _set_walkin_partner(self):
        """Set Walk-in partner to current record - For onchange"""
        walkin_partner = self._get_or_create_walkin_partner()
        self.guest_name = walkin_partner
        self.partner_id = walkin_partner
        self.booking_type = 'walk_in'

    # ========================================
    # CREATE & WRITE OVERRIDES
    # ========================================
    @api.model
    def create(self, vals):
        if vals.get('name', _('New')) == _('New'):
            vals['name'] = self.env['ir.sequence'].next_by_code('vacation.reservation') or _('New')

        house_ids = vals.pop('house_id', None)
        camping_ids = vals.pop('camping_id', None)
        walk_in_ids = vals.pop('walk_in_id', None)

        if vals.get('booking_type') == 'walk_in' and not vals.get('guest_name'):
            temp_rec = self.env['vacation.reservation'].new({})
            walkin_partner = temp_rec._get_or_create_walkin_partner()
            vals['guest_name'] = walkin_partner.id
            vals['partner_id'] = walkin_partner.id

        record = super(VacationReservation, self).create(vals)

        m2m_vals = {}
        if house_ids:
            m2m_vals['house_id'] = house_ids
        if camping_ids:
            m2m_vals['camping_id'] = camping_ids
        if walk_in_ids:
            m2m_vals['walk_in_id'] = walk_in_ids

        if m2m_vals:
            record.write(m2m_vals)

        return record

    def write(self, vals):
        """Auto-set Walk-in partner when booking type changes to Walk-in.
        Also clears stale property fields so dashboard shows correct availability.
        """
        for rec in self:
            # Only handle booking_type change to walk_in
            if vals.get('booking_type') == 'walk_in' and not vals.get('guest_name'):
                walkin_partner = rec._get_or_create_walkin_partner()
                vals['guest_name'] = walkin_partner.id
                vals['partner_id'] = walkin_partner.id

        # --- FIX: Clear old property fields when booking_type changes ---
        new_type = vals.get('booking_type')
        if new_type:
            if new_type == 'house':
                # Switching TO house: clear camping and walk_in links
                if 'camping_id' not in vals:
                    vals['camping_id'] = [(5, 0, 0)]
                if 'walk_in_id' not in vals:
                    vals['walk_in_id'] = [(5, 0, 0)]
            elif new_type == 'camping':
                # Switching TO camping: clear house and walk_in links
                if 'house_id' not in vals:
                    vals['house_id'] = [(5, 0, 0)]
                if 'walk_in_id' not in vals:
                    vals['walk_in_id'] = [(5, 0, 0)]
            elif new_type == 'walk_in':
                # Switching TO walk_in: clear house and camping links
                if 'house_id' not in vals:
                    vals['house_id'] = [(5, 0, 0)]
                if 'camping_id' not in vals:
                    vals['camping_id'] = [(5, 0, 0)]

        return super(VacationReservation, self).write(vals)

    #
    # @api.onchange('date_from')
    # def _onchange_date_from_set_checkout(self):
    #     """
    #     When check-in date changes, auto-set checkout to 18:00 of the same day
    #     (in user timezone, properly converted to UTC for storage).
    #
    #     ROOT CAUSE FIX for 23:30 bug:
    #       date_from is stored in UTC. When we do date_from.replace(hour=18),
    #       we set 18:00 UTC — but user in IST (UTC+5:30) sees 23:30.
    #       Fix: convert date_from to user tz, set 18:00 there, convert back to UTC.
    #     """
    #     if self.date_from:
    #         import pytz
    #         tz_name = self.env.user.tz or 'UTC'
    #         user_tz = pytz.timezone(tz_name)
    #
    #         # date_from is naive UTC — make it timezone-aware UTC first
    #         utc = pytz.utc
    #         date_from_utc = utc.localize(self.date_from)
    #
    #         # Convert to user local time
    #         date_from_local = date_from_utc.astimezone(user_tz)
    #
    #         # Set 18:00 in user local time (same calendar day as check-in)
    #         checkout_local = date_from_local.replace(hour=18, minute=0, second=0, microsecond=0)
    #
    #         # Convert back to UTC (naive) for storage
    #         checkout_utc = checkout_local.astimezone(utc).replace(tzinfo=None)
    #
    #         # Only auto-set if date_to is empty or same local day as check-in
    #         if not self.date_to:
    #             self.date_to = checkout_utc
    #         else:
    #             # Convert existing date_to to local to compare calendar day
    #             date_to_utc = utc.localize(self.date_to)
    #             date_to_local = date_to_utc.astimezone(user_tz)
    #             if date_to_local.date() == date_from_local.date():
    #                 self.date_to = checkout_utc

    @api.onchange('house_id', 'camping_id')
    def _onchange_property_set_walkin_client(self):
        """Auto-set Walk-in partner when Walk-in property is selected in UI"""
        # Since these are now many2many fields, we need to check if any selected property is walk_in
        all_properties = self.house_id + self.camping_id + self.walk_in_id

        # Check if any selected property is walk_in type
        is_walk_in = any(prop.property_type == 'walk_in' for prop in all_properties)

        if is_walk_in:
            self._set_walkin_partner()

    def action_print_invoice(self):
        return self.env.ref(
            'vacation_rental.action_report_reservation_invoice'
        ).report_action(self)

    @api.onchange('guest_name')
    def _onchange_guest_id(self):
        if self.guest_name:
            # Mobile first, fall back to phone
            self.phone = self.guest_name.mobile or self.guest_name.phone or ''
            self.email = self.guest_name.email or ''

    @api.depends('date_from', 'date_to', 'booking_type')
    def _compute_duration(self):
        """
        Slot-based duration logic with booking type specific rules.

        HOUSE:
          - Standard: 18:00 → 16:00 = 1.0x
          - Only whole number multipliers (1x, 2x, 3x...)
          - Late check-in/out handled by existing boundary logic

        CAMPING:
          - Standard: 08:00 → 18:00 = 1.0x
          - Special: 18:00 → 18:00 = 1.5x
          - All other combinations use slot counting

        WALK-IN:
          - Same as camping for fee calculation
        """
        import pytz
        import math
        from datetime import timedelta

        def _is_house_boundary(dt_local):
            """House only considers 18:00 as check-in boundary"""
            return dt_local.hour == 18

        def _is_camp_boundary(dt_local):
            """Camp considers both 8 and 18 as boundaries"""
            return dt_local.hour == 8 or dt_local.hour == 18

        def _snap(dt_local):
            """Zero out minute/second/microsecond, keep hour and date"""
            return dt_local.replace(minute=0, second=0, microsecond=0)

        def _count_boundary_slots(dt_from, dt_to, booking_type):
            """
            Walk slots from check-in to check-out for boundary cases.
            """
            f = _snap(dt_from)
            t = _snap(dt_to)

            # Special camp case: 18:00 to 18:00 = 1.5x
            if (booking_type == 'camping' and
                    f.hour == 18 and t.hour == 18 and
                    (t - f).days == 1):
                return 1.5  # Special case for camp

            cur = f
            slots = 0

            # Determine slot duration based on booking type
            if booking_type == 'house':
                # House uses 18:00 to 16:00 as a full day
                # But for slot counting, we'll use 18:00 to 18:00 slots
                slot_hours = 24  # House slots are 24 hours
                while cur < t:
                    slots += 1
                    cur += timedelta(hours=slot_hours)
                    if slots > 30:  # Safety break
                        break
            else:
                # Camp uses 12-hour slots (8-18 and 18-8)
                for _ in range(60):
                    cur_hour = cur.hour

                    if cur_hour == 8:
                        slot_end = cur.replace(hour=18)
                    else:
                        slot_end = (cur + timedelta(days=1)).replace(
                            hour=8, minute=0, second=0, microsecond=0
                        )

                    if t <= cur:
                        break

                    slots += 1

                    if t <= slot_end:
                        break

                    cur = slot_end

            return max(slots, 1)

        for rec in self:
            if not rec.date_from or not rec.date_to:
                rec.nights = 0
                rec.duration_type = 'full_day'
                rec.duration_label = '1 Day'
                rec.duration_multiplier = 1.0
                continue

            tz_name = (
                    rec.env.user.tz
                    or rec.company_id.partner_id.tz
                    or rec.env.company.partner_id.tz
                    or 'America/Paramaribo'
            )
            user_tz = pytz.timezone(tz_name)
            utc = pytz.utc

            dt_from = utc.localize(rec.date_from).astimezone(user_tz)
            dt_to = utc.localize(rec.date_to).astimezone(user_tz)

            multiplier = 1.0

            if rec.booking_type == 'house':
                # HOUSE LOGIC
                # Check if times are on house boundaries (18:00)
                if _is_house_boundary(dt_from) and dt_to.hour == 16:
                    # Standard house: 18:00 → 16:00
                    # Calculate days difference
                    days_diff = (dt_to.date() - dt_from.date()).days
                    if days_diff == 1:
                        multiplier = 1.0
                    else:
                        # For longer stays, each additional 24h adds 1.0
                        multiplier = float(days_diff)
                else:
                    # Non-standard times (late check-in/out)
                    # Use hour difference, but ensure whole number multipliers
                    from_snapped = _snap(dt_from)
                    to_snapped = _snap(dt_to)

                    # Adjust for 16:00 check-out
                    if to_snapped.hour != 16:
                        # If check-out is not 16:00, round up to next day
                        if to_snapped.hour > 16:
                            to_snapped += timedelta(days=1)
                        to_snapped = to_snapped.replace(hour=16)

                    total_hours = (to_snapped - from_snapped).total_seconds() / 3600.0
                    total_hours = max(total_hours, 1)

                    # House uses whole number multipliers only
                    days = math.ceil(total_hours / 24)
                    multiplier = float(days)  # 1.0, 2.0, 3.0, etc.

            elif rec.booking_type in ['camping', 'walk_in']:
                # CAMPING/WALK-IN LOGIC
                # Check if times are on camp boundaries
                if _is_camp_boundary(dt_from) and _is_camp_boundary(dt_to):
                    # Boundary case: use slot counting
                    num_slots = _count_boundary_slots(dt_from, dt_to, rec.booking_type)
                    if isinstance(num_slots, float):  # Special 1.5 case
                        multiplier = num_slots
                    else:
                        multiplier = 1.0 + (num_slots - 1) * 0.5
                else:
                    # Non-boundary: use hour difference
                    from_snapped = _snap(dt_from)
                    to_snapped = _snap(dt_to)
                    total_hours = (to_snapped - from_snapped).total_seconds() / 3600.0
                    total_hours = max(total_hours, 1)

                    num_slots = math.ceil(total_hours / 12)
                    multiplier = 1.0 + (num_slots - 1) * 0.5

            # Calendar day difference
            day_diff = (dt_to.date() - dt_from.date()).days
            rec.nights = day_diff

            # Set duration type and label
            if multiplier == 1.0:
                rec.duration_type = 'full_day'
            else:
                rec.duration_type = 'nights'

            if multiplier == int(multiplier):
                rec.duration_label = '%d Day%s' % (
                    int(multiplier), 's' if multiplier > 1 else ''
                )
            else:
                rec.duration_label = '%.1f Days' % multiplier

            rec.duration_multiplier = multiplier

    # @api.depends('adults', 'children')
    # def _compute_total_guests(self):
    #     for rec in self:
    #         rec.total_guests = rec.adults + rec.children

    @api.depends('adults', 'children', 'house_id', 'booking_type')
    def _compute_total_guests(self):
        """
        Requirement 1:
        - House booking: total_guests = adults + children + sum of all house capacities
        - Camping / Walk-in: total_guests = adults + children (no capacity added)
        """
        for rec in self:
            guests = (rec.adults or 0) + (rec.children or 0)
            if rec.booking_type == 'house' and rec.house_id:
                total_capacity = sum(rec.house_id.mapped('capacity'))
                rec.total_guests = guests + total_capacity
            else:
                rec.total_guests = guests

    @api.depends('adults', 'children', 'house_id', 'camping_id', 'walk_in_id', 'booking_type')
    def _compute_total_person(self):
        """
        Shows: "Total Guests / Capacity persons"
        For house: includes total capacity from all houses.
        """
        for rec in self:
            total_guests = rec.total_guests
            total_capacity = 0

            if rec.booking_type == 'house' and rec.house_id:
                total_capacity = sum(rec.house_id.mapped('capacity'))
            elif rec.booking_type == 'camping' and rec.camping_id:
                total_capacity = sum(rec.camping_id.mapped('capacity'))
            elif rec.booking_type == 'walk_in' and rec.walk_in_id:
                total_capacity = sum(rec.walk_in_id.mapped('capacity'))

            if total_capacity > 0:
                rec.total_person = f"{total_guests} / {total_capacity} Persons"
            else:
                rec.total_person = f"{total_guests} Persons"

    @api.depends(
        'house_id', 'camping_id', 'walk_in_id', 'adults', 'children',
        'duration_multiplier',
        'parking_car', 'parking_bus',
        'rental_table', 'rental_chairs',
        'rental_bbq_small', 'rental_bbq_large',
        'booking_type', 'other_services'
    )
    def _compute_prices(self):
        for rec in self:
            # ── Use duration_multiplier (0.5 half-day / 1.0 full-day / N nights) ──
            multiplier = rec.duration_multiplier if rec.duration_multiplier > 0 else 1.0

            adult_rate = 0
            child_rate = 0
            property_price = 0
            property_id = None

            # -------------------------------------------------
            # Property price based on booking type
            # -------------------------------------------------

            # Sum prices from all selected properties based on booking type
            if rec.booking_type == 'house':
                for house in rec.house_id:
                    property_price += house.price * multiplier
            elif rec.booking_type == 'camping':
                for camping in rec.camping_id:
                    property_price += camping.price * multiplier
            elif rec.booking_type == 'walk_in':
                for walk_in in rec.walk_in_id:
                    property_price += walk_in.price * multiplier

            # -------------------------------------------------
            # Adult / Child pricing - Requirement 2: GLOBAL price (same for all properties)
            # -------------------------------------------------
            property_type_map = {
                'house': 'home',
                'camping': 'camp',
                'walk_in': 'camp'
            }

            selected_property_type = property_type_map.get(rec.booking_type)

            # Adult pricing
            adult_master = self.env['vacation.pricing.master'].search([
                ('price_type', '=', 'adult'),
                ('Property_type', '=', selected_property_type),
                ('active', '=', True),
            ], limit=1)

            # Child pricing
            child_master = self.env['vacation.pricing.master'].search([
                ('price_type', '=', 'child'),
                ('Property_type', '=', selected_property_type),
                ('active', '=', True),
            ], limit=1)

            adult_rate = adult_master.price if adult_master else 0
            child_rate = child_master.price if child_master else 0

            rec.adult_price = rec.adults * adult_rate * multiplier
            rec.children_price = rec.children * child_rate * multiplier
            rec.house_price = property_price

            # -------------------------------------------------
            # SERVICES (Parking) – vacation.services.master
            # -------------------------------------------------
            service_masters = self.env['vacation.services.master'].search([('active', '=', True)])
            service_prices = {s.service_type: s.price for s in service_masters}

            parking_price = (
                    rec.parking_car * service_prices.get('parking_car', 0) +
                    rec.parking_bus * service_prices.get('parking_bus', 0)
            )

            # -------------------------------------------------
            # RENTALS – vacation.rental.price
            # -------------------------------------------------
            rental_masters = self.env['vacation.rental.price'].search([('active', '=', True)])
            rental_prices = {r.rental_type: r.price for r in rental_masters}

            rental_price = (
                    rec.rental_table * rental_prices.get('rental_table', 0) +
                    rec.rental_chairs * rental_prices.get('rental_chairs', 0) +
                    rec.rental_bbq_small * rental_prices.get('rental_bbq_small', 0) +
                    rec.rental_bbq_large * rental_prices.get('rental_bbq_large', 0)
            )

            # -------------------------------------------------
            # TOTAL SERVICES PRICE
            # -------------------------------------------------
            rec.services_price = parking_price + rental_price + rec.other_services

    @api.depends('early_checkin_price', 'late_checkout_price')
    def _compute_total_late_price(self):
        for rec in self:
            rec.total_late_price = rec.early_checkin_price + rec.late_checkout_price

    @api.constrains('early_checkin_datetime', 'date_from', 'late_checkout_datetime', 'date_to')
    def _check_early_late_datetimes(self):
        import pytz

        for rec in self:
            tz_name = (
                    rec.env.user.tz
                    or rec.company_id.partner_id.tz
                    or rec.env.company.partner_id.tz
                    or 'Asia/Kolkata'
            )
            user_tz = pytz.timezone(tz_name)
            utc = pytz.utc

            if rec.early_checkin_datetime and rec.date_from:
                # Convert both to user timezone for correct comparison
                early_local = utc.localize(rec.early_checkin_datetime).astimezone(user_tz)
                checkin_local = utc.localize(rec.date_from).astimezone(user_tz)

                if early_local >= checkin_local:
                    raise ValidationError(_(
                        'Early Check-in Time must be BEFORE the Check-in Date/Time!\n\n'
                        'Check-in      : %s\n'
                        'Early Check-in: %s'
                    ) % ( checkin_local.strftime('%d-%b-%Y %H:%M'),
                          early_local.strftime('%d-%b-%Y %H:%M'), ))

            if rec.late_checkout_datetime and rec.date_to:
                # Convert both to user timezone for correct comparison
                late_local = utc.localize(rec.late_checkout_datetime).astimezone(user_tz)
                checkout_local = utc.localize(rec.date_to).astimezone(user_tz)

                if late_local <= checkout_local:
                    raise ValidationError(_(
                        'Late Check-out Time must be AFTER the Check-out Date/Time!\n\n'
                        'Check-out      : %s\n'
                        'Late Check-out : %s'
                    ) % ( checkout_local.strftime('%d-%b-%Y %H:%M'),
                          late_local.strftime('%d-%b-%Y %H:%M'), ))

    @api.depends('house_price', 'adult_price', 'children_price', 'services_price',
                 'early_checkin_price', 'late_checkout_price')
    def _compute_total(self):
        for rec in self:
            rec.subtotal = rec.house_price + rec.adult_price + rec.children_price + rec.services_price
            rec.total_amount = rec.subtotal + rec.early_checkin_price + rec.late_checkout_price

    @api.depends('total_amount', 'payment_ids', 'payment_ids.amount', 'payment_ids.state',
                 'payment_ids.change_amount',
                 'refund_ids', 'refund_ids.total_refund_amount', 'refund_ids.state')
    def _compute_amounts(self):
        """
        AMOUNT LOGIC — CLEAR RULES:
        ══════════════════════════════════════════════════════════════
        amount_paid     = sum of customer payments (always positive)
        amount_refunded = sum of confirmed/paid refunds (company → customer, always positive)
        amount_residual = what customer STILL OWES company (never negative)
                        = max(0, total_amount - amount_paid)

        SEPARATE TRACKING:
          - amount_refunded is shown separately (NOT subtracted from amount_paid)
          - amount_residual never goes negative — it is purely "customer owes"
          - "company owes customer" = amount_paid - total_amount  (when > 0)
            → This is shown as amount_refunded / cash_to_return in refund form

        EXAMPLE — Fully paid then refund:
          total_amount  = 1000  → after refund: 850  (1 child removed)
          amount_paid   = 1000  (unchanged — customer actually gave 1000)
          amount_residual = max(0, 850 - 1000) = 0  (customer owes nothing)
          amount_refunded = 150  (company needs to give back 150)
          payment_state = 'paid'  (customer has paid in full for current total)
        ══════════════════════════════════════════════════════════════
        """
        for rec in self:
            # Sum only positive posted payments (customer → company)
            posted_payments = rec.payment_ids.filtered(
                lambda p: p.state == 'posted' and p.amount > 0
            )
            total_paid = sum(posted_payments.mapped('amount'))
            rec.amount_paid = total_paid

            # amount_residual = what customer still owes — NEVER negative
            # Formula: total - paid + change_given
            # Logic: customer paid 2600, change 100 returned → net = 2500
            # So residual = total - (paid - change) = total - paid + change
            # If total later increases by 100 → residual = 100 (correct!)
            total_change = sum(
                rec.payment_ids.filtered(lambda p: p.state == 'posted')
                .mapped('change_amount')
            )
            raw_residual = rec.total_amount - total_paid + total_change
            rec.amount_residual = max(0.0, raw_residual)

            # amount_refunded = what company has refunded (tracked separately)
            confirmed_refunds = rec.refund_ids.filtered(
                lambda r: r.state in ('confirmed', 'paid')
            )
            rec.amount_refunded = sum(confirmed_refunds.mapped('total_refund_amount'))

            # AUTO state: if paid but total changed and now customer owes again
            if rec.state == 'paid' and rec.amount_residual > 0.01:
                rec.state = 'deposit_paid'

    @api.depends('amount_paid', 'amount_residual', 'total_amount', 'amount_refunded', 'total_change_given')
    def _compute_payment_state(self):
        for rec in self:
            # net_paid = actual money company kept (paid minus change returned)
            net_paid = rec.amount_paid - rec.total_change_given
            if rec.total_amount == 0:
                rec.payment_state = 'not_paid'
            elif net_paid <= 0:
                rec.payment_state = 'not_paid'
            elif rec.amount_residual > 0.01:
                rec.payment_state = 'partial'
            else:
                rec.payment_state = 'paid'

    @api.depends('payment_ids')
    def _compute_payment_count(self):
        for rec in self:
            rec.payment_count = len(rec.payment_ids)

    @api.depends('refund_ids', 'refund_ids.state')
    def _compute_refund_count(self):
        # Only count confirmed/paid refunds — not draft (discarded) ones
        for rec in self:
            rec.refund_count = len(
                rec.refund_ids.filtered(lambda r: r.state in ('confirmed', 'paid'))
            )

    def _compute_refund_payment_count(self):
        """Count all account.payment records linked to refunds of this reservation"""
        for rec in self:
            all_payment_ids = []
            for refund in rec.refund_ids:
                all_payment_ids.extend(refund.refund_payment_ids.ids)
            rec.refund_payment_count = len(set(all_payment_ids))

    @api.depends('payment_ids', 'payment_ids.change_amount', 'payment_ids.state')
    def _compute_total_change_given(self):
        """Sum of change returned to customer across all posted payments."""
        for rec in self:
            posted = rec.payment_ids.filtered(lambda p: p.state == 'posted')
            rec.total_change_given = sum(posted.mapped('change_amount'))

    @api.depends('company_id')
    def _compute_currency(self):
        for rec in self:
            rec.currency_id = rec.company_id.currency_id.id if rec.company_id and rec.company_id.currency_id else False

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for rec in self:
            if rec.date_from and rec.date_to and rec.date_to <= rec.date_from:
                raise ValidationError(_('Check-out date/time must be after check-in date/time!'))

    @api.constrains('house_id', 'camping_id', 'walk_in_id', 'date_from', 'date_to', 'state', 'booking_type')
    def _check_property_availability(self):
        """
        Block double booking for all property types (house, camping, walk_in).
        Overlap condition: existing.date_from < new.date_to AND existing.date_to > new.date_from
        """
        for rec in self:
            if rec.state in ('cancelled',):
                continue
            if not rec.date_from or not rec.date_to:
                continue

            if rec.booking_type == 'walk_in':
                continue

            # Get all selected properties based on booking type
            properties = []
            property_field = None

            if rec.booking_type == 'house' and rec.house_id:
                properties = rec.house_id
                property_field = 'house_id'
            elif rec.booking_type == 'camping' and rec.camping_id:
                properties = rec.camping_id
                property_field = 'camping_id'
            else:
                continue

            # Check each property for conflicts
            for prop in properties:
                overlapping = self.search([
                    ('id', '!=', rec.id),
                    (property_field, 'in', [prop.id]),
                    ('state', 'in', ['reserved', 'deposit_paid', 'paid']),
                    ('date_from', '<', rec.date_to),
                    ('date_to', '>', rec.date_from),
                ])

                if overlapping:
                    conflict = overlapping[0]
                    raise ValidationError(_(
                        'Booking Conflict!\n\n'
                        'Property "%(property)s" is already booked for the selected dates.\n\n'
                        'Conflicting Reservation : %(res_name)s\n'
                        'Guest                   : %(guest)s\n'
                        'Check-in                : %(checkin)s\n'
                        'Check-out               : %(checkout)s\n\n'
                        'Please choose different dates or a different property.',
                        property=prop.name,
                        res_name=conflict.name,
                        guest=conflict.guest_name.name if conflict.guest_name else '—',
                        checkin=conflict.date_from.strftime('%d-%b-%Y %H:%M') if conflict.date_from else '—',
                        checkout=conflict.date_to.strftime('%d-%b-%Y %H:%M') if conflict.date_to else '—',
                    ))

    def action_confirm(self):
        self.write({'state': 'reserved'})
        return True

    def action_deposit_paid(self):
        for rec in self:
            if rec.amount_paid <= 0:
                raise UserError(_("You cannot set Deposit Paid.\nNo payment received yet!"))
            rec.state = 'deposit_paid'
        return True

    def action_set_paid(self):
        for rec in self:
            if rec.amount_residual > 0:
                raise UserError(_("Cannot set Fully Paid.\nCustomer still owes %.2f") % rec.amount_residual)
            rec.state = 'paid'
        return True

    def action_cancel(self):
        self.write({'state': 'cancelled'})
        return True

    def action_register_payment(self):
        """Open payment registration wizard"""
        self.ensure_one()
        return {
            'name': _('Register Payment'),
            'type': 'ir.actions.act_window',
            'res_model': 'vacation.payment.register',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_reservation_id': self.id,
                'default_amount': self.amount_residual,
                'default_partner_id': self.partner_id.id if self.partner_id else False,
            }
        }

    def action_view_payments(self):
        """View all payments for this reservation"""
        self.ensure_one()
        return {
            'name': _('Payments'),
            'type': 'ir.actions.act_window',
            'res_model': 'vacation.payment',
            'view_mode': 'list,form',
            'domain': [('reservation_id', '=', self.id)],
            'context': {'default_reservation_id': self.id}
        }

    def action_view_refund_payments(self):
        """View all account.payment refund records for this reservation"""
        self.ensure_one()
        all_payment_ids = []
        for refund in self.refund_ids:
            all_payment_ids.extend(refund.refund_payment_ids.ids)
        return {
            'name': _('Refund Payments'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.payment',
            'view_mode': 'list,form',
            'domain': [('id', 'in', list(set(all_payment_ids)))],
            'context': {},
        }

    def action_view_refunds(self):
        """View all refunds for this reservation"""
        self.ensure_one()
        return {
            'name': _('Refunds'),
            'type': 'ir.actions.act_window',
            'res_model': 'vacation.refund',
            'view_mode': 'list,form',
            'domain': [('reservation_id', '=', self.id)],
            'context': {'default_reservation_id': self.id}
        }
    #
    # def action_create_refund(self):
    #     """
    #     Open refund form with context — NO pre-create in DB.
    #     Record only created when user saves/confirms, not on open.
    #     This prevents refund count increasing on discard.
    #     Lines pre-populated via default_line_ids context.
    #     """
    #     self.ensure_one()
    #     if self.amount_paid <= 0:
    #         raise UserError(_('No payment received yet. Cannot create refund.'))
    #
    #     reservation = self
    #     # Use same duration_multiplier as pricing (0.5 half-day / 1.0 full-day / N nights)
    #     multiplier = reservation.duration_multiplier if reservation.duration_multiplier > 0 else 1.0

    def action_create_refund(self):
            """
            Create refund directly (no line selection needed)
            Opens refund form with 75/25 split pre-calculated.
            """
            self.ensure_one()
            if self.amount_paid <= 0:
                raise UserError(_('No payment received yet. Cannot create refund.'))

            return {
                'name': _('Create Refund — %s') % self.name,
                'type': 'ir.actions.act_window',
                'res_model': 'vacation.refund',
                'view_mode': 'form',
                'target': 'current',
                'context': {
                    'default_reservation_id': self.id,
                    'default_refund_date': fields.Date.today().isoformat(),
                    'default_state': 'draft',
                    'default_refund_percentage': 75.0,
                    'default_admin_percentage': 25.0,
                },
            }

        # def _guest_unit(price_type):
        #     domain = [('price_type', '=', price_type), ('active', '=', True)]
        #     if reservation.booking_type == 'house' and reservation.house_id:
        #         domain.append(('house_id', '=', reservation.house_id.id))
        #     elif reservation.booking_type == 'camping' and reservation.camping_id:
        #         domain.append(('camping_id', '=', reservation.camping_id.id))
        #     elif reservation.booking_type == 'walk_in' and reservation.walk_in_id:
        #         domain.append(('walk_in_id', '=', reservation.walk_in_id.id))
        #     m = self.env['vacation.pricing.master'].search(domain, limit=1)
        #     return (m.price if m else 0.0) * multiplier
        #
        # def _guest_unit(price_type):
        #     # Requirement 2: Global price — no property filter
        #     m = self.env['vacation.pricing.master'].search([
        #         ('price_type', '=', price_type),
        #         ('active', '=', True),
        #     ], limit=1)
        #     return (m.price if m else 0.0) * multiplier
        #
        # def _svc_unit(stype):
        #     s = self.env['vacation.services.master'].search(
        #         [('service_type', '=', stype), ('active', '=', True)], limit=1)
        #     return (s.price if s else 0.0) * multiplier
        #
        # def _rnl_unit(rtype):
        #     r = self.env['vacation.rental.price'].search(
        #         [('rental_type', '=', rtype), ('active', '=', True)], limit=1)
        #     return (r.price if r else 0.0) * multiplier
        #
        #
        # line_specs = [
        #     ('adults',           'adult',            'Adult Refund',           _guest_unit('adult')),
        #     ('children',         'child',            'Child (2-11 yr) Refund', _guest_unit('child')),
        #     ('parking_car',      'parking_car',      'Car Parking Refund',     _svc_unit('parking_car')),
        #     ('parking_bus',      'parking_bus',      'Bus Parking Refund',     _svc_unit('parking_bus')),
        #     ('rental_table',     'rental_table',     'Table Rental Refund',    _rnl_unit('rental_table')),
        #     ('rental_chairs',    'rental_chairs',    'Chair Rental Refund',    _rnl_unit('rental_chairs')),
        #     ('rental_bbq_small', 'rental_bbq_small', 'BBQ Set Small Refund',   _rnl_unit('rental_bbq_small')),
        #     ('rental_bbq_large', 'rental_bbq_large', 'BBQ Set Large Refund',   _rnl_unit('rental_bbq_large')),
        # ]
        #
        # # Build line_ids as default context (0, 0, vals) format
        # default_lines = []
        # for res_field, itype, desc, uprice in line_specs:
        #     qty = getattr(reservation, res_field, 0) or 0
        #     if qty > 0:
        #         default_lines.append((0, 0, {
        #             'item_type':   itype,
        #             'description': desc,
        #             'quantity':    0,
        #             'unit_price':  uprice,
        #         }))
        #
        # if reservation.house_price > 0:
        #     default_lines.append((0, 0, {
        #         'item_type':   'house',
        #         'description': 'House / Camping Base Refund',
        #         'quantity':    0,
        #         'unit_price':  reservation.house_price,
        #     }))
        #
        # return {
        #     'name':      _('Create Refund — %s') % reservation.name,
        #     'type':      'ir.actions.act_window',
        #     'res_model': 'vacation.refund',
        #     'view_mode': 'form',
        #     'target':    'current',
        #     'context': {
        #         'default_reservation_id': reservation.id,
        #         'default_refund_date':    fields.Date.today().isoformat(),
        #         'default_state':          'draft',
        #         'default_line_ids':       default_lines,
        #     },
        # }
    def unlink(self):
        for rec in self:
            if rec.state not in ('draft', 'cancelled'):
                raise UserError(_('You can only delete draft or cancelled reservations.'))

        is_manager = self.env.user.has_group('vacation_rental.group_vacation_rental_manager')
        if not is_manager:
            raise UserError(_('Only managers can delete reservations.'))

        return super().unlink()

    def action_print_receipt(self):
        """
        Requirement 4:
        - If POS iface_print_auto flag is ENABLED → use vacation_auto_print client action
          (same as after Register Payment — directly sends to print dialog)
        - If flag is DISABLED → normal Odoo report download/preview
        """
        self.ensure_one()
        auto_print = False
        if 'pos.config' in self.env:
            pos_config = self.env['pos.config'].search(
                [('company_id', '=', self.env.company.id)], limit=1
            )
            auto_print = pos_config.iface_print_auto if pos_config else False

        report = self.env.ref('vacation_rental.action_report_reservation_receipt')

        if auto_print:
            # POS flag ON → directly trigger print dialog (same as after payment)
            return {
                'type': 'ir.actions.client',
                'tag': 'vacation_auto_print',
                'params': {
                    'report_name': report.report_name,
                    'record_id': self.id,
                    'do_print': True,
                },
            }
        else:
            # POS flag OFF → normal report open/download
            return report.report_action(self)


class VacationReservationLine(models.Model):
    _name = 'vacation.reservation.line'
    _description = 'Reservation Line Item'

    reservation_id = fields.Many2one('vacation.reservation', string='Reservation',
                                     required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', string='Product')
    description = fields.Char(string='Description', required=True)
    quantity = fields.Float(string='Quantity', default=1.0)
    unit_price = fields.Float(string='Unit Price')
    subtotal = fields.Float(string='Subtotal', compute='_compute_subtotal', store=True)

    @api.depends('quantity', 'unit_price')
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = line.quantity * line.unit_price


    def get_terms_and_conditions(self):
        """
        Get Terms & Conditions based on booking type.
        If multiple booking types in one reservation (house multiple properties),
        returns all applicable T&C combined.
        """
        self.ensure_one()
        company = self.company_id

        if not company:
            return ''

        booking_types = set()

        # Collect all booking types present in this reservation
        if self.booking_type == 'house' and self.house_id:
            booking_types.add('house')
        elif self.booking_type == 'camping' and self.camping_id:
            booking_types.add('camping')
        elif self.booking_type == 'walk_in' and self.walk_in_id:
            booking_types.add('walk_in')
        else:
            # Fallback to booking_type field
            booking_types.add(self.booking_type)

        terms_parts = []

        if 'house' in booking_types and company.terms_house:
            terms_parts.append(f"House Booking Terms: {company.terms_house}")
        if 'camping' in booking_types and company.terms_camping:
            terms_parts.append(f"Camping Booking Terms: {company.terms_camping}")
        if 'walk_in' in booking_types and company.terms_walk_in:
            terms_parts.append(f"Walk-in Booking Terms: {company.terms_walk_in}")


        return '<br/><br/>'.join(terms_parts)

class VacationPayment(models.Model):
    _name = 'vacation.payment'
    _description = 'Vacation Payment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'payment_date desc'

    name = fields.Char(string='Payment Reference', required=True, copy=False,
                       readonly=True, default=lambda self: _('New'))
    reservation_id = fields.Many2one('vacation.reservation', string='Reservation',
                                     required=True, ondelete='cascade', tracking=True)
    partner_id = fields.Many2one('res.partner', string='Customer', store=True)

    # Payment Details
    payment_date = fields.Date(string='Payment Date', required=True,
                               default=fields.Date.today, tracking=True)
    amount = fields.Float(string='Amount', required=True, tracking=True)

    payment_method = fields.Selection([
        ('cash', 'Cash'),
        ('card', 'Card'),
        ('bank_transfer', 'Bank Transfer'),
        ('check', 'Check'),
        ('other', 'Other')
    ], string='Payment Method', default='cash', required=True, tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('posted', 'Posted'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', required=True, tracking=True)

    # Additional Info
    reference = fields.Char(string='Reference')
    notes = fields.Text(string='Notes')

    # Used by daily report to filter transactions per logged-in user.
    cashier_id = fields.Many2one(
        'res.users',
        string='Cashier',
        default=lambda self: self.env.user,
        tracking=True,
        help='The user who registered this payment. Managers see all; regular users see only their own.'
    )

    company_id = fields.Many2one('res.company', string='Company',
                                 default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', string='Currency',
                                  compute='_compute_payment_currency', store=True)
    change_amount = fields.Float(
        string='Change Returned',
        default=0.0,
        help='Change returned to customer = Amount given - Amount Due',
    )

    @api.model
    def default_get(self, fields_list):
        """Override default_get to set partner_id from reservation"""
        res = super(VacationPayment, self).default_get(fields_list)

        # Get reservation_id from context
        reservation_id = self.env.context.get('active_id')

        if reservation_id:
            reservation = self.env['vacation.reservation'].browse(reservation_id)

            # Set partner_id from reservation's guest_name
            if 'partner_id' in fields_list and reservation.guest_name:
                res['partner_id'] = reservation.guest_name.id

        return res

    # @api.model
    # def default_get(self, fields_list):
    #     """Override default_get to set partner_id from reservation"""
    #     res = super(VacationPayment, self).default_get(fields_list)
    #
    #     # Get reservation_id from context
    #     reservation_id = self.env.context.get('active_id')
    #
    #     if reservation_id:
    #         reservation = self.env['vacation.reservation'].browse(reservation_id)
    #
    #         # Set partner_id from reservation's guest_name
    #         if 'partner_id' in fields_list and reservation.guest_name:
    #             res['partner_id'] = reservation.guest_name.id
    #
    #     return res

    @api.depends('company_id')
    def _compute_payment_currency(self):
        for payment in self:
            payment.currency_id = payment.company_id.currency_id.id if payment.company_id and payment.company_id.currency_id else False

    @api.model
    def create(self, vals):
        if vals.get('name', _('New')) == _('New'):
            vals['name'] = self.env['ir.sequence'].next_by_code('vacation.payment') or _('New')
        return super(VacationPayment, self).create(vals)

    def action_post(self):
        """Post the payment"""
        for payment in self:
            if payment.state == 'posted':
                raise UserError(_('Payment is already posted!'))

            payment.write({'state': 'posted'})

            # Update reservation payment state
            if payment.reservation_id:
                payment.reservation_id._compute_payment_state()
                payment.reservation_id._compute_amounts()

        return True

    def action_cancel(self):
        """Cancel the payment"""
        for payment in self:
            payment.write({'state': 'cancelled'})
            if payment.reservation_id:
                payment.reservation_id._compute_payment_state()
                payment.reservation_id._compute_amounts()
        return True

    def action_draft(self):
        """Reset to draft"""
        self.write({'state': 'draft'})
        return True

    def unlink(self):
        # Allow deletion during module uninstall (context flag set by hooks.py)
        if not self.env.context.get('force_delete_vacation_data'):
            for payment in self:
                if payment.state == 'posted':
                    raise UserError(_('You cannot delete a posted payment! Cancel it first.'))
        return super(VacationPayment, self).unlink()