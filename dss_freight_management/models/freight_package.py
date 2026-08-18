# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
import barcode
# from barcode.writer import ImageWriter
import base64
from io import BytesIO


class FreightPackage(models.Model):
    _name = 'freight.package'
    _description = 'Freight Package'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _rec_name = 'display_name'

    # Basic Information
    name = fields.Char(
        string='ID / Warehouse Receipt Number',
        required=True,
        copy=False,
        readonly=True,
        default='New',
        tracking=True
    )
    display_name = fields.Char(
        string='Display Name',
        compute='_compute_display_name',
        store=True
    )
    register_date = fields.Date(
        string='Register Date',
        default=fields.Date.context_today,
        required=True,
        tracking=True
    )
    
    # Consignee & Shipping Details
    consignee_id = fields.Many2one(
        'res.partner',
        string='Consignee',
        required=True,
        tracking=True,
    )
    description = fields.Char(
        string='Description',
        tracking=True
    )
    
    # Carrier Information
    carrier_id = fields.Many2one(
        'res.partner',
        string='Carrier',
        tracking=True,
    )
    supplier_id = fields.Many2one(
        'res.partner',
        string='Supplier',
        tracking=True,
    )
    tracking_number = fields.Char(
        string='Tracking Number',
        tracking=True
    )
    
    # Package Details
    length = fields.Float(string='Length (in)', tracking=True)
    width = fields.Float(string='Width (in)', tracking=True)
    height = fields.Float(string='Height (in)', tracking=True)
    
    dimensions = fields.Char(
        string='Dimensions',
        compute='_compute_dimensions',
        store=True
    )
    
    weight = fields.Float(
        string='Weight (lb)',
        required=True,
        tracking=True
    )
    volumetric_weight = fields.Float(
        string='Volumetric Weight',
        compute='_compute_volumetric_weight',
        store=True
    )
    volume = fields.Float(
        string='Volume (in³)',
        compute='_compute_volume',
        store=True
    )
    cubic_feet = fields.Float(
        string='Cubic Feet',
        compute='_compute_cubic_feet',
        store=True
    )
    
    # Package Type
    package_type = fields.Selection([
        ('bag', 'Bag'),
        ('box', 'Box'),
        ('pallet', 'Pallet'),
        ('envelope', 'Envelope'),
        ('crate', 'Crate'),
    ], string='Package Type', required=True, default='box', tracking=True)
    
    carrier_type = fields.Selection([
        ('air', 'Air Freight'),
        ('ocean', 'Ocean Freight'),
    ], string='Carrier Type', required=True, default='air', tracking=True)
    
    # Status & Shipment
    shipping_status = fields.Selection([
        ('in_warehouse', 'In WareHouse'),
        ('shipped', 'Already Shipped'),
        ('on_hold', 'On Hold'),
        ('received', 'Received'),
    ], string='Shipping Status', default='in_warehouse', required=True, tracking=True)
    
    shipment_id = fields.Many2one(
        'freight.shipment',
        string='Shipment',
        tracking=True,
        ondelete='restrict'
    )
    pallet_id = fields.Many2one(
        'freight.pallet',
        string='Pallet',
        tracking=True
    )
    
    # Additional Information
    remarks = fields.Text(string='Remarks')
    image_ids = fields.Many2many(
        'ir.attachment',
        'freight_package_image_rel',
        'package_id',
        'attachment_id',
        string='Images'
    )
    
    # Barcode
    barcode_data = fields.Char(
        string='Barcode Data',
        compute='_compute_barcode_data',
        store=True
    )
    barcode_image = fields.Binary(
        string='Barcode Image',
        compute='_compute_barcode_image',
        store=True
    )
    
    # Send Email
    send_email = fields.Boolean(string='Send Email', default=False)
    
    # Company
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )

    @api.model
    def create(self, vals):
        if vals.get('name', 'New') == 'New':
            # Get carrier type for sequence
            carrier_type = vals.get('carrier_type', 'air')
            if carrier_type == 'air':
                vals['name'] = self.env['ir.sequence'].next_by_code('freight.package.air') or 'New'
            else:
                vals['name'] = self.env['ir.sequence'].next_by_code('freight.package.ocean') or 'New'
        
        result = super(FreightPackage, self).create(vals)
        
        # Send email if checkbox is checked
        if result.send_email and result.consignee_id.email:
            result._send_registration_email()
        
        return result

    def write(self, vals):
        result = super(FreightPackage, self).write(vals)
        
        # Send email if checkbox is checked
        if vals.get('send_email') and self.consignee_id.email:
            self._send_registration_email()
        
        return result

    @api.depends('name', 'consignee_id')
    def _compute_display_name(self):
        for record in self:
            if record.consignee_id:
                record.display_name = f"{record.name} - {record.consignee_id.name}"
            else:
                record.display_name = record.name

    @api.depends('length', 'width', 'height')
    def _compute_dimensions(self):
        for record in self:
            if record.length or record.width or record.height:
                l = record.length or 0
                w = record.width or 0
                h = record.height or 0
                record.dimensions = f"{l} x {w} x {h} in"
            else:
                record.dimensions = "0 x 0 x 0 in"

    @api.depends('length', 'width', 'height')
    def _compute_volume(self):
        for record in self:
            record.volume = (record.length or 0) * (record.width or 0) * (record.height or 0)

    @api.depends('volume')
    def _compute_cubic_feet(self):
        for record in self:
            # 1 cubic foot = 1728 cubic inches
            record.cubic_feet = record.volume / 1728 if record.volume else 0

    @api.depends('length', 'width', 'height')
    def _compute_volumetric_weight(self):
        for record in self:
            # Volumetric weight formula for air freight: (L x W x H) / 166
            if record.length and record.width and record.height:
                record.volumetric_weight = (record.length * record.width * record.height) / 166
            else:
                record.volumetric_weight = 0

    @api.depends('name')
    def _compute_barcode_data(self):
        for record in self:
            if record.name and record.name != 'New':
                # Format: (00) 0 04000000 000048284 2
                # Extract numeric part from name
                numeric_id = ''.join(filter(str.isdigit, record.name))
                record.barcode_data = f"(00) 0 04000000 {numeric_id.zfill(9)} 2"
            else:
                record.barcode_data = False

    @api.depends('barcode_data')
    def _compute_barcode_image(self):
        for record in self:
            if record.barcode_data and record.name != 'New':
                try:
                    # Generate Code128 barcode
                    numeric_part = ''.join(filter(str.isdigit, record.name))
                    barcode_value = f"0004000000{numeric_part.zfill(9)}2"
                    
                    CODE128 = barcode.get_barcode_class('code128')
                    rv = BytesIO()
                    CODE128(barcode_value, writer=ImageWriter()).write(rv)
                    record.barcode_image = base64.b64encode(rv.getvalue())
                except Exception:
                    record.barcode_image = False
            else:
                record.barcode_image = False

    def action_ship_package(self):
        """Open wizard to ship package"""
        self.ensure_one()
        return {
            'name': _('Ship Package'),
            'type': 'ir.actions.act_window',
            'res_model': 'ship.package.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_package_ids': [(6, 0, self.ids)],
                'default_carrier_type': self.carrier_type,
            }
        }

    def action_print_label(self):
        """Print package label"""
        self.ensure_one()
        return self.env.ref('dss_freight_management.action_report_package_label').report_action(self)

    def action_view_shipment(self):
        """View related shipment"""
        self.ensure_one()
        if self.shipment_id:
            return {
                'name': _('Shipment'),
                'type': 'ir.actions.act_window',
                'res_model': 'freight.shipment',
                'view_mode': 'form',
                'res_id': self.shipment_id.id,
            }

    def _send_registration_email(self):
        """Send package registration email to consignee"""
        template = self.env.ref('dss_freight_management.email_template_package_registration', raise_if_not_found=False)
        if template:
            for record in self:
                template.send_mail(record.id, force_send=True)

    # @api.constrains('weight')
    # def _check_weight(self):
    #     for record in self:
    #         if record.weight <= 0:
    #             raise ValidationError(_('Weight must be greater than 0'))

    def action_set_on_hold(self):
        """Set package status to On Hold"""
        self.write({'shipping_status': 'on_hold'})

    def action_release_from_hold(self):
        """Release package from On Hold status"""
        self.write({'shipping_status': 'in_warehouse'})

    def action_mark_received(self):
        """Mark package as received"""
        self.write({'shipping_status': 'received'})
