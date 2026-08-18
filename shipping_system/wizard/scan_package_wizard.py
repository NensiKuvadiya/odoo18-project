# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError


class ScanPackageWizard(models.TransientModel):
    _name = 'scan.package.wizard'
    _description = 'Scan Package Wizard'

    barcode = fields.Char(
        string='Scan Barcode',
        help='Scan or enter package barcode',
        required=True
    )

    operation_type = fields.Selection([
        ('ship', 'Ship Package'),
        ('receive', 'Receive Package'),
    ], string='Operation Type', required=True, default='ship')

    package_id = fields.Many2one(
        'air.freight.package',
        string='Scanned Package',
        readonly=True
    )

    # Shipment details (for shipping operation)
    shipment_id = fields.Many2one(
        'air.freight.shipment',
        string='Shipment',
        domain="[('state', '=', 'draft')]"
    )

    pallet_numbers = fields.Char(string='Pallet', default='Pallet #4',)

    # Package info display
    consignee = fields.Char(string='Consignee', related='package_id.consignee.name', readonly=True)
    description = fields.Char(string='Description', related='package_id.description', readonly=True)
    weight = fields.Float(string='Weight', related='package_id.weight', readonly=True)
    carrier_type = fields.Selection(related='package_id.carrier_type', readonly=True)

    # State management
    state = fields.Selection([
        ('scan', 'Scan Package'),
        ('confirm', 'Confirm Details'),
    ], default='scan')

    def action_scan(self):
        """Process barcode scan"""
        self.ensure_one()

        if not self.barcode:
            raise UserError(_('Please enter or scan a barcode!'))

        # Search for package by warehouse receipt number or tracking number
        package = self.env['air.freight.package'].search([
            '|',
            ('warehouse_receipt_number', '=', self.barcode),
            ('tracking_number', '=', self.barcode)
        ], limit=1)

        if not package:
            raise UserError(_('Package with barcode "%s" not found!') % self.barcode)

        # Validate based on operation type
        if self.operation_type == 'ship':
            if package.shipping_status not in ['in_warehouse', 'on_hold']:
                raise UserError(_('Package "%s" is already shipped!') % package.warehouse_receipt_number)
        elif self.operation_type == 'receive':
            if package.shipping_status != 'shipped':
                raise UserError(_('Package "%s" is not shipped!') % package.warehouse_receipt_number)

        self.package_id = package
        self.state = 'confirm'

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'scan.package.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'context': self.env.context,
        }

    def action_process(self):
        """Process the scanned package"""
        self.ensure_one()

        if not self.package_id:
            # Try to scan first
            return self.action_scan()

        if self.operation_type == 'ship':
            return self._ship_package()
        elif self.operation_type == 'receive':
            return self._receive_package()

    def _ship_package(self):
        """Ship the scanned package"""
        if not self.pallet_numbers:
            raise UserError(_('Please enter pallet number!'))

        if not self.shipment_id:
            # Create new shipment
            carrier_type = 'sea' if self.package_id.carrier_type == 'ocean' else self.package_id.carrier_type
            shipment = self.env['air.freight.shipment'].create({
                'shipment_date': fields.Date.context_today(self),
                'pallet_numbers': self.pallet_numbers,
                'carrier_type': carrier_type,
                'notes': _('Scanned package shipment'),
            })
        else:
            shipment = self.shipment_id

        # Assign package to shipment
        self.package_id.write({
            'shipment_id': shipment.id,
            'shipping_status': 'shipped'
        })

        # Confirm shipment
        if shipment.state == 'draft':
            shipment.action_confirm_shipment()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Package %s shipped successfully in %s!') % (
                    self.package_id.warehouse_receipt_number,
                    shipment.shipment_name
                ),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'}
            }
        }

    def _receive_package(self):
        """Receive the scanned package"""
        self.package_id.write({
            'shipping_status': 'in_warehouse',
            'shipment_id': False,
        })

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Package %s received successfully!') % self.package_id.warehouse_receipt_number,
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'}
            }
        }