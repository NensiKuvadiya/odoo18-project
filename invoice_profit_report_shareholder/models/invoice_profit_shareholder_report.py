# -*- coding: utf-8 -*-
from odoo import models, api, fields


class InvoiceProfitShareholderReport(models.AbstractModel):
    _name = 'report.invoice_profit_report_shareholder.report_template'
    _description = 'Invoice Profit Report Shareholder'

    @api.model
    def _get_report_values(self, docids, data=None):
        # FIX: wizard ID data dict mathi lo, docids par depend na karo
        wizard_id = (data or {}).get('wizard_id') or (docids[0] if docids else None)
        if not wizard_id:
            raise ValueError("Wizard ID not found. Please print from the wizard form.")

        wizard = self.env['invoice.profit.shareholder.report.wizard'].browse(wizard_id)

        company = wizard.company_id
        company_currency = company.currency_id
        cur_symbol = company_currency.symbol or 'Rs.'

        # Selected shareholders
        selected = wizard._get_selected_shareholders()

        # Get domain for invoices
        domain = [
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
            ('company_id', '=', company.id),
            ('invoice_date', '>=', wizard.date_from),
            ('invoice_date', '<=', wizard.date_to),
        ]
        if wizard.partner_ids:
            domain.append(('partner_id', 'in', wizard.partner_ids.ids))

        invoices = self.env['account.move'].search(domain)

        lines_data = []
        total_paid = total_vat = total_amount_due = 0.0
        total_10 = total_20 = total_35a = total_35b = total_100 = 0.0

        for invoice in invoices:
            inv_date = invoice.invoice_date or invoice.date
            inv_currency = invoice.currency_id
            first_line = True

            for line in invoice.invoice_line_ids:
                if line.display_type in ('line_section', 'line_note'):
                    continue

                # --- Currency conversion to company currency ---
                line_total_subtotal = line.price_subtotal or 0.0
                line_total_total    = line.price_total or 0.0

                # Convert line amounts if invoice currency != company currency
                if inv_currency and inv_currency != company_currency:
                    conv_date = inv_date or fields.Date.today()
                    paid_converted = inv_currency._convert(
                        line_total_total, company_currency, company, conv_date)
                    subtotal_converted = inv_currency._convert(
                        line_total_subtotal, company_currency, company, conv_date)
                else:
                    paid_converted     = line_total_total
                    subtotal_converted = line_total_subtotal

                paid = paid_converted
                vat  = paid_converted - subtotal_converted

                # Cost (use company currency standard_price)
                cost = 0.0
                if line.product_id and line.product_id.standard_price:
                    raw_cost = line.product_id.standard_price * (line.quantity or 1.0)
                    # standard_price is already in company currency in Odoo
                    cost = raw_cost
                if not cost:
                    cost = paid * 0.75

                profit = paid - cost - vat

                if first_line:
                    # Convert amount_residual to company currency
                    if inv_currency and inv_currency != company_currency:
                        amount_due = inv_currency._convert(
                            invoice.amount_residual or 0.0,
                            company_currency, company,
                            inv_date or fields.Date.today())
                    else:
                        amount_due = invoice.amount_residual or 0.0
                    payment_date = self._get_payment_date(invoice)
                else:
                    amount_due   = ''
                    payment_date = ''

                lines_data.append({
                    'invoice_date':    inv_date.strftime('%d-%b-%y') if first_line else '',
                    'customer_name':   invoice.partner_id.name if first_line else '',
                    'item_name':       line.product_id.display_name or line.name,
                    'invoice_number':  invoice.name if first_line else '',
                    'paid':            '%.2f' % paid,
                    'vat':             '%.2f' % vat,
                    'payment_date':    payment_date,
                    'amount_due':      '%.2f' % amount_due if amount_due != '' else '',
                    'cost':            '%.2f' % cost,
                    'pct_10':          '%.2f' % (profit * 0.10),
                    'pct_20':          '%.2f' % (profit * 0.20),
                    'pct_35a':         '%.2f' % (profit * 0.35),
                    'pct_35b':         '%.2f' % (profit * 0.35),
                    'pct_100':         '%.2f' % (profit * 1.0),
                    'cur_symbol':      cur_symbol,
                    # Store original currency symbol for display reference
                    'orig_currency':   inv_currency.symbol if inv_currency != company_currency else '',
                })

                total_paid       += paid
                total_vat        += vat
                if first_line:
                    total_amount_due += (amount_due if isinstance(amount_due, float) else 0.0)
                total_10  += profit * 0.10
                total_20  += profit * 0.20
                total_35a += profit * 0.35
                total_35b += profit * 0.35
                total_100 += profit * 1.0

                first_line = False

        return {
            'doc_ids':              docids,
            'doc_model':            'invoice.profit.shareholder.report.wizard',
            'docs':                 wizard,
            'date_from':            wizard.date_from.strftime('%d-%b-%Y'),
            'date_to':              wizard.date_to.strftime('%d-%b-%Y'),
            'invoice_lines':        lines_data,
            'selected_shareholders': selected,
            'total_paid':           '%.2f' % total_paid,
            'total_vat':            '%.2f' % total_vat,
            'total_amount_due':     '%.2f' % total_amount_due,
            'total_10':             '%.2f' % total_10,
            'total_20':             '%.2f' % total_20,
            'total_35a':            '%.2f' % total_35a,
            'total_35b':            '%.2f' % total_35b,
            'total_100':            '%.2f' % total_100,
            'cur_symbol':           cur_symbol,
            'company_currency_name': company_currency.name,
        }

    def _get_payment_date(self, invoice):
        """
        Odoo 18 compatible payment date fetch.
        account.move na reconciled payments mathi date lo.
        """
        try:
            # Method 1: invoice_payments_widget (Odoo 16/17/18)
            if hasattr(invoice, 'invoice_payments_widget') and invoice.invoice_payments_widget:
                payments_info = invoice.invoice_payments_widget
                if isinstance(payments_info, dict):
                    content = payments_info.get('content', [])
                    if content:
                        date_val = content[0].get('date') or content[0].get('payment_date')
                        if date_val:
                            if hasattr(date_val, 'strftime'):
                                return date_val.strftime('%d-%b-%y')
                            return str(date_val)

            # Method 2: reconciled_invoice_ids / payment move lines
            payment_lines = invoice.line_ids.filtered(
                lambda l: l.account_id.account_type in ('asset_receivable', 'liability_payable')
                and l.reconciled
            )
            dates = []
            for line in payment_lines:
                for partial in line.matched_credit_ids + line.matched_debit_ids:
                    counterpart = partial.credit_move_id if partial.debit_move_id == line else partial.debit_move_id
                    if counterpart.date:
                        dates.append(counterpart.date)

            if dates:
                latest = max(dates)
                if hasattr(latest, 'strftime'):
                    return latest.strftime('%d-%b-%y')
                return str(latest)

        except Exception:
            pass

        return ''