# -*- coding: utf-8 -*-
"""
Neoxen – Sale Word Report Controller
=====================================
Generates Quotation / Invoice / Pro-Forma DOCX and PDF (via WeasyPrint) with
custom header/footer content.

CHANGE LOG
----------
* Added Discount column after Qty (both with-amount and without-amount modes)
* _add_total_row_in_table now handles 6-col (without amount) and 7-col (with amount) tables
* Discount % shown as weighted average across all order lines
* "Sub Total" row now correctly shows amount after discount (= amount_untaxed)
* SGST / CGST rows replace the single GST row — values fetched from tax lines
* _add_invoice_signature() reads signature from account.move fields:
    - invoice.signature              (Binary image)
    - invoice.signed_by              (Char – signatory name)
    - invoice.signed_by_designation  (Char – signatory designation)
"""

import io
import os
import re
import sys
import json

from odoo import http
from odoo.http import request, content_disposition

_lib_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib')
if _lib_path not in sys.path:
    sys.path.insert(0, _lib_path)

try:
    from docx import Document
    from docx.shared import Pt, Cm, RGBColor, Twips, Inches
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    from docx.enum.section import WD_SECTION

    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False


# ══════════════════════════════════════════════════════════════════════════════
# HEADER AND FOOTER CREATION
# ══════════════════════════════════════════════════════════════════════════════

def create_custom_header_footer(doc: Document, company):
    """
    Create custom header and footer for the document.
    Header: Left=Website, Center=Logo, Right=Phone/Email
    Footer: Teal background with company name, address, GST
    """
    section = doc.sections[0]
    section.header_distance = Cm(0.70)
    section.footer_distance = Cm(0.80)

    header = section.header
    header_para = header.paragraphs[0] if header.paragraphs else header.add_paragraph()

    header_table = header.add_table(rows=1, cols=3, width=Inches(7))
    header_table.autofit = False
    header_table.columns[0].width = Inches(2.3)
    header_table.columns[1].width = Inches(2.4)
    header_table.columns[2].width = Inches(2.3)
    _remove_table_borders(header_table)

    # LEFT – Website
    left_cell = header_table.cell(0, 0)
    left_cell.vertical_alignment = 1
    left_para = left_cell.paragraphs[0]
    left_para.alignment = WD_ALIGN_PARAGRAPH.LEFT
    if company.website:
        website_run = left_para.add_run(company.website)
        website_run.font.size = Pt(9)
        website_run.font.name = 'Arial'

    # CENTER – Logo
    center_cell = header_table.cell(0, 1)
    center_cell.vertical_alignment = 1
    center_para = center_cell.paragraphs[0]
    center_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if company.logo:
        try:
            import base64
            logo_bytes = base64.b64decode(company.logo)
            logo_stream = io.BytesIO(logo_bytes)
            run_logo = center_para.add_run()
            run_logo.add_picture(logo_stream, width=Inches(2.0), height=Inches(1.0))
        except Exception:
            symbol_run = center_para.add_run('◉')
            symbol_run.font.size = Pt(24)
            symbol_run.font.color.rgb = RGBColor(0x56, 0x99, 0x8D)
    else:
        symbol_run = center_para.add_run('◉')
        symbol_run.font.size = Pt(24)
        symbol_run.font.color.rgb = RGBColor(0x56, 0x99, 0x8D)
        name_run = center_para.add_run('\n' + (company.name or 'NEXXEN').upper())
        name_run.font.size = Pt(10)
        name_run.font.bold = True
        name_run.font.name = 'Arial'

    # RIGHT – Phone & Email
    right_cell = header_table.cell(0, 2)
    right_cell.vertical_alignment = 1
    right_para = right_cell.paragraphs[0]
    right_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    if company.phone:
        phone_run = right_para.add_run(f'📞 {company.phone}\n')
        phone_run.font.size = Pt(9)
        phone_run.font.name = 'Arial'
    if hasattr(company, 'email') and company.email:
        email_run = right_para.add_run(f'✉ {company.email}')
        email_run.font.size = Pt(9)
        email_run.font.name = 'Arial'

    # FOOTER
    footer = section.footer
    footer_table = footer.add_table(rows=1, cols=1, width=Inches(7.4))
    footer_table.autofit = False
    _remove_table_borders(footer_table)

    footer_cell = footer_table.cell(0, 0)
    _set_cell_bg(footer_cell, '56998D')

    footer_para = footer_cell.paragraphs[0]
    footer_para.alignment = WD_ALIGN_PARAGRAPH.CENTER

    company_name = (company.name or 'NEXXEN').upper()
    name_run = footer_para.add_run(f'{company_name}')
    name_run.font.size = Pt(9)
    name_run.font.bold = True
    name_run.font.name = 'Arial'
    name_run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    footer_para.add_run('\n')

    address_parts = []
    if company.street:
        address_parts.append(company.street)
    if company.street2:
        address_parts.append(company.street2)

    city_state_parts = []
    if company.city:
        city_state_parts.append(company.city)
    if company.state_id and company.state_id.name:
        city_state_parts.append(company.state_id.name)
    if company.zip:
        city_state_parts.append(company.zip)
    if city_state_parts:
        address_parts.append(', '.join(city_state_parts))

    if address_parts:
        addr_run = footer_para.add_run(', '.join(address_parts))
        addr_run.font.size = Pt(8)
        addr_run.font.bold = True
        addr_run.font.name = 'Arial'
        addr_run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    if company.vat:
        footer_para.add_run('\n')
        gst_run = footer_para.add_run(f'GST No: {company.vat}')
        gst_run.font.size = Pt(8)
        gst_run.font.bold = True
        gst_run.font.name = 'Arial'
        gst_run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    contact_parts = []
    if company.phone:
        contact_parts.append(f'Tel: {company.phone}')
    if hasattr(company, 'email') and company.email:
        contact_parts.append(f'Email: {company.email}')
    if contact_parts:
        footer_para.add_run('\n')
        contact_run = footer_para.add_run(' | '.join(contact_parts))
        contact_run.font.size = Pt(7)
        contact_run.font.bold = True
        contact_run.font.name = 'Arial'
        contact_run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)


# ══════════════════════════════════════════════════════════════════════════════
# TABLE / CELL HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _set_cell_bg(cell, hex_color):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), hex_color)
    tcPr.append(shd)


def _add_include_text_in_cell(cell, col_dxa, col_index):
    cell.width = Twips(col_dxa[col_index])
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("include")
    run.font.size = Pt(10)
    run.font.name = 'Arial'
    run.italic = True
    run.font.color.rgb = RGBColor(0x56, 0x99, 0x8D)


def _remove_table_borders(table):
    tbl_pr = table._tbl.tblPr
    tbl_borders = OxmlElement('w:tblBorders')
    for side in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        b = OxmlElement(f'w:{side}')
        b.set(qn('w:val'), 'none')
        tbl_borders.append(b)
    tbl_pr.append(tbl_borders)


def _set_cell_all_borders(cell, color='000000', sz=6):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBdr = OxmlElement('w:tcBorders')
    for side in ('top', 'left', 'bottom', 'right'):
        b = OxmlElement(f'w:{side}')
        b.set(qn('w:val'), 'single')
        b.set(qn('w:sz'), str(sz))
        b.set(qn('w:space'), '0')
        b.set(qn('w:color'), color)
        tcBdr.append(b)
    tcPr.append(tcBdr)


def _clear_cell_borders(cell):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBdr = OxmlElement('w:tcBorders')
    for side in ('top', 'left', 'bottom', 'right'):
        b = OxmlElement(f'w:{side}')
        b.set(qn('w:val'), 'none')
        tcBdr.append(b)
    tcPr.append(tcBdr)


def _ar(para, text, bold=False, size=9, color=None, font='Arial'):
    r = para.add_run(text)
    r.bold = bold
    r.font.size = Pt(size)
    r.font.name = font
    if color:
        r.font.color.rgb = RGBColor(*color)
    return r


# ══════════════════════════════════════════════════════════════════════════════
# TOTAL ROW HELPER  (supports 6-col without-amount and 7-col with-amount)
# ══════════════════════════════════════════════════════════════════════════════
#
#  Layout with amount (7 cols):
#    0=SrNo  1=PartNo  2=Desc  3=Qty  4=Disc  5=UnitPrice  6=Amount
#  Layout without amount (6 cols):
#    0=SrNo  1=PartNo  2=Desc  3=Qty  4=Disc  5=Amount
#
#  Total row merges all columns except the last into a label cell.
#  The last column holds the amount value.
# ══════════════════════════════════════════════════════════════════════════════

def _add_total_row_in_table(prod_tbl, label, symbol, amount_str,
                            bold=True, teal_bg=False, col_dxa=None,
                            show_amount=True, num_cols=7):
    """
    Adds a summary/total row to prod_tbl.

    num_cols=7  → with-amount layout   (cols 0-5 merged for label, col 6 = amount)
    num_cols=6  → without-amount layout (cols 0-4 merged for label, col 5 = amount)
    """
    if col_dxa is None:
        # default with-amount widths
        col_dxa = [779, 1347, 4395, 800, 1134, 1134, 1913]

    row = prod_tbl.add_row()
    fg = RGBColor(0xFF, 0xFF, 0xFF) if teal_bg else RGBColor(0x20, 0x24, 0x28)

    # Merge all columns except the last one for the label
    last_col_idx = num_cols - 1
    merged_label = row.cells[0]
    for c in range(1, last_col_idx):
        merged_label = merged_label.merge(row.cells[c])

    # Calculate total width for the merged label cell
    merged_width = sum(col_dxa[:last_col_idx])
    merged_label.width = Twips(merged_width)

    p_label = merged_label.paragraphs[0]
    p_label.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r_label = p_label.add_run(label)
    r_label.bold = bold
    r_label.font.size = Pt(12)
    r_label.font.name = 'Arial'
    r_label.font.color.rgb = fg

    # Amount cell (last column)
    c_amt = row.cells[last_col_idx]
    c_amt.width = Twips(col_dxa[last_col_idx])
    p_amt = c_amt.paragraphs[0]
    p_amt.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    if show_amount:
        r_sym = p_amt.add_run(symbol)
        r_sym.bold = bold
        r_sym.font.name = 'Trebuchet MS'
        r_sym.font.size = Pt(12)
        r_sym.font.color.rgb = fg

        r_val = p_amt.add_run(amount_str)
        r_val.bold = bold
        r_val.font.size = Pt(12)
        r_val.font.name = 'Arial'
        r_val.font.color.rgb = fg

    if teal_bg:
        _set_cell_bg(merged_label, '56998D')
        _set_cell_bg(c_amt, '56998D')


# ══════════════════════════════════════════════════════════════════════════════
# TAX / DISCOUNT CALCULATION HELPERS
# ══════════════════════════════════════════════════════════════════════════════
def _get_tax_rows_from_record(record):
    """
    Fetch exact tax amounts from Odoo's tax_totals computed field.
    Groups SGST+CGST into single row, others shown separately.
    Returns list of (label, amount) tuples.
    """
    raw = []
    try:
        tax_totals = getattr(record, 'tax_totals', None)
        if not tax_totals:
            return raw

        subtotals = tax_totals.get('subtotals', [])
        groups_by_subtotal = tax_totals.get('groups_by_subtotal', {})

        if subtotals:
            for subtotal in subtotals:
                for group in subtotal.get('tax_groups', []):
                    name = group.get('tax_group_name', '') or group.get('group_name', '')
                    amount = group.get('tax_group_amount', 0.0) or group.get('group_amount', 0.0)
                    if name and amount:
                        raw.append((name, round(float(amount), 2)))
        elif groups_by_subtotal:
            for groups in groups_by_subtotal.values():
                for group in groups:
                    name = group.get('tax_group_name', '') or group.get('group_name', '')
                    amount = group.get('tax_group_amount', 0.0) or group.get('group_amount', 0.0)
                    if name and amount:
                        raw.append((name, round(float(amount), 2)))
    except Exception:
        pass

    return _merge_sgst_cgst(raw)


def _get_tax_rows_fallback(record):
    """Fallback: compute from lines grouped by tax_group_id.name."""
    tax_groups = {}
    model = getattr(record, '_name', '')

    if model == 'account.move':
        for line in record.line_ids:
            if line.display_type == 'tax' and line.tax_line_id:
                group_name = (
                    line.tax_line_id.tax_group_id.name
                    if line.tax_line_id.tax_group_id
                    else line.tax_line_id.name
                )
                amount = abs(float(line.balance))
                tax_groups[group_name] = tax_groups.get(group_name, 0.0) + amount
    else:
        for line in getattr(record, 'order_line', []):
            if getattr(line, 'display_type', False):
                continue
            base = line.price_subtotal
            for tax in line.tax_id:
                group_name = tax.tax_group_id.name if tax.tax_group_id else tax.name
                tax_amt = round(base * tax.amount / 100.0, 2)
                tax_groups[group_name] = tax_groups.get(group_name, 0.0) + tax_amt

    raw = [(name, round(amt, 2)) for name, amt in tax_groups.items() if amt]
    return _merge_sgst_cgst(raw)


def _merge_sgst_cgst(tax_rows):
    """
    Merge SGST and CGST into a single 'CGST/SGST @ X%' row.
    All other taxes shown as-is.
    """
    sgst_amt = 0.0
    cgst_amt = 0.0
    sgst_pct = ''
    cgst_pct = ''
    others = []

    for name, amt in tax_rows:
        name_upper = name.upper()
        if 'SGST' in name_upper:
            sgst_amt += amt
            # extract percentage if present e.g. "SGST @ 9%" or "SGST Group 9%"
            m = re.search(r'([\d.]+)\s*%', name)
            if m:
                sgst_pct = m.group(1)
        elif 'CGST' in name_upper:
            cgst_amt += amt
            m = re.search(r'([\d.]+)\s*%', name)
            if m:
                cgst_pct = m.group(1)
        else:
            others.append((name, amt))

    result = []

    if sgst_amt or cgst_amt:
        combined = round(sgst_amt + cgst_amt, 2)
        # Build label
        pct = sgst_pct or cgst_pct
        if pct:
            label = f'CGST/SGST @ {pct}%'
        else:
            label = 'CGST/SGST'
        result.append((label, combined))

    result.extend(others)
    return result
def _fmt_pct(pct):
    """Format percentage: show integer if whole number, else 1-decimal."""
    return int(pct) if pct == int(pct) else round(pct, 1)


def _weighted_avg_discount(lines):
    """
    Compute weighted-average discount % across all product lines.
    weighted_avg = sum(price_unit * qty * disc%) / sum(price_unit * qty)
    Returns a float (e.g. 10.0 for 10%).
    """
    total_base = 0.0
    total_disc_amount = 0.0
    for line in lines:
        if hasattr(line, 'display_type') and line.display_type in ('line_section', 'line_note'):
            continue
        disc = getattr(line, 'discount', 0.0) or 0.0
        qty_field = getattr(line, 'product_uom_qty', None) or getattr(line, 'quantity', 0.0)
        base = line.price_unit * qty_field
        total_base += base
        total_disc_amount += base * (disc / 100.0)

    if total_base == 0:
        return 0.0
    return round(total_disc_amount / total_base * 100, 2)


# ══════════════════════════════════════════════════════════════════════════════
# MISC TEXT HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _parse_html_to_lines(html_text):
    if not html_text:
        return []
    t = html_text
    t = re.sub(r'</p\s*>', '\n', t, flags=re.IGNORECASE)
    t = re.sub(r'<br\s*/?>', '\n', t, flags=re.IGNORECASE)
    t = re.sub(r'</li\s*>', '\n', t, flags=re.IGNORECASE)
    t = re.sub(r'</div\s*>', '\n', t, flags=re.IGNORECASE)
    t = re.sub(r'<[^>]+>', '', t)
    t = (t.replace('&lt;', '<').replace('&gt;', '>')
          .replace('&amp;', '&').replace('&nbsp;', ' ')
          .replace('&#13;', '\n').replace('&#10;', '\n')
          .replace('&quot;', '"').replace('&#39;', "'"))
    lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
    return lines


def _amount_in_words(amount, currency_name='Rupees'):
    try:
        from num2words import num2words
        rupees = int(amount)
        paise = round((amount - rupees) * 100)
        words = num2words(rupees, lang='en_IN').replace(',', '').title()
        result = f'{currency_name} {words}'
        if paise > 0:
            paise_words = num2words(paise, lang='en_IN').replace(',', '').title()
            result += f' And {paise_words} '
        return result + ' Only'
    except Exception:
        return ''


# ══════════════════════════════════════════════════════════════════════════════
# ADDRESS / HEADER TABLES
# ══════════════════════════════════════════════════════════════════════════════

def _build_header_table(doc, company, salesperson=None):
    city_state_zip = ', '.join(filter(None, [
        company.city,
        company.state_id.name if company.state_id else '',
        company.zip,
    ]))
    company_name_upper = (company.name or '').upper()

    hdr_tbl = doc.add_table(rows=1, cols=3)
    hdr_tbl.style = 'Table Grid'
    hdr_tbl.autofit = False
    hdr_tbl.columns[0].width = Cm(9.0)
    hdr_tbl.columns[1].width = Cm(1.0)
    hdr_tbl.columns[2].width = Cm(9.0)
    _remove_table_borders(hdr_tbl)

    left_cell = hdr_tbl.cell(0, 0)
    _set_cell_all_borders(left_cell)
    lp = left_cell.paragraphs[0]

    if salesperson:
        _ar(lp, 'Register Address:\n', bold=True, size=11)
        address_partner = None
        if hasattr(salesperson, 'address_id') and salesperson.address_id:
            address_partner = salesperson.address_id
        elif hasattr(salesperson, 'partner_id') and salesperson.partner_id:
            address_partner = salesperson.partner_id

        if address_partner:
            _ar(lp, (address_partner.name or salesperson.name or '').upper() + '\n', bold=True, size=11)
            if address_partner.street:
                _ar(lp, address_partner.street.upper() + '\n', bold=True, size=11)
            if address_partner.street2:
                _ar(lp, address_partner.street2.upper() + '\n', bold=True, size=11)
            city_state = ', '.join(filter(None, [
                address_partner.city or '',
                address_partner.state_id.name if address_partner.state_id else '',
                address_partner.zip or '',
            ]))
            if city_state:
                _ar(lp, city_state.upper() + '\n', bold=True, size=11)
            if address_partner.country_id:
                _ar(lp, address_partner.country_id.name.upper() + '\n', bold=True, size=11)
            if address_partner.vat:
                _ar(lp, f'GST: {address_partner.vat.upper()}\n', bold=True, size=11)
            phone_number = address_partner.phone or address_partner.mobile or ''
            if phone_number:
                _ar(lp, f'Phone: {phone_number}\n', bold=True, size=11)
            if address_partner.email:
                _ar(lp, f'Email: {address_partner.email}\n', bold=True, size=11)
        else:
            _ar(lp, 'NO ADDRESS FOUND\n', bold=True, size=11)
    else:
        _ar(lp, 'Register Address:\n', bold=True, size=11)
        _ar(lp, company_name_upper + '\n', bold=True, size=11)
        if company.street:
            _ar(lp, company.street.upper() + '\n', bold=True, size=11)
        if company.street2:
            _ar(lp, company.street2.upper() + '\n', bold=True, size=11)
        if city_state_zip:
            _ar(lp, city_state_zip.upper() + '\n', bold=True, size=11)
        if company.phone:
            _ar(lp, f'Phone: {company.phone}\n', bold=True, size=11)
        if company.vat:
            _ar(lp, f'GST: {company.vat}\n', bold=True, size=11)
        if hasattr(company, 'email') and company.email:
            _ar(lp, f'Email: {company.email}\n', bold=True, size=11)

    _clear_cell_borders(hdr_tbl.cell(0, 1))

    right_cell = hdr_tbl.cell(0, 2)
    _set_cell_all_borders(right_cell)
    rp = right_cell.paragraphs[0]
    _ar(rp, 'Work place :\n', bold=True, size=11)
    _ar(rp, (company.name or '') + '\n', size=11)
    if company.street:   _ar(rp, company.street + '\n', size=11)
    if company.street2:  _ar(rp, company.street2 + '\n', size=11)
    if city_state_zip:   _ar(rp, city_state_zip + '\n', size=11)
    if company.phone:    _ar(rp, f'Mob: {company.phone}\n', size=11)
    if company.vat:      _ar(rp, f'GST No: {company.vat}\n', size=11)
    if hasattr(company, 'email') and company.email:
        _ar(rp, f'Email: {company.email}\n', size=11)

    return hdr_tbl


def _build_address_table(doc, delivery_partner, billing_partner):
    addr_tbl = doc.add_table(rows=1, cols=3)
    addr_tbl.style = 'Table Grid'
    addr_tbl.autofit = False
    addr_tbl.columns[0].width = Cm(9.0)
    addr_tbl.columns[1].width = Cm(1.0)
    addr_tbl.columns[2].width = Cm(9.0)
    _remove_table_borders(addr_tbl)

    ship_cell = addr_tbl.cell(0, 0)
    _clear_cell_borders(ship_cell)
    p_left = ship_cell.paragraphs[0]
    _ar(p_left, 'Shipping Address\n', bold=True, size=11)
    _ar(p_left, (delivery_partner.name or '') + '\n', bold=True, size=11)
    if delivery_partner.street:  _ar(p_left, delivery_partner.street + '\n', size=11)
    if delivery_partner.street2: _ar(p_left, delivery_partner.street2 + '\n', size=11)
    city_st = ', '.join(filter(None, [
        delivery_partner.city or '',
        delivery_partner.state_id.name if delivery_partner.state_id else '',
    ]))
    if city_st: _ar(p_left, city_st + '\n', size=11)
    if delivery_partner.zip:        _ar(p_left, delivery_partner.zip + '\n', size=11)
    if delivery_partner.country_id: _ar(p_left, delivery_partner.country_id.name + '\n', size=11)
    state_code = delivery_partner.state_id.code if delivery_partner.state_id else ''
    if state_code: _ar(p_left, state_code + '\n', size=11)
    if delivery_partner.vat: _ar(p_left, f'GSTIN: {delivery_partner.vat}\n', size=11)
    pos = delivery_partner.state_id.name if delivery_partner.state_id else ''
    if pos: _ar(p_left, f'Place of supply: {pos}\n', size=11)
    _ar(p_left, 'Contact person: \n', size=11)
    mob = delivery_partner.phone or delivery_partner.mobile or ''
    _ar(p_left, f'Mobile No. {mob}\n', size=11)

    _clear_cell_borders(addr_tbl.cell(0, 1))

    bill_cell = addr_tbl.cell(0, 2)
    _clear_cell_borders(bill_cell)
    p_right = bill_cell.paragraphs[0]
    _ar(p_right, 'Billing Address\n', bold=True, size=11)
    _ar(p_right, (billing_partner.name or '') + '\n', bold=True, size=11)
    if billing_partner.street:  _ar(p_right, billing_partner.street + '\n', size=11)
    if billing_partner.street2: _ar(p_right, billing_partner.street2 + '\n', size=11)
    city_st = ', '.join(filter(None, [
        billing_partner.city or '',
        billing_partner.state_id.name if billing_partner.state_id else '',
    ]))
    if city_st: _ar(p_right, city_st + '\n', size=11)
    if billing_partner.zip:        _ar(p_right, billing_partner.zip + '\n', size=11)
    if billing_partner.country_id: _ar(p_right, billing_partner.country_id.name + '\n', size=11)
    state_code = billing_partner.state_id.code if billing_partner.state_id else ''
    if state_code: _ar(p_right, state_code + '\n', size=11)
    if billing_partner.vat: _ar(p_right, f'GSTIN: {billing_partner.vat}\n', size=11)
    _ar(p_right, 'Contact person: \n', size=11)
    mob = billing_partner.phone or billing_partner.mobile or ''
    _ar(p_right, f'Mobile No. {mob}\n', size=11)

    return addr_tbl


# ══════════════════════════════════════════════════════════════════════════════
# SIGNATURE HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _add_company_signature(doc, order):
    """Signature block for QUOTATION (sale.order)."""
    sig_p = doc.add_paragraph()
    _ar(sig_p, 'Signature: & Seal (DSC)', bold=True, size=11)

    if order and hasattr(order, 'signature') and order.signature:
        try:
            import base64
            sig_bytes = base64.b64decode(order.signature)
            sig_stream = io.BytesIO(sig_bytes)
            sig_img_p = doc.add_paragraph()
            sig_img_p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            run = sig_img_p.add_run()
            run.add_picture(sig_stream, width=Inches(2), height=Inches(0.8))
        except Exception:
            _ar(doc.add_paragraph(), '_________________________', size=11)
    else:
        _ar(doc.add_paragraph(), '_________________________', size=11)

    name_p = doc.add_paragraph()
    _ar(name_p, 'Name : ', size=11)
    if order and order.user_id:
        _ar(name_p, order.user_id.name, size=11)
    else:
        _ar(name_p, '_________________________', size=11)

    desig_p = doc.add_paragraph()
    _ar(desig_p, 'Designation : ', size=11)
    if order and order.user_id and order.user_id.job_title:
        _ar(desig_p, order.user_id.job_title, size=11)
    else:
        _ar(desig_p, '_________________________', size=11)


def _add_invoice_signature(doc, record):
    """Signature block for INVOICE and PRO-FORMA."""
    sig_p = doc.add_paragraph()
    _ar(sig_p, 'Signature & Seal (DSC)', bold=True, size=11)

    is_invoice = hasattr(record, '_name') and record._name == 'account.move'

    if is_invoice:
        sig_image    = record.signature
        signer_name  = record.signed_by or ''
        signer_desig = record.signed_by_designation or ''
    else:
        sig_image    = getattr(record, 'signature', None)
        signer_name  = record.user_id.name if record.user_id else ''
        signer_desig = (record.user_id.job_title
                        if record.user_id and record.user_id.job_title else '')

    if sig_image:
        try:
            import base64
            sig_bytes  = base64.b64decode(sig_image)
            sig_stream = io.BytesIO(sig_bytes)
            sig_img_p  = doc.add_paragraph()
            sig_img_p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            run = sig_img_p.add_run()
            run.add_picture(sig_stream, width=Inches(2), height=Inches(0.8))
        except Exception:
            _ar(doc.add_paragraph(), '_________________________', size=11)
    else:
        _ar(doc.add_paragraph(), '_________________________', size=11)

    name_p = doc.add_paragraph()
    _ar(name_p, 'Name : ', size=11)
    _ar(name_p, signer_name or '_________________________', size=11)

    desig_p = doc.add_paragraph()
    _ar(desig_p, 'Designation : ', size=11)
    _ar(desig_p, signer_desig or '_________________________', size=11)


def _get_ewaybill_number_from_edi(invoice):
    """Extract E-way bill number from EDI document JSON response."""
    try:
        edi_format = invoice.env.ref(
            'l10n_in_edi_ewaybill.edi_in_ewaybill_json_1_03',
            raise_if_not_found=False
        )
        if not edi_format:
            return ''

        ewaybill_edi = invoice.edi_document_ids.filtered(
            lambda x: x.edi_format_id == edi_format and x.state in ('sent', 'to_cancel')
        )
        if not ewaybill_edi:
            return ''

        edi_doc = ewaybill_edi[0]
        if edi_doc.sudo().attachment_id:
            json_content = json.loads(
                edi_doc.sudo().attachment_id.raw.decode('utf-8')
            )
            ewaybill_no = (
                    json_content.get('data', {}).get('ewayBillNo') or
                    json_content.get('ewayBillNo') or
                    json_content.get('EwbNo') or
                    json_content.get('ewbNo')
            )
            return str(ewaybill_no) if ewaybill_no else ''
    except Exception:
        pass
    return ''

# ══════════════════════════════════════════════════════════════════════════════
# QUOTATION
# ══════════════════════════════════════════════════════════════════════════════
#
#  Column layout (with amount, 7 cols):
#    0=Sr.No  1=Part No.  2=Description  3=Qty  4=Discount  5=Unit Price  6=Amount
#  Column layout (without amount, 6 cols):
#    0=Sr.No  1=Part No.  2=Description  3=Qty  4=Discount  5=Amount
# ══════════════════════════════════════════════════════════════════════════════

def _write_quotation_to_doc(doc, order, show_amount=False, add_page_break_before=False):
    from docx.oxml import OxmlElement as _OxmlElement

    if add_page_break_before:
        pb_para = doc.add_paragraph()
        pb_run = pb_para.add_run()
        br = _OxmlElement('w:br')
        br.set(qn('w:type'), 'page')
        pb_run._r.append(br)

    company = order.company_id
    partner = order.partner_id

    create_custom_header_footer(doc, company)

    to_tbl = doc.add_table(rows=1, cols=2)
    to_tbl.style = 'Table Grid'
    to_tbl.autofit = False
    to_tbl.columns[0].width = Cm(12)
    _remove_table_borders(to_tbl)

    lp = to_tbl.cell(0, 0).paragraphs[0]
    _ar(lp, 'To,\n', size=12)
    _ar(lp, (partner.name or '') + '\n', size=12)
    if partner.street:   _ar(lp, partner.street + '\n', size=11)
    if partner.street2:  _ar(lp, partner.street2 + '\n', size=11)
    city_state = ', '.join(filter(None, [
        partner.city,
        partner.state_id.name if partner.state_id else '',
    ]))
    if city_state: _ar(lp, city_state + '\n', size=11)
    if partner.zip:        _ar(lp, partner.zip + '\n', size=11)
    if partner.country_id: _ar(lp, partner.country_id.name + '\n', size=11)
    if order.partner_id != order.partner_invoice_id and order.partner_invoice_id:
        _ar(lp, f'Kind Atten: {order.partner_invoice_id.name}', bold=True, size=11)

    qno_p = doc.add_paragraph()
    qno_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    qno_r = qno_p.add_run(f'Quotation #  {order.name or ""}')
    qno_r.font.size = Pt(18)
    qno_r.font.name = 'Arial'
    qno_r.font.color.rgb = RGBColor(0x56, 0x99, 0x8D)

    quote_date = order.date_order.strftime('%d/%m/%Y') if order.date_order else ''
    expiry = order.validity_date.strftime('%d/%m/%Y') if order.validity_date else ''
    salesperson = order.user_id.name if order.user_id else ''
    sp_phone = ''
    if order.user_id and order.user_id.partner_id:
        sp_phone = order.user_id.partner_id.phone or order.user_id.partner_id.mobile or ''
    salesperson_full = f'{salesperson}  {sp_phone}'.strip()
    reference_val = order.client_order_ref or ''

    info_tbl = doc.add_table(rows=2, cols=4)
    info_tbl.style = 'Table Grid'
    info_tbl.autofit = False
    for i, w in enumerate([4.5, 3.5, 5.0, 4.0]):
        info_tbl.columns[i].width = Cm(w)
    for i, h in enumerate(['Quotation Date\n(or if Quotation Revised)',
                            'Expiration',
                            'Salesperson\n(Name & Mobile No.)',
                            'Reference (Mail /\nTender No./)']):
        r = info_tbl.rows[0].cells[i].paragraphs[0].add_run(h)
        r.bold = True; r.font.size = Pt(11); r.font.name = 'Arial'
    for i, v in enumerate([quote_date, expiry, salesperson_full, reference_val]):
        r = info_tbl.rows[1].cells[i].paragraphs[0].add_run(v)
        r.font.size = Pt(11); r.font.name = 'Arial'

    doc.add_paragraph()

    # ── Column setup ──────────────────────────────────────────────────────────
    # With amount (7 cols):    SrNo | PartNo | Desc | Qty | Disc% | UnitPrice | Amount
    # Without amount (6 cols): SrNo | PartNo | Desc | Qty | Disc% | Amount(include)
    if show_amount:
        col_dxa = [779, 1347, 3895, 800, 1134, 900, 1913]  # Swapped Disc% and Unit Price widths
        num_cols = 7
        headers = ['Sr.No', 'Part No.', 'Description', 'Qty.', 'Unit Price', 'Disc%', 'Amount']
        alignments = [
            WD_ALIGN_PARAGRAPH.CENTER,  # SrNo
            WD_ALIGN_PARAGRAPH.CENTER,  # PartNo
            WD_ALIGN_PARAGRAPH.LEFT,  # Desc
            WD_ALIGN_PARAGRAPH.CENTER,  # Qty
            WD_ALIGN_PARAGRAPH.RIGHT,  # UnitPrice
            WD_ALIGN_PARAGRAPH.CENTER,  # Disc%
        ]
    else:
        col_dxa  = [779, 1347, 4395, 800, 900, 1913]
        num_cols = 6
        headers  = ['Sr.No', 'Part No.', 'Description', 'Qty.', 'Disc%', 'Amount']
        alignments = [
            WD_ALIGN_PARAGRAPH.CENTER,  # SrNo
            WD_ALIGN_PARAGRAPH.CENTER,  # PartNo
            WD_ALIGN_PARAGRAPH.LEFT,    # Desc
            WD_ALIGN_PARAGRAPH.CENTER,  # Qty
            WD_ALIGN_PARAGRAPH.CENTER,  # Disc%
        ]

    prod_tbl = doc.add_table(rows=1, cols=num_cols)
    prod_tbl.style = 'Table Grid'
    prod_tbl.autofit = False
    for i, w in enumerate(col_dxa):
        prod_tbl.columns[i].width = Twips(w)

    hdr_row = prod_tbl.rows[0]
    hdr_row.height = Twips(660)
    for i, hdr in enumerate(headers):
        cell = hdr_row.cells[i]
        cell.width = Twips(col_dxa[i])
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(hdr)
        run.bold = True; run.font.size = Pt(12); run.font.name = 'Arial'

    currency_symbol = order.currency_id.symbol if order.currency_id else '\u20b9'
    sr_no = 1

    for line in order.order_line:
        if line.display_type in ('line_section', 'line_note'):
            row = prod_tbl.add_row()
            merged = row.cells[0].merge(row.cells[num_cols - 1])
            run = merged.paragraphs[0].add_run(line.name or '')
            run.bold = (line.display_type == 'line_section')
            run.font.size = Pt(11); run.font.name = 'Arial'
            continue

        row = prod_tbl.add_row()
        qty = line.product_uom_qty
        qty_str = str(int(qty)) if qty == int(qty) else str(qty)
        disc = getattr(line, 'discount', 0.0) or 0.0
        disc_str = f'{int(disc)}%' if disc == int(disc) else f'{disc}%'

        if show_amount:
            row_vals = [
                str(sr_no),
                line.product_id.default_code or '',
                line.name or line.product_id.name or '',
                qty_str,
                f'{currency_symbol} {line.price_unit:,.2f}',
                disc_str,
            ]
        else:
            row_vals = [
                str(sr_no),
                line.product_id.default_code or '',
                line.name or line.product_id.name or '',
                qty_str,
                disc_str,
            ]

        for i, (val, align) in enumerate(zip(row_vals, alignments)):
            cell = row.cells[i]
            cell.width = Twips(col_dxa[i])
            p = cell.paragraphs[0]; p.alignment = align
            run = p.add_run(val)
            run.font.size = Pt(11); run.font.name = 'Arial'

        # Last column: Amount (or "include")
        amt_cell = row.cells[num_cols - 1]
        amt_cell.width = Twips(col_dxa[num_cols - 1])
        if show_amount:
            p_amt = amt_cell.paragraphs[0]
            p_amt.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            r_sym = p_amt.add_run(currency_symbol)
            r_sym.font.name = 'Trebuchet MS'; r_sym.font.size = Pt(11)
            r_val = p_amt.add_run(f' {line.price_subtotal:,.2f}')
            r_val.font.size = Pt(11); r_val.font.name = 'Arial'
        else:
            _add_include_text_in_cell(amt_cell, col_dxa, num_cols - 1)
        sr_no += 1

    # ── TOTALS BLOCK ──────────────────────────────────────────────────────────
    #
    # gross_total      = sum of (price_unit × qty)   [before any discount]
    # discount_amount  = sum of discount money
    # amount_untaxed   = Odoo field  (= gross_total - discount_amount, after disc)
    # amount_tax       = Odoo field
    # amount_total     = Odoo field
    #
    # Row order:
    #   Total                  → gross_total
    #   Special Discount X%    → -discount_amount      (only if discount > 0)
    #   Total after discount   → amount_untaxed         (only if discount > 0)
    #   Freight Forwarding     → computed
    #   Sub Total              → amount_untaxed         (= after-discount taxable base)
    #   SGST @ Y%              → from tax lines
    #   CGST @ Y%              → from tax lines
    #   Grand Total            → amount_total
    # ─────────────────────────────────────────────────────────────────────────

    gross_total = sum(
        line.price_unit * line.product_uom_qty
        for line in order.order_line
        if not line.display_type
    )
    discount_amount = sum(
        line.price_unit * line.product_uom_qty * (getattr(line, 'discount', 0.0) or 0.0) / 100.0
        for line in order.order_line
        if not line.display_type
    )
    amount_untaxed = order.amount_untaxed
    amount_tax     = order.amount_tax
    amount_total   = order.amount_total

    _add_total_row_in_table(prod_tbl, 'Total', currency_symbol,
                            f' {gross_total:,.2f}', bold=True, col_dxa=col_dxa,
                            show_amount=True, num_cols=num_cols)

    if discount_amount > 0:
        avg_disc_pct = _weighted_avg_discount(order.order_line)
        disc_label = f'Special Discount {_fmt_pct(avg_disc_pct)}%'
        _add_total_row_in_table(prod_tbl, disc_label, currency_symbol,
                                f' -{discount_amount:,.2f}', bold=True, col_dxa=col_dxa,
                                show_amount=True, num_cols=num_cols)
        _add_total_row_in_table(prod_tbl, 'Total after discount', currency_symbol,
                                f' {amount_untaxed:,.2f}', bold=True, col_dxa=col_dxa,
                                show_amount=True, num_cols=num_cols)

    freight_product = sum(
        line.price_subtotal for line in order.order_line
        if line.product_id and 'freight' in (line.product_id.name or '').lower()
        and not line.display_type
    )
    freight_surcharge = round(amount_untaxed * 0.015, 2)
    freight_total = freight_product + freight_surcharge
    _add_total_row_in_table(prod_tbl, 'Freight Forwarding', currency_symbol,
                            f' {freight_total:,.2f}', bold=True, col_dxa=col_dxa,
                            show_amount=True, num_cols=num_cols)

    # Sub Total = taxable base after discount
    _add_total_row_in_table(prod_tbl, 'Sub Total', currency_symbol,
                            f' {amount_untaxed:,.2f}', bold=True, col_dxa=col_dxa,
                            show_amount=True, num_cols=num_cols)
    # ── TAX ROWS ──────────────────────────────────────────────────────────────
    # Replace the entire tax_rows block (from "tax_rows = _get_sgst_cgst..." to
    # the elif amount_tax > 0 block) with this:

    tax_rows = _get_tax_rows_from_record(order)  # 'order' or 'invoice' as applicable
    if not tax_rows:
        tax_rows = _get_tax_rows_fallback(order)

    for tax_label, tax_amt in tax_rows:
        _add_total_row_in_table(prod_tbl, tax_label, currency_symbol,
                                f' {tax_amt:,.2f}', bold=True, col_dxa=col_dxa,
                                show_amount=True, num_cols=num_cols)

    if not tax_rows and amount_tax > 0:
        # Last resort fallback
        _add_total_row_in_table(prod_tbl, 'Tax', currency_symbol,
                                f' {amount_tax:,.2f}', bold=True, col_dxa=col_dxa,
                                show_amount=True, num_cols=num_cols)

    _add_total_row_in_table(prod_tbl, 'Grand Total', currency_symbol,
                            f' {amount_total:,.2f}', bold=True, col_dxa=col_dxa,
                            show_amount=True, num_cols=num_cols)

    doc.add_paragraph()

    note_heading_p = doc.add_paragraph()
    _ar(note_heading_p, 'Note : ', bold=True, size=11)
    doc.add_paragraph()

    tc_p = doc.add_paragraph()
    _ar(tc_p, 'TERMS AND CONDITIONS', bold=True, size=12)
    if order.note:
        for i, t in enumerate(_parse_html_to_lines(order.note), 1):
            tp = doc.add_paragraph()
            _ar(tp, t, size=11)

    doc.add_paragraph()
    _add_company_signature(doc, order)


def _build_doc_with_margins(company=None) -> Document:
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Cm(2.5)
    section.bottom_margin = Cm(2.5)
    section.left_margin = Cm(1.5)
    section.right_margin = Cm(1.5)
    return doc


def _doc_to_bytes(doc: Document) -> bytes:
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.read()


def generate_quotation_docx(order, show_amount=False) -> bytes:
    doc = _build_doc_with_margins(order.company_id)
    _write_quotation_to_doc(doc, order, show_amount=show_amount)
    return _doc_to_bytes(doc)


def generate_quotation_multi_docx(orders, show_amount=False) -> bytes:
    doc = _build_doc_with_margins(orders[0].company_id if orders else None)
    for idx, order in enumerate(orders):
        _write_quotation_to_doc(doc, order, show_amount=show_amount,
                                add_page_break_before=(idx > 0))
    return _doc_to_bytes(doc)


# ══════════════════════════════════════════════════════════════════════════════
# INVOICE
# ══════════════════════════════════════════════════════════════════════════════
#
#  Column layout (with amount, 7 cols):
#    0=Sr.No  1=Part No.  2=Description  3=Qty  4=Disc%  5=Unit Price  6=Amount
#  Column layout (without amount, 6 cols):
#    0=Sr.No  1=Part No.  2=Description  3=Qty  4=Disc%  5=Amount(include)
# ══════════════════════════════════════════════════════════════════════════════

def _write_invoice_to_doc(doc, invoice, add_page_break_before=False, show_amount=True):
    from docx.oxml import OxmlElement as _OxmlElement

    if add_page_break_before:
        pb_para = doc.add_paragraph()
        pb_run = pb_para.add_run()
        br = _OxmlElement('w:br')
        br.set(qn('w:type'), 'page')
        pb_run._r.append(br)

    company = invoice.company_id
    partner = invoice.partner_id
    currency_symbol = invoice.currency_id.symbol if invoice.currency_id else '\u20b9'

    create_custom_header_footer(doc, company)

    salesperson = None
    if hasattr(invoice, 'invoice_user_id') and invoice.invoice_user_id:
        salesperson = invoice.invoice_user_id
    elif hasattr(invoice, 'user_id') and invoice.user_id:
        salesperson = invoice.user_id

    _build_header_table(doc, company, salesperson)
    doc.add_paragraph()

    delivery_partner = (
        invoice.partner_shipping_id
        if hasattr(invoice, 'partner_shipping_id') and invoice.partner_shipping_id
        else partner
    )
    billing_partner = (
        invoice.partner_invoice_id
        if hasattr(invoice, 'partner_invoice_id') and invoice.partner_invoice_id
        else partner
    )
    _build_address_table(doc, delivery_partner, billing_partner)
    doc.add_paragraph()

    inv_type = 'Proforma Invoice' if invoice.state == 'draft' else 'Tax Invoice'
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    title_r = title_p.add_run(f'{inv_type} \\ {invoice.name or ""}')
    title_r.bold = True; title_r.font.size = Pt(18)
    title_r.font.name = 'Arial'
    title_r.font.color.rgb = RGBColor(0x56, 0x99, 0x8D)

    invoice_date = invoice.invoice_date.strftime('%d/%m/%Y') if invoice.invoice_date else '/ /'
    due_date = invoice.invoice_date_due.strftime('%d/%m/%Y') if invoice.invoice_date_due else '/ /'
    reference = invoice.ref or invoice.payment_reference or ''

    eway_bill = _get_ewaybill_number_from_edi(invoice)

    info_tbl = doc.add_table(rows=2, cols=4)
    info_tbl.style = 'Table Grid'
    info_tbl.autofit = False
    for i, w in enumerate([Cm(4.5), Cm(4.5), Cm(5.0), Cm(5.0)]):
        info_tbl.columns[i].width = w
    for i, h in enumerate(['Invoice Date', 'Due Date', 'Reference', 'Eway bill']):
        r = info_tbl.rows[0].cells[i].paragraphs[0].add_run(h)
        r.bold = True; r.font.size = Pt(11); r.font.name = 'Arial'
    for i, v in enumerate([invoice_date, due_date, reference, eway_bill]):
        r = info_tbl.rows[1].cells[i].paragraphs[0].add_run(v)
        r.font.size = Pt(11); r.font.name = 'Arial'

    doc.add_paragraph()

    # ── Column setup ──────────────────────────────────────────────────────────
    if show_amount:
        col_dxa = [779, 1347, 3895, 800, 1134, 900, 1913]  # Swapped
        num_cols = 7
        inv_headers = ['Sr.\nNo', 'Part No.', 'Description', 'Qty.', 'Unit Price', 'Disc%', 'Amount']
        alignments = [
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.RIGHT,  # Unit Price
            WD_ALIGN_PARAGRAPH.CENTER,  # Disc%
        ]
    else:
        col_dxa  = [779, 1347, 4395, 800, 900, 1913]
        num_cols = 6
        inv_headers = ['Sr.\nNo', 'Part No.', 'Description', 'Qty.', 'Disc%', 'Amount']
        alignments = [
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.CENTER,
        ]

    prod_tbl = doc.add_table(rows=1, cols=num_cols)
    prod_tbl.style = 'Table Grid'
    prod_tbl.autofit = False
    for i, w in enumerate(col_dxa):
        prod_tbl.columns[i].width = Twips(w)

    hdr_row = prod_tbl.rows[0]
    hdr_row.height = Twips(660)
    for i, hdr in enumerate(inv_headers):
        cell = hdr_row.cells[i]
        cell.width = Twips(col_dxa[i])
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(hdr)
        run.bold = True; run.font.size = Pt(12); run.font.name = 'Arial'

    sr_no = 1

    for line in invoice.invoice_line_ids:
        if line.display_type in ('line_section', 'line_note'):
            row = prod_tbl.add_row()
            merged = row.cells[0].merge(row.cells[num_cols - 1])
            run = merged.paragraphs[0].add_run(line.name or '')
            run.bold = (line.display_type == 'line_section')
            run.font.size = Pt(11); run.font.name = 'Arial'
            continue

        row = prod_tbl.add_row()
        qty = line.quantity
        qty_str = str(int(qty)) if qty == int(qty) else str(qty)
        line_amount = line.price_subtotal
        disc = getattr(line, 'discount', 0.0) or 0.0
        disc_str = f'{int(disc)}%' if disc == int(disc) else f'{disc}%'

        if show_amount:
            row_vals = [
                str(sr_no),
                line.product_id.default_code or '',
                line.name or (line.product_id.name if line.product_id else '') or '',
                qty_str,
                f'{currency_symbol} {line.price_unit:,.2f}',
                disc_str,
            ]
        else:
            row_vals = [
                str(sr_no),
                line.product_id.default_code or '',
                line.name or (line.product_id.name if line.product_id else '') or '',
                qty_str,
                disc_str,
            ]

        for i, (val, align) in enumerate(zip(row_vals, alignments)):
            cell = row.cells[i]
            cell.width = Twips(col_dxa[i])
            p = cell.paragraphs[0]; p.alignment = align
            run = p.add_run(val)
            run.font.size = Pt(11); run.font.name = 'Arial'

        c_amt = row.cells[num_cols - 1]
        c_amt.width = Twips(col_dxa[num_cols - 1])
        if show_amount:
            p5 = c_amt.paragraphs[0]
            p5.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            r_sym = p5.add_run(currency_symbol)
            r_sym.font.name = 'Trebuchet MS'; r_sym.font.size = Pt(11)
            r_val = p5.add_run(f' {line_amount:,.2f}')
            r_val.font.size = Pt(11); r_val.font.name = 'Arial'
        else:
            _add_include_text_in_cell(c_amt, col_dxa, num_cols - 1)
        sr_no += 1

    # ── TOTALS BLOCK ──────────────────────────────────────────────────────────
    gross_total = 0.0
    discount_amount = 0.0
    for line in invoice.invoice_line_ids:
        if line.display_type in ('line_section', 'line_note'):
            continue
        gross_total += line.price_unit * line.quantity
        disc = getattr(line, 'discount', 0.0) or 0.0
        if disc:
            discount_amount += line.price_unit * line.quantity * (disc / 100.0)

    amount_untaxed = invoice.amount_untaxed
    amount_tax     = invoice.amount_tax
    amount_total   = invoice.amount_total

    _add_total_row_in_table(prod_tbl, 'Total', currency_symbol,
                            f' {gross_total:,.2f}', bold=True, col_dxa=col_dxa,
                            show_amount=True, num_cols=num_cols)

    if discount_amount > 0:
        avg_disc_pct = _weighted_avg_discount(invoice.invoice_line_ids)
        disc_label = f'Special Discount {_fmt_pct(avg_disc_pct)}%'
        _add_total_row_in_table(prod_tbl, disc_label, currency_symbol,
                                f' -{discount_amount:,.2f}', bold=True, col_dxa=col_dxa,
                                show_amount=True, num_cols=num_cols)
        _add_total_row_in_table(prod_tbl, 'Total after discount', currency_symbol,
                                f' {amount_untaxed:,.2f}', bold=True, col_dxa=col_dxa,
                                show_amount=True, num_cols=num_cols)

    freight_product = sum(
        line.price_subtotal for line in invoice.invoice_line_ids
        if line.product_id and 'freight' in (line.product_id.name or '').lower()
        and not line.display_type
    )
    freight_surcharge = round(amount_untaxed * 0.015, 2)
    freight_total = freight_product + freight_surcharge
    _add_total_row_in_table(prod_tbl, 'Freight Forwarding', currency_symbol,
                            f' {freight_total:,.2f}', bold=True, col_dxa=col_dxa,
                            show_amount=True, num_cols=num_cols)

    # Sub Total = after-discount taxable base
    _add_total_row_in_table(prod_tbl, 'Sub Total', currency_symbol,
                            f' {amount_untaxed:,.2f}', bold=True, col_dxa=col_dxa,
                            show_amount=True, num_cols=num_cols)
    # ── TAX ROWS ──────────────────────────────────────────────────────────────
    # Replace the entire tax_rows block (from "tax_rows = _get_sgst_cgst..." to
    # the elif amount_tax > 0 block) with this:

    tax_rows = _get_tax_rows_from_record(invoice)  # 'order' or 'invoice' as applicable
    if not tax_rows:
        tax_rows = _get_tax_rows_fallback(invoice)

    for tax_label, tax_amt in tax_rows:
        _add_total_row_in_table(prod_tbl, tax_label, currency_symbol,
                                f' {tax_amt:,.2f}', bold=True, col_dxa=col_dxa,
                                show_amount=True, num_cols=num_cols)

    if not tax_rows and amount_tax > 0:
        # Last resort fallback
        _add_total_row_in_table(prod_tbl, 'Tax', currency_symbol,
                                f' {amount_tax:,.2f}', bold=True, col_dxa=col_dxa,
                                show_amount=True, num_cols=num_cols)

    _add_total_row_in_table(prod_tbl, 'Grand Total', currency_symbol,
                            f' {amount_total:,.2f}', bold=True, col_dxa=col_dxa,
                            show_amount=True, num_cols=num_cols)

    doc.add_paragraph()

    if show_amount:
        currency_name = invoice.currency_id.name if invoice.currency_id else 'INR'
        word_label = 'Rupees' if currency_name == 'INR' else currency_name
        words_p = doc.add_paragraph()
        _ar(words_p, 'Total amount in word: ', bold=True, size=11)
        _ar(words_p, _amount_in_words(amount_total, word_label), size=11)
        doc.add_paragraph()

    tc_p = doc.add_paragraph()
    _ar(tc_p, 'Terms & Conditions:', bold=True, size=12)

    if invoice.narration:
        for i, t in enumerate(_parse_html_to_lines(invoice.narration), 1):
            tp = doc.add_paragraph()
            _ar(tp, t, size=11)
    else:
        doc.add_paragraph()

    doc.add_paragraph()
    _add_invoice_signature(doc, invoice)


def generate_invoice_docx(invoice, show_amount=True) -> bytes:
    doc = _build_doc_with_margins(invoice.company_id)
    _write_invoice_to_doc(doc, invoice, show_amount=show_amount)
    return _doc_to_bytes(doc)


def generate_invoice_multi_docx(invoices, show_amount=True) -> bytes:
    doc = _build_doc_with_margins(invoices[0].company_id if invoices else None)
    for idx, inv in enumerate(invoices):
        _write_invoice_to_doc(doc, inv, add_page_break_before=(idx > 0), show_amount=show_amount)
    return _doc_to_bytes(doc)


# ══════════════════════════════════════════════════════════════════════════════
# PROFORMA INVOICE
# ══════════════════════════════════════════════════════════════════════════════
#
#  Same 7-col / 6-col layout as Invoice.
# ══════════════════════════════════════════════════════════════════════════════

def _write_proforma_to_doc(doc, order, add_page_break_before=False, show_amount=True):
    from docx.oxml import OxmlElement as _OxmlElement

    if add_page_break_before:
        pb_para = doc.add_paragraph()
        pb_run = pb_para.add_run()
        br = _OxmlElement('w:br')
        br.set(qn('w:type'), 'page')
        pb_run._r.append(br)

    company = order.company_id
    partner = order.partner_id
    currency_symbol = order.currency_id.symbol if order.currency_id else '\u20b9'

    create_custom_header_footer(doc, company)

    salesperson = order.user_id if order.user_id else None
    _build_header_table(doc, company, salesperson)
    doc.add_paragraph()

    delivery_partner = (
        order.partner_shipping_id
        if hasattr(order, 'partner_shipping_id') and order.partner_shipping_id
        else partner
    )
    billing_partner = (
        order.partner_invoice_id
        if hasattr(order, 'partner_invoice_id') and order.partner_invoice_id
        else partner
    )
    _build_address_table(doc, delivery_partner, billing_partner)
    doc.add_paragraph()

    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    title_r = title_p.add_run(f'Pro-Forma Invoice # {order.name or ""}')
    title_r.bold = True; title_r.font.size = Pt(18)
    title_r.font.name = 'Arial'
    title_r.font.color.rgb = RGBColor(0x56, 0x99, 0x8D)

    linked_invoice = None
    if hasattr(order, 'invoice_ids') and order.invoice_ids:
        posted = order.invoice_ids.filtered(lambda m: m.state == 'posted')
        linked_invoice = posted[0] if posted else order.invoice_ids[0]

    if linked_invoice:
        invoice_date = linked_invoice.invoice_date.strftime('%d/%m/%Y') \
            if linked_invoice.invoice_date else '/ /'
        due_date = linked_invoice.invoice_date_due.strftime('%d/%m/%Y') \
            if linked_invoice.invoice_date_due else '/ /'
        reference = linked_invoice.ref or linked_invoice.payment_reference or \
                    order.client_order_ref or ''
    else:
        invoice_date = order.date_order.strftime('%d/%m/%Y') if order.date_order else '/ /'
        due_date = '/ /'
        reference = order.client_order_ref or ''

    if linked_invoice:
        eway_bill = _get_ewaybill_number_from_edi(linked_invoice)
    else:
        eway_bill = ''

    info_tbl = doc.add_table(rows=2, cols=4)
    info_tbl.style = 'Table Grid'
    info_tbl.autofit = False
    for i, w in enumerate([Cm(4.5), Cm(4.5), Cm(5.0), Cm(5.0)]):
        info_tbl.columns[i].width = w
    for i, h in enumerate(['Invoice Date', 'Due Date', 'Reference', 'Eway bill']):
        r = info_tbl.rows[0].cells[i].paragraphs[0].add_run(h)
        r.bold = True; r.font.size = Pt(11); r.font.name = 'Arial'
    for i, v in enumerate([invoice_date, due_date, reference, eway_bill]):
        r = info_tbl.rows[1].cells[i].paragraphs[0].add_run(v)
        r.font.size = Pt(11); r.font.name = 'Arial'

    doc.add_paragraph()

    # ── Column setup ──────────────────────────────────────────────────────────
    if show_amount:
        col_dxa = [779, 1347, 3895, 800, 1134, 900, 1913]  # Swapped
        num_cols = 7
        pf_headers = ['Sr.\nNo', 'Part No.', 'Description', 'Qty.', 'Unit Price', 'Disc%', 'Amount']
        alignments = [
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.RIGHT,  # Unit Price
            WD_ALIGN_PARAGRAPH.CENTER,  # Disc%
        ]
    else:
        col_dxa  = [779, 1347, 4395, 800, 900, 1913]
        num_cols = 6
        pf_headers = ['Sr.\nNo', 'Part No.', 'Description', 'Qty.', 'Disc%', 'Amount']
        alignments = [
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.CENTER,
        ]

    prod_tbl = doc.add_table(rows=1, cols=num_cols)
    prod_tbl.style = 'Table Grid'
    prod_tbl.autofit = False
    for i, w in enumerate(col_dxa):
        prod_tbl.columns[i].width = Twips(w)

    hdr_row = prod_tbl.rows[0]
    hdr_row.height = Twips(660)
    for i, hdr in enumerate(pf_headers):
        cell = hdr_row.cells[i]
        cell.width = Twips(col_dxa[i])
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(hdr)
        run.bold = True; run.font.size = Pt(12); run.font.name = 'Arial'

    sr_no = 1

    for line in order.order_line:
        if line.display_type in ('line_section', 'line_note'):
            row = prod_tbl.add_row()
            merged = row.cells[0].merge(row.cells[num_cols - 1])
            run = merged.paragraphs[0].add_run(line.name or '')
            run.bold = (line.display_type == 'line_section')
            run.font.size = Pt(11); run.font.name = 'Arial'
            continue

        row = prod_tbl.add_row()
        qty = line.product_uom_qty
        qty_str = str(int(qty)) if qty == int(qty) else str(qty)
        line_amount = line.price_subtotal
        disc = getattr(line, 'discount', 0.0) or 0.0
        disc_str = f'{int(disc)}%' if disc == int(disc) else f'{disc}%'

        if show_amount:
            row_vals = [
                str(sr_no),
                line.product_id.default_code or '',
                line.name or (line.product_id.name if line.product_id else '') or '',
                qty_str,
                f'{currency_symbol} {line.price_unit:,.2f}',
                disc_str,
            ]
        else:
            row_vals = [
                str(sr_no),
                line.product_id.default_code or '',
                line.name or (line.product_id.name if line.product_id else '') or '',
                qty_str,
                disc_str,
            ]

        for i, (val, align) in enumerate(zip(row_vals, alignments)):
            cell = row.cells[i]
            cell.width = Twips(col_dxa[i])
            p = cell.paragraphs[0]; p.alignment = align
            run = p.add_run(val)
            run.font.size = Pt(11); run.font.name = 'Arial'

        c_amt = row.cells[num_cols - 1]
        c_amt.width = Twips(col_dxa[num_cols - 1])
        if show_amount:
            p5 = c_amt.paragraphs[0]
            p5.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            r_sym = p5.add_run(currency_symbol)
            r_sym.font.name = 'Trebuchet MS'; r_sym.font.size = Pt(11)
            r_val = p5.add_run(f' {line_amount:,.2f}')
            r_val.font.size = Pt(11); r_val.font.name = 'Arial'
        else:
            _add_include_text_in_cell(c_amt, col_dxa, num_cols - 1)
        sr_no += 1

    # ── TOTALS BLOCK ──────────────────────────────────────────────────────────
    gross_total = sum(
        line.price_unit * line.product_uom_qty
        for line in order.order_line
        if not line.display_type
    )
    discount_amount = sum(
        line.price_unit * line.product_uom_qty * (getattr(line, 'discount', 0.0) or 0.0) / 100.0
        for line in order.order_line
        if not line.display_type
    )
    amount_untaxed = order.amount_untaxed
    amount_tax     = order.amount_tax
    amount_total   = order.amount_total

    _add_total_row_in_table(prod_tbl, 'Total', currency_symbol,
                            f' {gross_total:,.2f}', bold=True, col_dxa=col_dxa,
                            show_amount=True, num_cols=num_cols)

    if discount_amount > 0:
        avg_disc_pct = _weighted_avg_discount(order.order_line)
        disc_label = f'Special Discount {_fmt_pct(avg_disc_pct)}%'
        _add_total_row_in_table(prod_tbl, disc_label, currency_symbol,
                                f' -{discount_amount:,.2f}', bold=True, col_dxa=col_dxa,
                                show_amount=True, num_cols=num_cols)
        _add_total_row_in_table(prod_tbl, 'Total after discount', currency_symbol,
                                f' {amount_untaxed:,.2f}', bold=True, col_dxa=col_dxa,
                                show_amount=True, num_cols=num_cols)

    freight_product = sum(
        line.price_subtotal for line in order.order_line
        if line.product_id and 'freight' in (line.product_id.name or '').lower()
        and not line.display_type
    )
    freight_surcharge = round(amount_untaxed * 0.015, 2)
    freight_total = freight_product + freight_surcharge
    _add_total_row_in_table(prod_tbl, 'Freight Forwarding', currency_symbol,
                            f' {freight_total:,.2f}', bold=True, col_dxa=col_dxa,
                            show_amount=True, num_cols=num_cols)

    # Sub Total = after-discount taxable base
    _add_total_row_in_table(prod_tbl, 'Sub Total', currency_symbol,
                            f' {amount_untaxed:,.2f}', bold=True, col_dxa=col_dxa,
                            show_amount=True, num_cols=num_cols)
    # ── TAX ROWS ──────────────────────────────────────────────────────────────
    # Replace the entire tax_rows block (from "tax_rows = _get_sgst_cgst..." to
    # the elif amount_tax > 0 block) with this:

    tax_rows = _get_tax_rows_from_record(order)  # 'order' or 'invoice' as applicable
    if not tax_rows:
        tax_rows = _get_tax_rows_fallback(order)

    for tax_label, tax_amt in tax_rows:
        _add_total_row_in_table(prod_tbl, tax_label, currency_symbol,
                                f' {tax_amt:,.2f}', bold=True, col_dxa=col_dxa,
                                show_amount=True, num_cols=num_cols)

    if not tax_rows and amount_tax > 0:
        # Last resort fallback
        _add_total_row_in_table(prod_tbl, 'Tax', currency_symbol,
                                f' {amount_tax:,.2f}', bold=True, col_dxa=col_dxa,
                                show_amount=True, num_cols=num_cols)

    _add_total_row_in_table(prod_tbl, 'Grand Total', currency_symbol,
                            f' {amount_total:,.2f}', bold=True, col_dxa=col_dxa,
                            show_amount=True, num_cols=num_cols)

    doc.add_paragraph()

    if show_amount:
        currency_name = order.currency_id.name if order.currency_id else 'INR'
        word_label = 'Rupees' if currency_name == 'INR' else currency_name
        words_p = doc.add_paragraph()
        _ar(words_p, 'Total amount in word: ', bold=True, size=11)
        _ar(words_p, _amount_in_words(amount_total, word_label), size=11)
        doc.add_paragraph()

    tc_p = doc.add_paragraph()
    _ar(tc_p, 'TERMS AND CONDITIONS', bold=True, size=12)
    if order.note:
        for i, t in enumerate(_parse_html_to_lines(order.note), 1):
            tp = doc.add_paragraph()
            _ar(tp, t, size=11)

    doc.add_paragraph()
    _add_invoice_signature(doc, order)


def generate_proforma_docx(order, show_amount=True) -> bytes:
    doc = _build_doc_with_margins(order.company_id)
    _write_proforma_to_doc(doc, order, show_amount=show_amount)
    return _doc_to_bytes(doc)


def generate_proforma_multi_docx(orders, show_amount=True) -> bytes:
    doc = _build_doc_with_margins(orders[0].company_id if orders else None)
    for idx, order in enumerate(orders):
        _write_proforma_to_doc(doc, order, add_page_break_before=(idx > 0), show_amount=show_amount)
    return _doc_to_bytes(doc)


# ══════════════════════════════════════════════════════════════════════════════
# PDF CONVERSION
# ══════════════════════════════════════════════════════════════════════════════

def _docx_to_pdf(docx_bytes: bytes) -> bytes:
    import tempfile

    try:
        from docx2pdf import convert
        with tempfile.TemporaryDirectory() as tmpdir:
            docx_path = os.path.join(tmpdir, 'document.docx')
            pdf_path  = os.path.join(tmpdir, 'document.pdf')
            with open(docx_path, 'wb') as f:
                f.write(docx_bytes)
            convert(docx_path, pdf_path)
            if os.path.exists(pdf_path) and os.path.getsize(pdf_path) > 0:
                with open(pdf_path, 'rb') as f:
                    return f.read()
    except Exception:
        pass

    try:
        import weasyprint
        from docx import Document

        try:
            doc = Document(io.BytesIO(docx_bytes))
            html_parts = [
                '<!DOCTYPE html><html><head><meta charset="UTF-8"><style>',
                'body{font-family:Arial,sans-serif;margin:2cm;line-height:1.4;font-size:11pt;}',
                'table{width:100%;border-collapse:collapse;margin:15px 0;}',
                'th,td{border:1px solid #000;padding:8px;text-align:left;}',
                'th{background-color:#f2f2f2;font-weight:bold;}',
                '</style></head><body>',
            ]
            for paragraph in doc.paragraphs:
                if paragraph.text.strip():
                    html_parts.append(f'<p>{paragraph.text}</p>')
            for table in doc.tables:
                html_parts.append('<table>')
                for row in table.rows:
                    html_parts.append('<tr>')
                    for cell in row.cells:
                        html_parts.append(f'<td>{cell.text}</td>')
                    html_parts.append('</tr>')
                html_parts.append('</table>')
            html_parts.append('</body></html>')
            html_content = '\n'.join(html_parts)
        except Exception:
            html_content = '<html><body><p>Document generated. Download DOCX for full formatting.</p></body></html>'

        pdf_bytes = weasyprint.HTML(string=html_content).write_pdf()
        if pdf_bytes:
            return pdf_bytes
    except Exception as e:
        raise Exception(f'PDF conversion error: {str(e)}')


# ── Response helpers ───────────────────────────────────────────────────────────

def _docx_response(content: bytes, filename: str):
    return request.make_response(
        content,
        headers=[
            ('Content-Type',
             'application/vnd.openxmlformats-officedocument.wordprocessingml.document'),
            ('Content-Disposition', content_disposition(filename)),
            ('Content-Length', len(content)),
        ]
    )


def _pdf_response(docx_bytes: bytes, filename: str):
    try:
        pdf = _docx_to_pdf(docx_bytes)
        return request.make_response(
            pdf,
            headers=[
                ('Content-Type', 'application/pdf'),
                ('Content-Disposition', content_disposition(filename)),
                ('Content-Length', len(pdf)),
            ]
        )
    except Exception as e:
        return request.make_response(
            docx_bytes,
            headers=[
                ('Content-Type',
                 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'),
                ('Content-Disposition',
                 content_disposition(filename.replace('.pdf', '.docx'))),
                ('Content-Length', len(docx_bytes)),
                ('X-PDF-Conversion-Error', str(e)),
            ]
        )


def _make_docx_response(order, show_amount):
    content = generate_quotation_docx(order, show_amount=show_amount)
    filename = f'Quotation_{order.name.replace("/", "_")}.docx'
    return _docx_response(content, filename)


def _make_multi_docx_response(orders, show_amount):
    content = generate_quotation_multi_docx(orders, show_amount=show_amount)
    return _docx_response(content, 'Quotations_Combined.docx')


def _make_invoice_docx_response(invoice, show_amount=True):
    content = generate_invoice_docx(invoice, show_amount=show_amount)
    filename = f'Invoice_{(invoice.name or "draft").replace("/", "_")}.docx'
    return _docx_response(content, filename)


def _make_invoice_multi_docx_response(invoices, show_amount=True):
    content = generate_invoice_multi_docx(invoices, show_amount=show_amount)
    return _docx_response(content, 'Invoices_Combined.docx')


def _make_proforma_docx_response(order, show_amount=True):
    content = generate_proforma_docx(order, show_amount=show_amount)
    filename = f'ProForma_{(order.name or "draft").replace("/", "_")}.docx'
    return _docx_response(content, filename)


def _make_proforma_multi_docx_response(orders, show_amount=True):
    content = generate_proforma_multi_docx(orders, show_amount=show_amount)
    return _docx_response(content, 'ProFormaInvoices_Combined.docx')


# ══════════════════════════════════════════════════════════════════════════════
# CONTROLLERS
# ══════════════════════════════════════════════════════════════════════════════

class SaleWordReportController(http.Controller):

    def _err(self):
        return request.make_response(
            '<h3>Error: python-docx not available.</h3>',
            headers=[('Content-Type', 'text/html')]
        )

    def _tb(self):
        import traceback
        return request.make_response(
            f'<pre>{traceback.format_exc()}</pre>',
            headers=[('Content-Type', 'text/html')]
        )

    # ── Quotation – report menu (DOCX) ─────────────────────────────────────

    @http.route([
        '/report/pdf/sale_word_report.sale_order_word/<string:docids>',
        '/report/html/sale_word_report.sale_order_word/<string:docids>',
    ], type='http', auth='user')
    def report_sale_order_word(self, docids, **kw):
        if not DOCX_AVAILABLE: return self._err()
        try:
            ids = [int(i) for i in docids.split(',') if i.strip().isdigit()]
            if not ids: return request.not_found()
            orders = request.env['sale.order'].browse(ids)
            orders.check_access_rights('read'); orders.check_access_rule('read')
            return (_make_docx_response(orders[0], False)
                    if len(ids) == 1 else _make_multi_docx_response(orders, False))
        except Exception:
            return self._tb()

    @http.route([
        '/report/pdf/sale_word_report.sale_order_word_with_amount/<string:docids>',
        '/report/html/sale_word_report.sale_order_word_with_amount/<string:docids>',
    ], type='http', auth='user')
    def report_sale_order_word_with_amount(self, docids, **kw):
        if not DOCX_AVAILABLE: return self._err()
        try:
            ids = [int(i) for i in docids.split(',') if i.strip().isdigit()]
            if not ids: return request.not_found()
            orders = request.env['sale.order'].browse(ids)
            orders.check_access_rights('read'); orders.check_access_rule('read')
            return (_make_docx_response(orders[0], True)
                    if len(ids) == 1 else _make_multi_docx_response(orders, True))
        except Exception:
            return self._tb()

    # ── Quotation – direct download (DOCX) ───────────────────────────────

    @http.route('/sale/download_word/<int:order_id>', type='http', auth='user')
    def download_quotation_word(self, order_id, **kw):
        if not DOCX_AVAILABLE: return self._err()
        order = request.env['sale.order'].browse(order_id)
        if not order.exists(): return request.not_found()
        order.check_access_rights('read'); order.check_access_rule('read')
        try:
            return _make_docx_response(order, show_amount=False)
        except Exception:
            return self._tb()

    @http.route('/sale/download_word_with_amount/<int:order_id>', type='http', auth='user')
    def download_quotation_word_with_amount(self, order_id, **kw):
        if not DOCX_AVAILABLE: return self._err()
        order = request.env['sale.order'].browse(order_id)
        if not order.exists(): return request.not_found()
        order.check_access_rights('read'); order.check_access_rule('read')
        try:
            return _make_docx_response(order, show_amount=True)
        except Exception:
            return self._tb()

    @http.route('/sale/download_word_multi', type='http', auth='user')
    def download_quotation_word_multi(self, ids='', show_amount='0', **kw):
        if not DOCX_AVAILABLE: return self._err()
        try:
            id_list = [int(i) for i in ids.split(',') if i.strip().isdigit()]
            if not id_list: return request.not_found()
            orders = request.env['sale.order'].browse(id_list)
            orders.check_access_rights('read'); orders.check_access_rule('read')
            with_amt = str(show_amount).strip() in ('1', 'true', 'True')
            return (_make_docx_response(orders[0], with_amt)
                    if len(id_list) == 1 else _make_multi_docx_response(orders, with_amt))
        except Exception:
            return self._tb()

    # ── Quotation – PDF download ────────────────────────────────────────────

    @http.route('/sale/download_pdf/<int:order_id>', type='http', auth='user')
    def download_quotation_pdf(self, order_id, **kw):
        if not DOCX_AVAILABLE: return self._err()
        order = request.env['sale.order'].browse(order_id)
        if not order.exists(): return request.not_found()
        order.check_access_rights('read'); order.check_access_rule('read')
        try:
            docx_bytes = generate_quotation_docx(order, show_amount=False)
            return _pdf_response(docx_bytes, f'Quotation_{order.name.replace("/", "_")}.pdf')
        except Exception:
            return self._tb()

    @http.route('/sale/download_pdf_with_amount/<int:order_id>', type='http', auth='user')
    def download_quotation_pdf_with_amount(self, order_id, **kw):
        if not DOCX_AVAILABLE: return self._err()
        order = request.env['sale.order'].browse(order_id)
        if not order.exists(): return request.not_found()
        order.check_access_rights('read'); order.check_access_rule('read')
        try:
            docx_bytes = generate_quotation_docx(order, show_amount=True)
            return _pdf_response(docx_bytes,
                                 f'Quotation_{order.name.replace("/", "_")}_with_amount.pdf')
        except Exception:
            return self._tb()

    # ── Invoice – report menu ───────────────────────────────────────────────

    @http.route([
        '/report/pdf/sale_word_report.account_move_word/<string:docids>',
        '/report/html/sale_word_report.account_move_word/<string:docids>',
    ], type='http', auth='user')
    def report_account_move_word(self, docids, **kw):
        if not DOCX_AVAILABLE: return self._err()
        try:
            ids = [int(i) for i in docids.split(',') if i.strip().isdigit()]
            if not ids: return request.not_found()
            invoices = request.env['account.move'].browse(ids)
            invoices.check_access_rights('read'); invoices.check_access_rule('read')
            return (_make_invoice_docx_response(invoices[0])
                    if len(ids) == 1 else _make_invoice_multi_docx_response(invoices))
        except Exception:
            return self._tb()

    # ── Invoice – direct download ──────────────────────────────────────────

    @http.route('/account/download_word/<int:invoice_id>', type='http', auth='user')
    def download_invoice_word(self, invoice_id, **kw):
        if not DOCX_AVAILABLE: return self._err()
        invoice = request.env['account.move'].browse(invoice_id)
        if not invoice.exists(): return request.not_found()
        invoice.check_access_rights('read'); invoice.check_access_rule('read')
        try:
            return _make_invoice_docx_response(invoice, show_amount=True)
        except Exception:
            return self._tb()

    @http.route('/account/download_word_without_amount/<int:invoice_id>', type='http', auth='user')
    def download_invoice_word_without_amount(self, invoice_id, **kw):
        if not DOCX_AVAILABLE: return self._err()
        invoice = request.env['account.move'].browse(invoice_id)
        if not invoice.exists(): return request.not_found()
        invoice.check_access_rights('read'); invoice.check_access_rule('read')
        try:
            return _make_invoice_docx_response(invoice, show_amount=False)
        except Exception:
            return self._tb()

    @http.route('/account/download_pdf/<int:invoice_id>', type='http', auth='user')
    def download_invoice_pdf(self, invoice_id, **kw):
        if not DOCX_AVAILABLE: return self._err()
        invoice = request.env['account.move'].browse(invoice_id)
        if not invoice.exists(): return request.not_found()
        invoice.check_access_rights('read'); invoice.check_access_rule('read')
        try:
            docx_bytes = generate_invoice_docx(invoice, show_amount=True)
            return _pdf_response(docx_bytes,
                                 f'Invoice_{(invoice.name or "draft").replace("/", "_")}.pdf')
        except Exception:
            return self._tb()

    @http.route('/account/download_pdf_without_amount/<int:invoice_id>', type='http', auth='user')
    def download_invoice_pdf_without_amount(self, invoice_id, **kw):
        if not DOCX_AVAILABLE: return self._err()
        invoice = request.env['account.move'].browse(invoice_id)
        if not invoice.exists(): return request.not_found()
        invoice.check_access_rights('read'); invoice.check_access_rule('read')
        try:
            docx_bytes = generate_invoice_docx(invoice, show_amount=False)
            return _pdf_response(docx_bytes,
                                 f'Invoice_{(invoice.name or "draft").replace("/", "_")}_no_amount.pdf')
        except Exception:
            return self._tb()

    @http.route('/account/download_word_multi', type='http', auth='user')
    def download_invoice_word_multi(self, ids='', show_amount='1', **kw):
        if not DOCX_AVAILABLE: return self._err()
        try:
            id_list = [int(i) for i in ids.split(',') if i.strip().isdigit()]
            if not id_list: return request.not_found()
            invoices = request.env['account.move'].browse(id_list)
            invoices.check_access_rights('read'); invoices.check_access_rule('read')
            with_amt = str(show_amount).strip() not in ('0', 'false', 'False')
            return (_make_invoice_docx_response(invoices[0], show_amount=with_amt)
                    if len(id_list) == 1
                    else _make_invoice_multi_docx_response(invoices, show_amount=with_amt))
        except Exception:
            return self._tb()

    # ── Pro-Forma – report menu ─────────────────────────────────────────────

    @http.route([
        '/report/pdf/sale_word_report.sale_order_proforma_word/<string:docids>',
        '/report/html/sale_word_report.sale_order_proforma_word/<string:docids>',
    ], type='http', auth='user')
    def report_sale_order_proforma_word(self, docids, **kw):
        if not DOCX_AVAILABLE: return self._err()
        try:
            ids = [int(i) for i in docids.split(',') if i.strip().isdigit()]
            if not ids: return request.not_found()
            orders = request.env['sale.order'].browse(ids)
            orders.check_access_rights('read'); orders.check_access_rule('read')
            return (_make_proforma_docx_response(orders[0])
                    if len(ids) == 1 else _make_proforma_multi_docx_response(orders))
        except Exception:
            return self._tb()

    # ── Pro-Forma – direct download ─────────────────────────────────────────

    @http.route('/sale/download_proforma_word/<int:order_id>', type='http', auth='user')
    def download_proforma_word(self, order_id, **kw):
        if not DOCX_AVAILABLE: return self._err()
        order = request.env['sale.order'].browse(order_id)
        if not order.exists(): return request.not_found()
        order.check_access_rights('read'); order.check_access_rule('read')
        try:
            return _make_proforma_docx_response(order, show_amount=True)
        except Exception:
            return self._tb()

    @http.route('/sale/download_proforma_word_without_amount/<int:order_id>', type='http', auth='user')
    def download_proforma_word_without_amount(self, order_id, **kw):
        if not DOCX_AVAILABLE: return self._err()
        order = request.env['sale.order'].browse(order_id)
        if not order.exists(): return request.not_found()
        order.check_access_rights('read'); order.check_access_rule('read')
        try:
            return _make_proforma_docx_response(order, show_amount=False)
        except Exception:
            return self._tb()

    @http.route('/sale/download_proforma_pdf/<int:order_id>', type='http', auth='user')
    def download_proforma_pdf(self, order_id, **kw):
        if not DOCX_AVAILABLE: return self._err()
        order = request.env['sale.order'].browse(order_id)
        if not order.exists(): return request.not_found()
        order.check_access_rights('read'); order.check_access_rule('read')
        try:
            docx_bytes = generate_proforma_docx(order, show_amount=True)
            return _pdf_response(docx_bytes,
                                 f'ProForma_{(order.name or "draft").replace("/", "_")}.pdf')
        except Exception:
            return self._tb()

    @http.route('/sale/download_proforma_pdf_without_amount/<int:order_id>', type='http', auth='user')
    def download_proforma_pdf_without_amount(self, order_id, **kw):
        if not DOCX_AVAILABLE: return self._err()
        order = request.env['sale.order'].browse(order_id)
        if not order.exists(): return request.not_found()
        order.check_access_rights('read'); order.check_access_rule('read')
        try:
            docx_bytes = generate_proforma_docx(order, show_amount=False)
            return _pdf_response(docx_bytes,
                                 f'ProForma_{(order.name or "draft").replace("/", "_")}_no_amount.pdf')
        except Exception:
            return self._tb()

    @http.route('/sale/download_proforma_word_multi', type='http', auth='user')
    def download_proforma_word_multi(self, ids='', show_amount='1', **kw):
        if not DOCX_AVAILABLE: return self._err()
        try:
            id_list = [int(i) for i in ids.split(',') if i.strip().isdigit()]
            if not id_list: return request.not_found()
            orders = request.env['sale.order'].browse(id_list)
            orders.check_access_rights('read'); orders.check_access_rule('read')
            with_amt = str(show_amount).strip() not in ('0', 'false', 'False')
            return (_make_proforma_docx_response(orders[0], show_amount=with_amt)
                    if len(id_list) == 1
                    else _make_proforma_multi_docx_response(orders, show_amount=with_amt))
        except Exception:
            return self._tb()

    # ── Quotation PDF – report menu ─────────────────────────────────────────

    @http.route([
        '/report/pdf/sale_word_report.sale_order_pdf/<string:docids>',
        '/report/html/sale_word_report.sale_order_pdf/<string:docids>',
    ], type='http', auth='user')
    def report_sale_order_pdf(self, docids, **kw):
        if not DOCX_AVAILABLE: return self._err()
        try:
            ids = [int(i) for i in docids.split(',') if i.strip().isdigit()]
            if not ids: return request.not_found()
            orders = request.env['sale.order'].browse(ids)
            orders.check_access_rights('read'); orders.check_access_rule('read')
            docx_bytes = generate_quotation_multi_docx(orders, show_amount=False)
            return _pdf_response(docx_bytes, 'Quotation_no_amount.pdf')
        except Exception:
            return self._tb()

    @http.route([
        '/report/pdf/sale_word_report.sale_order_pdf_with_amount/<string:docids>',
        '/report/html/sale_word_report.sale_order_pdf_with_amount/<string:docids>',
    ], type='http', auth='user')
    def report_sale_order_pdf_with_amount(self, docids, **kw):
        if not DOCX_AVAILABLE: return self._err()
        try:
            ids = [int(i) for i in docids.split(',') if i.strip().isdigit()]
            if not ids: return request.not_found()
            orders = request.env['sale.order'].browse(ids)
            orders.check_access_rights('read'); orders.check_access_rule('read')
            docx_bytes = generate_quotation_multi_docx(orders, show_amount=True)
            return _pdf_response(docx_bytes, 'Quotation_with_amount.pdf')
        except Exception:
            return self._tb()

    # ── Pro-Forma PDF + Word no-amount – report menu ──────────────────────

    @http.route([
        '/report/pdf/sale_word_report.sale_order_proforma_word_no_amount/<string:docids>',
        '/report/html/sale_word_report.sale_order_proforma_word_no_amount/<string:docids>',
    ], type='http', auth='user')
    def report_sale_order_proforma_word_no_amount(self, docids, **kw):
        if not DOCX_AVAILABLE: return self._err()
        try:
            ids = [int(i) for i in docids.split(',') if i.strip().isdigit()]
            if not ids: return request.not_found()
            orders = request.env['sale.order'].browse(ids)
            orders.check_access_rights('read'); orders.check_access_rule('read')
            return (_make_proforma_docx_response(orders[0], show_amount=False)
                    if len(ids) == 1
                    else _make_proforma_multi_docx_response(orders, show_amount=False))
        except Exception:
            return self._tb()

    @http.route([
        '/report/pdf/sale_word_report.sale_order_proforma_pdf/<string:docids>',
        '/report/html/sale_word_report.sale_order_proforma_pdf/<string:docids>',
    ], type='http', auth='user')
    def report_sale_order_proforma_pdf(self, docids, **kw):
        if not DOCX_AVAILABLE: return self._err()
        try:
            ids = [int(i) for i in docids.split(',') if i.strip().isdigit()]
            if not ids: return request.not_found()
            orders = request.env['sale.order'].browse(ids)
            orders.check_access_rights('read'); orders.check_access_rule('read')
            docx_bytes = generate_proforma_multi_docx(orders, show_amount=True)
            return _pdf_response(docx_bytes, 'ProForma_with_amount.pdf')
        except Exception:
            return self._tb()

    @http.route([
        '/report/pdf/sale_word_report.sale_order_proforma_pdf_no_amount/<string:docids>',
        '/report/html/sale_word_report.sale_order_proforma_pdf_no_amount/<string:docids>',
    ], type='http', auth='user')
    def report_sale_order_proforma_pdf_no_amount(self, docids, **kw):
        if not DOCX_AVAILABLE: return self._err()
        try:
            ids = [int(i) for i in docids.split(',') if i.strip().isdigit()]
            if not ids: return request.not_found()
            orders = request.env['sale.order'].browse(ids)
            orders.check_access_rights('read'); orders.check_access_rule('read')
            docx_bytes = generate_proforma_multi_docx(orders, show_amount=False)
            return _pdf_response(docx_bytes, 'ProForma_no_amount.pdf')
        except Exception:
            return self._tb()

    # ── Invoice Word/PDF with and without amount – report menu ─────────────

    @http.route([
        '/report/pdf/sale_word_report.account_move_word_no_amount/<string:docids>',
        '/report/html/sale_word_report.account_move_word_no_amount/<string:docids>',
    ], type='http', auth='user')
    def report_account_move_word_no_amount(self, docids, **kw):
        if not DOCX_AVAILABLE: return self._err()
        try:
            ids = [int(i) for i in docids.split(',') if i.strip().isdigit()]
            if not ids: return request.not_found()
            invoices = request.env['account.move'].browse(ids)
            invoices.check_access_rights('read'); invoices.check_access_rule('read')
            return (_make_invoice_docx_response(invoices[0], show_amount=False)
                    if len(ids) == 1
                    else _make_invoice_multi_docx_response(invoices, show_amount=False))
        except Exception:
            return self._tb()

    @http.route([
        '/report/pdf/sale_word_report.account_move_pdf/<string:docids>',
        '/report/html/sale_word_report.account_move_pdf/<string:docids>',
    ], type='http', auth='user')
    def report_account_move_pdf(self, docids, **kw):
        if not DOCX_AVAILABLE: return self._err()
        try:
            ids = [int(i) for i in docids.split(',') if i.strip().isdigit()]
            if not ids: return request.not_found()
            invoices = request.env['account.move'].browse(ids)
            invoices.check_access_rights('read'); invoices.check_access_rule('read')
            docx_bytes = generate_invoice_multi_docx(invoices, show_amount=True)
            return _pdf_response(docx_bytes, 'Invoice_with_amount.pdf')
        except Exception:
            return self._tb()

    @http.route([
        '/report/pdf/sale_word_report.account_move_pdf_no_amount/<string:docids>',
        '/report/html/sale_word_report.account_move_pdf_no_amount/<string:docids>',
    ], type='http', auth='user')
    def report_account_move_pdf_no_amount(self, docids, **kw):
        if not DOCX_AVAILABLE: return self._err()
        try:
            ids = [int(i) for i in docids.split(',') if i.strip().isdigit()]
            if not ids: return request.not_found()
            invoices = request.env['account.move'].browse(ids)
            invoices.check_access_rights('read'); invoices.check_access_rule('read')
            docx_bytes = generate_invoice_multi_docx(invoices, show_amount=False)
            return _pdf_response(docx_bytes, 'Invoice_no_amount.pdf')
        except Exception:
            return self._tb()