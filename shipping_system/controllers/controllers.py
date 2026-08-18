# -*- coding: utf-8 -*-

from odoo import models, api


class FreightDashboard(models.AbstractModel):
    _name = 'freight.dashboard'
    _description = 'Freight Management Dashboard'

    @api.model
    def get_dashboard_data(self):
        """Get dashboard statistics"""
        package_model = self.env['air.freight.package']
        shipment_model = self.env['air.freight.shipment']

        # Count packages by status and carrier type
        air_warehouse = package_model.search_count([
            ('carrier_type', '=', 'air'),
            ('shipping_status', 'in', ['in_warehouse', 'on_hold'])
        ])

        air_shipped = package_model.search_count([
            ('carrier_type', '=', 'air'),
            ('shipping_status', '=', 'shipped')
        ])

        ocean_warehouse = package_model.search_count([
            ('carrier_type', '=', 'ocean'),
            ('shipping_status', 'in', ['in_warehouse', 'on_hold'])
        ])

        ocean_shipped = package_model.search_count([
            ('carrier_type', '=', 'ocean'),
            ('shipping_status', '=', 'shipped')
        ])

        on_hold = package_model.search_count([
            ('shipping_status', '=', 'on_hold')
        ])

        # Count shipments (manifests)
        manifests = shipment_model.search_count([])

        # Total packages
        total_packages = package_model.search_count([])

        return {
            'air_warehouse': air_warehouse,
            'air_shipped': air_shipped,
            'ocean_warehouse': ocean_warehouse,
            'ocean_shipped': ocean_shipped,
            'on_hold': on_hold,
            'manifests': manifests,
            'total_packages': total_packages,
        }