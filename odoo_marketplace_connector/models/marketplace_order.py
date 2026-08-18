# -*- coding: utf-8 -*-

import json
import logging
from odoo import models, fields, api
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class MarketplaceOrder(models.Model):
    """Imported marketplace orders linked to Odoo sale orders."""
    _name = 'marketplace.order'
    _description = 'Marketplace Order'
    _order = 'marketplace_order_date desc'
    _rec_name = 'marketplace_order_id'
    _inherit = ['mail.thread']

    account_id = fields.Many2one('marketplace.account', string='Marketplace Account',
                                  required=True, ondelete='cascade', index=True)
    marketplace_type = fields.Selection(related='account_id.marketplace_type',
                                         store=True, string='Marketplace')

    # Marketplace data
    marketplace_order_id = fields.Char(string='Marketplace Order ID', required=True,
                                       index=True, tracking=True)
    marketplace_order_date = fields.Datetime(string='Order Date')
    marketplace_status = fields.Char(string='Marketplace Status', tracking=True)
    marketplace_payment_status = fields.Char(string='Payment Status')
    marketplace_shipping_method = fields.Char(string='Shipping Method')
    marketplace_tracking_number = fields.Char(string='Tracking Number')
    marketplace_channel = fields.Char(string='Sales Channel')

    # Financials
    marketplace_total = fields.Float(string='Marketplace Total', digits=(12, 2))
    marketplace_shipping_charge = fields.Float(string='Shipping Charge', digits=(12, 2))
    marketplace_tax = fields.Float(string='Tax Amount', digits=(12, 2))
    marketplace_discount = fields.Float(string='Discount', digits=(12, 2))
    marketplace_commission = fields.Float(string='Commission', digits=(12, 2))
    marketplace_currency = fields.Char(string='Currency', default='INR')

    # Customer
    customer_name = fields.Char(string='Customer Name')
    customer_email = fields.Char(string='Customer Email')
    customer_phone = fields.Char(string='Customer Phone')
    shipping_address = fields.Text(string='Shipping Address')
    billing_address = fields.Text(string='Billing Address')

    # Odoo links
    partner_id = fields.Many2one('res.partner', string='Odoo Customer')
    sale_order_id = fields.Many2one('sale.order', string='Odoo Sale Order', index=True)
    invoice_id = fields.Many2one('account.move', string='Invoice')
    picking_id = fields.Many2one('stock.picking', string='Delivery')

    # Line items (JSON)
    order_lines_json = fields.Text(string='Order Lines (JSON)',
                                   help='Raw order lines from marketplace')

    # Sync
    sync_state = fields.Selection([
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('done', 'Created in Odoo'),
        ('error', 'Error'),
        ('cancelled', 'Cancelled'),
        ('returned', 'Returned'),
    ], string='Sync State', default='pending', tracking=True, index=True)
    sync_error = fields.Text(string='Sync Error')
    raw_data = fields.Text(string='Raw API Response')

    company_id = fields.Many2one(related='account_id.company_id', store=True)

    _sql_constraints = [
        ('unique_marketplace_order',
         'unique(account_id, marketplace_order_id)',
         'This marketplace order has already been imported!'),
    ]

    # ----------------------------------------------------------------
    # Order → Odoo Sale Order conversion
    # ----------------------------------------------------------------
    def action_create_sale_order(self):
        """Convert marketplace order into an Odoo sale order."""
        for rec in self:
            if rec.sale_order_id:
                raise UserError(f'Sale order {rec.sale_order_id.name} already exists.')
            try:
                rec._create_sale_order()
            except Exception as e:
                rec.write({'sync_state': 'error', 'sync_error': str(e)})
                raise UserError(f'Failed to create sale order: {e}')

    def _create_sale_order(self):
        self.ensure_one()
        self.write({'sync_state': 'processing'})

        # 1. Find or create customer
        partner = self._get_or_create_partner()

        # 2. Parse order lines
        lines = self._parse_order_lines()

        # 3. Create sale order
        order_vals = {
            'partner_id': partner.id,
            'date_order': self.marketplace_order_date or fields.Datetime.now(),
            'warehouse_id': self.account_id.warehouse_id.id if self.account_id.warehouse_id else False,
            'company_id': self.account_id.company_id.id,
            'client_order_ref': f'{self.account_id.get_marketplace_display()} #{self.marketplace_order_id}',
            'order_line': [],
        }

        for line in lines:
            product = self._resolve_product(line)
            if not product:
                _logger.warning("Product not found for line: %s", line)
                continue
            order_vals['order_line'].append((0, 0, {
                'product_id': product.id,
                'product_uom_qty': line.get('quantity', 1),
                'price_unit': line.get('price', product.lst_price),
                'discount': line.get('discount', 0),
            }))

        if not order_vals['order_line']:
            raise UserError('No valid order lines found. Check product mappings.')

        sale_order = self.env['sale.order'].sudo().create(order_vals)
        sale_order.action_confirm()

        self.write({
            'sale_order_id': sale_order.id,
            'partner_id': partner.id,
            'sync_state': 'done',
            'sync_error': False,
        })

        self.account_id._log('order_import', 'info',
                              f'Created SO {sale_order.name} from {self.marketplace_order_id}')
        return sale_order

    def _get_or_create_partner(self):
        Partner = self.env['res.partner'].sudo()
        # Try email match
        if self.customer_email:
            partner = Partner.search([('email', '=ilike', self.customer_email)], limit=1)
            if partner:
                return partner
        # Try phone match
        if self.customer_phone:
            partner = Partner.search([('phone', '=', self.customer_phone)], limit=1)
            if partner:
                return partner
        # Create new
        vals = {
            'name': self.customer_name or f'Marketplace Customer #{self.marketplace_order_id}',
            'email': self.customer_email,
            'phone': self.customer_phone,
            'comment': f'Auto-created from {self.account_id.get_marketplace_display()} order',
        }
        if self.shipping_address:
            vals['street'] = self.shipping_address[:128]
        return Partner.create(vals)

    def _parse_order_lines(self):
        if not self.order_lines_json:
            return []
        try:
            return json.loads(self.order_lines_json)
        except Exception:
            return []

    def _resolve_product(self, line):
        """Find the Odoo product from SKU, marketplace_id, or barcode."""
        Product = self.env['product.product'].sudo()

        sku = line.get('sku') or line.get('seller_sku', '')
        mp_id = line.get('marketplace_product_id', '')

        # Check mapping table first
        if sku:
            mapping = self.env['marketplace.product.map'].sudo().search([
                ('account_id', '=', self.account_id.id),
                ('marketplace_sku', '=', sku),
            ], limit=1)
            if mapping and mapping.product_id:
                return mapping.product_id

        # Try by default_code
        if sku:
            product = Product.search([('default_code', '=', sku)], limit=1)
            if product:
                return product

        # Try by barcode
        barcode = line.get('barcode') or line.get('ean', '')
        if barcode:
            product = Product.search([('barcode', '=', barcode)], limit=1)
            if product:
                return product

        # Try by name
        name = line.get('title') or line.get('product_name', '')
        if name:
            product = Product.search([('name', 'ilike', name)], limit=1)
            if product:
                return product

        return False

    # ----------------------------------------------------------------
    # Tracking push
    # ----------------------------------------------------------------
    def action_push_tracking(self):
        """Push tracking number to the marketplace."""
        for rec in self:
            if not rec.marketplace_tracking_number:
                raise UserError('Set a tracking number first.')
            try:
                service = rec.account_id._get_service()
                service.push_tracking(rec)
                rec.account_id._log('tracking_push', 'info',
                                     f'Tracking pushed for {rec.marketplace_order_id}')
            except Exception as e:
                raise UserError(f'Failed to push tracking: {e}')

    def action_open_sale_order(self):
        self.ensure_one()
        if not self.sale_order_id:
            raise UserError('No linked sale order.')
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'res_id': self.sale_order_id.id,
            'view_mode': 'form',
        }
