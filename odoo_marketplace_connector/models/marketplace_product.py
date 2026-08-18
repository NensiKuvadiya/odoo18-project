# -*- coding: utf-8 -*-

import logging
from odoo import models, fields, api
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class MarketplaceProductMap(models.Model):
    """Maps Odoo products to marketplace listings."""
    _name = 'marketplace.product.map'
    _description = 'Marketplace Product Mapping'
    _order = 'write_date desc'
    _rec_name = 'display_name'

    account_id = fields.Many2one('marketplace.account', string='Marketplace Account',
                                  required=True, ondelete='cascade', index=True)
    marketplace_type = fields.Selection(related='account_id.marketplace_type',
                                         store=True, string='Marketplace')

    # Odoo side
    product_id = fields.Many2one('product.product', string='Odoo Product (Variant)',
                                  index=True)
    product_tmpl_id = fields.Many2one('product.template', string='Odoo Product (Template)',
                                      index=True)

    # Marketplace side
    marketplace_product_id = fields.Char(string='Marketplace Product ID', index=True)
    marketplace_sku = fields.Char(string='Marketplace SKU', index=True)
    marketplace_title = fields.Char(string='Marketplace Title')
    marketplace_url = fields.Char(string='Listing URL')
    marketplace_category = fields.Char(string='Marketplace Category')
    marketplace_status = fields.Char(string='Listing Status')

    # Pricing
    marketplace_price = fields.Float(string='Marketplace Price', digits=(12, 2))
    marketplace_currency = fields.Char(string='Currency', default='INR')
    odoo_price = fields.Float(string='Odoo Price', related='product_id.lst_price')

    # Stock
    marketplace_stock = fields.Float(string='Marketplace Stock')
    odoo_stock = fields.Float(string='Odoo Stock', compute='_compute_odoo_stock')

    # Sync state
    sync_status = fields.Selection([
        ('pending', 'Pending'),
        ('synced', 'Synced'),
        ('error', 'Error'),
        ('not_found', 'Not Found on Marketplace'),
    ], string='Sync Status', default='pending')
    last_synced = fields.Datetime(string='Last Synced')
    sync_error = fields.Text(string='Last Sync Error')

    # Mapping
    attribute_mapping = fields.Text(string='Attribute Mapping (JSON)',
                                    help='JSON mapping for color, size, etc.')
    image_synced = fields.Boolean(string='Images Synced', default=False)

    active = fields.Boolean(default=True)
    company_id = fields.Many2one(related='account_id.company_id', store=True)

    display_name = fields.Char(compute='_compute_display_name', store=True)

    _sql_constraints = [
        ('unique_marketplace_mapping',
         'unique(account_id, marketplace_product_id, marketplace_sku)',
         'This marketplace product/SKU is already mapped!'),
    ]

    @api.depends('product_id', 'marketplace_sku', 'account_id.marketplace_type')
    def _compute_display_name(self):
        for rec in self:
            parts = []
            if rec.product_id:
                parts.append(rec.product_id.display_name)
            if rec.marketplace_sku:
                parts.append(f'[{rec.marketplace_sku}]')
            rec.display_name = ' '.join(parts) or 'New Mapping'

    def _compute_odoo_stock(self):
        for rec in self:
            if rec.product_id:
                rec.odoo_stock = rec.product_id.qty_available
            else:
                rec.odoo_stock = 0.0

    def action_sync_to_marketplace(self):
        """Push product data from Odoo to the marketplace."""
        for rec in self:
            try:
                service = rec.account_id._get_service()
                service.push_product(rec)
                rec.write({
                    'sync_status': 'synced',
                    'last_synced': fields.Datetime.now(),
                    'sync_error': False,
                })
            except Exception as e:
                rec.write({'sync_status': 'error', 'sync_error': str(e)})
                raise UserError(f'Sync failed: {e}')

    def action_sync_stock(self):
        """Push current stock from Odoo to the marketplace."""
        for rec in self:
            try:
                service = rec.account_id._get_service()
                buffer = rec.account_id.buffer_stock or 0
                stock = max(rec.odoo_stock - buffer, 0)
                service.update_stock(rec, stock)
                rec.write({
                    'marketplace_stock': stock,
                    'last_synced': fields.Datetime.now(),
                    'sync_error': False,
                })
            except Exception as e:
                rec.write({'sync_error': str(e)})

    def action_sync_price(self):
        """Push price from Odoo to the marketplace (applying price rules)."""
        for rec in self:
            try:
                service = rec.account_id._get_service()
                price = self.env['marketplace.price.rule']._compute_marketplace_price(
                    rec.product_id, rec.account_id)
                service.update_price(rec, price)
                rec.write({
                    'marketplace_price': price,
                    'last_synced': fields.Datetime.now(),
                    'sync_error': False,
                })
            except Exception as e:
                rec.write({'sync_error': str(e)})

    def action_open_listing(self):
        """Open the marketplace listing URL in a browser."""
        self.ensure_one()
        if not self.marketplace_url:
            raise UserError('No listing URL available.')
        return {
            'type': 'ir.actions.act_url',
            'url': self.marketplace_url,
            'target': 'new',
        }
