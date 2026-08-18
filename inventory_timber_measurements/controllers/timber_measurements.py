from odoo import http
from odoo.http import request
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
import io


class TimberMeasurementsController(http.Controller):

    @http.route('/timber_measurements/excel_report', type='http', auth='user')
    def download_excel_report(self, ids, **kwargs):
        record_ids = [int(id) for id in ids.split(',')]
        records = request.env['timber.measurement'].browse(record_ids)

        # Create workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Timber Measurements"

        # Define styles
        header_fill = PatternFill(start_color='C6EFCE', end_color='C6EFCE', fill_type='solid')   # Title Row
        blue_fill = PatternFill(start_color='A9C47F', end_color='A9C47F', fill_type='solid')     # Column Headers (main)
        pink_fill = PatternFill(start_color='A9C47F', end_color='A9C47F', fill_type='solid')     # Column Headers (voet/top)
        yellow_fill = PatternFill(start_color='D9EAD3', end_color='D9EAD3', fill_type='solid')   # Date Group Row
        data_blue_fill = PatternFill(start_color='FFFFFF', end_color='FFFFFF', fill_type='solid') # Data cells (main)
        data_pink_fill = PatternFill(start_color='FFFFFF', end_color='FFFFFF', fill_type='solid') # Data cells (voet/top)
        green_fill = PatternFill(start_color='D9EAD3', end_color='D9EAD3', fill_type='solid')    # Total Row

        bold_font = Font(bold=True, size=11)
        normal_font = Font(bold=False, size=10)
        border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        center_align = Alignment(horizontal='center', vertical='center', wrap_text=True)

        # Header row 1 - Title
        ws['A1'] = 'Timber Measurements Report'
        ws['A1'].fill = header_fill
        ws['A1'].font = Font(bold=True, size=14)
        ws['A1'].alignment = center_align
        ws.merge_cells('A1:Q1')

        # Row 3 - Column headers
        column_headers = {
            'A3': ('DATE', blue_fill),
            'B3': ('TERNO', blue_fill),
            'C3': ('VVB', blue_fill),
            'D3': ('KENTE KEN', blue_fill),
            'E3': ('CHAUFFEUR', blue_fill),
            'F3': ('Label Number', blue_fill),
            'G3': ('Species', blue_fill),
            'H3': ('Voet 1', pink_fill),
            'I3': ('Voet 2', pink_fill),
            'J3': ('Top 1', pink_fill),
            'K3': ('Top 2', pink_fill),
            'L3': ('Length', blue_fill),
            'M3': ('Average Diameter', blue_fill),
            'N3': ('Volume (m³)', blue_fill),
            'O3': ('H', blue_fill),
            'P3': ('R', blue_fill),
            'Q3': ('LC', blue_fill),
        }

        for cell, (text, fill) in column_headers.items():
            ws[cell] = text
            ws[cell].fill = fill
            ws[cell].font = Font(bold=True, size=10)
            ws[cell].alignment = center_align
            ws[cell].border = border

        # Data rows
        current_row = 4
        total_volume = 0

        # Group by date
        dates = {}
        for record in records.sorted(key=lambda x: x.date):
            date_str = record.date.strftime('%d-%b-%y') if record.date else ''
            if date_str not in dates:
                dates[date_str] = []
            dates[date_str].append(record)

        for date_str, date_records in dates.items():
            # Date header row
            ws[f'A{current_row}'] = date_str
            ws[f'A{current_row}'].fill = yellow_fill
            ws[f'A{current_row}'].font = Font(bold=True, size=11)
            ws.merge_cells(f'A{current_row}:Q{current_row}')
            current_row += 1

            # Data for this date
            for record in date_records:
                ws[f'A{current_row}'] = record.date.strftime('%d-%b-%y') if record.date else ''
                ws[f'B{current_row}'] = record.terno or ''
                ws[f'C{current_row}'] = record.vvb or ''
                ws[f'D{current_row}'] = record.kente_ken or ''
                ws[f'E{current_row}'] = record.chauffeur_id.name if record.chauffeur_id else ''
                ws[f'F{current_row}'] = record.label_number or ''
                ws[f'G{current_row}'] = record.species_id.name if record.species_id else ''
                ws[f'H{current_row}'] = record.voet_1 or 0
                ws[f'I{current_row}'] = record.voet_2 or 0
                ws[f'J{current_row}'] = record.top_1 or 0
                ws[f'K{current_row}'] = record.top_2 or 0
                ws[f'L{current_row}'] = record.length or 0
                ws[f'M{current_row}'] = record.average_diameter or 0
                ws[f'N{current_row}'] = record.volume or 0
                ws[f'O{current_row}'] = record.h or ''
                ws[f'P{current_row}'] = record.r or ''
                ws[f'Q{current_row}'] = record.lc or ''

                # Apply background color to data cells
                for col in ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'L', 'M', 'N', 'O', 'P', 'Q']:
                    ws[f'{col}{current_row}'].fill = data_blue_fill
                    ws[f'{col}{current_row}'].font = normal_font

                for col in ['H', 'I', 'J', 'K']:
                    ws[f'{col}{current_row}'].fill = data_pink_fill
                    ws[f'{col}{current_row}'].font = normal_font

                # Add borders and alignment
                for col in 'ABCDEFGHIJKLMNOPQ':
                    ws[f'{col}{current_row}'].border = border
                    ws[f'{col}{current_row}'].alignment = center_align

                total_volume += record.volume or 0
                current_row += 1

        # Total row
        ws[f'M{current_row}'] = 'Total Volume:'
        ws[f'M{current_row}'].font = Font(bold=True, size=11)
        ws[f'M{current_row}'].alignment = center_align
        ws[f'N{current_row}'] = round(total_volume, 3)
        ws[f'N{current_row}'].font = Font(bold=True, size=11)
        ws[f'N{current_row}'].fill = green_fill
        ws[f'N{current_row}'].alignment = center_align

        # Auto-fit column widths
        for column in range(1, 18):  # A to Q = 17 columns
            max_length = 0
            column_letter = chr(64 + column)

            for row in range(1, current_row + 1):
                try:
                    cell_value = ws[f'{column_letter}{row}'].value
                    if cell_value:
                        max_length = max(max_length, len(str(cell_value)))
                except:
                    pass

            adjusted_width = min((max_length + 2) * 1.2, 50)
            ws.column_dimensions[column_letter].width = max(adjusted_width, 10)

        # Save to bytes
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        # Return as file download
        return request.make_response(
            output.read(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename=timber_measurements_report.xlsx;')
            ]
        )