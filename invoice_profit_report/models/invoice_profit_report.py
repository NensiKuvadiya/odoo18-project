# -*- coding: utf-8 -*-
import datetime
from odoo import models, api, fields


class InvoiceProfitReport(models.AbstractModel):
    _name = 'report.invoice_profit_report.report_invoice_profit_template'
    _description = 'Invoice Profit Report Parser'

    def _get_payment_date(self, invoice):
        """Get payment date using multiple methods."""
        best_date = None

        # Method 1: _get_reconciled_info_JSON_values
        try:
            payments = invoice._get_reconciled_info_JSON_values()
            if payments:
                for p in payments:
                    for key in ('date', 'payment_date', 'move_date'):
                        d = p.get(key)
                        if d:
                            if hasattr(d, 'strftime'):
                                pd = d
                            else:
                                try:
                                    pd = datetime.datetime.strptime(str(d), '%Y-%m-%d').date()
                                except Exception:
                                    continue
                            if not best_date or pd > best_date:
                                best_date = pd
        except Exception:
            pass

        # Method 2: invoice_payments_widget JSON
        if not best_date:
            try:
                import json
                widget = invoice.invoice_payments_widget
                if widget:
                    if isinstance(widget, str):
                        widget = json.loads(widget)
                    content = widget.get('content', []) if isinstance(widget, dict) else []
                    for p in content:
                        for key in ('date', 'payment_date'):
                            d = p.get(key)
                            if d:
                                if hasattr(d, 'strftime'):
                                    pd = d
                                else:
                                    try:
                                        pd = datetime.datetime.strptime(str(d), '%Y-%m-%d').date()
                                    except Exception:
                                        continue
                                if not best_date or pd > best_date:
                                    best_date = pd
            except Exception:
                pass

        # Method 3: reconciled move lines
        if not best_date:
            try:
                for move_line in invoice.line_ids:
                    for rec in move_line.matched_credit_ids:
                        other = rec.credit_move_id
                        if other and other.move_id and other.move_id.id != invoice.id:
                            d = other.move_id.date or other.date
                            if d:
                                if not best_date or d > best_date:
                                    best_date = d
                    for rec in move_line.matched_debit_ids:
                        other = rec.debit_move_id
                        if other and other.move_id and other.move_id.id != invoice.id:
                            d = other.move_id.date or other.date
                            if d:
                                if not best_date or d > best_date:
                                    best_date = d
            except Exception:
                pass

        # Method 4: payment_ids
        if not best_date:
            try:
                for pay in invoice.payment_id:
                    if pay.date:
                        if not best_date or pay.date > best_date:
                            best_date = pay.date
            except Exception:
                pass

        # Method 5: account_partial_reconcile
        if not best_date:
            try:
                domain_rec = [
                    ('account_id.account_type', 'in', ['asset_receivable', 'liability_payable']),
                    ('move_id', '=', invoice.id),
                ]
                inv_lines = self.env['account.move.line'].sudo().search(domain_rec)
                for inv_line in inv_lines:
                    for partial in inv_line.matched_credit_ids + inv_line.matched_debit_ids:
                        credit_line = partial.credit_move_id
                        debit_line = partial.debit_move_id
                        for ml in [credit_line, debit_line]:
                            if ml and ml.move_id and ml.move_id.id != invoice.id:
                                d = ml.move_id.date
                                if d and (not best_date or d > best_date):
                                    best_date = d
            except Exception:
                pass

        if best_date and hasattr(best_date, 'strftime'):
            return best_date.strftime('%d-%b-%y')
        return ''

    @api.model
    def _get_report_values(self, docids, data=None):
        wizard_id = data.get('wizard_id') if data else (docids[0] if docids else False)
        wizard = self.env['invoice.profit.report.wizard'].browse(wizard_id)

        company = wizard.company_id
        company_currency = company.currency_id
        cur_symbol = company_currency.symbol or company_currency.name or 'Rs.'

        domain = [
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
            ('company_id', '=', company.id),
            '|',
            '&', ('invoice_date', '>=', wizard.date_from), ('invoice_date', '<=', wizard.date_to),
            '&', ('date', '>=', wizard.date_from), ('date', '<=', wizard.date_to),
        ]
        if wizard.partner_ids:
            domain = [('partner_id', 'in', wizard.partner_ids.ids)] + domain

        invoices = self.env['account.move'].sudo().search(
            domain, order='invoice_date asc, date asc, name asc'
        )

        invoice_lines_data = []
        total_paid = total_vat = total_10 = total_20 = total_35 = total_50 = total_100 = total_amount_due = 0.0

        for invoice in invoices:
            inv_date = invoice.invoice_date or invoice.date
            invoice_currency = invoice.currency_id
            payment_date_str = self._get_payment_date(invoice)

            lines = invoice.invoice_line_ids.filtered(
                lambda l: l.display_type == 'product' or (not l.display_type and l.product_id)
            )
            if not lines:
                lines = invoice.invoice_line_ids.filtered(
                    lambda l: l.display_type not in ('line_section', 'line_note') and l.price_unit != 0
                )
            if not lines:
                continue

            first_line_of_invoice = True

            for line in lines:
                paid_amount = line.price_total or 0.0

                if invoice_currency != company_currency:
                    paid_amount = invoice_currency._convert(
                        paid_amount, company_currency, company,
                        inv_date or fields.Date.today()
                    )

                raw_tax = (line.price_total or 0.0) - (line.price_subtotal or 0.0)
                if invoice_currency != company_currency and raw_tax:
                    vat_amount = invoice_currency._convert(
                        raw_tax, company_currency, company,
                        inv_date or fields.Date.today()
                    )
                else:
                    vat_amount = raw_tax

                cost = 0.0
                if hasattr(line, 'purchase_price') and line.purchase_price:
                    cost = float(line.purchase_price) * float(line.quantity or 1.0)
                elif line.product_id and line.product_id.standard_price:
                    cost = float(line.product_id.standard_price) * float(line.quantity or 1.0)

                if invoice_currency != company_currency and cost:
                    cost = invoice_currency._convert(
                        cost, company_currency, company,
                        inv_date or fields.Date.today()
                    )

                if not cost:
                    cost = paid_amount * 0.75

                amount_due = 0.0
                if first_line_of_invoice:
                    try:
                        residual = invoice.amount_residual or 0.0
                        if invoice_currency != company_currency and residual:
                            residual = invoice_currency._convert(
                                residual, company_currency, company,
                                inv_date or fields.Date.today()
                            )
                        amount_due = residual
                    except Exception:
                        amount_due = 0.0

                profit  = paid_amount - cost - vat_amount
                pct_10  = profit * 0.10
                pct_20  = profit * 0.20
                pct_35  = profit * 0.35
                pct_50  = profit * 0.50
                pct_100 = profit * 1.0

                total_paid       += paid_amount
                total_vat        += vat_amount
                total_10         += pct_10
                total_20         += pct_20
                total_35         += pct_35
                total_50         += pct_50
                total_100        += pct_100
                total_amount_due += amount_due

                item_name = ''
                if line.product_id:
                    item_name = line.product_id.name or ''
                if not item_name and line.name:
                    item_name = line.name.split('\n')[0].strip()
                if not item_name:
                    item_name = 'Item'

                # FIX: Date & Customer shown on first line of EVERY invoice.
                # Same date different invoice => both show their date separately.
                if first_line_of_invoice:
                    show_date = inv_date.strftime('%d-%b-%y') if inv_date else ''
                    show_customer_name = invoice.partner_id.name if invoice.partner_id else ''
                    show_invoice_num   = invoice.name
                    show_payment_date  = payment_date_str
                    show_amount_due    = '%.2f' % amount_due
                else:
                    show_date = ''
                    show_customer_name = ''
                    show_invoice_num   = ''
                    show_payment_date  = ''
                    show_amount_due    = ''

                invoice_lines_data.append({
                    'invoice_date':   show_date,
                    'customer_name':  show_customer_name,
                    'item_name':      item_name,
                    'invoice_number': show_invoice_num,
                    'paid':           '%.2f' % paid_amount,
                    'vat':            '%.2f' % vat_amount,
                    'payment_date':   show_payment_date,
                    'amount_due':     show_amount_due,
                    'cost':           '%.2f' % cost,
                    'pct_10':         '%.2f' % pct_10,
                    'pct_20':         '%.2f' % pct_20,
                    'pct_35':         '%.2f' % pct_35,
                    'pct_50':         '%.2f' % pct_50,
                    'pct_100':        '%.2f' % pct_100,
                    'cur_symbol':     cur_symbol,
                    'is_first_line':  first_line_of_invoice,
                })
                first_line_of_invoice = False

        partner_name = partner_street = partner_city = partner_phone = partner_email = ''
        if wizard.partner_ids and len(wizard.partner_ids) == 1:
            p = wizard.partner_ids[0]
            partner_name   = p.name or ''
            partner_street = p.street or ''
            partner_city   = ', '.join(filter(None, [
                p.city or '', p.state_id.name if p.state_id else '', p.zip or ''
            ]))
            partner_phone  = p.phone or p.mobile or ''
            partner_email  = p.email or ''
        elif wizard.partner_ids:
            partner_name = ', '.join(wizard.partner_ids.mapped('name'))

        return {
            'doc_ids':   docids,
            'doc_model': 'invoice.profit.report.wizard',
            'docs':      wizard,
            'company_name':    company.name or '',
            'company_street':  company.street or '',
            'company_city':    ', '.join(filter(None, [
                company.city or '',
                company.state_id.name if company.state_id else '',
                company.zip or ''
            ])),
            'company_phone':   company.phone or '',
            'company_email':   company.email or '',
            'company_website': company.website or '',
            'partner_name':   partner_name,
            'partner_street': partner_street,
            'partner_city':   partner_city,
            'partner_phone':  partner_phone,
            'partner_email':  partner_email,
            'date_from': wizard.date_from.strftime('%d-%b-%Y') if wizard.date_from else '',
            'date_to':   wizard.date_to.strftime('%d-%b-%Y')   if wizard.date_to   else '',
            'invoice_lines':     invoice_lines_data,
            'total_paid':        '%.2f' % total_paid,
            'total_vat':         '%.2f' % total_vat,
            'total_amount_due':  '%.2f' % total_amount_due,
            'total_10':          '%.2f' % total_10,
            'total_20':          '%.2f' % total_20,
            'total_35':          '%.2f' % total_35,
            'total_50':          '%.2f' % total_50,
            'total_100':         '%.2f' % total_100,
            'cur_symbol':        cur_symbol,
        }