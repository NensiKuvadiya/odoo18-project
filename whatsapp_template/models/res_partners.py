# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from random import choice
from string import digits
import re


class ResPartner(models.Model):
    _inherit = 'res.partner'

    barcode = fields.Char(
        string="Membership Barcode",
        help="Barcode for customer membership identification",
        copy=False
    )

    _sql_constraints = [
        ('barcode_uniq', 'unique (barcode)', "The Membership Barcode must be unique, this one is already assigned to another customer.")
    ]

    @api.constrains('barcode')
    def _verify_barcode(self):
        for partner in self:
            if partner.barcode:
                if not (re.match(r'^[A-Za-z0-9]+$', partner.barcode) and len(partner.barcode) <= 18):
                    raise ValidationError(_("The Barcode must be alphanumeric without any accents and no longer than 18 characters."))

    def generate_random_barcode(self):
        """Generate random barcode for customer membership"""
        for partner in self:
            partner.barcode = '041' + "".join(choice(digits) for i in range(9))