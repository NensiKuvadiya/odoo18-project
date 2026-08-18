# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class FreightShipment(models.Model):
    _name = 'freight.shipment'
    _description = 'Freight Shipment / Manifest'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'shipment_date desc, id desc'

    name = fields.Char(
        string='Shipment Number',
        required=True,
        copy=False,
        readonly=True,
        default='New',
        tracking=True
    )
    description = fields.Char(
        string='Description',
        compute='_compute_description',
        store=True,
        tracking=True
    )
    
    shipment_date = fields.Date(
        string='Shipment Date',
        default=fields.Date.context_today,
        required=True,
        tracking=True
    )
    
    carrier_type = fields.Selection([
        ('air', 'Air Freight'),
        ('ocean', 'Ocean Freight'),
    ], string='Carrier Type', required=True, default='air', tracking=True)
    
    supplier_id = fields.Many2one(
        'res.partner',
        string='Supplier',
        tracking=True,
    )
    
    shipper_id = fields.Many2one(
        'res.partner',
        string='Shipper',
        default=lambda self: self.env.company.partner_id,
        required=True,
        tracking=True
    )
    
    # Shipment Details
    booking_number = fields.Char(string='Booking Number', tracking=True)
    seal_number = fields.Char(string='Seal Number', tracking=True)
    
    transit_time = fields.Integer(
        string='Transit Time (days)',
        compute='_compute_transit_time',
        store=True
    )
    
    # Packages & Pallets
    package_ids = fields.One2many(
        'freight.package',
        'shipment_id',
        string='Packages'
    )
    package_count = fields.Integer(
        string='Package Count',
        compute='_compute_package_count',
        store=True
    )
    
    pallet_ids = fields.One2many(
        'freight.pallet',
        'shipment_id',
        string='Pallets'
    )
    pallet_numbers = fields.Char(
        string='Pallet Numbers',
        help='e.g., Pallet #1'
    )
    
    # Totals
    total_weight = fields.Float(
        string='Total Weight (lb)',
        compute='_compute_totals',
        store=True
    )
    total_volume = fields.Float(
        string='Total Volume (ft³)',
        compute='_compute_totals',
        store=True
    )
    
    # Status
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('shipped', 'Shipped'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', required=True, tracking=True)
    
    # Additional Info
    notes = fields.Text(string='Notes')
    
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )

    @api.model
    def create(self, vals):
        if vals.get('name', 'New') == 'New':
            carrier_type = vals.get('carrier_type', 'air')
            if carrier_type == 'air':
                vals['name'] = self.env['ir.sequence'].next_by_code('freight.shipment.air') or 'New'
            else:
                vals['name'] = self.env['ir.sequence'].next_by_code('freight.shipment.ocean') or 'New'
        
        return super(FreightShipment, self).create(vals)

    @api.depends('name', 'shipment_date', 'carrier_type', 'booking_number')
    def _compute_description(self):
        for record in self:
            parts = []
            if record.carrier_type == 'air':
                parts.append('Air Freight')
            else:
                parts.append('Ocean Freight')
            
            if record.shipment_date:
                parts.append(record.shipment_date.strftime('%Y-%m-%d'))
            
            if record.name and record.name != 'New':
                parts.append(record.name)
            
            if record.booking_number:
                parts.append(f"Booking#{record.booking_number}")
            
            if record.seal_number:
                parts.append(f"Seal#{record.seal_number}")
            
            record.description = ' '.join(parts)

    @api.depends('package_ids')
    def _compute_package_count(self):
        for record in self:
            record.package_count = len(record.package_ids)

    @api.depends('package_ids.weight', 'package_ids.cubic_feet')
    def _compute_totals(self):
        for record in self:
            record.total_weight = sum(record.package_ids.mapped('weight'))
            record.total_volume = sum(record.package_ids.mapped('cubic_feet'))

    @api.depends('shipment_date')
    def _compute_transit_time(self):
        for record in self:
            # Default transit time based on carrier type
            if record.carrier_type == 'air':
                record.transit_time = 3  # 3 days for air freight
            else:
                record.transit_time = 21  # 21 days for ocean freight

    def action_confirm(self):
        """Confirm shipment"""
        for record in self:
            if not record.package_ids:
                raise ValidationError(_('Cannot confirm shipment without packages.'))
            
            record.write({'state': 'confirmed'})
            # Update package status
            record.package_ids.write({'shipping_status': 'shipped'})

    def action_cancel(self):
        """Cancel shipment"""
        self.write({'state': 'cancelled'})
        # Reset package shipment
        self.package_ids.write({
            'shipment_id': False,
            'shipping_status': 'in_warehouse'
        })

    def action_draft(self):
        """Set to draft"""
        self.write({'state': 'draft'})

    def action_print_manifest(self):
        """Print shipment manifest"""
        self.ensure_one()
        return self.env.ref('dss_freight_management.action_report_shipment_manifest').report_action(self)

    def action_view_packages(self):
        """View shipment packages"""
        self.ensure_one()
        return {
            'name': _('Shipment Packages'),
            'type': 'ir.actions.act_window',
            'res_model': 'freight.package',
            'view_mode': 'tree,form',
            'domain': [('shipment_id', '=', self.id)],
            'context': {'default_shipment_id': self.id}
        }

    @api.constrains('package_ids')
    def _check_packages_carrier_type(self):
        """Ensure all packages have same carrier type as shipment"""
        for record in self:
            if record.package_ids:
                different_carrier = record.package_ids.filtered(
                    lambda p: p.carrier_type != record.carrier_type
                )
                if different_carrier:
                    raise ValidationError(_(
                        'All packages must have the same carrier type as the shipment. '
                        'Found packages with different carrier type: %s'
                    ) % ', '.join(different_carrier.mapped('name')))
