# -*- coding: utf-8 -*-
import io
import base64
from odoo import models, fields, api
from odoo.exceptions import UserError

# Shareholder options: value -> (label, multiplier)
SHAREHOLDER_OPTIONS = [
    ('10',  '10%'),
    ('20',  '20%'),
    ('35a', '35% (Shareholder 3)'),
    ('35b', '35% (Shareholder 4)'),
    ('100', '100%'),
]

# Map shareholder key -> percentage multiplier
SHAREHOLDER_MULTIPLIER = {
    '10':  0.10,
    '20':  0.20,
    '35a': 0.35,
    '35b': 0.35,
    '100': 1.0,
}


class InvoiceProfitShareholderReportWizard(models.TransientModel):
    _name = 'invoice.profit.shareholder.report.wizard'
    _description = 'Invoice Profit Report Wizard'

    date_from = fields.Date(string='Date From', required=True, default=fields.Date.context_today)
    date_to   = fields.Date(string='Date To',   required=True, default=fields.Date.context_today)
    partner_ids = fields.Many2many(
        'res.partner', string='Customers',
        help='Select customer',
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        required=True, default=lambda self: self.env.company,
    )

    # Shareholder Payment multi-select (Many2many on a selection helper model)
    shareholder_payment = fields.Many2many(
        'invoice.profit.shareholder.option',
        relation='inv_profit_sh_wizard_option_rel',
        string='Shareholder Payment',
        help='Select which shareholder percentages to include in the report. Leave empty to show all.',
    )

    # Show "Create Invoice" button only when exactly one shareholder is selected
    show_create_invoice = fields.Boolean(
        string='Show Create Invoice Button',
        compute='_compute_show_create_invoice',
    )

    # Excel file fields (stored temporarily for download)
    excel_file     = fields.Binary(string='Excel File', readonly=True)
    excel_filename = fields.Char(string='Excel Filename', readonly=True)

    @api.depends('shareholder_payment')
    def _compute_show_create_invoice(self):
        for rec in self:
            rec.show_create_invoice = len(rec.shareholder_payment) >= 1

    def _get_selected_shareholders(self):
        """Return list of selected shareholder keys, or all if none selected."""
        if self.shareholder_payment:
            return [r.key for r in self.shareholder_payment]
        return ['10', '20', '35a', '35b', '100']

    def _get_company_currency_amount(self, amount, currency, date):
        """Convert amount from given currency to company currency."""
        company_currency = self.company_id.currency_id
        if not currency or currency == company_currency:
            return amount
        return currency._convert(
            amount,
            company_currency,
            self.company_id,
            date or fields.Date.today(),
        )

    def action_print_report(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError('Date From must be earlier than or equal to Date To.')

        return self.env.ref(
            'invoice_profit_report_shareholder.action_invoice_profit_shareholder_report'
        ).report_action(
            None,
            data={'wizard_id': self.id, 'active_id': self.id}
        )

    # ------------------------------------------------------------------
    # CREATE INVOICE ACTION
    # ------------------------------------------------------------------
    # def action_create_invoice(self):
    #     """
    #     Create draft vendor/customer invoices for each selected shareholder.
    #     """
    #     self.ensure_one()
    #     if self.date_from > self.date_to:
    #         raise UserError('Date From must be earlier than or equal to Date To.')
    #
    #     selected_keys = self._get_selected_shareholders()
    #     if not selected_keys:
    #         raise UserError('Please select at least one shareholder to create invoices.')
    #
    #     # Human-readable label map
    #     label_map = {
    #         '10': '10%',
    #         '20': '20%',
    #         '35a': '35% (Shareholder 3)',
    #         '35b': '35% (Shareholder 4)',
    #         '100': '100%',
    #     }
    #
    #     # ----- 1. Collect invoices in date range (common for all shareholders) -----
    #     domain = [
    #         ('move_type', '=', 'out_invoice'),
    #         ('state', '=', 'posted'),
    #         ('company_id', '=', self.company_id.id),
    #         ('invoice_date', '>=', self.date_from),
    #         ('invoice_date', '<=', self.date_to),
    #     ]
    #     if self.partner_ids:
    #         domain.append(('partner_id', 'in', self.partner_ids.ids))
    #
    #     invoices = self.env['account.move'].search(domain)
    #     if not invoices:
    #         raise UserError('No posted invoices found for the selected date range and filters.')
    #
    #     # ----- 2. Compute total in company currency (common for all shareholders) -----
    #     company_currency = self.company_id.currency_id
    #     total_in_company_currency = 0.0
    #     for inv in invoices:
    #         inv_date = inv.invoice_date or fields.Date.today()
    #         converted = self._get_company_currency_amount(
    #             inv.amount_total,
    #             inv.currency_id,
    #             inv_date,
    #         )
    #         total_in_company_currency += converted
    #
    #     # ----- 3. Build description from invoice names (common for all shareholders) -----
    #     invoice_names = ', '.join(inv.name for inv in invoices if inv.name)
    #
    #     # ----- 4. Get income account from product or company fallback (will be reused) -----
    #     sample_product = self.env['product.product'].search([('name', '=', 'Shareholder 10% Share')], limit=1)
    #     account = None
    #     if sample_product:
    #         account = (
    #                 sample_product.property_account_income_id
    #                 or sample_product.categ_id.property_account_income_categ_id
    #         )
    #     if not account:
    #         account = self.env['account.account'].search([
    #             ('company_id', '=', self.company_id.id),
    #             ('account_type', '=', 'income'),
    #         ], limit=1)
    #
    #     # ----- 5. Create a separate invoice for each selected shareholder -----
    #     created_invoices = []
    #     Product = self.env['product.product']
    #     created_invoice_info = []  # Store info as dictionary instead of just name
    #
    #     for sh_key in selected_keys:
    #         multiplier = SHAREHOLDER_MULTIPLIER.get(sh_key, 0.0)
    #         sh_label = label_map.get(sh_key, sh_key)
    #         product_name = 'Shareholder {} Share'.format(sh_label)
    #
    #         # Find or create the shareholder product
    #         product = Product.search([('name', '=', product_name)], limit=1)
    #         if not product:
    #             product = Product.create({
    #                 'name': product_name,
    #                 'type': 'service',
    #                 'invoice_policy': 'order',
    #             })
    #
    #         # Calculate shareholder amount
    #         shareholder_amount = total_in_company_currency * multiplier
    #
    #         # Create draft invoice
    #         move_vals = {
    #             'move_type': 'out_invoice',
    #             'company_id': self.company_id.id,
    #             'currency_id': company_currency.id,
    #             'invoice_line_ids': [
    #                 (0, 0, {
    #                     'product_id': product.id,
    #                     'name': product_name,
    #                     'quantity': 1.0,
    #                     'price_unit': shareholder_amount,
    #                     'account_id': account.id if account else False,
    #                 }),
    #                 (0, 0, {
    #                     'display_type': 'line_section',
    #                     'name': invoice_names,
    #                 }),
    #             ],
    #         }
    #         new_invoice = self.env['account.move'].create(move_vals)
    #         created_invoices.append(new_invoice)
    #
    #         # Store invoice info safely
    #         invoice_display_name = new_invoice.name or f"Draft Invoice #{new_invoice.id}"
    #         created_invoice_info.append(f"{invoice_display_name} ({sh_label})")
    #
    #     # ----- 6. Show appropriate response -----
    #     if len(created_invoices) == 1:
    #         # If only one invoice created, open it directly
    #         return {
    #             'type': 'ir.actions.act_window',
    #             'name': 'Shareholder Invoice',
    #             'res_model': 'account.move',
    #             'res_id': created_invoices[0].id,
    #             'view_mode': 'form',
    #             'target': 'current',
    #         }
    #     else:
    #         # For multiple invoices, show success message with details
    #         invoice_list = '\n'.join(created_invoice_info)
    #         message = f"{len(created_invoices)} invoices created successfully:\n\n{invoice_list}\n\nYou can find them in the Invoices menu."
    #
    #         # Return a warning message that will be shown to the user
    #         return {
    #             'type': 'ir.actions.client',
    #             'tag': 'display_notification',
    #             'params': {
    #                 'title': 'Invoices Created Successfully',
    #                 'message': message,
    #                 'type': 'success',
    #                 'sticky': True,
    #                 'next': {
    #                     'type': 'ir.actions.act_window_close',
    #                 }
    #             }
    #         }

    # ----------------------------------------------------------------
    # Create Vendor bill
    # ----------------------------------------------------------------
    def action_create_vendor_bill(self):
        """
        Create draft vendor bills (Supplier Invoices) for each selected shareholder.

        Real-life scenario:
        Company pays shareholders their profit share = Vendor Bill
        Shareholder sends bill to company for their share
        """
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError('Date From must be earlier than or equal to Date To.')

        selected_keys = self._get_selected_shareholders()
        if not selected_keys:
            raise UserError('Please select at least one shareholder to create vendor bills.')

        # Human-readable label map
        label_map = {
            '10': '10%',
            '20': '20%',
            '35a': '35% (Shareholder 3)',
            '35b': '35% (Shareholder 4)',
            '100': '100%',
        }

        # ----- 1. Collect invoices in date range -----
        domain = [
            ('move_type', '=', 'out_invoice'),  # Customer invoices that company issued
            ('state', '=', 'posted'),
            ('company_id', '=', self.company_id.id),
            ('invoice_date', '>=', self.date_from),
            ('invoice_date', '<=', self.date_to),
        ]
        if self.partner_ids:
            domain.append(('partner_id', 'in', self.partner_ids.ids))

        invoices = self.env['account.move'].search(domain)
        if not invoices:
            raise UserError('No posted invoices found for the selected date range.')

        # ----- 2. Calculate total PROFIT in company currency (same logic as report) -----
        # Report uses: profit = paid - cost - vat  (per invoice line)
        # Shareholder % is applied on profit, NOT on total invoice amount.
        company_currency = self.company_id.currency_id
        total_profit = 0.0

        for inv in invoices:
            inv_date = inv.invoice_date or fields.Date.today()
            inv_currency = inv.currency_id

            for line in inv.invoice_line_ids:
                if line.display_type in ('line_section', 'line_note'):
                    continue

                line_total = line.price_total or 0.0
                line_subtotal = line.price_subtotal or 0.0

                # Convert to company currency if needed
                if inv_currency and inv_currency != company_currency:
                    paid = inv_currency._convert(line_total, company_currency, self.company_id, inv_date)
                    subtotal = inv_currency._convert(line_subtotal, company_currency, self.company_id, inv_date)
                else:
                    paid = line_total
                    subtotal = line_subtotal

                vat = paid - subtotal

                # Cost: same as report logic
                cost = 0.0
                if line.product_id and line.product_id.standard_price:
                    cost = line.product_id.standard_price * (line.quantity or 1.0)
                if not cost:
                    cost = paid * 0.75

                profit = paid - cost - vat
                total_profit += profit

        if total_profit == 0:
            raise UserError('Total profit is zero. Cannot create vendor bills.')

        # ----- 3. Build description from invoice references -----
        invoice_refs = ', '.join(inv.name for inv in invoices if inv.name)
        description = invoice_refs
        # ----- 4. Get expense account for shareholder payments -----
        # We need to search without company_id filter first
        expense_account = self.env['account.account'].search([
            ('account_type', '=', 'expense'),
        ], limit=1)

        if not expense_account:
            raise UserError('No expense account found. Please configure chart of accounts first.')

        # ----- 5. Get or create product for shareholder profit share -----
        Product = self.env['product.product']
        product = Product.search([
            ('name', '=', 'Shareholder Profit Distribution'),
        ], limit=1)

        if not product:
            product = Product.create({
                'name': 'Shareholder Profit Distribution',
                'type': 'service',
                'purchase_method': 'purchase',  # For vendor bills
            })

        # ----- 6. Create Vendor Bill (Supplier Invoice) for each shareholder -----
        created_bills = []
        created_bill_info = []

        for sh_key in selected_keys:
            multiplier = SHAREHOLDER_MULTIPLIER.get(sh_key, 0.0)
            sh_label = label_map.get(sh_key, sh_key)

            # Get or create partner for this shareholder
            partner_name = f"Shareholder - {sh_label}"
            partner = self.env['res.partner'].search([
                ('name', '=', partner_name),
            ], limit=1)

            if not partner:
                partner = self.env['res.partner'].create({
                    'name': partner_name,
                    'supplier_rank': 1,  # Mark as supplier
                    'is_company': False,
                })

            # Calculate shareholder amount based on PROFIT (same as report)
            shareholder_amount = total_profit * multiplier

            if shareholder_amount == 0:
                continue  # Skip if amount is zero

            # Create Vendor Bill (move_type = 'in_invoice')
            move_vals = {
                'move_type': 'in_invoice',  # Supplier Invoice / Vendor Bill
                'partner_id': partner.id,
                'company_id': self.company_id.id,
                'currency_id': company_currency.id,
                'invoice_date': fields.Date.today(),
                'invoice_line_ids': [
                    (0, 0, {
                        'product_id': product.id,
                        'name': f"Profit Share - {sh_label}",
                        'quantity': 1.0,
                        'price_unit': shareholder_amount,
                        'account_id': expense_account.id,
                    }),
                    (0, 0, {
                        'display_type': 'line_section',
                        'name': description,
                    }),
                ],
            }

            try:
                new_bill = self.env['account.move'].create(move_vals)
                created_bills.append(new_bill)

                bill_name = new_bill.name or f"Draft Bill #{new_bill.id}"
                created_bill_info.append(
                    f"• {bill_name}: {sh_label} = {company_currency.symbol}{shareholder_amount:,.2f}")

            except Exception as e:
                raise UserError(f"Error creating bill for {sh_label}: {str(e)}")

        if not created_bills:
            raise UserError('No vendor bills were created (all amounts were zero or error occurred).')

        # ----- 7. Return response -----
        if len(created_bills) == 1:
            # Open single vendor bill
            return {
                'type': 'ir.actions.act_window',
                'name': 'Shareholder Vendor Bill',
                'res_model': 'account.move',
                'res_id': created_bills[0].id,
                'view_mode': 'form',
                'target': 'current',
            }
        else:
            # Show success message and close wizard
            bill_list = '\n'.join(created_bill_info)
            full_message = f"{len(created_bills)} vendor bills created successfully:\n\n{bill_list}\n\nYou can view them in Accounting > Vendors > Vendor Bills."

            # Return notification
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Vendor Bills Created Successfully',
                    'message': full_message,
                    'type': 'success',
                    'sticky': True,
                    'next': {
                        'type': 'ir.actions.act_window_close',
                    }
                }
            }

    # ------------------------------------------------------------------
    # EXCEL DOWNLOAD
    # ------------------------------------------------------------------
    def action_download_excel(self):
        """Generate and download Excel report."""
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError('Date From must be earlier than or equal to Date To.')

        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
            from openpyxl.utils import get_column_letter
        except ImportError:
            raise UserError('openpyxl library is not installed. Please install it: pip install openpyxl')

        # Get report data using same parser
        report_model = self.env['report.invoice_profit_report_shareholder.report_template']
        data_vals = report_model._get_report_values([self.id], data={'wizard_id': self.id})
        invoice_lines = data_vals.get('invoice_lines', [])
        cur = data_vals.get('cur_symbol', 'Rs.')
        selected = data_vals.get('selected_shareholders', ['10', '20', '35a', '35b', '100'])

        # Map key -> header label
        key_label = {
            '10':  '10%',
            '20':  '20%',
            '35a': '35%',
            '35b': '35%',
            '100': '100%',
        }
        # Map key -> data field
        key_field = {
            '10':  'pct_10',
            '20':  'pct_20',
            '35a': 'pct_35a',
            '35b': 'pct_35b',
            '100': 'pct_100',
        }
        key_total = {
            '10':  'total_10',
            '20':  'total_20',
            '35a': 'total_35a',
            '35b': 'total_35b',
            '100': 'total_100',
        }

        # Build dynamic headers
        fixed_headers = [
            'Invoice Date', 'Customer', 'Invoice Item', 'Invoice #',
            'Paid ({})'.format(cur), 'VAT ({})'.format(cur), 'Payment Date',
            'Amount Due ({})'.format(cur), 'Cost ({})'.format(cur),
        ]
        shareholder_headers = [key_label[k] for k in selected]
        headers = fixed_headers + shareholder_headers
        total_cols = len(headers)

        # ── Create workbook ──────────────────────────────────────────────────
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = 'Invoice Profit Report'

        ws.page_setup.orientation = 'landscape'
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.page_setup.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.print_title_rows = '1:3'

        thin   = Side(style='thin', color='CCCCCC')
        medium = Side(style='medium', color='333333')
        thin_border  = Border(left=thin, right=thin, top=thin, bottom=thin)
        total_border = Border(left=medium, right=medium, top=medium, bottom=medium)

        header_font  = Font(name='Arial', bold=True, size=10, color='FFFFFF')
        header_fill  = PatternFill('solid', start_color='1A2B3C', end_color='1A2B3C')
        header_align = Alignment(horizontal='center', vertical='center', wrap_text=True)

        title_font  = Font(name='Arial', bold=True, size=14, color='1A2B3C')
        period_font = Font(name='Arial', size=10, color='555555')

        data_font  = Font(name='Arial', size=9)
        total_font = Font(name='Arial', bold=True, size=10, color='1A2B3C')
        total_fill = PatternFill('solid', start_color='E8EEF4', end_color='E8EEF4')
        alt_fill   = PatternFill('solid', start_color='F5F8FB', end_color='F5F8FB')

        num_fmt = '#,##0.00'
        last_col_letter = get_column_letter(total_cols)

        # ── Row 1: Title ─────────────────────────────────────────────────────
        ws.merge_cells('A1:{}1'.format(last_col_letter))
        ws['A1'] = 'Invoice Profit Report'
        ws['A1'].font = title_font
        ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
        ws.row_dimensions[1].height = 28

        # ── Row 2: Period ────────────────────────────────────────────────────
        ws.merge_cells('A2:{}2'.format(last_col_letter))
        ws['A2'] = 'Period: {} to {}'.format(data_vals.get('date_from', ''), data_vals.get('date_to', ''))
        ws['A2'].font = period_font
        ws['A2'].alignment = Alignment(horizontal='center', vertical='center')
        ws.row_dimensions[2].height = 18

        # ── Row 3: Column headers ─────────────────────────────────────────────
        for col_idx, hdr in enumerate(headers, start=1):
            cell = ws.cell(row=3, column=col_idx, value=hdr)
            cell.font      = header_font
            cell.fill      = header_fill
            cell.alignment = header_align
            cell.border    = thin_border
        ws.row_dimensions[3].height = 30

        # numeric columns (1-indexed): paid=5, vat=6, amount_due=8, cost=9, then shareholder cols
        num_col_indices = {5, 6, 8, 9}
        for i in range(len(selected)):
            num_col_indices.add(10 + i)

        # ── Data rows ────────────────────────────────────────────────────────
        for row_idx, line in enumerate(invoice_lines, start=4):
            is_even  = (row_idx % 2 == 0)
            row_fill = alt_fill if is_even else None

            fixed_vals = [
                line.get('invoice_date', ''),
                line.get('customer_name', ''),
                line.get('item_name', ''),
                line.get('invoice_number', ''),
                float(line.get('paid', 0) or 0),
                float(line.get('vat', 0) or 0),
                line.get('payment_date', ''),
                float(line.get('amount_due', 0) or 0) if line.get('amount_due') else '',
                float(line.get('cost', 0) or 0),
            ]
            shareholder_vals = [float(line.get(key_field[k], 0) or 0) for k in selected]
            values = fixed_vals + shareholder_vals

            for col_idx, val in enumerate(values, start=1):
                cell = ws.cell(row=row_idx, column=col_idx, value=val)
                cell.font   = data_font
                cell.border = thin_border
                if row_fill:
                    cell.fill = row_fill
                if col_idx in num_col_indices and val != '':
                    cell.number_format = num_fmt
                    cell.alignment = Alignment(horizontal='right', vertical='center')
                elif col_idx in (1, 4, 7):
                    cell.alignment = Alignment(horizontal='center', vertical='center')
                else:
                    cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)

            ws.row_dimensions[row_idx].height = 16

        # ── Total row ────────────────────────────────────────────────────────
        total_row = len(invoice_lines) + 4
        ws.merge_cells(start_row=total_row, start_column=1, end_row=total_row, end_column=4)
        ws.cell(total_row, 1).value     = 'TOTAL'
        ws.cell(total_row, 1).font      = total_font
        ws.cell(total_row, 1).fill      = total_fill
        ws.cell(total_row, 1).border    = total_border
        ws.cell(total_row, 1).alignment = Alignment(horizontal='right', vertical='center')
        for col_idx in range(2, 5):
            ws.cell(total_row, col_idx).fill   = total_fill
            ws.cell(total_row, col_idx).border = total_border

        total_fixed = [
            float(data_vals.get('total_paid', 0) or 0),
            float(data_vals.get('total_vat', 0) or 0),
            '',
            float(data_vals.get('total_amount_due', 0) or 0),
            '',
        ]
        total_shareholder = [float(data_vals.get(key_total[k], 0) or 0) for k in selected]
        total_values = total_fixed + total_shareholder

        for col_idx, val in enumerate(total_values, start=5):
            cell = ws.cell(row=total_row, column=col_idx, value=val if val != '' else '')
            cell.font   = total_font
            cell.fill   = total_fill
            cell.border = total_border
            if isinstance(val, float):
                cell.number_format = num_fmt
                cell.alignment = Alignment(horizontal='right', vertical='center')
            else:
                cell.alignment = Alignment(horizontal='center', vertical='center')

        ws.row_dimensions[total_row].height = 20

        # ── Column widths ───────────────────────────────────────────────────
        base_min_widths = [12, 16, 14, 16, 16, 12, 13, 16, 14]
        sh_min_widths   = [14] * len(selected)
        min_widths = base_min_widths + sh_min_widths

        for i, min_w in enumerate(min_widths, start=1):
            col_letter = get_column_letter(i)
            max_len = min_w
            for row_num in range(1, ws.max_row + 1):
                cell = ws.cell(row=row_num, column=i)
                if isinstance(cell, openpyxl.cell.cell.MergedCell):
                    continue
                if cell.value is not None:
                    if isinstance(cell.value, (int, float)):
                        formatted = '{:,.2f}'.format(abs(cell.value))
                        cell_len  = len(formatted) + 4
                    else:
                        val_str  = str(cell.value)
                        lines    = val_str.split('\n')
                        cell_len = max(len(line) for line in lines)
                    max_len = max(max_len, cell_len)
            if i == 3:
                ws.column_dimensions[col_letter].width = 28
            else:
                ws.column_dimensions[col_letter].width = min(max_len + 2, 40)

        for row_num in range(4, ws.max_row + 1):
            cell = ws.cell(row=row_num, column=3)
            if cell.value and isinstance(cell.value, str):
                char_width  = 28
                text_len    = len(str(cell.value))
                lines_needed = max(1, -(-text_len // char_width))
                ws.row_dimensions[row_num].height = max(16, lines_needed * 14)
            else:
                ws.row_dimensions[row_num].height = 16

        for row_num in range(4, ws.max_row):
            cell = ws.cell(row=row_num, column=3)
            if not isinstance(cell, openpyxl.cell.cell.MergedCell):
                cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)

        ws.freeze_panes = 'A4'

        # ── Save ─────────────────────────────────────────────────────────────
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        excel_data = base64.b64encode(output.read())

        filename = 'Invoice_Profit_Report_shareholder_{}_{}.xlsx'.format(
            data_vals.get('date_from', '').replace('-', ''),
            data_vals.get('date_to', '').replace('-', '')
        )
        self.write({'excel_file': excel_data, 'excel_filename': filename})

        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content?model=invoice.profit.shareholder.report.wizard&id={}&field=excel_file&filename={}&download=true'.format(
                self.id, filename
            ),
            'target': 'self',
        }


class InvoiceProfitShareholderOption(models.Model):
    """Static lookup table for shareholder percentage options."""
    _name = 'invoice.profit.shareholder.option'
    _description = 'Shareholder Payment Option'
    _order = 'sequence'

    key      = fields.Char(string='Key', required=True)
    name     = fields.Char(string='Label', required=True)
    sequence = fields.Integer(string='Sequence', default=10)