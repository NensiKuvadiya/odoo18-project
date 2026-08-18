# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class ShipPackageWizard(models.TransientModel):
    _name = 'ship.package.wizard'
    _description = 'Ship Package Wizard'

    package_ids = fields.Many2many(
        'freight.package',
        string='Packages to Ship',
        required=True
    )
    
    carrier_type = fields.Selection([
        ('air', 'Air Freight'),
        ('ocean', 'Ocean Freight'),
    ], string='Carrier Type', required=True, default='air')
    
    shipment_id = fields.Many2one(
        'freight.shipment',
        string='Existing Shipment',
        domain="[('state', '=', 'draft'), ('carrier_type', '=', carrier_type)]"
    )
    
    create_new_shipment = fields.Boolean(
        string='Create New Shipment',
        default=True
    )
    
    # New Shipment Details
    shipment_date = fields.Date(
        string='Shipment Date',
        default=fields.Date.context_today
    )
    
    supplier_id = fields.Many2one(
        'res.partner',
        string='Supplier',
    )
    
    # Pallet Assignment
    pallet_id = fields.Many2one(
        'freight.pallet',
        string='Assign to Pallet',
        domain="[('shipment_id', '=', shipment_id)]"
    )
    
    pallet_number = fields.Char(
        string='New Pallet Number',
        default='Pallet #1'
    )
    
    create_new_pallet = fields.Boolean(
        string='Create New Pallet',
        default=False
    )

    @api.onchange('create_new_shipment')
    def _onchange_create_new_shipment(self):
        if self.create_new_shipment:
            self.shipment_id = False
        else:
            self.supplier_id = False
            self.shipment_date = False

    @api.onchange('shipment_id')
    def _onchange_shipment_id(self):
        if self.shipment_id:
            self.carrier_type = self.shipment_id.carrier_type

    @api.onchange('create_new_pallet')
    def _onchange_create_new_pallet(self):
        if self.create_new_pallet:
            self.pallet_id = False

    def action_ship_packages(self):
        """Ship selected packages"""
        self.ensure_one()
        
        # Validate packages
        if not self.package_ids:
            raise ValidationError(_('Please select at least one package to ship.'))
        
        # Check all packages have same carrier type
        carrier_types = self.package_ids.mapped('carrier_type')
        if len(set(carrier_types)) > 1:
            raise ValidationError(_('All selected packages must have the same carrier type.'))
        
        # Check packages are in warehouse
        not_in_warehouse = self.package_ids.filtered(lambda p: p.shipping_status != 'in_warehouse')
        if not_in_warehouse:
            raise ValidationError(_(
                'Following packages are not in warehouse: %s'
            ) % ', '.join(not_in_warehouse.mapped('name')))
        
        # Create or use shipment
        if self.create_new_shipment:
            shipment = self.env['freight.shipment'].create({
                'carrier_type': self.carrier_type,
                'shipment_date': self.shipment_date,
                'supplier_id': self.supplier_id.id if self.supplier_id else False,
            })
        else:
            if not self.shipment_id:
                raise ValidationError(_('Please select a shipment or create a new one.'))
            shipment = self.shipment_id
        
        # Create or use pallet
        pallet = False
        if self.create_new_pallet:
            pallet = self.env['freight.pallet'].create({
                'name': self.pallet_number,
                'shipment_id': shipment.id,
            })
        elif self.pallet_id:
            pallet = self.pallet_id
        
        # Update packages
        self.package_ids.write({
            'shipment_id': shipment.id,
            'pallet_id': pallet.id if pallet else False,
        })
        
        return {
            'name': _('Shipment'),
            'type': 'ir.actions.act_window',
            'res_model': 'freight.shipment',
            'view_mode': 'form',
            'res_id': shipment.id,
            'target': 'current',
        }
