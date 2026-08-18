# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
import random
import base64
import io


class AirFreightPackage(models.Model):
    _name = 'air.freight.package'
    _description = 'Air Freight Package'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'register_date desc, id desc'
    _rec_name = 'warehouse_receipt_number'

    # Basic Information
    warehouse_receipt_number = fields.Char(
        string='ID / Warehouse Receipt Number',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New')
    )

    # NEW FIELD: Random Barcode Number
    barcode_number = fields.Char(
        string='Barcode Number',
        readonly=True,
        copy=False,
        help='Auto-generated barcode number for scanning'
    )

    # Clean barcode for image generation (no spaces)
    barcode_clean = fields.Char(
        string='Clean Barcode',
        compute='_compute_barcode_clean',
        store=True,
        help='Barcode without spaces for image generation'
    )

    # NEW: Barcode image as binary field
    barcode_image = fields.Binary(
        string='Barcode Image',
        compute='_compute_barcode_image',
        store=True,
        help='Generated barcode image'
    )

    register_date = fields.Date(
        string='Register Date',
        required=True,
        default=fields.Date.context_today
    )

    consignee = fields.Many2one(
        'res.partner',
        string='Consignee',
        required=True,
        help='Name of the person or company receiving the package'
    )

    description = fields.Char(
        string='Description',
        required=True,
        help='Package contents description'
    )

    # Shipping Details
    carrier = fields.Many2one('delivery.carrier', 'Carrier', required=False)
    supplier = fields.Char(string='Supplier')

    tracking_number = fields.Char(
        string='Tracking Number',
        help='Carrier tracking number'
    )

    # Package Dimensions
    length = fields.Float(
        string='Length (in)',
        digits=(10, 2),
        help='Package length in inches'
    )

    width = fields.Float(
        string='Width (in)',
        digits=(10, 2),
        help='Package width in inches'
    )

    height = fields.Float(
        string='Height (in)',
        digits=(10, 2),
        help='Package height in inches'
    )

    dimensions = fields.Char(
        string='Dimensions',
        compute='_compute_dimensions',
        store=True,
        help='Dimensions in L × W × H format'
    )

    # Package Measurements
    volume = fields.Float(
        string='Volume (in³)',
        digits=(10, 2),
        default=0.0,
        compute='_compute_volume',
        store=True
    )

    weight = fields.Float(
        string='Weight (lb)',
        digits=(10, 2),
        required=True,
        default=0.0
    )

    volumetric_weight = fields.Float(
        string='Volumetric Weight',
        digits=(10, 2),
        compute='_compute_volumetric_weight',
        store=True
    )

    cubic_feet = fields.Float(
        string='Cubic Feet',
        digits=(10, 2),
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
        ('other', 'Other'),
    ], string='Package Type', default='bag', required=True)

    carrier_type = fields.Selection([
        ('air', 'Air Freight'),
        ('ocean', 'Ocean Freight'),
    ], string='Carrier Type', default='air', required=True)

    # Status
    shipping_status = fields.Selection([
        ('in_warehouse', 'In WareHouse'),
        ('on_hold', 'On Hold'),
        ('shipped', 'Already Shipped'),
    ], string='Shipping Status', default='in_warehouse', required=True)

    # Additional Information
    remarks = fields.Text(string='Remarks')

    # Images
    image_ids = fields.Many2many(
        'ir.attachment',
        'package_image_rel',
        'package_id',
        'attachment_id',
        string='Images'
    )

    # Shipment Reference
    shipment_id = fields.Many2one(
        'air.freight.shipment',
        string='Shipment',
        readonly=True,
    )

    pallet_number = fields.Char(
        string='Pallet',
        readonly=True,
        compute='_compute_pallet_info',
        store=True
    )

    # Computed State
    state = fields.Selection([
        ('draft', 'Draft'),
        ('in_warehouse', 'In Warehouse'),
        ('on_hold', 'On Hold'),
        ('shipped', 'Shipped'),
    ], string='State', default='draft', compute='_compute_state', store=True)

    def _generate_barcode_number(self, warehouse_number):
        """
        Generate a random barcode number in format: (00) 0 0400000 00048962 9
        Format: (00) 0 [7-digit random] [warehouse number padded to 8 digits] [check digit]
        """
        # Get warehouse number digits only
        warehouse_digits = ''.join(filter(str.isdigit, str(warehouse_number)))

        # Pad to 8 digits
        warehouse_padded = warehouse_digits.zfill(8)

        # Generate random 7-digit number
        random_part = str(random.randint(1000000, 9999999))

        # Combine: 0 + random7digits + warehouse8digits
        barcode_base = '0' + random_part + warehouse_padded

        # Calculate check digit (simple modulo 10)
        check_digit = str(sum(int(d) for d in barcode_base) % 10)

        # Format: (00) 0 0400000 00048962 9
        barcode_formatted = f"(00) 0 {random_part} {warehouse_padded} {check_digit}"

        return barcode_formatted

    @api.depends('barcode_number')
    def _compute_barcode_clean(self):
        """Remove spaces and parentheses for barcode image generation"""
        for package in self:
            if package.barcode_number:
                # Remove spaces, parentheses
                package.barcode_clean = package.barcode_number.replace(' ', '').replace('(', '').replace(')', '')
            else:
                package.barcode_clean = False

    @api.depends('barcode_clean', 'warehouse_receipt_number')
    def _compute_barcode_image(self):
        """Generate barcode image as base64"""
        for package in self:
            try:
                # Import barcode library
                from barcode import Code128
                from barcode.writer import ImageWriter

                # Get barcode value
                barcode_value = package.barcode_clean or package.warehouse_receipt_number

                if barcode_value:
                    # Create barcode
                    output = io.BytesIO()
                    Code128(barcode_value, writer=ImageWriter()).write(output, {
                        'module_height': 10.0,
                        'module_width': 0.3,
                        'quiet_zone': 2.0,
                        'font_size': 0,  # No text under barcode
                        'text_distance': 1.0,
                    })

                    # Convert to base64
                    package.barcode_image = base64.b64encode(output.getvalue())
                else:
                    package.barcode_image = False
            except Exception:
                # Fallback if barcode library not available
                package.barcode_image = False

    @api.depends('length', 'width', 'height')
    def _compute_dimensions(self):
        for package in self:
            if package.length and package.width and package.height:
                package.dimensions = f"{package.length} × {package.width} × {package.height}"
            else:
                package.dimensions = "0 × 0 × 0"

    @api.depends('length', 'width', 'height')
    def _compute_volume(self):
        for package in self:
            if package.length and package.width and package.height:
                package.volume = package.length * package.width * package.height
            else:
                package.volume = 0.0

    @api.depends('volume')
    def _compute_cubic_feet(self):
        for package in self:
            # Convert cubic inches to cubic feet (1728 cubic inches = 1 cubic foot)
            package.cubic_feet = package.volume / 1728.0 if package.volume else 0.0

    @api.depends('volume')
    def _compute_volumetric_weight(self):
        for package in self:
            # Volumetric weight calculation (volume / 166 for air freight)
            if package.volume > 0:
                package.volumetric_weight = package.volume / 166.0
            else:
                package.volumetric_weight = 0.0

    @api.depends('shipping_status')
    def _compute_state(self):
        for record in self:
            if record.shipping_status == 'in_warehouse':
                record.state = 'in_warehouse'
            elif record.shipping_status == 'on_hold':
                record.state = 'on_hold'
            elif record.shipping_status == 'shipped':
                record.state = 'shipped'
            else:
                record.state = 'draft'

    @api.depends('shipment_id', 'shipment_id.pallet_numbers')
    def _compute_pallet_info(self):
        for record in self:
            if record.shipment_id and record.shipment_id.pallet_numbers:
                record.pallet_number = record.shipment_id.pallet_numbers
            else:
                record.pallet_number = ''

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('warehouse_receipt_number', _('New')) == _('New'):
                carrier_type = vals.get('carrier_type', 'air')
                if carrier_type == 'ocean':
                    sequence_code = 'ocean.freight.package'
                else:
                    sequence_code = 'air.freight.package'

                vals['warehouse_receipt_number'] = self.env['ir.sequence'].next_by_code(
                    sequence_code) or _('New')

            # Generate barcode number automatically
            if vals.get('warehouse_receipt_number'):
                vals['barcode_number'] = self._generate_barcode_number(vals['warehouse_receipt_number'])

        records = super(AirFreightPackage, self).create(vals_list)

        # ── Send confirmation email to consignee ──────────────────────
        for record in records:
            record._send_registration_confirmation_email()

        return records

    def _send_registration_confirmation_email(self):
        """
        Send automated confirmation email to the consignee after
        package registration is saved to DSS database.
        """
        self.ensure_one()

        # Only send if consignee has an email address
        if not self.consignee or not self.consignee.email:
            return

        # Fetch the email template
        template = self.env.ref(
            'shipping_system.email_template_package_registered',
            raise_if_not_found=False
        )

        if template:
            try:
                template.send_mail(
                    self.id,
                    force_send=True,
                    raise_exception=False,
                )
                # Log note in chatter
                self.message_post(
                    body=_(
                        '📧 Confirmation email sent to %s (%s)'
                    ) % (self.consignee.name, self.consignee.email),
                    message_type='notification',
                    subtype_xmlid='mail.mt_note',
                )
            except Exception as e:
                # Log error in chatter instead of crashing
                self.message_post(
                    body=_('Could not send confirmation email: %s') % str(e),
                    message_type='notification',
                    subtype_xmlid='mail.mt_note',
                )

    def action_ship_package(self):
        """Open wizard to ship single package"""
        self.ensure_one()

        if self.shipping_status not in ['in_warehouse', 'on_hold']:
            raise ValidationError(_('Only packages in warehouse or on hold can be shipped.'))

        return {
            'name': _('Ship Package'),
            'type': 'ir.actions.act_window',
            'res_model': 'ship.packages.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_package_ids': [(6, 0, [self.id])],
                'default_carrier_type': 'sea' if self.carrier_type == 'ocean' else self.carrier_type,
            }
        }

    def action_bulk_ship(self):
        """Action to ship multiple packages - opens wizard"""
        warehouse_packages = self.filtered(
            lambda p: p.shipping_status in ['in_warehouse', 'on_hold']
        )

        if not warehouse_packages:
            raise ValidationError(_('Please select packages that are in warehouse or on hold.'))

        # Determine carrier type from first package
        first_carrier = warehouse_packages[0].carrier_type
        carrier_type = 'sea' if first_carrier == 'ocean' else first_carrier

        return {
            'name': _('Ship Selected Packages'),
            'type': 'ir.actions.act_window',
            'res_model': 'ship.packages.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_package_ids': [(6, 0, warehouse_packages.ids)],
                'default_carrier_type': carrier_type,
            }
        }

    def action_return_to_warehouse(self):
        """Return shipped package back to warehouse"""
        for package in self:
            if package.shipment_id and package.shipment_id.state in ['confirmed', 'shipped']:
                raise ValidationError(_(
                    'Cannot return package from confirmed shipment. '
                    'Please cancel the shipment first.'
                ))
            package.write({
                'shipping_status': 'in_warehouse',
                'shipment_id': False,
            })
        return True

    def action_put_on_hold(self):
        """Put package on hold"""
        self.write({'shipping_status': 'on_hold'})
        return True

    def action_release_from_hold(self):
        """Release package from hold"""
        self.write({'shipping_status': 'in_warehouse'})
        return True

    def action_print_barcode(self):
        """Print package barcode label"""
        return self.env.ref('shipping_system.action_report_package_label').report_action(self)

    def action_scan_to_ship(self):
        """Open barcode scanner to ship package"""
        return {
            'name': _('Scan Package to Ship'),
            'type': 'ir.actions.act_window',
            'res_model': 'scan.package.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_operation_type': 'ship'}
        }

    def action_scan_to_receive(self):
        """Open barcode scanner to receive package"""
        return {
            'name': _('Scan Package to Receive'),
            'type': 'ir.actions.act_window',
            'res_model': 'scan.package.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_operation_type': 'receive'}
        }

    @api.constrains('weight')
    def _check_weight(self):
        for record in self:
            if record.weight < 0:
                raise ValidationError(_('Weight cannot be negative.'))

    @api.constrains('volume')
    def _check_volume(self):
        for record in self:
            if record.volume < 0:
                raise ValidationError(_('Volume cannot be negative.'))

    @api.constrains('length', 'width', 'height')
    def _check_dimensions(self):
        for record in self:
            if record.length < 0 or record.width < 0 or record.height < 0:
                raise ValidationError(_('Dimensions cannot be negative.'))