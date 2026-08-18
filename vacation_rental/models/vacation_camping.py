from odoo import models, fields, api


class VacationCamping(models.Model):
    _name = 'vacation.camping'
    _description = 'Camping Spot'
    _order = 'sequence, name'

    name = fields.Char(string='Spot Name', required=True)
    code = fields.Char(string='Spot Code', required=True)
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(string='Active', default=True)
    description = fields.Text(string='Description')

    # Grid position
    grid_row = fields.Integer(string='Grid Row')
    grid_col = fields.Integer(string='Grid Column')

    # Special spots
    is_recreation_hall = fields.Boolean(string='Recreation Hall')
    is_walk_in = fields.Boolean(string='Walk-in (No Camping)')

    # Reservation tracking
    reservation_ids = fields.One2many('vacation.reservation', 'camping_id', string='Reservations')
    current_reservation_id = fields.Many2one('vacation.reservation',
                                             string='Current Reservation',
                                             compute='_compute_current_reservation')

    @api.depends('reservation_ids', 'reservation_ids.date_from', 'reservation_ids.date_to', 'reservation_ids.state')
    def _compute_current_reservation(self):
        now = fields.Datetime.now()
        for camping in self:
            camping.current_reservation_id = self.env['vacation.reservation'].search([
                ('camping_id', '=', camping.id),
                ('date_from', '<=', now),
                ('date_to', '>=', now),
                ('state', 'in', ['reserved', 'deposit_paid', 'paid'])
            ], limit=1)

    def get_availability_status(self, date):
        """Check if camping spot is available on a specific date/datetime"""
        reservation = self.env['vacation.reservation'].search([
            ('camping_id', '=', self.id),
            ('date_from', '<=', date),
            ('date_to', '>=', date),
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

    def action_create_reservation(self):
        """Open new reservation form with this camping spot pre-selected"""
        self.ensure_one()
        return {
            'name': 'New Reservation',
            'type': 'ir.actions.act_window',
            'res_model': 'vacation.reservation',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_camping_id': self.id,
                'default_booking_type': 'camping',
                'default_date_from': fields.Datetime.now(),
            }
        }