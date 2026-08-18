from odoo import models, fields, api
from datetime import datetime, date, time
import pytz

from odoo.exceptions import UserError


class VacationHouse(models.Model):
    _name = 'vacation.house'
    _description = 'Vacation Property'
    _order = 'sequence, name'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Property Name', required=True, tracking=True)
    code = fields.Char(string='Property Code', required=True, tracking=True)
    sequence = fields.Integer(string='Sequence', default=10, tracking=True)
    capacity = fields.Integer(string='Capacity (Persons)', tracking=True)
    price = fields.Float(string='Base Price', tracking=True)

    property_type = fields.Selection([
        ('house', 'House'),
        ('camping', 'Camping'),
        ('walk_in', 'Walk-in (No Camping)')
    ], string='Booking Type', required=True, default='house', tracking=True)

    house_type = fields.Selection([
        ('nh8', 'NH-8 (Middle House 8 Pers)'),
        ('gh10', 'GH-10 (Large House 10 Pers)'),
        ('mh7', 'MH-7 (Small House 7 Pers)'),
        ('hw', 'HW (House Willy 10 Pers)'),
    ], string='House Type', tracking=True)

    is_recreation_hall = fields.Boolean(string='Recreation Hall')
    is_walk_in = fields.Boolean(string='Walk-in (No Camping)')

    active = fields.Boolean(string='Active', default=True, tracking=True)
    description = fields.Text(string='Description')

    grid_row = fields.Integer(string='Grid Row', tracking=True)
    grid_col = fields.Integer(string='Grid Column', tracking=True)

    reservation_ids = fields.Many2many(
        'vacation.reservation',
        string='Reservations',
        compute='_compute_reservation_ids',
        store=False,
    )

    @api.depends()
    def _compute_reservation_ids(self):
        for house in self:
            reservations = self.env['vacation.reservation'].search([
                '|', '|',
                ('house_id', 'in', [house.id]),
                ('camping_id', 'in', [house.id]),
                ('walk_in_id', 'in', [house.id]),
            ])
            house.reservation_ids = reservations

    current_reservation_id = fields.Many2one(
        'vacation.reservation',
        string='Current Reservation',
        compute='_compute_current_reservation',
        store=False,
    )
    current_payment_state = fields.Selection([
        ('not_paid', 'Not Paid'),
        ('partial', 'Partially Paid'),
        ('paid', 'Paid'),
        ('overpaid', 'Overpaid'),
    ], string='Current Payment Status', compute='_compute_current_reservation', store=False)
    current_payment_color = fields.Char(
        string='Payment Color', compute='_compute_current_reservation', store=False)
    reservation_date = fields.Date(
        string="Reservation Date",
        compute="_compute_reservation_date",
        store=True
    )

    @api.depends('reservation_ids.date_from')
    def _compute_reservation_date(self):
        for house in self:
            reservation = house.reservation_ids[:1]
            house.reservation_date = reservation.date_from.date() if reservation and reservation.date_from else False

    def _is_night_reservation(self, reservation):
        """
        Determine if reservation is night (રાત્રીનું reservation છે કે નહીં)
        Night: starts at 18:00 or later (local time America/Paramaribo)
        """
        if not reservation or not reservation.date_from or not reservation.date_to:
            return False

        try:
            # Client timezone - America/Paramaribo (UTC-3, no DST)
            tz_name = self.env.user.tz or 'America/Paramaribo'
            local_tz = pytz.timezone(tz_name)

            # Get UTC datetimes from reservation
            date_from_utc = reservation.date_from
            date_to_utc = reservation.date_to

            # Make them timezone-aware if they are naive
            if date_from_utc.tzinfo is None:
                date_from_utc = pytz.UTC.localize(date_from_utc)
            if date_to_utc.tzinfo is None:
                date_to_utc = pytz.UTC.localize(date_to_utc)

            # Convert to local time (America/Paramaribo)
            date_from_local = date_from_utc.astimezone(local_tz)
            date_to_local = date_to_utc.astimezone(local_tz)

            # Extract hours in local time
            start_hour = date_from_local.hour
            start_minute = date_from_local.minute

            if start_hour >= 18:
                # Starts at or after 6 PM
                is_night = True
            elif start_hour < 8 and date_from_local.date() != date_to_local.date():
                # Starts early morning (0-7 AM) and ends next day
                is_night = True
            else:
                is_night = False

            return is_night

        except Exception as e:
            # Fallback to simple check
            return False

    @api.depends('reservation_ids', 'reservation_ids.date_from', 'reservation_ids.date_to',
                 'reservation_ids.state', 'reservation_ids.payment_state',
                 'reservation_ids.amount_paid', 'reservation_ids.amount_residual',
                 'reservation_ids.total_amount',
                 'reservation_ids.payment_ids', 'reservation_ids.payment_ids.state',
                 'reservation_ids.payment_ids.amount')
    def _compute_current_reservation(self):
        ctx = self.env.context

        dashboard_date = ctx.get('dashboard_date')
        date_from_ctx = ctx.get('dashboard_date_from')
        date_to_ctx = ctx.get('dashboard_date_to')

        if dashboard_date:
            if isinstance(dashboard_date, str):
                d_from = datetime.strptime(dashboard_date, '%Y-%m-%d').replace(hour=0, minute=0, second=0)
                d_to = datetime.strptime(dashboard_date, '%Y-%m-%d').replace(hour=23, minute=59, second=59)
            else:
                d_from = datetime.combine(dashboard_date, time.min)
                d_to = datetime.combine(dashboard_date, time.max)

        elif date_from_ctx and date_to_ctx:
            if isinstance(date_from_ctx, str):
                d_from = datetime.strptime(date_from_ctx, '%Y-%m-%d')
            else:
                d_from = datetime.combine(date_from_ctx, time.min)
            if isinstance(date_to_ctx, str):
                d_to = datetime.strptime(date_to_ctx, '%Y-%m-%d').replace(hour=23, minute=59, second=59)
            else:
                d_to = datetime.combine(date_to_ctx, time.max)
        else:
            today = fields.Date.today()
            d_from = datetime.combine(today, time.min)
            d_to = datetime.combine(today, time.max)

        # Color map - સાધારણ (House અને Walk-in માટે)
        color_map_regular = {
            'not_paid': '#f44336',
            'partial': '#ff9800',
            'paid': '#4caf50',
            'overpaid': '#2196f3',
        }

        # Color map - Camping Night
        color_map_camping_night = {
            'not_paid': '#3b1461',
            'partial': '#7c3aed',
            'paid': '#3b1461',
            'overpaid': '#7c3aed',
        }

        # Color map - Camping Day
        color_map_camping_day = {
            'not_paid': '#8c118a',  # Deep midnight purple
            'partial': '#e362e3',  # Vibrant violet
            'paid': '#8c118a',
            'overpaid': '#e362e3',
        }

        for house in self:

            # Search for reservations for this specific house
            reservation = self.env['vacation.reservation'].search([
                '|', '|',
                ('house_id', 'in', [house.id]),
                ('camping_id', 'in', [house.id]),
                ('walk_in_id', 'in', [house.id]),
                ('state', 'in', ['reserved', 'deposit_paid', 'paid']),
                ('date_from', '<=', fields.Datetime.to_string(d_to)),
                ('date_to', '>=', fields.Datetime.to_string(d_from)),
            ], limit=1)

            if reservation:
                house.current_reservation_id = reservation.id
                pay_state = reservation.payment_state or 'not_paid'
                house.current_payment_state = pay_state

                # Determine color based on property type અને reservation type
                if house.property_type == 'camping':
                    is_night = self._is_night_reservation(reservation)
                    if is_night:
                        house.current_payment_color = color_map_camping_night.get(pay_state, '#3b1461')
                    else:
                        house.current_payment_color = color_map_camping_day.get(pay_state, '#8c118a')
                else:
                    # House અને Walk-in માટે regular colors
                    house.current_payment_color = color_map_regular.get(pay_state, '#9e9e9e')
            else:
                house.current_reservation_id = False
                house.current_payment_state = False
                house.current_payment_color = False

    def get_availability_status(self, date_check):
        reservation = self.env['vacation.reservation'].search([
            '|', '|',
            ('house_id', 'in', [self.id]),
            ('camping_id', 'in', [self.id]),
            ('walk_in_id', 'in', [self.id]),
            ('date_from', '<=', date_check),
            ('date_to', '>=', date_check),
            ('state', 'in', ['reserved', 'deposit_paid', 'paid'])
        ], limit=1)
        if reservation:
            return {
                'available': False,
                'status': reservation.state,
                'reservation_id': reservation.id,
                'guest_name': reservation.guest_name
            }
        return {'available': True, 'status': 'free'}

    def action_view_reservations(self):
        self.ensure_one()
        if self.property_type == 'house':
            domain = [('house_id', 'in', [self.id])]

        elif self.property_type == 'camping':
            domain = [('camping_id', 'in', [self.id])]

        elif self.property_type == 'walk_in':
            domain = [('walk_in_id', 'in', [self.id])]

        else:
            domain = []

        return {
            'name': f'Reservations - {self.name}',
            'type': 'ir.actions.act_window',
            'res_model': 'vacation.reservation',
            'view_mode': 'list,form,calendar,kanban',
            'domain': domain,
            'context': {
                'default_house_id': self.id,
                'default_booking_type': self.property_type,
            },
            'target': 'current',
        }

    def action_create_reservation(self):
        self.ensure_one()
        ctx = {
            'default_booking_type': self.property_type,
            'default_date_from': fields.Datetime.now(),
        }
        if self.property_type == 'house':
            ctx['default_house_id'] = [(6, 0, [self.id])]
        elif self.property_type == 'camping':
            ctx['default_camping_id'] = [(6, 0, [self.id])]
        elif self.property_type == 'walk_in':
            ctx['default_walk_in_id'] = [(6, 0, [self.id])]
            walkin_partner = self.env['res.partner'].search(
                [('name', '=', 'Walk-in')], limit=1)
            if not walkin_partner:
                walkin_partner = self.env['res.partner'].create({
                    'name': 'Walk-in', 'customer_rank': 1, 'is_company': False})
            ctx['default_guest_name'] = walkin_partner.id
            ctx['default_partner_id'] = walkin_partner.id
        return {
            'name': 'New Reservation',
            'type': 'ir.actions.act_window',
            'res_model': 'vacation.reservation',
            'view_mode': 'form',
            'target': 'current',
            'context': ctx,
        }

    def action_view_current_reservation(self):
        """
        View reservation for this property filtered by dashboard date range.
        Context thi date_from / date_to leva — sirf te range ni reservations dikhav.
        """
        self.ensure_one()

        date_from = self.env.context.get('dashboard_date_from')
        date_to = self.env.context.get('dashboard_date_to')

        # Base domain — cancelled/draft skip
        domain = [
            ('state', 'not in', ['cancelled', 'draft']),
        ]

        # Property filter — booking type based
        if self.property_type == 'house':
            domain.append(('house_id', 'in', [self.id]))
        elif self.property_type == 'camping':
            domain.append(('camping_id', 'in', [self.id]))
        elif self.property_type == 'walk_in':
            domain.append(('walk_in_id', 'in', [self.id]))

        # Date range filter — overlap logic
        # Reservation overlap: date_from <= range_end AND date_to >= range_start
        if date_from:
            domain.append(('date_to', '>=', date_from + ' 00:00:00'))
        if date_to:
            domain.append(('date_from', '<=', date_to + ' 23:59:59'))

        # Count matching reservations
        reservations = self.env['vacation.reservation'].search(domain)

        if len(reservations) == 1:
            # Directly open single reservation form
            return {
                'type': 'ir.actions.act_window',
                'name': 'Reservation — %s' % self.name,
                'res_model': 'vacation.reservation',
                'res_id': reservations.id,
                'view_mode': 'form',
                'target': 'current',
            }
        else:
            # Multiple reservations — list view show karo
            return {
                'type': 'ir.actions.act_window',
                'name': 'Reservations — %s' % self.name,
                'res_model': 'vacation.reservation',
                'view_mode': 'list,form',
                'domain': [('id', 'in', reservations.ids)],
                'target': 'current',
                'context': {
                    'default_booking_type': self.property_type,
                }
            }

    @api.model
    def _get_dashboard_date_domain(self, date_val=None):
        if not date_val:
            return []
        return [
            ('reservation_ids.date_from', '<=', date_val),
            ('reservation_ids.date_to', '>=', date_val),
            ('reservation_ids.state', 'in', ['reserved', 'deposit_paid', 'paid'])
        ]

    def unlink(self):
        """
        Override unlink to check for active reservations before deletion.
        Even in developer mode, prevent deletion if there are active reservations.
        """
        for house in self:
            # Check for active reservations (not cancelled)
            active_reservations = self.env['vacation.reservation'].search([
                '|', '|',
                ('house_id', 'in', [house.id]),
                ('camping_id', 'in', [house.id]),
                ('walk_in_id', 'in', [house.id]),
                ('state', 'not in', ['cancelled', 'draft']),  # Active reservations only
            ])

            if active_reservations:
                # Build detailed error message
                reservation_list = []
                for res in active_reservations[:5]:  # Show first 5 reservations
                    reservation_list.append(
                        f"  • {res.name} - {res.guest_name.name if res.guest_name else 'Unknown'} "
                        f"({res.date_from.strftime('%d-%b-%Y')} to {res.date_to.strftime('%d-%b-%Y')})"
                    )

                if len(active_reservations) > 5:
                    reservation_list.append(f"  • ... and {len(active_reservations) - 5} more reservations")

                raise UserError(
                    f'❌ Cannot delete House/Property: "{house.name}"\n\n'
                    f'Please cancel or complete these reservations before deleting the property.'
                )

        # Call parent unlink (which will check developer mode via mixin)
        return super().unlink()