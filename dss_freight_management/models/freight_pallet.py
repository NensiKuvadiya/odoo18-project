# -*- coding: utf-8 -*-

from odoo import models, fields, api, _


class FreightPallet(models.Model):
    _name = 'freight.pallet'
    _description = 'Freight Pallet'
    _order = 'name'

    name = fields.Char(
        string='Pallet Number',
        required=True,
        default='Pallet #1'
    )
    
    shipment_id = fields.Many2one(
        'freight.shipment',
        string='Shipment',
        required=True,
        ondelete='cascade'
    )
    
    package_ids = fields.One2many(
        'freight.package',
        'pallet_id',
        string='Packages'
    )
    
    package_count = fields.Integer(
        string='Package Count',
        compute='_compute_totals',
        store=True
    )
    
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
    
    notes = fields.Text(string='Notes')

    @api.depends('package_ids', 'package_ids.weight', 'package_ids.cubic_feet')
    def _compute_totals(self):
        for record in self:
            record.package_count = len(record.package_ids)
            record.total_weight = sum(record.package_ids.mapped('weight'))
            record.total_volume = sum(record.package_ids.mapped('cubic_feet'))

    def action_view_packages(self):
        """View pallet packages"""
        self.ensure_one()
        return {
            'name': _('Pallet Packages'),
            'type': 'ir.actions.act_window',
            'res_model': 'freight.package',
            'view_mode': 'tree,form',
            'domain': [('pallet_id', '=', self.id)],
            'context': {'default_pallet_id': self.id}
        }
