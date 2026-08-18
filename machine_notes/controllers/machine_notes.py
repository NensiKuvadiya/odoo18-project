from odoo import http
from odoo.http import request
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
import io
import re


class MachineNotesController(http.Controller):

    @http.route('/machine_notes/excel_report', type='http', auth='user')
    def download_excel_report(self, ids, **kwargs):
        note_ids = [int(id) for id in ids.split(',')]
        notes = request.env['machine.notes'].browse(note_ids)

        # Create workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Machine Notes"

        # Define styles
        header_fill = PatternFill(start_color='FFA500', end_color='FFA500', fill_type='solid')
        blue_fill = PatternFill(start_color='ADD8E6', end_color='ADD8E6', fill_type='solid')
        yellow_fill = PatternFill(start_color='00ffd5', end_color='00ffd5', fill_type='solid')
        pink_fill = PatternFill(start_color='FFC0CB', end_color='FFC0CB', fill_type='solid')

        bold_font = Font(bold=True, size=11)
        normal_font = Font(bold=False, size=10)
        border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        center_align = Alignment(horizontal='center', vertical='center', wrap_text=True)
        left_align = Alignment(horizontal='left', vertical='top', wrap_text=True)

        # Header row 1 - Title
        ws['A1'] = 'Machine Notes Report'
        ws['A1'].fill = header_fill
        ws['A1'].font = Font(bold=True, size=14)
        ws['A1'].alignment = center_align
        ws.merge_cells('A1:F1')

        # Row 3 - Column headers
        column_headers = [
            ('A3', 'Date', blue_fill),
            ('B3', 'Machine Name', blue_fill),
            ('C3', 'Created By', blue_fill),
            ('D3', 'RAM 1 Notes', pink_fill),
            ('E3', 'RAM 2 Notes', pink_fill),
        ]

        for cell, text, fill in column_headers:
            ws[cell] = text
            ws[cell].fill = fill
            ws[cell].font = Font(bold=True, size=10)
            ws[cell].alignment = center_align
            ws[cell].border = border

        # Data rows
        current_row = 4

        # Group by date
        dates = {}
        for note in notes.sorted(key=lambda x: x.date):
            date_str = note.date.strftime('%d-%b-%y') if note.date else ''
            if date_str not in dates:
                dates[date_str] = []
            dates[date_str].append(note)

        def clean_html(html_content):
            """Remove HTML tags and clean up text"""
            if not html_content:
                return ''
            # Remove HTML tags
            text = re.sub('<[^<]+?>', '', html_content)
            # Remove extra whitespace
            text = re.sub(r'\s+', ' ', text)
            # Decode HTML entities
            text = text.replace('&nbsp;', ' ').replace('&amp;', '&')
            return text.strip()

        for date_str, date_notes in dates.items():
            # Date header row
            ws[f'A{current_row}'] = date_str
            ws[f'A{current_row}'].fill = yellow_fill
            ws[f'A{current_row}'].font = Font(bold=True, size=11)
            ws.merge_cells(f'A{current_row}:E{current_row}')
            current_row += 1

            # Data for this date
            for note in date_notes:
                ws[f'A{current_row}'] = note.date.strftime('%d-%b-%y') if note.date else ''
                ws[f'B{current_row}'] = note.machine_name or ''
                ws[f'C{current_row}'] = note.created_by.name if note.created_by else ''
                ws[f'D{current_row}'] = clean_html(note.ram1_notes)
                ws[f'E{current_row}'] = clean_html(note.ram2_notes)

                # Apply background color and formatting
                for col in ['A', 'B', 'C']:
                    ws[f'{col}{current_row}'].fill = blue_fill
                    ws[f'{col}{current_row}'].font = normal_font
                    ws[f'{col}{current_row}'].border = border
                    ws[f'{col}{current_row}'].alignment = center_align

                for col in ['D', 'E']:
                    ws[f'{col}{current_row}'].fill = pink_fill
                    ws[f'{col}{current_row}'].font = normal_font
                    ws[f'{col}{current_row}'].border = border
                    ws[f'{col}{current_row}'].alignment = left_align

                current_row += 1

        # Auto-fit column widths
        ws.column_dimensions['A'].width = 15
        ws.column_dimensions['B'].width = 25
        ws.column_dimensions['C'].width = 20
        ws.column_dimensions['D'].width = 50
        ws.column_dimensions['E'].width = 50

        # Save to bytes
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        # Return as file download
        return request.make_response(
            output.read(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename=machine_notes_report.xlsx;')
            ]
        )