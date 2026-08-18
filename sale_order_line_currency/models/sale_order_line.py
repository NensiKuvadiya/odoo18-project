# -*- coding: utf-8 -*-

from odoo import models, fields, api


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    # Custom Fields for Line-Level Currency
    x_currency_id = fields.Many2one(
        'res.currency',
        string="Line Currency",
        help="Currency in which this line item was quoted (e.g., USD for shipping)"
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

    # Add product currency field to track original product price currency
    x_product_currency_id = fields.Many2one(
        'res.currency',
        string="Product Currency",
        help="Original currency of the product price"
    )

    x_name = fields.Text(
        string='Description',
        compute='_compute_x_name',
        store=True,
        readonly=False,
    )

    @api.depends('x_price_unit', 'product_uom_qty')
    def _compute_x_subtotal(self):
        """Calculate the negotiated subtotal in the line currency"""
        for line in self:
            line.x_price_subtotal = line.x_price_unit * line.product_uom_qty

    @api.depends('product_id', 'linked_line_id', 'linked_line_ids', 'display_type')
    def _compute_x_name(self):
        """Compute the description from product"""
        for line in self:
            # Handle sections and notes
            if line.display_type:
                continue

            if not line.product_id and not line.is_downpayment:
                continue

            lang = line.order_id._get_lang()
            if lang != self.env.lang:
                line = line.with_context(lang=lang)

            if line.product_id:
                line.x_name = line._get_sale_order_line_multiline_description_sale()
                continue

            if line.is_downpayment:
                line.x_name = line._get_downpayment_description()

    @api.onchange('x_price_unit', 'x_currency_id')
    def _onchange_x_price_logic(self):
        """
        Automatically convert the negotiated price to the order currency.
        This updates the standard price_unit field used in Odoo's calculations.
        """
        for line in self:
            if line.x_currency_id and line.order_id and line.order_id.currency_id:
                # Get the order date for exchange rate calculation
                date = line.order_id.date_order or fields.Date.today()
                company = line.order_id.company_id or self.env.company

                # Convert from line currency to order currency
                converted_price = line.x_currency_id._convert(
                    line.x_price_unit,
                    line.order_id.currency_id,
                    company,
                    date
                )

                # Update the standard price_unit field (in order currency)
                line.price_unit = converted_price

    @api.onchange('product_id')
    def _onchange_product_id_set_currency(self):
        """
        When product changes, handle currency conversion based on product and line currency
        """
        res = super(SaleOrderLine, self)._onchange_product_id_set_currency() if hasattr(
            super(SaleOrderLine, self), '_onchange_product_id_set_currency'
        ) else {}

        for line in self:
            if line.product_id and line.order_id:
                # Get product's list price and currency
                product_price = line.product_id.lst_price
                product_currency = line.product_id.currency_id or self.env.company.currency_id

                # Store product currency for reference
                line.x_product_currency_id = product_currency

                # Set line currency to order currency by default if not set
                if not line.x_currency_id:
                    line.x_currency_id = line.order_id.currency_id

                # Convert product price to line currency
                date = line.order_id.date_order or fields.Date.today()
                company = line.order_id.company_id or self.env.company

                # Convert product price from product currency to line currency
                if product_currency != line.x_currency_id:
                    converted_price = product_currency._convert(
                        product_price,
                        line.x_currency_id,
                        company,
                        date
                    )
                    line.x_price_unit = converted_price
                else:
                    line.x_price_unit = product_price

                # Now convert from line currency to order currency for price_unit
                if line.x_currency_id != line.order_id.currency_id:
                    line.price_unit = line.x_currency_id._convert(
                        line.x_price_unit,
                        line.order_id.currency_id,
                        company,
                        date
                    )
                else:
                    line.price_unit = line.x_price_unit

        return res

    @api.onchange('x_currency_id')
    def _onchange_line_currency(self):
        """
        When line currency changes, convert the product price to new line currency
        """
        for line in self:
            if line.product_id and line.order_id:
                # Get product currency - either from stored field or from product
                product_currency = line.x_product_currency_id or line.product_id.currency_id or self.env.company.currency_id

                # If x_product_currency_id is not set, set it now
                if not line.x_product_currency_id:
                    line.x_product_currency_id = product_currency

                date = line.order_id.date_order or fields.Date.today()
                company = line.order_id.company_id or self.env.company

                # Get original product price
                product_price = line.product_id.lst_price

                # Convert from product currency to new line currency
                if product_currency != line.x_currency_id:
                    converted_price = product_currency._convert(
                        product_price,
                        line.x_currency_id,
                        company,
                        date
                    )
                    line.x_price_unit = converted_price
                else:
                    line.x_price_unit = product_price

                # Trigger conversion to order currency
                line._onchange_x_price_logic()

    def _prepare_invoice_line(self, **optional_values):
        """
        Override to pass custom currency fields to invoice lines
        """
        res = super(SaleOrderLine, self)._prepare_invoice_line(**optional_values)

        # Add custom currency fields to invoice line (DO NOT pass x_product_currency_id)
        res.update({
            'x_currency_id': self.x_currency_id.id,
            'x_price_unit': self.x_price_unit,
        })

        return res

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

        lines = super(SaleOrderLine, self).create(vals_list)

        # Trigger conversion after creation
        for line in lines:
            line._onchange_x_price_logic()

        return lines

    def write(self, vals):
        """
        Trigger conversion when currency or price changes
        """
        res = super(SaleOrderLine, self).write(vals)

        # If currency or negotiated price changed, recalculate
        if 'x_currency_id' in vals or 'x_price_unit' in vals:
            for line in self:
                line._onchange_x_price_logic()

        return res