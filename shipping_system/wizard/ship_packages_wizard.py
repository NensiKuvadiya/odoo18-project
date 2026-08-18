# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class ShipPackagesWizard(models.TransientModel):
    _name = 'ship.packages.wizard'
    _description = 'Ship Multiple Packages Wizard'

    package_ids = fields.Many2many(
        'air.freight.package',
        string='Packages to Ship',
        required=True
    )

    shipment_date = fields.Date(
        string='Shipment Date',
        required=True,
        default=fields.Date.context_today
    )

    pallet_numbers = fields.Char(
        string='Pallet',
        help='e.g., Pallet #4',
        default='Pallet #4',
    )

    carrier_type = fields.Selection([
        ('air', 'Air Freight'),
        ('sea', 'Ocean'),
    ], string='Carrier Type', required=True)

    supplier_id = fields.Char(
        string='Supplier'
    )

    shipper = fields.Char(
        string='Shipper',
        required=True
    )

    transit_time = fields.Char(
        string='Transit Time',
        help='e.g., 3 days, 5-7 days'
    )

    notes = fields.Text(string='Shipment Notes')

    package_count = fields.Integer(
        string='Package Count',
        compute='_compute_package_stats',
        readonly=True
    )

    total_weight = fields.Float(
        string='Total Weight (lb)',
        compute='_compute_package_stats',
        readonly=True,
        digits=(10, 2)
    )

    total_volume = fields.Float(
        string='Total Volume (in³)',
        compute='_compute_package_stats',
        readonly=True,
        digits=(10, 2)
    )

    # Show available shipments
    shipment_id = fields.Many2one(
        'air.freight.shipment',
        string='Shipment',
        domain="[('state', '=', 'draft'), ('carrier_type', '=', carrier_type)]",
        help='Select existing shipment or create new one'
    )

    create_new_shipment = fields.Boolean(
        string='Create New Shipment',
        default=True
    )

    @api.depends('package_ids')
    def _compute_package_stats(self):
        for wizard in self:
            wizard.package_count = len(wizard.package_ids)
            wizard.total_weight = sum(wizard.package_ids.mapped('weight'))
            wizard.total_volume = sum(wizard.package_ids.mapped('volume'))

    @api.model
    def default_get(self, fields_list):
        res = super(ShipPackagesWizard, self).default_get(fields_list)

        active_ids = self._context.get('active_ids', [])
        if active_ids:
            packages = self.env['air.freight.package'].browse(active_ids)
            warehouse_packages = packages.filtered(
                lambda p: p.shipping_status in ['in_warehouse', 'on_hold']
            )
            if warehouse_packages:
                res['package_ids'] = [(6, 0, warehouse_packages.ids)]
                first_package_carrier = warehouse_packages[0].carrier_type
                res['carrier_type'] = 'sea' if first_package_carrier == 'ocean' else first_package_carrier

                # Auto-fill supplier only if all packages have the SAME supplier
                suppliers = warehouse_packages.mapped('supplier')
                # Remove False/empty values
                suppliers = [s for s in suppliers if s]

                # Only set if all packages have exactly the same supplier
                if len(set(suppliers)) == 1:
                    # All packages have the same supplier
                    res['supplier_id'] = suppliers[0]
                # else: leave blank if multiple different suppliers

        return res

    @api.onchange('create_new_shipment')
    def _onchange_create_new_shipment(self):
        if self.create_new_shipment:
            self.shipment_id = False

    @api.onchange('package_ids')
    def _onchange_package_ids(self):
        """Auto-fill supplier only if all packages have same supplier"""
        if self.package_ids:
            suppliers = self.package_ids.mapped('supplier')
            # Remove False/empty values
            suppliers = [s for s in suppliers if s]

            # Only auto-fill if all packages have exactly the same supplier
            if len(set(suppliers)) == 1:
                # All packages have the same supplier
                self.supplier_id = suppliers[0]
            else:
                # Multiple different suppliers or no suppliers - leave blank
                self.supplier_id = False

    def action_create_shipment(self):
        """Create shipment with selected packages"""
        self.ensure_one()

        if not self.package_ids:
            raise ValidationError(_('Please select at least one package to ship.'))

        non_warehouse = self.package_ids.filtered(
            lambda p: p.shipping_status not in ['in_warehouse', 'on_hold']
        )
        if non_warehouse:
            raise ValidationError(_(
                'Some packages are already shipped. '
                'Only packages in warehouse or on hold can be shipped.'
            ))

        if self.create_new_shipment or not self.shipment_id:
            # Create new shipment
            shipment = self.env['air.freight.shipment'].create({
                'shipment_date': self.shipment_date,
                'pallet_numbers': self.pallet_numbers,
                'carrier_type': self.carrier_type,
                'supplier_id': self.supplier_id,  # Now this is a Char field
                'shipper': self.shipper,
                'transit_time': self.transit_time,
                'notes': self.notes,
            })
        else:
            # Use existing shipment
            shipment = self.shipment_id

        # Assign packages to shipment
        self.package_ids.write({
            'shipment_id': shipment.id,
        })

        # Confirm shipment automatically
        shipment.action_confirm_shipment()

        # Show success message
        message = _('%s package(s) shipped successfully! Shipment: %s') % (
            len(self.package_ids), shipment.shipment_name
        )

        # Return action to open the shipment
        return {
            'type': 'ir.actions.act_window',
            'name': _('Shipment'),
            'res_model': 'air.freight.shipment',
            'res_id': shipment.id,
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'success_message': message
            }
        }

    def action_submit(self):
        """Submit button action"""
        return self.action_create_shipment()

    def action_cancel(self):
        """Close wizard without creating shipment"""
        return {'type': 'ir.actions.act_window_close'}