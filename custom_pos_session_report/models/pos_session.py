from odoo import models, fields, api
from collections import defaultdict


class PosSession(models.Model):
    _inherit = 'pos.session'

    def _get_cash_drawer_summary(self):
        """Calculate cash drawer summary"""
        self.ensure_one()

        currency_data = defaultdict(lambda: {
            'opening_cash': 0.0,
            'cash_sales': 0.0,
            'cash_in': 0.0,
            'cash_out': 0.0,
            'expected_drawer_total': 0.0,
        })

        # Get cash payment method
        cash_payment_methods = self.payment_method_ids.filtered(lambda pm: pm.type == 'cash')

        for payment_method in cash_payment_methods:
            currency = payment_method.journal_id.currency_id or self.currency_id

            # Opening cash
            currency_data[currency]['opening_cash'] += self.cash_register_balance_start or 0.0

            # Cash sales from payments
            payments = self.env['pos.payment'].search([
                ('session_id', '=', self.id),
                ('payment_method_id', '=', payment_method.id)
            ])
            cash_sales = sum(payments.mapped('amount'))
            currency_data[currency]['cash_sales'] += cash_sales

            # Cash in/out from bank statement lines
            statement_lines = self.statement_line_ids.filtered(
                lambda l: l.journal_id == payment_method.journal_id
            )

            for line in statement_lines:
                # Check if it's a cash in/out operation (not a regular payment)
                if not line.pos_session_id or line.pos_session_id != self:
                    continue

                # Look for manual cash movements
                if line.payment_ref:
                    if 'Cash In' in line.payment_ref or 'Put Money In' in line.payment_ref:
                        currency_data[currency]['cash_in'] += abs(line.amount)
                    elif 'Cash Out' in line.payment_ref or 'Take Money Out' in line.payment_ref:
                        currency_data[currency]['cash_out'] += abs(line.amount)

            # Expected drawer total
            currency_data[currency]['expected_drawer_total'] = (
                    currency_data[currency]['opening_cash'] +
                    currency_data[currency]['cash_sales'] +
                    currency_data[currency]['cash_in'] -
                    currency_data[currency]['cash_out']
            )

        return dict(currency_data)

    def _get_payment_breakdown(self):
        """Calculate payment method breakdown"""
        self.ensure_one()

        payment_data = defaultdict(lambda: defaultdict(float))

        payments = self.env['pos.payment'].search([
            ('session_id', '=', self.id)
        ])

        for payment in payments:
            payment_method = payment.payment_method_id.name
            currency = payment.currency_id or self.currency_id
            payment_data[payment_method][currency] += payment.amount

        return dict(payment_data)

    def _get_opening_closing_details(self):
        """Get opening and closing cash control details"""
        self.ensure_one()

        opening_details = []
        closing_details = []

        # Get cash payment methods
        cash_payment_methods = self.payment_method_ids.filtered(lambda pm: pm.type == 'cash')

        for payment_method in cash_payment_methods:
            currency = payment_method.journal_id.currency_id or self.currency_id

            # Opening details
            if self.cash_register_balance_start:
                opening_notes = self.opening_notes or ''
                opening_details.append({
                    'currency': currency,
                    'details': self._parse_cash_control(opening_notes),
                    'total': self.cash_register_balance_start
                })

            # Closing details
            if self.state in ['closed', 'closing_control']:
                closing_notes = self.closing_notes or ''
                closing_details.append({
                    'currency': currency,
                    'details': self._parse_cash_control(closing_notes),
                    'total': self.cash_register_balance_end_real or 0.0
                })

        return opening_details, closing_details

    def _parse_cash_control(self, notes):
        """Parse cash control notes to extract bill counts"""
        details = []
        if not notes:
            return details

        lines = notes.split('\n')
        for line in lines:
            if 'x' in line.lower():
                try:
                    parts = line.split('x')
                    if len(parts) == 2:
                        count = parts[0].strip()
                        value = parts[1].strip()
                        details.append({'count': count, 'value': value})
                except:
                    continue

        return details

    def _get_all_currencies(self):
        """Get all currencies used in the session"""
        self.ensure_one()
        currencies = set()

        # From payments
        payments = self.env['pos.payment'].search([('session_id', '=', self.id)])
        for payment in payments:
            currencies.add(payment.currency_id or self.currency_id)

        # Session currency
        currencies.add(self.currency_id)

        return list(currencies)