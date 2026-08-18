# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class AirFreightShipment(models.Model):
    _name = 'air.freight.shipment'
    _description = 'Air Freight Shipment / Manifest'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'shipment_date desc, id desc'
    _rec_name = 'shipment_name'

    shipment_name = fields.Char(
        string='Shipment',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
        tracking=True
    )

    shipment_date = fields.Date(
        string='Ship Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True
    )

    pallet_numbers = fields.Char(
        string='Pallet Numbers',
        help='Pallet identification numbers (e.g., Pallet #4)',
        default='Pallet #4',
        tracking=True
    )

    supplier_id = fields.Char(
        string='Supplier',
        tracking=True,
        help='Supplier for this shipment'
    )

    shipper = fields.Char(
        string='Shipper',
        tracking=True
    )

    carrier_type = fields.Selection([
        ('air', 'Air Freight'),
        ('sea', 'Ocean'),
    ], string='Carrier Type', default='air', required=True, tracking=True)

    package_type = fields.Selection([
        ('bag', 'Bag'),
        ('box', 'Box'),
        ('pallet', 'Pallet'),
        ('envelope', 'Envelope'),
        ('other', 'Other'),
    ], string='Package Type', default='bag', required=True)

    package_ids = fields.One2many(
        'air.freight.package',
        'shipment_id',
        string='Packages',
        readonly=False
    )

    package_count = fields.Integer(
        string='Package Count',
        compute='_compute_package_stats',
        store=True
    )

    total_weight = fields.Float(
        string='Total Weight (lb)',
        compute='_compute_package_stats',
        store=True,
        digits=(10, 2)
    )

    total_volume = fields.Float(
        string='Total Volume (in³)',
        compute='_compute_package_stats',
        store=True,
        digits=(10, 2)
    )

    notes = fields.Text(string='Notes', tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('shipped', 'Shipped'),
        ('cancelled', 'Cancelled'),
    ], string='State', default='draft', required=True, tracking=True)

    # Transit information
    transit_time = fields.Char(string='Transit Time', help='e.g., 3 days')

    @api.depends('package_ids', 'package_ids.weight', 'package_ids.volume')
    def _compute_package_stats(self):
        for shipment in self:
            shipment.package_count = len(shipment.package_ids)
            shipment.total_weight = sum(shipment.package_ids.mapped('weight'))
            shipment.total_volume = sum(shipment.package_ids.mapped('volume'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('shipment_name', _('New')) == _('New'):
                carrier_type = vals.get('carrier_type', 'air')

                if carrier_type == 'sea':
                    sequence_code = 'ocean.freight.shipment'
                else:
                    sequence_code = 'air.freight.shipment'

                vals['shipment_name'] = self.env['ir.sequence'].next_by_code(
                    sequence_code) or _('New')

        records = super(AirFreightShipment, self).create(vals_list)

        for record in records:
            if record.supplier_id and record.package_ids:
                record.package_ids.write({'supplier': record.supplier_id})

        return records

    def write(self, vals):
        """Update packages when supplier changes"""
        res = super(AirFreightShipment, self).write(vals)

        if 'supplier_id' in vals:
            for record in self:
                if record.supplier_id and record.package_ids:
                    record.package_ids.write({'supplier': record.supplier_id})

        return res

    @api.onchange('supplier_id')
    def _onchange_supplier_id(self):
        """Update supplier in all packages when shipment supplier changes"""
        if self.supplier_id and self.package_ids:
            for package in self.package_ids:
                package.supplier = self.supplier_id

    def action_confirm_shipment(self):
        """Confirm shipment and update package status"""
        for shipment in self:
            if not shipment.package_ids:
                raise ValidationError(_('Cannot confirm shipment without packages.'))

            vals_to_write = {'shipping_status': 'shipped'}
            if shipment.supplier_id:
                vals_to_write['supplier'] = shipment.supplier_id

            shipment.package_ids.write(vals_to_write)
            shipment.state = 'confirmed'

            shipment.message_post(
                body=_('Shipment confirmed with %s packages') % len(shipment.package_ids)
            )

    def action_ship(self):
        """Mark shipment as shipped"""
        self.write({'state': 'shipped'})
        self.message_post(body=_('Shipment marked as shipped'))

    def action_cancel(self):
        """Cancel shipment and reset packages to warehouse"""
        for shipment in self:
            shipment.package_ids.write({
                'shipping_status': 'in_warehouse',
                'shipment_id': False,
            })
            shipment.state = 'cancelled'
            shipment.message_post(body=_('Shipment cancelled. Packages returned to warehouse.'))

    def action_reset_to_draft(self):
        """Reset shipment to draft"""
        self.write({'state': 'draft'})
        self.message_post(body=_('Shipment reset to draft'))

    def unlink(self):
        """Reset packages before deleting shipment"""
        for shipment in self:
            if shipment.state != 'draft':
                raise ValidationError(_('Cannot delete confirmed or shipped shipments.'))
            shipment.package_ids.write({
                'shipping_status': 'in_warehouse',
                'shipment_id': False,
            })
        return super(AirFreightShipment, self).unlink()

    def action_view_packages(self):
        """View packages in this shipment"""
        self.ensure_one()
        return {
            'name': _('Shipment Packages'),
            'type': 'ir.actions.act_window',
            'res_model': 'air.freight.package',
            'view_mode': 'list,form',
            'domain': [('shipment_id', '=', self.id)],
            'context': {'default_shipment_id': self.id}
        }