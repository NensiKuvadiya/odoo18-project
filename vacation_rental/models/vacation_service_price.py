from email.policy import default

from odoo import models, fields

class VacationServicesMaster(models.Model):
    _name = 'vacation.services.master'
    _description = 'Vacation Services'

    name = fields.Char(string='Service Name', required=True)
    service_type = fields.Selection([
        ('parking_car', 'Car Parking'),
        ('parking_bus', 'Bus Parking')
    ], string='Service Type', required=True)
    price = fields.Float(string='Price per Day', required=True)
    active = fields.Boolean(default=True)


class VacationRentalsPrice(models.Model):
    _name = 'vacation.rental.price'
    _rec_name = 'rental_type'
    _description = 'Vacation Rental Price'

    rental_type = fields.Selection([
        ('rental_table', 'Table Rental'),
        ('rental_chairs', 'Chair Rental'),
        ('rental_bbq_small', 'BBQ Small'),
        ('rental_bbq_large', 'BBQ Large'),], string='Rental',required=True)

    price = fields.Float(string="Price")
    active = fields.Boolean(default=True)
