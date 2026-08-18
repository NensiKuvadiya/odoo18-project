# -*- coding: utf-8 -*-
from odoo import models, fields,api
import qrcode
import base64
from io import BytesIO

class ShResCompany(models.Model):
    _inherit = "res.company"

    label = fields.Char(string="Label")
    bank_name  = fields.Char(string ="Bank Name")
    swift_code = fields.Char(string="Swift Code")
    ifsc_code  = fields.Char(string="IFSC Code")
    ifsc_code_ids = fields.One2many('sh.ifsc.details','company_id', 'IFSC Code')
    web_qr  = fields.Binary("qr" ,  compute='compute_web_qr_code',readonly=False)

    @api.depends('website')
    def compute_web_qr_code(self):
        for record in self:
            website = record.website
            qr = qrcode.QRCode(version=1, box_size=10, border=5)
            qr.add_data(website)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white")
            buffer = BytesIO()
            img.save(buffer, format='PNG')
            img_str = base64.b64encode(buffer.getvalue()).decode()
            record.web_qr = img_str

class shIfscDetails(models.Model):
    _name = "sh.ifsc.details"

    sh_currency_id = fields.Many2one('res.currency',  string="Currency")
    name  = fields.Char("IFSC Code")
    company_id = fields.Many2one('res.company', string='Company', )

