from odoo import models, fields

class HoutsoortMaster(models.Model):
    _name = 'houtsoort.master'
    _description = 'Houtsoort Master'

    name = fields.Char(required=True)