# -*- coding: utf-8 -*-

import secrets
import logging

from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)

MARKETPLACE_TYPES = [
    ('amazon', 'Amazon'),
    ('flipkart', 'Flipkart'),
    ('meesho', 'Meesho'),
    ('etsy', 'Etsy'),
    ('ebay', 'eBay'),
]

MARKETPLACE_REGIONS = [
    ('in', 'India'),
    ('us', 'United States'),
    ('uk', 'United Kingdom'),
    ('eu', 'Europe'),
    ('ca', 'Canada'),
    ('au', 'Australia'),
    ('global', 'Global'),
]


class MarketplaceAccount(models.Model):
    """Marketplace seller account configuration."""
    _name = 'marketplace.account'
    _description = 'Marketplace Account'
    _order = 'name'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Account Name', required=True, tracking=True,
                       help='e.g. Amazon India, Flipkart Main Store')
    marketplace_type = fields.Selection(MARKETPLACE_TYPES, string='Marketplace',
                                        required=True, tracking=True)
    # ---------- credentials ----------
    api_key = fields.Char(string='API Key / Client ID')
    api_secret = fields.Char(string='API Secret / Client Secret')
    access_token = fields.Text(string='Access Token')
    refresh_token = fields.Text(string='Refresh Token')
    seller_id = fields.Char(string='Seller / Merchant ID')
    token_expiry = fields.Datetime(string='Token Expires At')

    # ---------- config ----------
    region = fields.Selection(MARKETPLACE_REGIONS, string='Region', default='in')
    environment = fields.Selection([
        ('sandbox', 'Sandbox / Testing'),
        ('production', 'Production'),
    ], string='Environment', default='sandbox', required=True)
    base_url = fields.Char(string='API Base URL', compute='_compute_base_url', store=True)
    warehouse_id = fields.Many2one('stock.warehouse', string='Default Warehouse')
    pricelist_id = fields.Many2one('product.pricelist', string='Pricelist')
    company_id = fields.Many2one('res.company', string='Company',
                                 default=lambda self: self.env.company)
    webhook_secret = fields.Char(string='Webhook Secret', readonly=True, copy=False)

    # ---------- sync config ----------
    auto_sync_orders = fields.Boolean(string='Auto Sync Orders', default=True)
    auto_sync_stock = fields.Boolean(string='Auto Sync Stock', default=True)
    auto_sync_price = fields.Boolean(string='Auto Sync Prices', default=False)
    sync_interval_minutes = fields.Integer(string='Sync Interval (min)', default=15)
    buffer_stock = fields.Integer(string='Buffer Stock', default=5,
                                  help='Stock = Odoo stock - buffer. Prevents overselling.')

    # ---------- status ----------
    active = fields.Boolean(default=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('connected', 'Connected'),
        ('error', 'Error'),
        ('disabled', 'Disabled'),
    ], string='Status', default='draft', tracking=True)
    last_sync_orders = fields.Datetime(string='Last Order Sync')
    last_sync_stock = fields.Datetime(string='Last Stock Sync')
    last_sync_products = fields.Datetime(string='Last Product Sync')
    last_error = fields.Text(string='Last Error')

    # ---------- counts ----------
    product_count = fields.Integer(compute='_compute_counts')
    order_count = fields.Integer(compute='_compute_counts')
    log_count = fields.Integer(compute='_compute_counts')

    @api.depends('marketplace_type', 'environment', 'region')
    def _compute_base_url(self):
        urls = {
            'amazon': {
                'sandbox': 'https://sandbox.sellingpartnerapi-na.amazon.com',
                'production': {
                    'us': 'https://sellingpartnerapi-na.amazon.com',
                    'in': 'https://sellingpartnerapi-eu.amazon.com',
                    'uk': 'https://sellingpartnerapi-eu.amazon.com',
                    'eu': 'https://sellingpartnerapi-eu.amazon.com',
                },
            },
            'flipkart': {
                'sandbox': 'https://sandbox-api.flipkart.net/sellers',
                'production': 'https://api.flipkart.net/sellers',
            },
            'meesho': {
                'sandbox': 'https://sandbox.meesho.com/api/v1',
                'production': 'https://supplier.meesho.com/api/v1',
            },
            'etsy': {
                'sandbox': 'https://openapi.etsy.com/v3',
                'production': 'https://openapi.etsy.com/v3',
            },
            'ebay': {
                'sandbox': 'https://api.sandbox.ebay.com',
                'production': 'https://api.ebay.com',
            },
        }
        for rec in self:
            mp = urls.get(rec.marketplace_type, {})
            env_url = mp.get(rec.environment or 'sandbox', '')
            if isinstance(env_url, dict):
                env_url = env_url.get(rec.region or 'us', list(env_url.values())[0] if env_url else '')
            rec.base_url = env_url or ''

    def _compute_counts(self):
        for rec in self:
            rec.product_count = self.env['marketplace.product.map'].search_count(
                [('account_id', '=', rec.id)])
            rec.order_count = self.env['marketplace.order'].search_count(
                [('account_id', '=', rec.id)])
            rec.log_count = self.env['marketplace.log'].search_count(
                [('account_id', '=', rec.id)])

    # ---------- actions ----------
    def action_test_connection(self):
        """Test marketplace API connection."""
        self.ensure_one()
        try:
            service = self._get_service()
            result = service.test_connection()
            self.write({
                'state': 'connected',
                'last_error': False,
            })
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '✅ Connection Successful',
                    'message': f'{self.name}: Connected to {self.get_marketplace_display()}',
                    'type': 'success',
                    'sticky': False,
                },
            }
        except Exception as e:
            self.write({
                'state': 'error',
                'last_error': str(e),
            })
            raise UserError(f'Connection failed: {e}')

    def action_generate_webhook_secret(self):
        for rec in self:
            rec.webhook_secret = secrets.token_urlsafe(32)

    def action_sync_orders_now(self):
        self.ensure_one()
        self._sync_orders()

    def action_sync_stock_now(self):
        self.ensure_one()
        self._sync_stock()

    def action_sync_products_now(self):
        self.ensure_one()
        self._sync_products()

    def action_view_products(self):
        return {
            'type': 'ir.actions.act_window',
            'name': f'Products – {self.name}',
            'res_model': 'marketplace.product.map',
            'view_mode': 'list,form',
            'domain': [('account_id', '=', self.id)],
            'context': {'default_account_id': self.id},
        }

    def action_view_orders(self):
        return {
            'type': 'ir.actions.act_window',
            'name': f'Orders – {self.name}',
            'res_model': 'marketplace.order',
            'view_mode': 'list,form',
            'domain': [('account_id', '=', self.id)],
            'context': {'default_account_id': self.id},
        }

    def action_view_logs(self):
        return {
            'type': 'ir.actions.act_window',
            'name': f'Logs – {self.name}',
            'res_model': 'marketplace.log',
            'view_mode': 'list,form',
            'domain': [('account_id', '=', self.id)],
        }

    def get_marketplace_display(self):
        return dict(MARKETPLACE_TYPES).get(self.marketplace_type, self.marketplace_type)

    # ---------- service layer ----------
    def _get_service(self):
        """Return the appropriate service class for this marketplace."""
        self.ensure_one()
        from odoo.addons.odoo_marketplace_connector.services import get_service
        return get_service(self)

    # ---------- sync methods ----------
    def _sync_orders(self):
        self.ensure_one()
        try:
            service = self._get_service()
            service.sync_orders()
            self.write({'last_sync_orders': fields.Datetime.now(), 'last_error': False})
            self._log('order_sync', 'info', 'Order sync completed successfully')
        except Exception as e:
            self.write({'last_error': str(e)})
            self._log('order_sync', 'error', str(e))
            _logger.exception("Order sync failed for %s", self.name)

    def _sync_stock(self):
        self.ensure_one()
        try:
            service = self._get_service()
            service.sync_stock()
            self.write({'last_sync_stock': fields.Datetime.now(), 'last_error': False})
            self._log('stock_sync', 'info', 'Stock sync completed successfully')
        except Exception as e:
            self.write({'last_error': str(e)})
            self._log('stock_sync', 'error', str(e))
            _logger.exception("Stock sync failed for %s", self.name)

    def _sync_products(self):
        self.ensure_one()
        try:
            service = self._get_service()
            service.sync_products()
            self.write({'last_sync_products': fields.Datetime.now(), 'last_error': False})
            self._log('product_sync', 'info', 'Product sync completed successfully')
        except Exception as e:
            self.write({'last_error': str(e)})
            self._log('product_sync', 'error', str(e))
            _logger.exception("Product sync failed for %s", self.name)

    def _log(self, operation, level, message, details=''):
        self.env['marketplace.log'].sudo().create({
            'account_id': self.id,
            'operation': operation,
            'level': level,
            'message': message,
            'details': details,
        })

    # ---------- cron entry points ----------
    @api.model
    def _cron_sync_orders(self):
        accounts = self.search([('active', '=', True), ('state', '=', 'connected'),
                                ('auto_sync_orders', '=', True)])
        for account in accounts:
            account._sync_orders()

    @api.model
    def _cron_sync_stock(self):
        accounts = self.search([('active', '=', True), ('state', '=', 'connected'),
                                ('auto_sync_stock', '=', True)])
        for account in accounts:
            account._sync_stock()

    @api.model
    def _cron_sync_prices(self):
        accounts = self.search([('active', '=', True), ('state', '=', 'connected'),
                                ('auto_sync_price', '=', True)])
        for account in accounts:
            try:
                service = account._get_service()
                service.sync_prices()
                account._log('price_sync', 'info', 'Price sync completed')
            except Exception as e:
                account._log('price_sync', 'error', str(e))
