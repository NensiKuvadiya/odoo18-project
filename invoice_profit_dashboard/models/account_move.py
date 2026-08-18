from odoo import models, api, fields, _
from odoo.exceptions import UserError
import logging
import json

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = 'account.move'

    @api.model
    def _get_product_cost_price(self, product, company):
        """
        Get standard/average cost price for a product.
        Uses standard_price from the product (cost method: standard or average).
        """
        if not product:
            return 0.0
        # Use product cost in company currency
        cost = product.with_company(company).standard_price
        return cost or 0.0

    def action_open_profit_dashboard(self):
        """
        Open the profit dashboard wizard for this invoice.
        Collects line data including credit note offsets (returns).
        """
        self.ensure_one()

        if self.move_type not in ('out_invoice', 'out_refund'):
            raise UserError(_('Profit dashboard is only available on Customer Invoices.'))

        lines_data = self._compute_profit_dashboard_data()

        # Get customer name
        customer_name = self.partner_id.display_name if self.partner_id else 'N/A'

        # Get currency from invoice (THIS IS THE MISSING PART)
        currency = self.currency_id
        currency_symbol = currency.symbol if currency else '₹'  # Default to ₹ if no currency found
        currency_name = currency.name if currency else 'Indian Rupee'

        # Convert to JSON for easier JS parsing
        dashboard_data = {
            'invoice_number': self.name,
            'customer_name': customer_name,
            'invoice_date': self.invoice_date.strftime('%Y-%m-%d') if self.invoice_date else '',
            'currency_symbol': currency_symbol,  # ADD THIS
            'currency_name': currency_name,  # ADD THIS
            'lines': lines_data
        }
        json_data = json.dumps(dashboard_data)

        _logger.info(f"Profit Dashboard Data: {json_data}")

        # Create the wizard record with the data
        wizard = self.env['invoice.profit.dashboard.wizard'].create({
            'invoice_id': self.id,
            'lines_data': json_data,
        })

        return {
            'name': _('Profit Dashboard — %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'invoice.profit.dashboard.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'dialog_size': 'xl',
            },
        }

    def _compute_profit_dashboard_data(self):
        """
        Compute profit data for each product line.
        Aggregates by product across the invoice and subtracts
        credit note returns linked to this invoice.
        """
        self.ensure_one()
        company = self.company_id

        # Gather invoice lines (skip notes / sections)
        product_map = {}  # key: product.id

        for line in self.invoice_line_ids:
            if not line.product_id or line.display_type in ('line_section', 'line_note'):
                continue

            p = line.product_id
            pid = p.id
            cost_price = self._get_product_cost_price(p, company)
            qty = line.quantity
            price_unit = line.price_unit
            discount = line.discount or 0.0
            price_subtotal = line.price_subtotal  # after discount, excl. tax

            if pid not in product_map:
                product_map[pid] = {
                    'product_id': pid,
                    'product_name': p.display_name,
                    'uom': line.product_uom_id.name or '',
                    'cost_price': cost_price,
                    'sale_price': price_unit,  # Add sale price per unit
                    'invoiced_qty': 0.0,
                    'invoiced_amount': 0.0,
                    'returned_qty': 0.0,
                    'returned_amount': 0.0,
                }

            if self.move_type == 'out_invoice':
                product_map[pid]['invoiced_qty'] += qty
                product_map[pid]['invoiced_amount'] += price_subtotal
            else:
                # out_refund: this IS a return
                product_map[pid]['returned_qty'] += qty
                product_map[pid]['returned_amount'] += price_subtotal

        # Find credit notes linked to this invoice (returns)
        if self.move_type == 'out_invoice':
            refund_moves = self.env['account.move'].search([
                ('move_type', '=', 'out_refund'),
                ('reversed_entry_id', '=', self.id),
                ('state', '=', 'posted'),
            ])
            for refund in refund_moves:
                for line in refund.invoice_line_ids:
                    if not line.product_id or line.display_type in ('line_section', 'line_note'):
                        continue
                    pid = line.product_id.id
                    if pid in product_map:
                        product_map[pid]['returned_qty'] += line.quantity
                        product_map[pid]['returned_amount'] += line.price_subtotal
                    else:
                        # Return for product not in original invoice (edge case)
                        p = line.product_id
                        cost_price = self._get_product_cost_price(p, company)
                        product_map[pid] = {
                            'product_id': pid,
                            'product_name': p.display_name,
                            'uom': line.product_uom_id.name or '',
                            'cost_price': cost_price,
                            'sale_price': line.price_unit,
                            'invoiced_qty': 0.0,
                            'invoiced_amount': 0.0,
                            'returned_qty': line.quantity,
                            'returned_amount': line.price_subtotal,
                        }

        # Build result list with computed profit fields
        result = []
        for pid, data in product_map.items():
            net_qty = data['invoiced_qty'] - data['returned_qty']
            net_invoice_amount = data['invoiced_amount'] - data['returned_amount']
            total_cost = data['cost_price'] * net_qty
            profit = net_invoice_amount - total_cost
            margin_pct = 0.0
            if net_invoice_amount:
                margin_pct = (profit / net_invoice_amount) * 100.0

            # Profit per unit (after returns)
            profit_per_unit = profit / net_qty if net_qty else 0.0

            result.append({
                'product_name': data['product_name'],
                'uom': data['uom'],
                'quantity': round(net_qty, 2),  # Net quantity after returns
                'sale_price': round(data['sale_price'], 2),
                'cost_price': round(data['cost_price'], 2),
                'profit_per_unit': round(profit_per_unit, 2),
                'total_sale_amount': round(net_invoice_amount, 2),
                'total_cost_amount': round(total_cost, 2),
                'total_profit': round(profit, 2),
                'margin_pct': round(margin_pct, 2),
                # Additional fields for detailed view
                'invoiced_qty': round(data['invoiced_qty'], 2),
                'returned_qty': round(data['returned_qty'], 2),
            })

        return result


class InvoiceProfitDashboardWizard(models.TransientModel):
    _name = 'invoice.profit.dashboard.wizard'
    _description = 'Invoice Profit Dashboard'

    invoice_id = fields.Many2one('account.move', string='Invoice', readonly=True)
    lines_data = fields.Text(string='Dashboard Data (JSON)', readonly=True)