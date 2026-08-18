from odoo import models, fields, api
import logging

_logger = logging.getLogger(__name__)


class DeliveryCostTemp(models.Model):
    _name = 'delivery.cost.temp'
    _description = 'Temporary Delivery Cost for Project Dashboard'
    _order = 'create_date desc'

    name = fields.Char(string='Description', required=True)
    project_id = fields.Many2one('project.project', string='Project', required=True, index=True)
    picking_id = fields.Many2one('stock.picking', string='Delivery Order', index=True)
    move_id = fields.Many2one('stock.move', string='Stock Move', index=True)
    product_id = fields.Many2one('product.product', string='Product')
    quantity = fields.Float(
        string='Quantity',
        digits=(16, 6),  # Full precision: up to 6 decimal places for qty
    )
    cost = fields.Float(
        string='Cost',
        digits=(16, 6),  # Full precision: no rounding, up to 6 decimal places
    )
    # currency_id = fields.Many2one('res.currency', related='company_id.currency_id', store=True)
    currency_id = fields.Many2one(
        'res.currency',
        compute='_compute_currency_from_context',  # Compute field
        store=True,  # Store for performance
        help="Currency from Sale Order's pricelist or company default"
    )

    @api.depends('sale_line_id', 'sale_line_id.order_id.pricelist_id')
    def _compute_currency_from_context(self):
        """Get currency from sale order's pricelist, fallback to company currency."""
        for rec in self:
            currency = None
            # Try to get from sale order line
            if rec.sale_line_id and rec.sale_line_id.order_id:
                pricelist = rec.sale_line_id.order_id.pricelist_id
                if pricelist and pricelist.currency_id:
                    currency = pricelist.currency_id

            # If no sale line or no pricelist, use company currency
            if not currency:
                currency = rec.company_id.currency_id

            rec.currency_id = currency

    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    date = fields.Date(string='Delivery Date', default=fields.Date.context_today)
    sale_line_id = fields.Many2one('sale.order.line', string='Sale Order Line', index=True)
    invoice_id = fields.Many2one(
        'account.move',
        string='Invoice',
        index=True,
        help='Invoice that consumed this cost. Set when the invoice is posted.',
    )
    product_type = fields.Selection(
        selection=[('goods', 'Goods'), ('service', 'Service'), ('consumable', 'Consumable')],
        string='Product Type',
        compute='_compute_product_type',
        store=True,
    )

    @api.depends('product_id')
    def _compute_product_type(self):
        for rec in self:
            if rec.product_id and rec.product_id.product_tmpl_id:
                # Access product.template to get type field
                product_template = rec.product_id.product_tmpl_id
                if product_template.type == 'service':
                    rec.product_type = 'service'
                elif product_template.type == 'consu':
                    rec.product_type = 'consumable'
                else:  # 'product' or other types
                    rec.product_type = 'goods'
            else:
                rec.product_type = 'goods'

    def unlink(self):
        """Allow deletion; automated deletion via cancel/invoice post."""
        return super().unlink()