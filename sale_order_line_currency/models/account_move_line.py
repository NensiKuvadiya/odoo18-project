# -*- coding: utf-8 -*-

from odoo import models, fields, api


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    # Custom Fields for Line-Level Currency (mirrored from sale.order.line)
    x_currency_id = fields.Many2one(
        'res.currency',
        string="Line Currency",
        help="Currency in which this line item was originally quoted"
    )

    x_price_unit = fields.Float(
        string="Line Price",
        digits='Product Price',
        help="Original price per unit in the Line Currency"
    )

    x_price_subtotal = fields.Monetary(
        string="Line Subtotal",
        compute='_compute_x_subtotal',
        currency_field='x_currency_id',
        store=True,
        help="Calculated as: Quantity × Line Price (in Line Currency)"
    )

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

    @api.depends('x_price_unit', 'quantity')
    def _compute_x_subtotal(self):
        """Calculate the line subtotal in the line currency"""
        for line in self:
            if line.x_currency_id:
                line.x_price_subtotal = line.x_price_unit * line.quantity
            else:
                line.x_price_subtotal = 0.0

    @api.depends('product_id')
    def _compute_x_name(self):
        """Compute the description from product"""
        for line in self:
            if not line.product_id or line.display_type in ('line_section', 'line_note'):
                continue

            # Get product display name with variant attributes
            if line.product_id:
                line.x_name = line._get_computed_name()

    def _get_computed_name(self):
        """Get the computed product name - similar to sale order line"""
        self.ensure_one()

        if not self.product_id:
            return self.name

        if self.move_id.move_type in ('out_invoice', 'out_refund'):
            # For customer invoices
            if self.product_id.description_sale:
                return self.product_id.description_sale
        else:
            # For vendor bills
            if self.product_id.description_purchase:
                return self.product_id.description_purchase

        return self.product_id.get_product_multiline_description_sale()

    @api.onchange('x_currency_id')
    def _onchange_line_currency(self):
        """
        When line currency changes, convert the price from product currency
        to the selected line currency
        """
        for line in self:
            if line.product_id and line.move_id:
                # Get product currency - either from stored field or from product
                product_currency = line.x_product_currency_id or line.product_id.currency_id or self.env.company.currency_id

                # If x_product_currency_id is not set, set it now
                if not line.x_product_currency_id:
                    line.x_product_currency_id = product_currency

                if line.x_currency_id and line.display_type == 'product':
                    date = line.move_id.invoice_date or line.move_id.date or fields.Date.today()
                    company = line.move_id.company_id or self.env.company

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

                    # Also update price_unit in invoice currency
                    if line.x_currency_id != line.move_id.currency_id:
                        line.price_unit = line.x_currency_id._convert(
                            line.x_price_unit,
                            line.move_id.currency_id,
                            company,
                            date
                        )
                    else:
                        line.price_unit = line.x_price_unit

    @api.onchange('x_price_unit')
    def _onchange_x_price_unit(self):
        """
        When line price changes, convert back to invoice currency
        """
        for line in self:
            if line.x_currency_id and line.move_id and line.move_id.currency_id and line.x_price_unit and line.display_type == 'product':
                date = line.move_id.invoice_date or line.move_id.date or fields.Date.today()
                company = line.move_id.company_id or self.env.company

                # Convert from LINE currency BACK TO INVOICE currency
                converted_price = line.x_currency_id._convert(
                    line.x_price_unit,
                    line.move_id.currency_id,
                    company,
                    date
                )

                line.price_unit = converted_price

    @api.model_create_multi
    def create(self, vals_list):
        """
        Ensure currency fields are properly set on creation
        """
        for vals in vals_list:
            move = None
            if 'move_id' in vals:
                move = self.env['account.move'].browse(vals['move_id'])

            # If line currency not specified, use move currency
            if 'x_currency_id' not in vals and move:
                vals['x_currency_id'] = move.currency_id.id

            # Handle product currency and price conversion on create
            if 'product_id' in vals and move:
                product = self.env['product.product'].browse(vals['product_id'])
                product_currency = product.currency_id or self.env.company.currency_id
                vals['x_product_currency_id'] = product_currency.id

                if 'x_price_unit' not in vals:
                    line_currency = self.env['res.currency'].browse(
                        vals.get('x_currency_id', move.currency_id.id)
                    )

                    date = move.invoice_date or move.date or fields.Date.today()
                    company = move.company_id or self.env.company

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

        lines = super(AccountMoveLine, self).create(vals_list)

        return lines