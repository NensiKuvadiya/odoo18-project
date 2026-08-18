from odoo import http
from odoo.http import request, content_disposition
import io
import xlsxwriter
from datetime import datetime


class ExpenseCategoryExcelController(http.Controller):

    @http.route('/vacation_rental/expense_category_excel/<int:wizard_id>',
                type='http', auth='user')
    def download_expense_category_excel(self, wizard_id, **kwargs):
        """Generate and download Excel report"""

        # Get wizard record
        wizard = request.env['vacation.expense.category.report.wizard'].browse(wizard_id)

        if not wizard.exists():
            return request.not_found()

        # ── Language detection ────────────────────────────────────────────
        is_dutch = request.env.user.lang == 'nl_NL'

        if is_dutch:
            lbl_title         = 'Uitgavencategorierapport'
            lbl_date_to       = 'tot'
            lbl_tot_expenses  = 'Totale uitgaven'
            lbl_categories    = 'Categorieën'
            lbl_properties    = 'Accommodaties'
            lbl_col_category  = 'Categorie'
            lbl_col_booking   = 'Boekingstype'
            lbl_col_property  = 'Accommodatienaam'
            lbl_col_count     = 'Aantal uitgaven'
            lbl_col_average   = 'Gemiddelde'
            lbl_col_total     = 'Totaalbedrag'
            lbl_house         = 'Huis'
            lbl_camping       = 'Camping'
            lbl_walkin        = 'Inloop'
            lbl_grand_total   = 'EINDTOTAAL:'
            lbl_note_prefix   = 'Opmerking:'
            lbl_note_text     = (
                'Dit rapport toont uitgaven gegroepeerd per categorie en verdeeld over '
                'accommodaties op basis van actieve reserveringen tijdens de uitgaveperiode.'
            )
        else:
            lbl_title         = 'Expense Category Report'
            lbl_date_to       = 'to'
            lbl_tot_expenses  = 'Total Expenses'
            lbl_categories    = 'Categories'
            lbl_properties    = 'Properties'
            lbl_col_category  = 'Category'
            lbl_col_booking   = 'Booking Type'
            lbl_col_property  = 'Property Name'
            lbl_col_count     = 'No. of Expenses'
            lbl_col_average   = 'Average'
            lbl_col_total     = 'Total Amount'
            lbl_house         = 'House'
            lbl_camping       = 'Camping'
            lbl_walkin        = 'Walk-in'
            lbl_grand_total   = 'GRAND TOTAL:'
            lbl_note_prefix   = 'Note:'
            lbl_note_text     = (
                'This report shows expenses grouped by category and distributed across '
                'properties based on active reservations during the expense period.'
            )

        # ── Create Excel file in memory ───────────────────────────────────
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        worksheet = workbook.add_worksheet(lbl_title[:31])  # sheet name <= 31 chars

        # ── Formats ───────────────────────────────────────────────────────
        title_format = workbook.add_format({
            'bold': True,
            'font_size': 18,
            'align': 'center',
            'valign': 'vcenter',
            'font_color': '#2c3e50'
        })

        date_format = workbook.add_format({
            'font_size': 12,
            'align': 'center',
            'valign': 'vcenter',
            'font_color': '#7f8c8d'
        })

        card_label_format = workbook.add_format({
            'font_size': 11,
            'align': 'center',
            'valign': 'vcenter',
            'font_color': '#2c3e50',
            'bold': True
        })

        card1_value_format = workbook.add_format({
            'bold': True,
            'font_size': 16,
            'align': 'center',
            'valign': 'vcenter',
            'bg_color': '#e3f2fd',
            'font_color': '#1976d2',
            'num_format': '#,##0.00'
        })

        card2_value_format = workbook.add_format({
            'bold': True,
            'font_size': 16,
            'align': 'center',
            'valign': 'vcenter',
            'bg_color': '#fff3e0',
            'font_color': '#f57c00'
        })

        card3_value_format = workbook.add_format({
            'bold': True,
            'font_size': 16,
            'align': 'center',
            'valign': 'vcenter',
            'bg_color': '#f3e5f5',
            'font_color': '#7b1fa2'
        })

        header_format = workbook.add_format({
            'bold': True,
            'font_size': 11,
            'align': 'center',
            'valign': 'vcenter',
            'bg_color': '#2c3e50',
            'font_color': 'white',
            'border': 1
        })

        cell_format = workbook.add_format({
            'border': 1,
            'valign': 'vcenter',
            'font_color': '#2c3e50'
        })

        money_format = workbook.add_format({
            'num_format': '#,##0.00',
            'border': 1,
            'align': 'right',
            'font_color': '#2c3e50'
        })

        center_format = workbook.add_format({
            'border': 1,
            'align': 'center',
            'font_color': '#2c3e50'
        })

        grand_total_label_format = workbook.add_format({
            'bold': True,
            'font_size': 12,
            'align': 'right',
            'valign': 'vcenter',
            'bg_color': '#e74c3c',
            'font_color': 'white'
        })

        grand_total_value_format = workbook.add_format({
            'bold': True,
            'font_size': 14,
            'align': 'right',
            'valign': 'vcenter',
            'bg_color': '#e74c3c',
            'font_color': 'white',
            'num_format': '#,##0.00'
        })

        note_format = workbook.add_format({
            'font_size': 10,
            'bg_color': '#e8f4f8',
            'font_color': '#34495e',
            'text_wrap': True,
            'valign': 'vcenter'
        })

        # ── Column widths ─────────────────────────────────────────────────
        worksheet.set_column('A:A', 18)   # Category
        worksheet.set_column('B:B', 15)   # Booking Type
        worksheet.set_column('C:C', 25)   # Property Name
        worksheet.set_column('D:D', 15)   # No. of Expenses
        worksheet.set_column('E:E', 15)   # Average
        worksheet.set_column('F:F', 18)   # Total Amount

        row = 0

        # ── Title ─────────────────────────────────────────────────────────
        worksheet.merge_range(row, 0, row, 5, lbl_title, title_format)
        worksheet.set_row(row, 25)
        row += 1

        # ── Date Range ────────────────────────────────────────────────────
        date_range = (
            f"{wizard.date_from.strftime('%d/%m/%Y')} "
            f"{lbl_date_to} "
            f"{wizard.date_to.strftime('%d/%m/%Y')}"
        )
        worksheet.merge_range(row, 0, row, 5, date_range, date_format)
        row += 2

        # ── Summary Cards ─────────────────────────────────────────────────
        worksheet.write(row, 0, lbl_tot_expenses, card_label_format)
        worksheet.write(row, 2, lbl_categories,   card_label_format)
        worksheet.write(row, 4, lbl_properties,   card_label_format)
        row += 1

        worksheet.set_row(row, 30)
        worksheet.write(row, 0, wizard.total_expenses,   card1_value_format)
        worksheet.write(row, 2, wizard.total_categories, card2_value_format)
        worksheet.write(row, 4, wizard.total_houses,     card3_value_format)
        row += 3

        # ── Table Headers ─────────────────────────────────────────────────
        worksheet.write(row, 0, lbl_col_category, header_format)
        worksheet.write(row, 1, lbl_col_booking,  header_format)
        worksheet.write(row, 2, lbl_col_property, header_format)
        worksheet.write(row, 3, lbl_col_count,    header_format)
        worksheet.write(row, 4, lbl_col_average,  header_format)
        worksheet.write(row, 5, lbl_col_total,    header_format)
        worksheet.set_row(row, 20)
        row += 1

        # ── Data Rows ─────────────────────────────────────────────────────
        categories = sorted(set(wizard.report_line_ids.mapped('category_name')))

        for category in categories:
            category_lines = wizard.report_line_ids.filtered(
                lambda l: l.category_name == category
            ).sorted(key=lambda l: l.house_name)

            for line in category_lines:
                worksheet.write(row, 0, line.category_name or '', cell_format)

                # Booking Type — translated
                if line.booking_type == 'house':
                    worksheet.write(row, 1, lbl_house,   center_format)
                elif line.booking_type == 'camping':
                    worksheet.write(row, 1, lbl_camping, center_format)
                elif line.booking_type == 'walk_in':
                    worksheet.write(row, 1, lbl_walkin,  center_format)
                else:
                    worksheet.write(row, 1, '-', center_format)

                worksheet.write(row, 2, line.house_name or '',  cell_format)
                worksheet.write(row, 3, line.expense_count,     center_format)
                worksheet.write(row, 4, line.average_expense,   money_format)
                worksheet.write(row, 5, line.total_amount,      money_format)
                row += 1

        row += 1

        # ── Grand Total ───────────────────────────────────────────────────
        worksheet.set_row(row, 25)
        worksheet.merge_range(row, 0, row, 4, lbl_grand_total, grand_total_label_format)
        worksheet.write(row, 5, wizard.total_expenses, grand_total_value_format)
        row += 2

        # ── Footer Note ───────────────────────────────────────────────────
        full_note = f"{lbl_note_prefix} {lbl_note_text}"
        worksheet.merge_range(row, 0, row + 1, 5, full_note, note_format)
        worksheet.set_row(row, 30)

        # ── Close and return ──────────────────────────────────────────────
        workbook.close()
        output.seek(0)

        filename = (
            f"Expense_Category_Report_"
            f"{wizard.date_from.strftime('%d-%m-%Y')}_"
            f"{wizard.date_to.strftime('%d-%m-%Y')}.xlsx"
        )

        return request.make_response(
            output.read(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', content_disposition(filename))
            ]
        )