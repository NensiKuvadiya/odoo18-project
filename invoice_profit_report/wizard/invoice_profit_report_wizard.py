# -*- coding: utf-8 -*-
import io
import base64
from odoo import models, fields, api
from odoo.exceptions import UserError


class InvoiceProfitReportWizard(models.TransientModel):
    _name = 'invoice.profit.report.wizard'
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

    # Excel file fields (stored temporarily for download)
    excel_file = fields.Binary(string='Excel File', readonly=True)
    excel_filename = fields.Char(string='Excel Filename', readonly=True)

    def action_print_report(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError('Date From must be earlier than or equal to Date To.')
        return self.env.ref('invoice_profit_report.action_invoice_profit_report').report_action(
            self, data={'wizard_id': self.id}
        )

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
        report_model = self.env['report.invoice_profit_report.report_invoice_profit_template']
        data_vals = report_model._get_report_values([self.id], data={'wizard_id': self.id})
        invoice_lines = data_vals.get('invoice_lines', [])
        cur = data_vals.get('cur_symbol', 'Rs.')

        # ── Create workbook ──────────────────────────────────────────────────
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = 'Invoice Profit Report'

        # Page setup - Landscape A4
        ws.page_setup.orientation = 'landscape'
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.page_setup.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.print_title_rows = '1:3'  # Repeat header rows on each printed page

        # Styles
        thin = Side(style='thin', color='CCCCCC')
        medium = Side(style='medium', color='333333')
        thin_border  = Border(left=thin, right=thin, top=thin, bottom=thin)
        total_border = Border(left=medium, right=medium, top=medium, bottom=medium)

        header_font  = Font(name='Arial', bold=True, size=10, color='FFFFFF')
        header_fill  = PatternFill('solid', start_color='1A2B3C', end_color='1A2B3C')
        header_align = Alignment(horizontal='center', vertical='center', wrap_text=True)

        title_font  = Font(name='Arial', bold=True, size=14, color='1A2B3C')
        period_font = Font(name='Arial', size=10, color='555555')

        data_font   = Font(name='Arial', size=9)
        total_font  = Font(name='Arial', bold=True, size=10, color='1A2B3C')
        total_fill  = PatternFill('solid', start_color='E8EEF4', end_color='E8EEF4')
        alt_fill    = PatternFill('solid', start_color='F5F8FB', end_color='F5F8FB')

        num_fmt = '#,##0.00'

        # ── Row 1: Title ─────────────────────────────────────────────────────
        ws.merge_cells('A1:N1')
        ws['A1'] = 'Invoice Profit Report'
        ws['A1'].font = title_font
        ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
        ws.row_dimensions[1].height = 28

        # ── Row 2: Period ────────────────────────────────────────────────────
        ws.merge_cells('A2:N2')
        ws['A2'] = 'Period: {} to {}'.format(
            data_vals.get('date_from', ''), data_vals.get('date_to', '')
        )
        ws['A2'].font = period_font
        ws['A2'].alignment = Alignment(horizontal='center', vertical='center')
        ws.row_dimensions[2].height = 18

        # ── Row 3: Column headers ─────────────────────────────────────────────
        headers = [
            'Invoice Date', 'Customer', 'Invoice Item', 'Invoice #',
            'Paid ({})'.format(cur), 'VAT ({})'.format(cur), 'Payment Date',
            'Amount Due ({})'.format(cur), 'Cost ({})'.format(cur),
            '10%', '20%', '35%', '35%', '100%'
        ]
        for col_idx, hdr in enumerate(headers, start=1):
            cell = ws.cell(row=3, column=col_idx, value=hdr)
            cell.font   = header_font
            cell.fill   = header_fill
            cell.alignment = header_align
            cell.border = thin_border
        ws.row_dimensions[3].height = 30

        # ── Data rows ────────────────────────────────────────────────────────
        num_cols = {5, 6, 8, 9, 10, 11, 12, 13, 14}  # 1-indexed columns that are numeric

        for row_idx, line in enumerate(invoice_lines, start=4):
            is_even = (row_idx % 2 == 0)
            row_fill = alt_fill if is_even else None

            values = [
                line.get('invoice_date', ''),
                line.get('customer_name', ''),
                line.get('item_name', ''),
                line.get('invoice_number', ''),
                float(line.get('paid', 0) or 0),
                float(line.get('vat', 0) or 0),
                line.get('payment_date', ''),
                float(line.get('amount_due', 0) or 0) if line.get('amount_due') else '',
                float(line.get('cost', 0) or 0),
                float(line.get('pct_10', 0) or 0),
                float(line.get('pct_20', 0) or 0),
                float(line.get('pct_35', 0) or 0),
                float(line.get('pct_35', 0) or 0),
                float(line.get('pct_100', 0) or 0),
            ]

            for col_idx, val in enumerate(values, start=1):
                cell = ws.cell(row=row_idx, column=col_idx, value=val)
                cell.font   = data_font
                cell.border = thin_border
                if row_fill:
                    cell.fill = row_fill

                if col_idx in num_cols and val != '':
                    cell.number_format = num_fmt
                    cell.alignment = Alignment(horizontal='right', vertical='center')
                elif col_idx in (1, 4, 7):
                    cell.alignment = Alignment(horizontal='center', vertical='center')
                else:
                    cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)

            ws.row_dimensions[row_idx].height = 16

        # ── Total row ────────────────────────────────────────────────────────
        total_row = len(invoice_lines) + 4
        total_values = [
            'TOTAL', '', '', '',
            float(data_vals.get('total_paid', 0) or 0),
            float(data_vals.get('total_vat', 0) or 0),
            '',
            float(data_vals.get('total_amount_due', 0) or 0),
            '',
            float(data_vals.get('total_10', 0) or 0),
            float(data_vals.get('total_20', 0) or 0),
            float(data_vals.get('total_35', 0) or 0),
            float(data_vals.get('total_35', 0) or 0),
            float(data_vals.get('total_100', 0) or 0),
        ]

        # Merge first 4 cells for "TOTAL" label
        ws.merge_cells(start_row=total_row, start_column=1, end_row=total_row, end_column=4)
        ws.cell(total_row, 1).value = 'TOTAL'
        ws.cell(total_row, 1).font = total_font
        ws.cell(total_row, 1).fill = total_fill
        ws.cell(total_row, 1).border = total_border
        ws.cell(total_row, 1).alignment = Alignment(horizontal='right', vertical='center')

        for col_idx in range(2, 5):
            ws.cell(total_row, col_idx).fill   = total_fill
            ws.cell(total_row, col_idx).border = total_border

        for col_idx, val in enumerate(total_values[4:], start=5):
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
        # ── Column widths (true auto-fit) ───────────────────────────────────────
        min_widths = [12, 16, 14, 16, 16, 12, 13, 16, 14, 14, 14, 14, 14, 14]

        for i, min_w in enumerate(min_widths, start=1):
            col_letter = get_column_letter(i)
            max_len = min_w

            for row_num in range(1, ws.max_row + 1):
                cell = ws.cell(row=row_num, column=i)
                # Skip merged cells
                if isinstance(cell, openpyxl.cell.cell.MergedCell):
                    continue
                if cell.value is not None:
                    if isinstance(cell.value, (int, float)):
                        # Format as it would appear with currency
                        formatted = '{:,.2f}'.format(abs(cell.value))
                        cell_len = len(formatted) + 4  # +4 for "₹ " prefix and padding
                    else:
                        val_str = str(cell.value)
                        # For multi-line content, use longest line
                        lines = val_str.split('\n')
                        cell_len = max(len(line) for line in lines)
                    max_len = max(max_len, cell_len)

            # Invoice Item column (col 3) - cap at 28, use wrap_text
            if i == 3:
                ws.column_dimensions[col_letter].width = 28
            else:
                ws.column_dimensions[col_letter].width = min(max_len + 2, 40)

        # ── Fix row heights for wrapped Invoice Item column ──────────────────────
        for row_num in range(4, ws.max_row + 1):
            cell = ws.cell(row=row_num, column=3)  # Invoice Item column
            if cell.value and isinstance(cell.value, str):
                # Estimate lines needed at width=28
                char_width = 28
                text_len = len(str(cell.value))
                lines_needed = max(1, -(-text_len // char_width))  # ceiling division
                ws.row_dimensions[row_num].height = max(16, lines_needed * 14)
            else:
                ws.row_dimensions[row_num].height = 16

        # Ensure wrap_text is set on all Invoice Item cells
        for row_num in range(4, ws.max_row):
            cell = ws.cell(row=row_num, column=3)
            if not isinstance(cell, openpyxl.cell.cell.MergedCell):
                cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)

        # ── Freeze header rows ───────────────────────────────────────────────
        ws.freeze_panes = 'A4'

        # ── Save to binary ───────────────────────────────────────────────────
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        excel_data = base64.b64encode(output.read())

        filename = 'Invoice_Profit_Report_{}_{}.xlsx'.format(
            data_vals.get('date_from', '').replace('-', ''),
            data_vals.get('date_to', '').replace('-', '')
        )

        # Store on wizard and return download action
        self.write({'excel_file': excel_data, 'excel_filename': filename})

        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content?model=invoice.profit.report.wizard&id={}&field=excel_file&filename={}&download=true'.format(
                self.id, filename
            ),
            'target': 'self',
        }
