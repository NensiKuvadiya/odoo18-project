from odoo import http
from odoo.http import request
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
import io


class LogNotesController(http.Controller):

    @http.route('/log_notes/excel_report', type='http', auth='user')
    def download_excel_report(self, ids, **kwargs):
        log_ids = [int(id) for id in ids.split(',')]
        logs = request.env['machine.log.notes'].browse(log_ids)

        # Create workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Overzicht dag"

        # Define styles
        header_fill = PatternFill(start_color='FFA500', end_color='FFA500', fill_type='solid')
        blue_fill = PatternFill(start_color='ADD8E6', end_color='ADD8E6', fill_type='solid')
        pink_fill = PatternFill(start_color='FFC0CB', end_color='FFC0CB', fill_type='solid')
        yellow_fill = PatternFill(start_color='00ffd5', end_color='00ffd5', fill_type='solid')
        green_fill = PatternFill(start_color='90EE90', end_color='90EE90', fill_type='solid')

        bold_font = Font(bold=True, size=11)
        normal_font = Font(bold=False, size=10)
        border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        center_align = Alignment(horizontal='center', vertical='center', wrap_text=True)

        # Header row 1 - Overzicht dag (BOLD) - Full width A to P
        ws['A1'] = 'Overzicht dag'
        ws['A1'].fill = header_fill
        ws['A1'].font = Font(bold=True, size=14)
        ws['A1'].alignment = center_align
        ws.merge_cells('A1:P1')

        # Row 4 - Verzaagde Hout (BOLD)
        ws['A4'] = 'Verzaagde Hout'
        ws['A4'].fill = blue_fill
        ws['A4'].font = Font(bold=True, size=12)

        # Row 5 - Section Headers (BOLD)
        # Opmeting: A to E (blue)
        ws['A5'] = 'Opmeting'
        ws['A5'].fill = blue_fill
        ws['A5'].font = Font(bold=True, size=11)
        ws['A5'].alignment = center_align
        ws.merge_cells('A5:E5')

        # Volume kruismeting: F to L (pink)
        ws['F5'] = 'Volume kruismeting'
        ws['F5'].fill = pink_fill
        ws['F5'].font = Font(bold=True, size=11)
        ws['F5'].alignment = center_align
        ws.merge_cells('F5:L5')

        # Kalipasmeting: M to P (blue)
        ws['M5'] = 'Kalipasmeting'
        ws['M5'].fill = blue_fill
        ws['M5'].font = Font(bold=True, size=11)
        ws['M5'].alignment = center_align
        ws.merge_cells('M5:P5')

        # Row 6 - Column headers (ALL BOLD)
        column_headers = [
            ('A6', 'Date', blue_fill),
            ('B6', 'Datum', blue_fill),
            ('C6', 'Label #', blue_fill),
            ('D6', '', blue_fill),
            ('E6', '', blue_fill),
            ('F6', 'V1', pink_fill),
            ('G6', 'V2', pink_fill),
            ('H6', 'T1', pink_fill),
            ('I6', 'T2', pink_fill),
            ('J6', 'L', pink_fill),
            ('K6', 'Gem', pink_fill),
            ('L6', 'M3', pink_fill),
            ('M6', 'Lengte', blue_fill),
            ('N6', 'Dikte', blue_fill),
            ('O6', 'M³', blue_fill),
            ('P6', 'Totaal M³', blue_fill),
        ]

        for cell, text, fill in column_headers:
            ws[cell] = text
            ws[cell].fill = fill
            ws[cell].font = Font(bold=True, size=10)
            ws[cell].alignment = center_align
            ws[cell].border = border

        # Data rows
        current_row = 7
        total_m3 = 0
        total_kali_m3 = 0

        # Group by date
        dates = {}
        for log in logs.sorted(key=lambda x: x.date):
            date_str = log.date.strftime('%d-%b-%y') if log.date else ''
            if date_str not in dates:
                dates[date_str] = []
            dates[date_str].append(log)

        for date_str, date_logs in dates.items():
            # Date header row (BOLD)
            ws[f'A{current_row}'] = date_str
            ws[f'A{current_row}'].fill = yellow_fill
            ws[f'A{current_row}'].font = Font(bold=True, size=11)
            ws.merge_cells(f'A{current_row}:P{current_row}')
            current_row += 1

            # Data for this date
            for log in date_logs:
                # Opmeting section (A to E) - Blue background
                ws[f'A{current_row}'] = ''
                ws[f'B{current_row}'] = log.date.strftime('%d-%b-%y') if log.date else ''
                ws[f'C{current_row}'] = log.label or ''
                ws[f'D{current_row}'] = ''
                ws[f'E{current_row}'] = ''

                # Volume kruismeting section (F to L) - Pink background
                ws[f'F{current_row}'] = log.v1 or 0
                ws[f'G{current_row}'] = log.v2 or 0
                ws[f'H{current_row}'] = log.t1 or 0
                ws[f'I{current_row}'] = log.t2 or 0
                ws[f'J{current_row}'] = log.l or 0
                ws[f'K{current_row}'] = log.gem or 0
                ws[f'L{current_row}'] = log.m3 or 0

                # Kalipasmeting section (M to P) - Blue background
                ws[f'M{current_row}'] = log.lengte or 0
                ws[f'N{current_row}'] = log.dikte or 0
                ws[f'O{current_row}'] = log.kali_m3 or 0
                ws[f'P{current_row}'] = ''

                # Apply background colors
                for col in ['A', 'B', 'C', 'D', 'E']:
                    ws[f'{col}{current_row}'].fill = blue_fill
                    ws[f'{col}{current_row}'].font = normal_font
                    ws[f'{col}{current_row}'].border = border
                    ws[f'{col}{current_row}'].alignment = center_align

                for col in ['F', 'G', 'H', 'I', 'J', 'K', 'L']:
                    ws[f'{col}{current_row}'].fill = pink_fill
                    ws[f'{col}{current_row}'].font = normal_font
                    ws[f'{col}{current_row}'].border = border
                    ws[f'{col}{current_row}'].alignment = center_align

                for col in ['M', 'N', 'O', 'P']:
                    ws[f'{col}{current_row}'].fill = blue_fill
                    ws[f'{col}{current_row}'].font = normal_font
                    ws[f'{col}{current_row}'].border = border
                    ws[f'{col}{current_row}'].alignment = center_align

                total_m3 += log.m3 or 0
                total_kali_m3 += log.kali_m3 or 0
                current_row += 1

        # Total row (BOLD)
        ws[f'O{current_row}'] = 'Totaal M³'
        ws[f'O{current_row}'].font = Font(bold=True, size=11)
        ws[f'O{current_row}'].alignment = center_align
        ws[f'P{current_row}'] = round(total_kali_m3, 2)
        ws[f'P{current_row}'].font = Font(bold=True, size=11)
        ws[f'P{current_row}'].fill = green_fill
        ws[f'P{current_row}'].alignment = center_align

        # Auto-fit column widths
        for col_idx in range(1, 17):  # A to P = 16 columns
            column_letter = get_column_letter(col_idx)
            max_length = 0

            for row_idx in range(1, ws.max_row + 1):
                try:
                    cell = ws.cell(row=row_idx, column=col_idx)
                    if cell.value:
                        cell_length = len(str(cell.value))
                        if cell_length > max_length:
                            max_length = cell_length
                except:
                    pass

            adjusted_width = min((max_length + 2) * 1.2, 50)
            ws.column_dimensions[column_letter].width = max(adjusted_width, 8)

        # Save to bytes
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        # Return as file download
        return request.make_response(
            output.read(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename=log_notes_report.xlsx;')
            ]
        )