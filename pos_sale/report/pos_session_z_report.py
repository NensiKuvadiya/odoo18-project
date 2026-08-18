# -*- coding: utf-8 -*-
from odoo import api, models
from collections import defaultdict


class PosSessionZReport(models.AbstractModel):
    _name = 'report.pos_sale.report_pos_session_z'
    _description = 'POS Session Z Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        sessions = self.env['pos.session'].browse(docids)
        return {
            'doc_ids': docids,
            'doc_model': 'pos.session',
            'docs': sessions,
            'data': [self._get_session_data(session) for session in sessions],
        }

    def _get_session_data(self, session):
        # ── Sales grouped by category → product ──────────────────────────────
        sales_lines = session.order_ids.filtered(
            lambda o: o.state in ('paid', 'invoiced', 'done')
        ).mapped('lines').filtered(lambda l: l.qty > 0)

        refund_lines = session.order_ids.filtered(
            lambda o: o.state in ('paid', 'invoiced', 'done')
        ).mapped('lines').filtered(lambda l: l.qty < 0)

        # Group sales
        cat_products = defaultdict(lambda: defaultdict(lambda: {'qty': 0.0, 'total': 0.0}))
        for line in sales_lines:
            cat = line.product_id.categ_id.name if line.product_id.categ_id else 'Not Categorized'
            prod = line.product_id.name
            cat_products[cat][prod]['qty'] += line.qty
            cat_products[cat][prod]['total'] += line.price_subtotal

        sales_by_category = []
        total_qty = 0.0
        total_sales = 0.0
        for cat_name, products in cat_products.items():
            cat_qty = sum(p['qty'] for p in products.values())
            cat_total = sum(p['total'] for p in products.values())
            prods = [{'name': pname, 'qty': pdata['qty'], 'total': pdata['total']}
                     for pname, pdata in products.items()]
            sales_by_category.append({
                'category': cat_name,
                'qty': cat_qty,
                'total': cat_total,
                'products': prods,
            })
            total_qty += cat_qty
            total_sales += cat_total

        # ── Taxes ────────────────────────────────────────────────────────────
        tax_data = defaultdict(lambda: {'tax_amount': 0.0, 'base_amount': 0.0})
        for line in sales_lines:
            if not line.tax_ids:
                tax_data['No Taxes']['base_amount'] += line.price_subtotal
            else:
                for tax in line.tax_ids:
                    tax_data[tax.name]['base_amount'] += line.price_subtotal
                    tax_data[tax.name]['tax_amount'] += line.price_subtotal_incl - line.price_subtotal

        taxes = [{'name': name, 'tax_amount': v['tax_amount'], 'base_amount': v['base_amount']}
                 for name, v in tax_data.items()]

        # ── Refunds ──────────────────────────────────────────────────────────
        refund_by_cat = defaultdict(lambda: defaultdict(lambda: {'qty': 0.0, 'total': 0.0}))
        for line in refund_lines:
            cat = line.product_id.categ_id.name if line.product_id.categ_id else 'Not Categorized'
            prod = line.product_id.name
            refund_by_cat[cat][prod]['qty'] += line.qty
            refund_by_cat[cat][prod]['total'] += line.price_subtotal

        refunds_by_category = []
        total_refund_qty = 0.0
        total_refund = 0.0
        for cat_name, products in refund_by_cat.items():
            cat_qty = sum(p['qty'] for p in products.values())
            cat_total = sum(p['total'] for p in products.values())
            prods = [{'name': pname, 'qty': pdata['qty'], 'total': pdata['total']}
                     for pname, pdata in products.items()]
            refunds_by_category.append({
                'category': cat_name,
                'qty': cat_qty,
                'total': cat_total,
                'products': prods,
            })
            total_refund_qty += cat_qty
            total_refund += cat_total

        # Refund taxes
        refund_tax_data = defaultdict(lambda: {'tax_amount': 0.0, 'base_amount': 0.0})
        for line in refund_lines:
            if not line.tax_ids:
                refund_tax_data['No Taxes']['base_amount'] += line.price_subtotal
            else:
                for tax in line.tax_ids:
                    refund_tax_data[tax.name]['base_amount'] += line.price_subtotal
                    refund_tax_data[tax.name]['tax_amount'] += line.price_subtotal_incl - line.price_subtotal

        refund_taxes = [{'name': name, 'tax_amount': v['tax_amount'], 'base_amount': v['base_amount']}
                        for name, v in refund_tax_data.items()]

        # ── Payments ─────────────────────────────────────────────────────────
        payment_data = defaultdict(float)
        for order in session.order_ids.filtered(lambda o: o.state in ('paid', 'invoiced', 'done')):
            for payment in order.payment_ids:
                payment_data[payment.payment_method_id.name] += payment.amount

        payments = [{'name': name, 'total': total} for name, total in payment_data.items()]

        # ── Discounts ────────────────────────────────────────────────────────
        discount_count = sum(1 for line in sales_lines if line.discount > 0)
        discount_amount = sum(
            line.price_unit * line.discount / 100 * line.qty
            for line in sales_lines if line.discount > 0
        )

        # ── Session total ────────────────────────────────────────────────────
        session_total = sum(o.amount_total for o in session.order_ids.filtered(
            lambda o: o.state in ('paid', 'invoiced', 'done')
        ))
        nb_transactions = len(session.order_ids.filtered(
            lambda o: o.state in ('paid', 'invoiced', 'done')
        ))

        # ── Cash In/Out moves with reason ────────────────────────────────────
        cash_in_out = []
        total_cash_in = 0.0
        total_cash_out = 0.0

        # In Odoo 17, cash in/out moves are bank statement lines without pos payment
        try:
            # Try Odoo 17 approach: session has _statement_ids or statement_ids
            for st in (session.statement_ids if hasattr(session, 'statement_ids') else []):
                for line in st.line_ids:
                    if not line.payment_id:  # not a regular payment → cash in/out
                        amount = line.amount
                        reason = line.payment_ref or line.name or ''
                        if amount >= 0:
                            cash_in_out.append({'credit': amount, 'debit': 0.0, 'reason': reason})
                            total_cash_in += amount
                        else:
                            cash_in_out.append({'credit': 0.0, 'debit': abs(amount), 'reason': reason})
                            total_cash_out += abs(amount)
        except Exception:
            pass

        # Fallback: try pos.session cash moves model if exists
        if not cash_in_out:
            try:
                cash_moves = self.env['pos.session'].search_read(
                    [('id', '=', session.id)], ['name']
                )
                # Check for cash_in_count/cash_out_count approach
                move_model = self.env.get('account.bank.statement.line')
                if move_model:
                    moves = move_model.search([
                        ('pos_session_id', '=', session.id),
                        ('payment_id', '=', False),
                    ])
                    for m in moves:
                        amount = m.amount
                        reason = getattr(m, 'payment_ref', '') or getattr(m, 'name', '')
                        if amount >= 0:
                            cash_in_out.append({'credit': amount, 'debit': 0.0, 'reason': reason})
                            total_cash_in += amount
                        else:
                            cash_in_out.append({'credit': 0.0, 'debit': abs(amount), 'reason': reason})
                            total_cash_out += abs(amount)
            except Exception:
                pass

        # ── Balance ──────────────────────────────────────────────────────────
        opening_notes = getattr(session, 'opening_notes', '') or ''
        closing_notes = getattr(session, 'closing_notes', '') or ''
        cash_balance_start = getattr(session, 'cash_register_balance_start', 0.0) or 0.0
        cash_balance_end = getattr(session, 'cash_register_balance_end_real', 0.0) or 0.0

        # ── Payment statement lines (Expected / Counted / Difference) ─────────
        statement_lines = []
        try:
            for pm in session.payment_method_ids:
                if pm.type == 'cash':
                    expected = cash_balance_start + sum(
                        p.amount for o in session.order_ids
                        for p in o.payment_ids if p.payment_method_id == pm
                    ) + total_cash_in - total_cash_out
                    counted = cash_balance_end
                    diff = counted - expected
                    statement_lines.append({
                        'name': pm.name + ' ' + session.name,
                        'expected': expected,
                        'counted': counted,
                        'difference': diff,
                        'is_cash': True,
                        'opening': cash_balance_start,
                        'transactions': [
                            {'name': session.name, 'amount': p.amount}
                            for o in session.order_ids
                            for p in o.payment_ids if p.payment_method_id == pm
                        ],
                        'cash_moves': cash_in_out,
                    })
                else:
                    pm_total = sum(
                        p.amount for o in session.order_ids
                        for p in o.payment_ids if p.payment_method_id == pm
                    )
                    statement_lines.append({
                        'name': pm.name + ' ' + session.name,
                        'expected': pm_total,
                        'counted': pm_total,
                        'difference': 0.0,
                        'is_cash': False,
                    })
        except Exception:
            pass

        # ── Parse money denomination notes ────────────────────────────────────
        def parse_denominations(notes):
            denoms = []
            if notes:
                for line in notes.splitlines():
                    line = line.strip()
                    if line.startswith('-'):
                        line = line.lstrip('- ').strip()
                    if 'x' in line:
                        parts = line.split('x', 1)
                        try:
                            count = int(parts[0].strip())
                            value = parts[1].strip()
                            denoms.append({'count': count, 'value': value})
                        except Exception:
                            pass
            return denoms

        return {
            'session': session,
            'currency': session.currency_id,
            'sales_by_category': sales_by_category,
            'total_qty': total_qty,
            'total_sales': total_sales,
            'taxes': taxes,
            'refunds_by_category': refunds_by_category,
            'total_refund_qty': total_refund_qty,
            'total_refund': total_refund,
            'refund_taxes': refund_taxes,
            'payments': payments,
            'discount_count': discount_count,
            'discount_amount': discount_amount,
            'session_total': session_total,
            'nb_transactions': nb_transactions,
            'cash_in_out': cash_in_out,
            'total_cash_in': total_cash_in,
            'total_cash_out': total_cash_out,
            'cash_balance_start': cash_balance_start,
            'cash_balance_end': cash_balance_end,
            'transferred_amount': 0.0,
            'statement_lines': statement_lines,
            'opening_notes': opening_notes,
            'closing_notes': closing_notes,
            'opening_denominations': parse_denominations(opening_notes),
            'closing_denominations': parse_denominations(closing_notes),
        }
