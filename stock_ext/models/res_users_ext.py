from odoo import api, fields, models


class ResUsersExt(models.Model):
    _inherit = 'res.users'

    is_delivery_access = fields.Boolean(string='Delivery Line Admin', default=False)
