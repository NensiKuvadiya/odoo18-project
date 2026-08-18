# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import ValidationError
from odoo.http import request
import secrets
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.graphics.barcode import code128
from io import BytesIO
import base64
import logging 
_logger = logging.getLogger(__name__)

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    lock_price = fields.Boolean(
        string='Lock Price',
        default=False,
        config_parameter='pf_pos_lock_price_discount.lock_price'
    )
    
    lock_discount = fields.Boolean(
        string='Lock Discount',
        default=False,
        config_parameter='pf_pos_lock_price_discount.lock_discount'
    )
    
    price_lock = fields.Char(
        string='Price Lock Password',
        compute='_compute_price_lock',
        inverse='_inverse_price_lock',
    )

    discount_lock = fields.Char(
        string='Discount Lock Password',
        compute='_compute_discount_lock',
        inverse='_inverse_discount_lock',
    )

     # NEW fields in settings
    allow_barcode_price_lock = fields.Boolean(string="Allow Barcode Price Lock",
                                               config_parameter='pf_pos_lock_price_discount.allow_barcode_price_lock',default=False)
    allow_barcode_discount_lock = fields.Boolean(string="Allow Barcode Discount Lock",
                                                  config_parameter='pf_pos_lock_price_discount.allow_barcode_discount_lock',default=False)
    

    # Show the generated codes
    price_lock_barcode_code = fields.Char(string="Price Lock Barcode Code")
    discount_lock_barcode_code = fields.Char(string="Discount Lock Barcode Code")


    allow_barcode_manager_lock = fields.Boolean(
        string="Allow Manager Barcode Lock",
        config_parameter='pf_pos_lock_price_discount.allow_barcode_manager_lock',
        default=False,
    )


    # Manager barcode code
    manager_lock_barcode_code = fields.Char(string="Manager Lock Barcode Code",
        compute='_compute_manager_lock',
        inverse='_inverse_manager_lock',)


    barcode_lock_option = fields.Selection([
    ('none', 'None'),
    ('price', 'Price'),
    ('discount', 'Discount'),
    ('both', 'Both Price & Discount'),
    ('manager', 'Remove Item from Cart (Manager)'),
    ('refund', 'Refund (Manager)'),
    ], string="Barcode Lock Option", default="none",config_parameter='pf_pos_lock_price_discount.barcode_lock_option',required=True)

    pos_config_id = fields.Many2one('pos.config', string='Point of Sale')
    allow_barcode_refund_lock = fields.Boolean(
        string="Allow Manager Barcode for Refunds",
        config_parameter='pf_pos_lock_price_discount.allow_barcode_refund_lock',
        default=False,
    )

    refund_lock_barcode_code = fields.Char(
        string="Refund Lock Barcode Code",
        compute='_compute_refund_lock',
        inverse='_inverse_refund_lock',
    )

    @api.depends('pos_config_id')
    def _compute_refund_lock(self):
        for record in self:
            if record.pos_config_id:
                record.allow_barcode_refund_lock = record.pos_config_id.allow_barcode_refund_lock
                record.refund_lock_barcode_code = record.pos_config_id.refund_lock_barcode_code
            else:
                record.allow_barcode_refund_lock = False
                record.refund_lock_barcode_code = ''

    def _inverse_refund_lock(self):
        for record in self:
            if record.pos_config_id:
                record.pos_config_id.write({
                    'allow_barcode_refund_lock': record.allow_barcode_refund_lock,
                    'refund_lock_barcode_code': record.refund_lock_barcode_code,
                })

    @api.onchange('allow_barcode_refund_lock')
    def _onchange_allow_barcode_refund_lock(self):
        if self.allow_barcode_refund_lock:
            if not self.refund_lock_barcode_code:
                self.refund_lock_barcode_code = self._generate_random_code("RF")
        else:
            self.refund_lock_barcode_code = ''

    @api.depends('pos_config_id')
    def _compute_manager_lock(self):
        for record in self:
            if record.pos_config_id:
                record.allow_barcode_manager_lock = record.pos_config_id.allow_barcode_manager_lock
                record.manager_lock_barcode_code = record.pos_config_id.manager_lock_barcode_code
            else:
                record.allow_barcode_manager_lock = False
                record.manager_lock_barcode_code = ''

    def _inverse_manager_lock(self):
        for record in self:
            if record.pos_config_id:
                _logger.info("Writing manager lock settings to POS config_____________________")
                record.pos_config_id.write({
                    'allow_barcode_manager_lock': record.allow_barcode_manager_lock,
                    'manager_lock_barcode_code': record.manager_lock_barcode_code,
                })


    @api.depends('pos_config_id')
    def _compute_price_lock(self):
        for record in self:
            if record.pos_config_id:
                record.price_lock = record.pos_config_id.price_lock_password or ''
                record.allow_barcode_price_lock = record.pos_config_id.allow_barcode_price_lock
                record.price_lock_barcode_code = record.pos_config_id.price_lock_barcode_code or ''
            else:
                record.price_lock = ''
                record.allow_barcode_price_lock = False
                record.price_lock_barcode_code = ''

    @api.depends('pos_config_id')
    def _compute_discount_lock(self):
        for record in self:
            if record.pos_config_id:
                record.discount_lock = record.pos_config_id.discount_lock_password or ''
                record.allow_barcode_discount_lock = record.pos_config_id.allow_barcode_discount_lock
                record.discount_lock_barcode_code = record.pos_config_id.discount_lock_barcode_code or ''
            else:
                record.discount_lock = ''
                record.allow_barcode_discount_lock = False
                record.discount_lock_barcode_code = ''

    def _inverse_price_lock(self):
        for record in self:
            if record.pos_config_id:
                record.pos_config_id.write({
                    'price_lock_password': record.price_lock,
                    'lock_price': record.lock_price,
                    'allow_barcode_price_lock': record.allow_barcode_price_lock,
                    'price_lock_barcode_code': record.price_lock_barcode_code,
                })

    def _inverse_discount_lock(self):
        for record in self:
            if record.pos_config_id:
                record.pos_config_id.write({
                    'discount_lock_password': record.discount_lock,
                    'lock_discount': record.lock_discount,
                    'allow_barcode_discount_lock': record.allow_barcode_discount_lock,
                    'discount_lock_barcode_code': record.discount_lock_barcode_code,
                })

    @api.constrains('price_lock', 'discount_lock')
    def _check_integer_password(self):
        for record in self:
            for field in ['price_lock', 'discount_lock']:
                value = getattr(record, field)
                if value and not value.isdigit():
                    raise ValidationError(f"{field.replace('_', ' ').title()} must be a valid integer.")

    def set_values(self):
        super(ResConfigSettings, self).set_values()
        for record in self:
            if record.pos_config_id:
                record.pos_config_id.write({
                    'lock_price': record.lock_price,
                    'lock_discount': record.lock_discount,
                    'price_lock_password': record.price_lock,
                    'discount_lock_password': record.discount_lock,
                    'allow_barcode_price_lock': record.allow_barcode_price_lock,
                    'allow_barcode_discount_lock': record.allow_barcode_discount_lock,
                    'price_lock_barcode_code': record.price_lock_barcode_code,
                    'discount_lock_barcode_code': record.discount_lock_barcode_code,
                    'allow_barcode_manager_lock': record.allow_barcode_manager_lock,
                    'manager_lock_barcode_code': record.manager_lock_barcode_code,
                    'allow_barcode_refund_lock': record.allow_barcode_refund_lock,  # NEW
                    'refund_lock_barcode_code': record.refund_lock_barcode_code,  # NEW
                })

    @api.onchange('allow_barcode_price_lock')
    def _onchange_allow_barcode_price_lock(self):
        if self.allow_barcode_price_lock:  # enabled
            self.price_lock_barcode_code = self._generate_random_code("PR")
        else:  # disabled → clear code
            self.price_lock_barcode_code = ''

    @api.onchange('allow_barcode_discount_lock')
    def _onchange_allow_barcode_discount_lock(self):
        if self.allow_barcode_discount_lock:  # enabled
            self.discount_lock_barcode_code = self._generate_random_code("DS")
        else:  # disabled → clear code
            self.discount_lock_barcode_code = ''

    @api.onchange('allow_barcode_manager_lock')
    def _onchange_allow_barcode_manager_lock(self):
        if self.allow_barcode_manager_lock:
            if not self.manager_lock_barcode_code :
                self.manager_lock_barcode_code = self._generate_random_code("MG")
        else:
            self.manager_lock_barcode_code = ''

    def _generate_random_code(self, prefix):
        """Generate short random code"""
        return f"{prefix}-{secrets.token_hex(6).upper()}"

    def action_download_barcode(self):
        """Generate PDF with barcode(s)"""
        self.ensure_one()
        buffer = BytesIO()
        c = canvas.Canvas(buffer, pagesize=A4)
        y = 750

        if self.barcode_lock_option in ['price', 'both'] and self.price_lock_barcode_code:
            barcode = code128.Code128(self.price_lock_barcode_code, barHeight=40)
            barcode.drawOn(c, 100, y)
            c.drawString(100, y + 50, f"Price Lock: {self.price_lock_barcode_code}")
            y -= 120

        if self.barcode_lock_option in ['discount', 'both'] and self.discount_lock_barcode_code:
            barcode = code128.Code128(self.discount_lock_barcode_code, barHeight=40)
            barcode.drawOn(c, 100, y)
            c.drawString(100, y + 50, f"Discount Lock: {self.discount_lock_barcode_code}")
            y -= 120

        if self.barcode_lock_option in ['manager'] and self.manager_lock_barcode_code:
            barcode = code128.Code128(self.manager_lock_barcode_code, barHeight=40)
            barcode.drawOn(c, 100, y)
            c.drawString(100, y + 50, f"Remove Item from Cart (Manager): {self.manager_lock_barcode_code}")
            y -= 120

        # NEW: Refund barcode
        if self.barcode_lock_option in ['refund'] and self.refund_lock_barcode_code:
            barcode = code128.Code128(self.refund_lock_barcode_code, barHeight=40)
            barcode.drawOn(c, 100, y)
            c.drawString(100, y + 50, f"Refund (Manager): {self.refund_lock_barcode_code}")
            y -= 120

        c.showPage()
        c.save()

        pdf_data = buffer.getvalue()
        buffer.close()

        attachment = self.env['ir.attachment'].create({
            'name': "barcode_codes.pdf",
            'type': 'binary',
            'datas': base64.b64encode(pdf_data),
            'res_model': self._name,
            'res_id': self.id,
            'mimetype': 'application/pdf',
        })

        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }