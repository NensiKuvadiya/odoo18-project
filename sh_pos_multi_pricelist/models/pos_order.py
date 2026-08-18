# -*- coding: utf-8 -*-
# Copyright (C) Softhealer Technologies.
from odoo import models, api, _, fields
from odoo.exceptions import UserError
from odoo.tools import float_is_zero


class PosOrder(models.Model):
    _inherit = 'pos.order'

    sh_currency_id = fields.Many2one('res.currency', 'POS Currency')
    # Fields for storing amounts in POS currency (for reference)
    amount_total_pos_currency = fields.Monetary(
        string='Total Amount (POS Currency)', currency_field='sh_currency_id', help='Total amount in POS currency')
    amount_tax_pos_currency = fields.Monetary(
        string='Tax Amount (POS Currency)', currency_field='sh_currency_id', help='Tax amount in POS currency')
    amount_untaxed_pos_currency = fields.Monetary(
        string='Untaxed Amount (POS Currency)', currency_field='sh_currency_id', help='Untaxed amount in POS currency')
    # currency_id = fields.Many2one('res.currency', related='config_id.currency_id', string="Currency")
    # currency_id = fields.Many2one('res.currency', compute='_compute_currency_id', string="Currency")

    # @api.depends('config_id', 'sh_currency_id')
    # def _compute_currency_id(self):
    #     for order in self:
    #         if order.sh_currency_id:
    #             order.currency_id = order.sh_currency_id
    #         else:
    #             order.currency_id = order.config_id.currency_id

    def _export_for_ui(self, order):
        """Override to include sh_currency_id field for the refund screen"""
        result = super(PosOrder, self)._export_for_ui(order)
        result['sh_currency_id'] = order.sh_currency_id.id if order.sh_currency_id else False
        return result

    @api.model
    def _order_fields(self, ui_order):
        res = super(PosOrder, self)._order_fields(ui_order)
        res['sh_currency_id'] = ui_order.get('sh_currency_id', False)
        
        # Store amounts in POS currency for reference
        res['amount_total_pos_currency'] = ui_order.get('amount_total', 0.0)
        res['amount_tax_pos_currency'] = ui_order.get('amount_tax', 0.0)
        # res['amount_untaxed_pos_currency'] = ui_order.get('amount_untaxed', 0.0)
        
        company = self.env['res.company'].browse(res.get('company_id'))
        
        # Ensure existing POS order fields are always in USD (company currency)
        if ui_order.get('sh_currency_id') and ui_order.get('sh_currency_id') != company.currency_id.id:
            pos_currency = self.env['res.currency'].browse(ui_order.get('sh_currency_id'))
            company_currency = company.currency_id
            date_order = ui_order.get('date_order', fields.Datetime.now())
            
            # Convert amounts to company currency and store in existing fields
            res['amount_total'] = pos_currency._convert(
                ui_order.get('amount_total', 0.0), company_currency, company, date_order)
            res['amount_tax'] = pos_currency._convert(
                ui_order.get('amount_tax', 0.0), company_currency, company, date_order)
            res['amount_paid'] = pos_currency._convert(
                ui_order.get('amount_paid', 0.0), company_currency, company, date_order)
            res['amount_return'] = pos_currency._convert(
                ui_order.get('amount_return', 0.0), company_currency, company, date_order)
        # If same currency, amounts are already in USD, no conversion needed
        
        # if ui_order.get('sh_currency_id', False):
        #     res['currency_id'] = ui_order.get('sh_currency_id', False)
        
        # Process order lines to store amounts in both currencies
        # lines = res.get('lines')
        new_lines = []
        if res.get('lines'):
            for line in res.get('lines', []):
                line_data = line[2]

                line_currency_data = self._update_order_line_currencies(line_data, company, ui_order.get('sh_currency_id'))
                line_data.update(line_currency_data)
                new_lines.append((0, 0, line_data))
        res['lines'] = new_lines
        
        # Process payment amounts to store in both currencies
        # if ui_order.get('statement_ids'):
        #     new_statement_ids = []
        #     for statement in ui_order.get('statement_ids', []):
        #         print('statement...', statement)
        #         statement_data = statement[2]
        #
        #         statement_currency_data = self._update_payment_currencies(statement_data, company, ui_order.get('sh_currency_id'))
        #         statement_data.update(statement_currency_data)
        #         new_statement_ids.append((0, 0, statement_data))
        #     res['statement_ids'] = new_statement_ids
        
        return res
    
    def _update_order_line_currencies(self, line_data, company, pos_currency_id):
        """Update order line amounts - existing fields in USD, new fields in POS currency"""
        res = {}
        if not pos_currency_id or pos_currency_id == company.currency_id.id:
            # Same currency, copy amounts
            res = {
                'price_subtotal_pos_currency': line_data.get('price_subtotal', 0.0),
                'price_tax_pos_currency': line_data.get('price_tax', 0.0),
                'price_total_pos_currency': line_data.get('price_subtotal_incl', 0.0),
            }
        else:
            # Different currency, convert amounts
            pos_currency = self.env['res.currency'].browse(pos_currency_id)
            company_currency = company.currency_id
            date_order = fields.Datetime.now()
            
            # Convert amounts to company currency for existing fields
            price_subtotal_company = pos_currency._convert(
                line_data.get('price_subtotal', 0.0), company_currency, company, date_order)
            # price_tax_company = pos_currency._convert(
            #     line_data.get('price_tax', 0.0),
            #     company_currency, company, date_order)
            price_total_company = pos_currency._convert(
                line_data.get('price_subtotal_incl', 0.0), company_currency, company, date_order)
            
            # Update existing fields to store amounts in USD
            res.update({
                'price_subtotal': price_subtotal_company,
                'price_subtotal_incl': price_total_company,
                'price_extra': pos_currency._convert(
                    line_data.get('price_extra', 0.0), company_currency, company, date_order),
                'total_cost': pos_currency._convert(
                    line_data.get('total_cost', 0.0), company_currency, company, date_order)
            })
            
            # Store POS currency amounts in reference fields
            res.update({
                'price_subtotal_pos_currency': line_data.get('price_subtotal', 0.0),
                'price_tax_pos_currency': line_data.get('price_tax', 0.0),
                'price_total_pos_currency': line_data.get('price_subtotal_incl', 0.0),
            })
        return res

    def _update_payment_currencies(self, payment_data, company, pos_currency_id):
        """Update payment amounts - amount field in POS currency, account_currency field in USD"""
        res = {}
        if not pos_currency_id or pos_currency_id == company.currency_id.id:
            # Same currency, copy amounts
            res = {
                'account_currency': payment_data.get('amount', 0.0),
            }
        else:
            # Different currency, convert amounts
            pos_currency = self.env['res.currency'].browse(pos_currency_id)
            company_currency = company.currency_id
            date_order = fields.Datetime.now()

            # Convert amount to company currency for account_currency field
            account_currency_amount = pos_currency._convert(
                payment_data.get('amount', 0.0), company_currency, company, date_order)

            # amount field keeps POS currency amount, account_currency field gets USD amount
            res = {
                'account_currency': account_currency_amount,
            }
        return res

    @api.model
    def _create_order_line(self, order, line_data):
        """Override to handle currency conversion for new order lines"""
        order_line = super(PosOrder, self)._create_order_line(order, line_data)
        
        # Update the order line with currency amounts
        if order.sh_currency_id:
            self._update_order_line_currencies(order_line, line_data, order.sh_currency_id.id)
        
        return order_line

    # def _process_order(self, order, draft, existing_order):
    #     # Safety net: block orders for tracked products without serial/lot numbers
    #     print('order.2...', order)
    #     data = order.get('data', {})
    #     if data.get('sh_currency_id', False):
    #         order['data']['currency_id'] = data.get('sh_currency_id', False)
    #     print('order...3.', order)
    #     return super()._process_order(order, draft, existing_order)

    @api.model
    def _payment_fields(self, order, ui_paymentline):
        res = super(PosOrder, self)._payment_fields(order, ui_paymentline)
        
        # Handle currency conversion for payment amounts
        if order.sh_currency_id and order.sh_currency_id != order.company_id.currency_id:
            pos_currency = order.sh_currency_id
            company_currency = order.company_id.currency_id
            date_order = order.date_order or fields.Datetime.now()
            
            # Convert amount to company currency for account_currency field
            account_currency_amount = pos_currency._convert(
                ui_paymentline.get('amount', 0.0), company_currency, order.company_id, date_order)
            
            # amount field keeps POS currency amount, account_currency field gets USD amount
            res.update({
                'account_currency': ui_paymentline.get('amount', 0.0),
                'amount': account_currency_amount,
                'currency': pos_currency.name,
                'sh_currency_id': order.sh_currency_id.id,
            })
        else:
            # Same currency, copy amounts
            res.update({
                'account_currency': ui_paymentline.get('amount', 0.0),
                'currency': order.company_id.currency_id.name,
                'sh_currency_id': order.sh_currency_id.id,
            })
        return res

    def _process_payment_lines(self, pos_order, order, pos_session, draft):
        """Create account.bank.statement.lines from the dictionary given to the parent function.

        If the payment_line is an updated version of an existing one, the existing payment_line will first be
        removed before making a new one.
        :param pos_order: dictionary representing the order.
        :type pos_order: dict.
        :param order: Order object the payment lines should belong to.
        :type order: pos.order
        :param pos_session: PoS session the order was created in.
        :type pos_session: pos.session
        :param draft: Indicate that the pos_order is not validated yet.
        :type draft: bool.
        """
        prec_acc = order.pricelist_id.currency_id.decimal_places

        order_bank_statement_lines = self.env['pos.payment'].search([('pos_order_id', '=', order.id)])
        order_bank_statement_lines.unlink()
        for payments in pos_order['statement_ids']:
            if not float_is_zero(payments[2]['amount'], precision_digits=prec_acc):
                order.add_payment(self._payment_fields(order, payments[2]))

        order.amount_paid = sum(order.payment_ids.mapped('amount'))
        if not draft and not float_is_zero(pos_order['amount_return'], prec_acc):
            cash_payment_method = pos_session.payment_method_ids.filtered('is_cash_count')[:1]
            if not cash_payment_method:
                raise UserError(_("No cash statement found for this session. Unable to record returned cash."))

            return_amount = 0
            sc = order.pricelist_id.currency_id
            if pos_order.get('currency_amount') and pos_order.get('currency_symbol'):
                oc = self.env['res.currency'].search([('name', '=', pos_order.get('currency_name', ''))])
                if oc != sc:
                    return_amount = sc._convert(pos_order.get('amount_return', 0), oc, order.company_id,
                                                order.date_order)

            return_payment_vals = {
                'name': _('return'),
                'pos_order_id': order.id,
                'amount': -pos_order['amount_return'],
                'payment_date': fields.Datetime.now(),
                'payment_method_id': cash_payment_method.id,
                'account_currency': -return_amount or 0.0,
                'currency': pos_order.get('currency_name', order.pricelist_id.currency_id.name),
            }
            order.add_payment(return_payment_vals)
