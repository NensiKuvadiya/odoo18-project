# -*- coding: utf-8 -*-

from odoo import models, fields, api


class SaleOrderOption(models.Model):
    _inherit = 'sale.order.option'

    # Custom Fields for Line-Level Currency (same as sale.order.line)
    x_currency_id = fields.Many2one(
        'res.currency',
        string="Line Currency",
        help="Currency in which this optional product was quoted"
    )

    x_price_unit = fields.Float(
        string="Negotiated Price",
        digits='Product Price',
        default=0.0,
        help="Price per unit in the Line Currency"
    )

    x_price_subtotal = fields.Monetary(
        string="Negotiated Subtotal",
        compute='_compute_x_subtotal',
        currency_field='x_currency_id',
        store=True,
        help="Calculated as: Quantity × Negotiated Price"
    )

    x_product_currency_id = fields.Many2one(
        'res.currency',
        string="Product Currency",
        help="Original currency of the product price"
    )

    @api.depends('x_price_unit', 'quantity')
    def _compute_x_subtotal(self):
        """Calculate the negotiated subtotal in the line currency"""
        for option in self:
            option.x_price_subtotal = option.x_price_unit * option.quantity

    @api.onchange('x_price_unit', 'x_currency_id')
    def _onchange_x_price_logic(self):
        """
        Automatically convert the negotiated price to the order currency.
        """
        for option in self:
            if option.x_currency_id and option.order_id and option.order_id.currency_id:
                date = option.order_id.date_order or fields.Date.today()
                company = option.order_id.company_id or self.env.company

                # Convert from line currency to order currency
                converted_price = option.x_currency_id._convert(
                    option.x_price_unit,
                    option.order_id.currency_id,
                    company,
                    date
                )

                # Update the standard price_unit field (in order currency)
                option.price_unit = converted_price

    @api.onchange('product_id')
    def _onchange_product_id_set_currency(self):
        """
        When product changes, handle currency conversion
        """
        for option in self:
            if option.product_id and option.order_id:
                # Get product's list price and currency
                product_price = option.product_id.lst_price
                product_currency = option.product_id.currency_id or self.env.company.currency_id

                # Store product currency
                option.x_product_currency_id = product_currency

                # Set line currency to order currency by default if not set
                if not option.x_currency_id:
                    option.x_currency_id = option.order_id.currency_id

                date = option.order_id.date_order or fields.Date.today()
                company = option.order_id.company_id or self.env.company

                # Convert product price from product currency to line currency
                if product_currency != option.x_currency_id:
                    converted_price = product_currency._convert(
                        product_price,
                        option.x_currency_id,
                        company,
                        date
                    )
                    option.x_price_unit = converted_price
                else:
                    option.x_price_unit = product_price

                # Convert from line currency to order currency for price_unit
                if option.x_currency_id != option.order_id.currency_id:
                    option.price_unit = option.x_currency_id._convert(
                        option.x_price_unit,
                        option.order_id.currency_id,
                        company,
                        date
                    )
                else:
                    option.price_unit = option.x_price_unit

    @api.onchange('x_currency_id')
    def _onchange_line_currency(self):
        """
        When line currency changes, convert the product price to new line currency
        """
        for option in self:
            if option.product_id and option.order_id:
                product_currency = option.x_product_currency_id or option.product_id.currency_id or self.env.company.currency_id

                if not option.x_product_currency_id:
                    option.x_product_currency_id = product_currency

                date = option.order_id.date_order or fields.Date.today()
                company = option.order_id.company_id or self.env.company

                product_price = option.product_id.lst_price

                # Convert from product currency to new line currency
                if product_currency != option.x_currency_id:
                    converted_price = product_currency._convert(
                        product_price,
                        option.x_currency_id,
                        company,
                        date
                    )
                    option.x_price_unit = converted_price
                else:
                    option.x_price_unit = product_price

                # Trigger conversion to order currency
                option._onchange_x_price_logic()

    @api.model_create_multi
    def create(self, vals_list):
        """
        Ensure currency fields are properly set on creation
        """
        for vals in vals_list:
            order = None
            if 'order_id' in vals:
                order = self.env['sale.order'].browse(vals['order_id'])

            # If line currency not specified, use order currency
            if 'x_currency_id' not in vals and order:
                vals['x_currency_id'] = order.currency_id.id

            # Handle product currency and price conversion on create
            if 'product_id' in vals and order:
                product = self.env['product.product'].browse(vals['product_id'])
                product_currency = product.currency_id or self.env.company.currency_id
                vals['x_product_currency_id'] = product_currency.id

                if 'x_price_unit' not in vals:
                    line_currency = self.env['res.currency'].browse(
                        vals.get('x_currency_id', order.currency_id.id)
                    )

                    date = order.date_order or fields.Date.today()
                    company = order.company_id or self.env.company

                    # Convert product price to line currency
                    if product_currency != line_currency:
                        converted_price = product_currency._convert(
                            product.lst_price,
                            line_currency,
                            company,
                            date
                        )
                        vals['x_price_unit'] = converted_price
                    else:
                        vals['x_price_unit'] = product.lst_price

        options = super(SaleOrderOption, self).create(vals_list)

        # Trigger conversion after creation
        for option in options:
            option._onchange_x_price_logic()

        return options

    def write(self, vals):
        """
        Trigger conversion when currency or price changes
        """
        res = super(SaleOrderOption, self).write(vals)

        if 'x_currency_id' in vals or 'x_price_unit' in vals:
            for option in self:
                option._onchange_x_price_logic()

        return res