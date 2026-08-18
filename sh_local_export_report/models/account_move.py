# -*- coding: utf-8 -*-

from odoo import models, fields


class Shaccountmove(models.Model):
    _inherit = "account.move"

    sh_note = fields.Text(string="Note")
    sh_reference_number  = fields.Char("Reference Number")
    sh_bl_number  = fields.Char("BL Number")
    sh_fob  = fields.Char("FOB")
    sh_destination_location_id = fields.Many2one('stock.location', string="Destination Location")


class shSaleOrderLine(models.Model):
    _inherit = "account.move.line"

    sh_containers  = fields.Char("Containers")