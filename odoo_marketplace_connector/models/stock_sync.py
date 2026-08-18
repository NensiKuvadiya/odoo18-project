# -*- coding: utf-8 -*-

import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class StockSync(models.Model):
    """Tracks per-product stock sync history and buffer logic."""
    _name = 'marketplace.stock.sync'
    _description = 'Stock Sync Record'
    _order = 'sync_date desc'

    account_id = fields.Many2one('marketplace.account', string='Account',
                                  required=True, ondelete='cascade', index=True)
    product_id = fields.Many2one('product.product', string='Product',
                                  required=True, index=True)
    product_map_id = fields.Many2one('marketplace.product.map', string='Product Mapping')

    # Before sync
    odoo_stock_before = fields.Float(string='Odoo Stock (Before)', digits=(12, 2))
    marketplace_stock_before = fields.Float(string='Marketplace Stock (Before)', digits=(12, 2))

    # After sync
    odoo_stock_after = fields.Float(string='Odoo Stock (After)', digits=(12, 2))
    marketplace_stock_pushed = fields.Float(string='Stock Pushed', digits=(12, 2))
    buffer_applied = fields.Integer(string='Buffer Applied')

    # Status
    sync_date = fields.Datetime(string='Sync Date', default=fields.Datetime.now)
    sync_result = fields.Selection([
        ('success', 'Success'),
        ('skipped', 'Skipped (No Change)'),
        ('error', 'Error'),
    ], string='Result', default='success')
    error_message = fields.Text(string='Error')
    warehouse_id = fields.Many2one('stock.warehouse', string='Warehouse')
    company_id = fields.Many2one(related='account_id.company_id', store=True)

    @api.model
    def _record_sync(self, account, product, product_map, odoo_before, mp_before,
                     pushed, buffer, result='success', error=''):
        return self.sudo().create({
            'account_id': account.id,
            'product_id': product.id,
            'product_map_id': product_map.id if product_map else False,
            'odoo_stock_before': odoo_before,
            'marketplace_stock_before': mp_before,
            'odoo_stock_after': product.qty_available,
            'marketplace_stock_pushed': pushed,
            'buffer_applied': buffer,
            'warehouse_id': account.warehouse_id.id if account.warehouse_id else False,
            'sync_result': result,
            'error_message': error or '',
        })
