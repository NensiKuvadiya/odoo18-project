from odoo import models, fields

class HoutsoortMaster(models.Model):
    _name = 'houtsoorts.masters'
    _description = 'Houtsoort Master'

    name = fields.Char(required=True)