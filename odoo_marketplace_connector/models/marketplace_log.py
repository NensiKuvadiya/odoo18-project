# -*- coding: utf-8 -*-

from odoo import models, fields, api


class MarketplaceLog(models.Model):
    """Audit log for all marketplace operations."""
    _name = 'marketplace.log'
    _description = 'Marketplace Sync Log'
    _order = 'create_date desc'
    _rec_name = 'message'

    account_id = fields.Many2one('marketplace.account', string='Account',
                                  ondelete='cascade', index=True)
    marketplace_type = fields.Selection(related='account_id.marketplace_type', store=True)

    operation = fields.Selection([
        ('order_sync', 'Order Sync'),
        ('order_import', 'Order Import'),
        ('stock_sync', 'Stock Sync'),
        ('price_sync', 'Price Sync'),
        ('product_sync', 'Product Sync'),
        ('tracking_push', 'Tracking Push'),
        ('webhook', 'Webhook'),
        ('auth', 'Authentication'),
        ('other', 'Other'),
    ], string='Operation', required=True, index=True)

    level = fields.Selection([
        ('info', 'Info'),
        ('warning', 'Warning'),
        ('error', 'Error'),
        ('debug', 'Debug'),
    ], string='Level', default='info', index=True)

    message = fields.Char(string='Message', required=True)
    details = fields.Text(string='Details')
    request_url = fields.Char(string='Request URL')
    request_method = fields.Char(string='HTTP Method')
    request_data = fields.Text(string='API Request')
    response_data = fields.Text(string='API Response')
    duration_ms = fields.Float(string='Duration (ms)', digits=(10, 2))
    http_status = fields.Integer(string='HTTP Status')

    company_id = fields.Many2one(related='account_id.company_id', store=True)

    @api.model
    def _cron_cleanup_old_logs(self):
        """Remove logs older than 60 days."""
        cutoff = fields.Datetime.subtract(fields.Datetime.now(), days=60)
        self.search([('create_date', '<', cutoff)]).unlink()

    @api.model
    def get_dashboard_data(self, days=30):
        """Aggregate data for the analytics dashboard."""
        interval = f'{int(days)} days'

        # Channel-level summary
        self.env.cr.execute("""
            SELECT
                ma.marketplace_type,
                COUNT(DISTINCT mo.id) AS order_count,
                COALESCE(SUM(mo.marketplace_total), 0) AS revenue,
                (SELECT COUNT(*) FROM marketplace_product_map mp
                 WHERE mp.account_id = ma.id) AS product_count
            FROM marketplace_account ma
            LEFT JOIN marketplace_order mo ON mo.account_id = ma.id
                AND mo.create_date >= NOW() - %s::interval
            WHERE ma.active = true AND ma.state = 'connected'
            GROUP BY ma.marketplace_type, ma.id
            ORDER BY revenue DESC
        """, [interval])
        channels = self.env.cr.dictfetchall()

        # Daily orders
        self.env.cr.execute("""
            SELECT
                mo.marketplace_order_date::date AS date,
                COUNT(*) AS count
            FROM marketplace_order mo
            WHERE mo.marketplace_order_date >= NOW() - %s::interval
            GROUP BY mo.marketplace_order_date::date
            ORDER BY date
        """, [interval])
        daily_orders = self.env.cr.dictfetchall()
        for d in daily_orders:
            d['date'] = str(d['date']) if d.get('date') else ''

        # Top products by order count
        self.env.cr.execute("""
            SELECT
                COALESCE(pt.name->>'en_US', pt.name->>'en', mp.marketplace_sku) AS product_name,
                COUNT(DISTINCT mo.id) AS order_count,
                COALESCE(SUM(mp.marketplace_price), 0) AS revenue
            FROM marketplace_product_map mp
            LEFT JOIN product_product pp ON pp.id = mp.product_id
            LEFT JOIN product_template pt ON pt.id = pp.product_tmpl_id
            LEFT JOIN marketplace_order mo ON mo.account_id = mp.account_id
                AND mo.create_date >= NOW() - %s::interval
            GROUP BY product_name
            ORDER BY order_count DESC
            LIMIT 10
        """, [interval])
        top_products = self.env.cr.dictfetchall()

        # Recent errors
        errors = self.search([('level', '=', 'error')], limit=20, order='create_date desc')
        recent_errors = [{
            'create_date': str(e.create_date),
            'account_name': e.account_id.name or '',
            'operation': e.operation,
            'message': e.message,
        } for e in errors]

        return {
            'channels': channels,
            'daily_orders': daily_orders,
            'top_products': top_products,
            'recent_errors': recent_errors,
        }
