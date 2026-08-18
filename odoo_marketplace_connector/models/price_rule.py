# -*- coding: utf-8 -*-

import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class MarketplacePriceRule(models.Model):
    """Channel-specific pricing rules (markup, rounding, min/max)."""
    _name = 'marketplace.price.rule'
    _description = 'Marketplace Price Rule'
    _order = 'sequence, id'

    name = fields.Char(string='Rule Name', required=True)
    sequence = fields.Integer(string='Sequence', default=10)
    account_id = fields.Many2one('marketplace.account', string='Marketplace Account',
                                  required=True, ondelete='cascade')
    marketplace_type = fields.Selection(related='account_id.marketplace_type', store=True)

    # Rule type
    rule_type = fields.Selection([
        ('percentage_markup', 'Percentage Markup'),
        ('fixed_markup', 'Fixed Amount Markup'),
        ('fixed_price', 'Fixed Price'),
        ('formula', 'Formula (Cost × factor + offset)'),
    ], string='Rule Type', required=True, default='percentage_markup')

    # Rule values
    percentage = fields.Float(string='Markup %', digits=(5, 2), default=10.0,
                              help='e.g. 20 means Cost + 20%')
    fixed_amount = fields.Float(string='Fixed Amount', digits=(12, 2))
    price_factor = fields.Float(string='Price Factor', default=1.0,
                                help='Multiply cost by this factor')
    price_offset = fields.Float(string='Price Offset', digits=(12, 2),
                                help='Add this after factor multiplication')
    fixed_price = fields.Float(string='Fixed Price', digits=(12, 2))

    # Constraints
    min_price = fields.Float(string='Minimum Price', digits=(12, 2))
    max_price = fields.Float(string='Maximum Price', digits=(12, 2))
    round_to = fields.Float(string='Round To', default=0.99, digits=(5, 2),
                            help='Round price to end in this value. E.g. 0.99 → 199.99')
    include_shipping = fields.Boolean(string='Include Shipping Cost')
    shipping_cost = fields.Float(string='Shipping Cost to Add', digits=(12, 2))

    # Filters
    categ_id = fields.Many2one('product.category', string='Product Category',
                               help='Apply only to this category. Leave empty for all.')
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(related='account_id.company_id', store=True)

    # ----------------------------------------------------------------
    # Price computation
    # ----------------------------------------------------------------
    @api.model
    def _compute_marketplace_price(self, product, account):
        """Compute the final marketplace price for a product + account combination."""
        if not product or not account:
            return 0.0

        base_price = product.lst_price or 0.0
        cost = product.standard_price or base_price

        # Find matching rules
        domain = [
            ('account_id', '=', account.id),
            ('active', '=', True),
        ]
        rules = self.search(domain, order='sequence')

        if not rules:
            return base_price

        final_price = base_price

        for rule in rules:
            # Category filter
            if rule.categ_id and product.categ_id != rule.categ_id:
                continue

            if rule.rule_type == 'percentage_markup':
                final_price = cost * (1 + rule.percentage / 100.0)
            elif rule.rule_type == 'fixed_markup':
                final_price = cost + rule.fixed_amount
            elif rule.rule_type == 'fixed_price':
                final_price = rule.fixed_price
            elif rule.rule_type == 'formula':
                final_price = cost * rule.price_factor + rule.price_offset

            # Add shipping
            if rule.include_shipping:
                final_price += rule.shipping_cost

            # Apply min/max
            if rule.min_price and final_price < rule.min_price:
                final_price = rule.min_price
            if rule.max_price and final_price > rule.max_price:
                final_price = rule.max_price

            # Round
            if rule.round_to and rule.round_to > 0:
                integer_part = int(final_price)
                final_price = float(integer_part) + rule.round_to
                if final_price < integer_part:
                    final_price += 1.0

            break  # Apply first matching rule only

        return round(final_price, 2)
