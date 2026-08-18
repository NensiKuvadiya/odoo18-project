from email.policy import default

from odoo import models, fields, api
from odoo.exceptions import ValidationError


class VacationPricingMaster(models.Model):
    _name = 'vacation.pricing.master'
    _description = 'Vacation Pricing Master'
    _rec_name = 'price_type'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # Requirement 2: Only 2 fields — price_type (Adult/Child) and price
    # This price applies globally to ALL houses, camping, and walk-in properties
    price_type = fields.Selection([
        ('adult', 'Adult'),
        ('child', 'Child'),
    ], string='Guest Type', default='adult', required=True, tracking=True)
    Property_type = fields.Selection([
        ('home', 'Home'),
        ('camp', 'Camping/Walk-in')
    ],default='home', required=True, tracking=True)
    price = fields.Float(string='Price', required=True, tracking=True)

    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('unique_price_type_property',
         'unique(price_type, Property_type)',
         'Only one price per Guest Type + Property Type is allowed!')
    ]

    @api.constrains('price_type', 'Property_type')
    def _check_unique_price(self):
        for rec in self:
            existing = self.search([
                ('price_type', '=', rec.price_type),
                ('Property_type', '=', rec.Property_type),
                ('id', '!=', rec.id)
            ])
            if existing:
                raise ValidationError("Duplicate price for same Guest Type + Property Type not allowed!")