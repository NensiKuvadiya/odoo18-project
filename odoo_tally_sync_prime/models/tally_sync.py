# -*- coding: utf-8 -*-
import requests
import re
import xml.etree.ElementTree as ET
from datetime import datetime, date
from odoo import models, fields, api
import logging

_logger = logging.getLogger(__name__)


class TallySync(models.Model):
    _name = 'tally.sync'
    _description = 'Tally Sync Log'
    _order = 'create_date desc'

    name = fields.Char(string='Sync Reference', required=True, default='Sync Log')
    sync_type = fields.Selection([
        ('odoo_to_tally', 'Odoo → Tally'),
        ('tally_to_odoo', 'Tally → Odoo'),
    ], string='Sync Direction')
    data_type = fields.Selection([
        ('customer', 'Customers/Ledgers'),
        ('invoice', 'Invoices/Vouchers'),
        ('product', 'Products/Stock'),
        ('all', 'All'),
    ], string='Data Type')
    status = fields.Selection([
        ('draft', 'Draft'),
        ('running', 'Running'),
        ('success', 'Success'),
        ('failed', 'Failed'),
    ], default='draft')
    log = fields.Text(string='Sync Log')
    record_count = fields.Integer(string='Records Synced')
    error_count = fields.Integer(string='Errors')

    # ─── HELPERS ────────────────────────────────────────────────────

    def _x(self, text):
        """Escape XML special characters."""
        if not text:
            return ''
        return (str(text)
                .replace('&', '&amp;')
                .replace('<', '&lt;')
                .replace('>', '&gt;')
                .replace('"', '&quot;'))

    def _clean_xml(self, text):
        """Remove invalid XML characters from Tally response."""
        text = re.sub(r'&#x[0-9a-fA-F]+;', '', text)
        text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', text)
        return text

    def _wrap_masters_xml(self, sv_company, messages_xml):
        """Tally Prime Masters import envelope — compact, no whitespace."""
        return (
            '<ENVELOPE>'
            '<HEADER>'
            '<TALLYREQUEST>Import</TALLYREQUEST>'
            '</HEADER>'
            '<BODY>'
            '<IMPORTDATA>'
            '<REQUESTDESC>'
            '<REPORTNAME>All Masters</REPORTNAME>'
            '<STATICVARIABLES>'
            f'<SVCURRENTCOMPANY>{sv_company}</SVCURRENTCOMPANY>'
            '</STATICVARIABLES>'
            '</REQUESTDESC>'
            '<REQUESTDATA>'
            f'{messages_xml}'
            '</REQUESTDATA>'
            '</IMPORTDATA>'
            '</BODY>'
            '</ENVELOPE>'
        )

    def _wrap_vouchers_xml(self, sv_company, messages_xml):
        """Tally Prime Vouchers import envelope — compact, no whitespace."""
        return (
            '<ENVELOPE>'
            '<HEADER>'
            '<TALLYREQUEST>Import</TALLYREQUEST>'
            '</HEADER>'
            '<BODY>'
            '<IMPORTDATA>'
            '<REQUESTDESC>'
            '<REPORTNAME>Vouchers</REPORTNAME>'
            '<STATICVARIABLES>'
            f'<SVCURRENTCOMPANY>{sv_company}</SVCURRENTCOMPANY>'
            '</STATICVARIABLES>'
            '</REQUESTDESC>'
            '<REQUESTDATA>'
            f'{messages_xml}'
            '</REQUESTDATA>'
            '</IMPORTDATA>'
            '</BODY>'
            '</ENVELOPE>'
        )

    def _post_to_tally(self, xml_data, config):
        """
        POST XML to Tally Prime Gateway.

        FIX: requests library by default sends Content-Type as
        'application/x-www-form-urlencoded' which TallyPrime rejects.
        We must explicitly pass Content-Type: text/xml.
        Send raw utf-8 bytes only.
        """
        try:
            url = config.get_tally_url()
            _logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
            _logger.info(f"[TALLY POST] URL: {url}")
            _logger.info(f"[TALLY POST] XML size: {len(xml_data)} bytes")
            _logger.info(f"[TALLY POST] XML preview:\n{xml_data[:3000]}")
            _logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

            response = requests.post(
                url,
                data=xml_data.encode('utf-8'),
                headers={'Content-Type': 'text/xml'},
                timeout=30
            )
            _logger.info(f"[TALLY RESPONSE] HTTP Status: {response.status_code}")
            _logger.info(f"[TALLY RESPONSE] Body: {response.text[:2000]}")
            return response

        except requests.exceptions.ConnectionError as e:
            _logger.error(f"[TALLY ERROR] Connection failed: {str(e)}")
            raise Exception(f"Tally connection failed: {str(e)}")
        except requests.exceptions.Timeout:
            _logger.error("[TALLY ERROR] Request timeout")
            raise Exception("Tally timeout - Gateway did not respond in time")
        except Exception as e:
            _logger.error(f"[TALLY ERROR] Unexpected error: {str(e)}")
            raise

    def _parse_response(self, response, record_count, data_type):
        """Parse Tally Prime response and return result dict."""
        _logger.info(f"[PARSE] Parsing Tally response for: {data_type}")
        if response.status_code != 200:
            return {'status': 'failed', 'message': f'HTTP Error {response.status_code}', 'count': 0}
        try:
            cleaned = self._clean_xml(response.text)
            _logger.info(f"[PARSE] Cleaned response: {cleaned[:1000]}")

            if 'Unknown Request' in cleaned or 'unknown request' in cleaned.lower():
                _logger.error("[PARSE] Tally returned 'Unknown Request'")
                return {
                    'status': 'failed',
                    'message': 'Tally returned Unknown Request. Check: Gateway enabled, company open.',
                    'count': 0
                }

            root = ET.fromstring(cleaned)

            status_val = (
                root.findtext('HEADER/STATUS') or
                root.findtext('.//STATUS') or '1'
            ).strip()

            if status_val == '0':
                lineerr = (root.findtext('.//LINEERROR') or '').strip()
                errmsg  = (root.findtext('.//ERRORMSG') or '').strip()
                detail  = lineerr or errmsg or 'No detail provided by Tally'
                _logger.error(f"[PARSE] Tally STATUS=0 — Detail: {detail}")
                return {'status': 'failed', 'message': f'Tally rejected (STATUS=0): {detail}', 'count': 0}

            created = int((root.findtext('.//CREATED') or '0').strip())
            altered = int((root.findtext('.//ALTERED') or '0').strip())
            errors  = int((root.findtext('.//ERRORS')  or '0').strip())
            lineerr = (root.findtext('.//LINEERROR') or '').strip()

            _logger.info(f"[PARSE] Result → Created: {created}, Altered: {altered}, Errors: {errors}")

            if created > 0 or altered > 0:
                return {
                    'status': 'success',
                    'message': f'{data_type}: {created} created, {altered} updated in Tally Prime.',
                    'count': created + altered
                }
            elif lineerr:
                return {'status': 'failed', 'message': f'Tally Error: {lineerr}', 'count': 0}
            else:
                return {'status': 'failed', 'message': f'0 records processed. Errors: {errors}', 'count': 0}

        except ET.ParseError as e:
            return {'status': 'partial', 'message': f'XML Parse error: {str(e)}', 'count': 0}
        except Exception as e:
            return {'status': 'partial', 'message': f'Parse error: {str(e)}', 'count': 0}

    # ═══════════════════════════════════════════════════════════════
    # CUSTOMERS → TALLY LEDGERS
    # ═══════════════════════════════════════════════════════════════

    def _build_customer_xml(self, partners, company_name):
        """Build Ledger XML for Customers/Vendors — Tally Prime compact format."""
        _logger.info(f"[CUSTOMER XML] Building XML for {len(partners)} partners")
        sv_company = self._x(company_name) if company_name else ''
        ledger_msgs = []

        for p in partners:
            group    = ('Sundry Creditors'
                        if p.supplier_rank > 0 and p.customer_rank == 0
                        else 'Sundry Debtors')
            name     = self._x(p.name)
            gstin    = self._x(p.vat or '')
            state    = self._x(p.state_id.name if p.state_id else '')
            phone    = self._x(p.phone or p.mobile or '')
            email    = self._x(p.email or '')
            street   = self._x(p.street or '')
            city     = self._x(p.city or '')
            gst_type = 'Regular' if p.vat else 'Unregistered'

            _logger.info(
                f"[CUSTOMER XML] Partner: '{p.name}' → Group: '{group}' "
                f"| GSTIN: '{p.vat or '-'}' | State: '{state or '-'}'"
            )

            extra = ''
            if gstin:  extra += f'<PARTYGSTIN>{gstin}</PARTYGSTIN>'
            if state:  extra += f'<STATENAME>{state}</STATENAME>'
            if phone:  extra += f'<LEDGERPHONE>{phone}</LEDGERPHONE>'
            if email:  extra += f'<EMAIL>{email}</EMAIL>'
            if street or city:
                extra += f'<LEDMAILINGNAME>{name}</LEDMAILINGNAME>'
                if street:
                    extra += f'<ADDRESS.LIST TYPE="String"><ADDRESS>{street}</ADDRESS></ADDRESS.LIST>'
                if city:
                    extra += f'<ADDRESS.LIST TYPE="String"><ADDRESS>{city}</ADDRESS></ADDRESS.LIST>'

            # NOTE: <NAME> tag inside LEDGER body (not the attribute)
            ledger_msgs.append(
                f'<TALLYMESSAGE xmlns:UDF="TallyUDF">'
                f'<LEDGER NAME="{name}" ACTION="Create">'
                f'<NAME>{name}</NAME>'
                f'<PARENT>{group}</PARENT>'
                f'<GSTREGISTRATIONTYPE>{gst_type}</GSTREGISTRATIONTYPE>'
                f'{extra}'
                f'</LEDGER>'
                f'</TALLYMESSAGE>'
            )

        messages_xml = ''.join(ledger_msgs)
        xml = self._wrap_masters_xml(sv_company, messages_xml)
        _logger.info(f"[CUSTOMER XML] XML ready, {len(ledger_msgs)} ledger messages")
        return xml

    def push_customers_to_tally(self, partner_ids=None):
        """Push Odoo Customers/Vendors → Tally Prime Ledgers."""
        _logger.info("[PUSH CUSTOMERS] Starting customer push...")
        config = self.env['tally.config'].get_active_config()
        domain = [('active', '=', True)]
        if partner_ids:
            domain.append(('id', 'in', partner_ids))
        else:
            domain += ['|', ('customer_rank', '>', 0), ('supplier_rank', '>', 0)]
        partners = self.env['res.partner'].search(domain)
        _logger.info(f"[PUSH CUSTOMERS] Found {len(partners)} partners to push")
        if not partners:
            return {'status': 'warning', 'message': 'No customers or vendors found.'}
        xml = self._build_customer_xml(partners, config.tally_company)
        result = self._parse_response(self._post_to_tally(xml, config), len(partners), 'Customers')
        _logger.info(f"[PUSH CUSTOMERS] Result: {result}")
        return result

    # ═══════════════════════════════════════════════════════════════
    # PRODUCTS + TAX LEDGERS → TALLY PRIME
    # ═══════════════════════════════════════════════════════════════

    def _build_product_ledger_xml(self, invoices, company_name):
        """Build XML for product and tax ledgers found in invoices."""
        sv_company = self._x(company_name) if company_name else ''
        products_seen = {}
        taxes_seen    = {}

        for inv in invoices:
            is_sales = inv.move_type in ('out_invoice', 'out_refund')
            for line in inv.invoice_line_ids:
                if line.product_id:
                    pname = line.product_id.name
                    if pname not in products_seen:
                        products_seen[pname] = 'Sales Accounts' if is_sales else 'Purchase Accounts'
            for tl in inv.line_ids:
                if tl.tax_line_id:
                    tname = tl.name or tl.tax_line_id.name
                    if tname and tname not in taxes_seen:
                        taxes_seen[tname] = 'Duties & Taxes'

        msgs = []
        for pname, group in products_seen.items():
            name = self._x(pname)
            msgs.append(
                f'<TALLYMESSAGE xmlns:UDF="TallyUDF">'
                f'<LEDGER NAME="{name}" ACTION="Create">'
                f'<NAME>{name}</NAME>'
                f'<PARENT>{group}</PARENT>'
                f'</LEDGER>'
                f'</TALLYMESSAGE>'
            )
        for tname, group in taxes_seen.items():
            name = self._x(tname)
            msgs.append(
                f'<TALLYMESSAGE xmlns:UDF="TallyUDF">'
                f'<LEDGER NAME="{name}" ACTION="Create">'
                f'<NAME>{name}</NAME>'
                f'<PARENT>{group}</PARENT>'
                f'<TAXTYPE>GST</TAXTYPE>'
                f'</LEDGER>'
                f'</TALLYMESSAGE>'
            )
        if not msgs:
            return None

        return self._wrap_masters_xml(sv_company, ''.join(msgs))

    def push_product_ledgers_to_tally(self, invoices, config):
        """Auto-create product and tax ledgers in Tally Prime."""
        xml = self._build_product_ledger_xml(invoices, config.tally_company)
        if not xml:
            return
        resp = self._post_to_tally(xml, config)
        try:
            root    = ET.fromstring(self._clean_xml(resp.text))
            created = int((root.findtext('.//CREATED') or '0').strip())
            altered = int((root.findtext('.//ALTERED') or '0').strip())
            _logger.info(f"[PRODUCT PUSH] Created: {created}, Existing: {altered}")
        except Exception as e:
            _logger.warning(f"[PRODUCT PUSH] Response parse (non-fatal): {e}")

    # ═══════════════════════════════════════════════════════════════
    # INVOICES → TALLY PRIME VOUCHERS
    # ═══════════════════════════════════════════════════════════════

    def _build_invoice_xml(self, invoices, company_name):
        """Build Voucher XML for Tally Prime."""
        sv_company = self._x(company_name) if company_name else ''
        vtype_map  = {
            'out_invoice': 'Sales', 'in_invoice': 'Purchase',
            'out_refund': 'Credit Note', 'in_refund': 'Debit Note',
        }
        msgs = []
        for inv in invoices:
            vtype    = vtype_map.get(inv.move_type, 'Sales')
            tdate    = (inv.invoice_date or date.today()).strftime('%Y%m%d')
            party    = self._x(inv.partner_id.name)
            vnum     = self._x(inv.name or '')
            narr     = self._x(inv.ref or inv.name or '')
            is_sales = inv.move_type in ('out_invoice', 'out_refund')
            total    = inv.amount_total
            entries  = []

            party_deemed = 'Yes' if is_sales else 'No'
            party_amt    = -total if is_sales else total
            entries.append(
                f'<ALLLEDGERENTRIES.LIST>'
                f'<LEDGERNAME>{party}</LEDGERNAME>'
                f'<ISDEEMEDPOSITIVE>{party_deemed}</ISDEEMEDPOSITIVE>'
                f'<AMOUNT>{party_amt:.2f}</AMOUNT>'
                f'</ALLLEDGERENTRIES.LIST>'
            )

            for line in inv.invoice_line_ids:
                if not line.product_id and not line.name:
                    continue
                prod = self._x(line.product_id.name if line.product_id else ('Sales' if is_sales else 'Purchase'))
                line_deemed = 'No' if is_sales else 'Yes'
                line_amt    = line.price_subtotal if is_sales else -line.price_subtotal
                entries.append(
                    f'<ALLLEDGERENTRIES.LIST>'
                    f'<LEDGERNAME>{prod}</LEDGERNAME>'
                    f'<ISDEEMEDPOSITIVE>{line_deemed}</ISDEEMEDPOSITIVE>'
                    f'<AMOUNT>{line_amt:.2f}</AMOUNT>'
                    f'</ALLLEDGERENTRIES.LIST>'
                )

            seen = set()
            for tl in inv.line_ids:
                if tl.tax_line_id and tl.tax_line_id.id not in seen:
                    seen.add(tl.tax_line_id.id)
                    tname    = self._x(tl.name or tl.tax_line_id.name)
                    tamt_abs = abs(tl.balance)
                    tax_deemed = 'No' if is_sales else 'Yes'
                    tax_amt    = tamt_abs if is_sales else -tamt_abs
                    entries.append(
                        f'<ALLLEDGERENTRIES.LIST>'
                        f'<LEDGERNAME>{tname}</LEDGERNAME>'
                        f'<ISDEEMEDPOSITIVE>{tax_deemed}</ISDEEMEDPOSITIVE>'
                        f'<AMOUNT>{tax_amt:.2f}</AMOUNT>'
                        f'</ALLLEDGERENTRIES.LIST>'
                    )

            msgs.append(
                f'<TALLYMESSAGE xmlns:UDF="TallyUDF">'
                f'<VOUCHER ACTION="Create" VCHTYPE="{vtype}">'
                f'<DATE>{tdate}</DATE>'
                f'<VOUCHERTYPENAME>{vtype}</VOUCHERTYPENAME>'
                f'<VOUCHERNUMBER>{vnum}</VOUCHERNUMBER>'
                f'<PARTYLEDGERNAME>{party}</PARTYLEDGERNAME>'
                f'<NARRATION>{narr}</NARRATION>'
                f'<ISINVOICE>Yes</ISINVOICE>'
                f'{"".join(entries)}'
                f'</VOUCHER>'
                f'</TALLYMESSAGE>'
            )

        return self._wrap_vouchers_xml(sv_company, ''.join(msgs))

    def push_invoices_to_tally(self, invoice_ids=None, date_from=None, date_to=None):
        """Push Odoo Invoices → Tally Prime Vouchers."""
        _logger.info("[PUSH INVOICES] Starting invoice push to Tally Prime")
        config = self.env['tally.config'].get_active_config()
        domain = [
            ('state', '=', 'posted'),
            ('move_type', 'in', ['out_invoice', 'in_invoice', 'out_refund', 'in_refund'])
        ]
        if invoice_ids:  domain.append(('id', 'in', invoice_ids))
        if date_from:    domain.append(('invoice_date', '>=', date_from))
        if date_to:      domain.append(('invoice_date', '<=', date_to))

        invoices = self.env['account.move'].search(domain)
        if not invoices:
            return {'status': 'warning', 'message': 'No posted invoices found.'}

        party_ids = invoices.mapped('partner_id').ids
        if party_ids:
            self.push_customers_to_tally(partner_ids=party_ids)
        self.push_product_ledgers_to_tally(invoices, config)

        xml    = self._build_invoice_xml(invoices, config.tally_company)
        result = self._parse_response(self._post_to_tally(xml, config), len(invoices), 'Invoices')
        _logger.info(f"[PUSH INVOICES] Final Result: {result}")
        return result

    # ═══════════════════════════════════════════════════════════════
    # TALLY PRIME → ODOO (PULL)
    # ═══════════════════════════════════════════════════════════════

    def _fetch_from_tally(self, xml_request, config):
        """Fetch data from Tally Prime."""
        try:
            response = requests.post(
                config.get_tally_url(),
                data=xml_request.encode('utf-8'),
                headers={'Content-Type': 'text/xml'},
                timeout=30,
            )
            return self._clean_xml(response.text)
        except Exception as e:
            raise Exception(f"Tally fetch error: {str(e)}")

    def pull_ledgers_from_tally(self):
        """Pull Tally Prime Ledgers → Odoo Contacts."""
        config = self.env['tally.config'].get_active_config()
        sv     = self._x(config.tally_company) if config.tally_company else ''
        xml    = (
            '<ENVELOPE><HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER>'
            '<BODY><EXPORTDATA><REQUESTDESC><REPORTNAME>List of Accounts</REPORTNAME>'
            '<STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>'
            f'<SVCURRENTCOMPANY>{sv}</SVCURRENTCOMPANY>'
            '</STATICVARIABLES></REQUESTDESC></EXPORTDATA></BODY></ENVELOPE>'
        )
        raw = self._fetch_from_tally(xml, config)
        try:
            root = ET.fromstring(raw)
        except ET.ParseError as e:
            raise Exception(f"XML parse error: {e}\n{raw[:300]}")

        skip = {'Cash','Sundry Debtors','Sundry Creditors','Sales','Purchase',
                'Capital Account','Opening Stock','Closing Stock',
                'Duties & Taxes','Indirect Expenses','Direct Expenses',
                'Indirect Income','Direct Income','Bank OCC A/c'}
        count, errors = 0, []
        for ledger in root.iter('LEDGER'):
            name = ''
            try:
                name = ledger.findtext('NAME', '').strip()
                if not name or name in skip:
                    continue
                parent = ledger.findtext('PARENT', '').strip()
                vals   = {'name': name}
                if ledger.findtext('LEDGERPHONE', '').strip(): vals['phone']  = ledger.findtext('LEDGERPHONE').strip()
                if ledger.findtext('EMAIL', '').strip():       vals['email']  = ledger.findtext('EMAIL').strip()
                if ledger.findtext('PARTYGSTIN', '').strip():  vals['vat']    = ledger.findtext('PARTYGSTIN').strip()
                sname = ledger.findtext('STATENAME', '').strip()
                if sname:
                    s = self.env['res.country.state'].search([('name', '=', sname)], limit=1)
                    if s: vals['state_id'] = s.id
                if 'Debtor' in parent:     vals['customer_rank'] = 1
                elif 'Creditor' in parent: vals['supplier_rank'] = 1
                partner = self.env['res.partner'].search([('name', '=', name)], limit=1)
                if partner: partner.write(vals)
                else: self.env['res.partner'].create(vals)
                count += 1
            except Exception as e:
                errors.append(f"{name}: {e}")
        return {'status': 'success' if not errors else 'partial', 'count': count,
                'message': f'{count} ledgers imported. {len(errors)} errors.'}

    def pull_sales_orders_from_tally(self, from_date=None, to_date=None):
        """Pull Sales Vouchers from Tally Prime → Odoo Sale Orders."""
        config = self.env['tally.config'].get_active_config()
        if not from_date: from_date = date(date.today().year, 4, 1)
        if not to_date:   to_date   = date.today()
        sv  = self._x(config.tally_company) if config.tally_company else ''
        xml = (
            '<ENVELOPE><HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER>'
            '<BODY><EXPORTDATA><REQUESTDESC><REPORTNAME>Day Book</REPORTNAME>'
            '<STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>'
            f'<SVFROMDATE>{from_date.strftime("%Y%m%d")}</SVFROMDATE>'
            f'<SVTODATE>{to_date.strftime("%Y%m%d")}</SVTODATE>'
            f'<SVCURRENTCOMPANY>{sv}</SVCURRENTCOMPANY>'
            '</STATICVARIABLES></REQUESTDESC></EXPORTDATA></BODY></ENVELOPE>'
        )
        raw = self._fetch_from_tally(xml, config)
        try:
            root = ET.fromstring(raw)
        except ET.ParseError as e:
            raise Exception(f"XML parse error: {e}")

        count, errors = 0, []
        for v in root.iter('VOUCHER'):
            vnum = ''
            try:
                vnum  = v.findtext('VOUCHERNUMBER', '').strip()
                vtype = v.findtext('VOUCHERTYPENAME', '').strip()
                party = v.findtext('PARTYLEDGERNAME', '').strip()
                narr  = v.findtext('NARRATION', '').strip()
                dstr  = v.findtext('DATE', '').strip()
                amt   = abs(float((v.findtext('AMOUNT', '0').strip() or '0').replace('-', '')))
                if vtype != 'Sales' or not vnum or not dstr:
                    continue
                ref_tag = f'TALLY-SO-{vnum}'
                if self.env['sale.order'].search([('client_order_ref', '=', ref_tag)], limit=1):
                    continue
                try: mdate = datetime.strptime(dstr, '%Y%m%d').date()
                except Exception: mdate = date.today()
                pr = self.env['res.partner'].search([('name', '=', party)], limit=1)
                if not pr and party:
                    pr = self.env['res.partner'].create({'name': party, 'customer_rank': 1})
                if not pr:
                    errors.append(f"Voucher {vnum}: Party '{party}' not found")
                    continue
                product = self.env['product.product'].search([('name', '=', 'Tally Import Item')], limit=1)
                if not product:
                    product = self.env['product.product'].create({
                        'name': 'Tally Import Item', 'type': 'service', 'sale_ok': True, 'list_price': 0.0,
                    })
                self.env['sale.order'].create({
                    'partner_id': pr.id,
                    'date_order': datetime.combine(mdate, datetime.min.time()),
                    'client_order_ref': ref_tag,
                    'note': f'[Tally Prime Import] {vtype} | {narr or vnum}',
                    'order_line': [(0, 0, {
                        'product_id': product.id, 'name': f'[Tally] {narr or vnum}',
                        'product_uom_qty': 1, 'price_unit': amt,
                    })],
                })
                count += 1
            except Exception as e:
                errors.append(f"Voucher {vnum}: {e}")
        return {
            'status': 'success' if not errors else 'partial', 'count': count,
            'message': (f'{count} Sale Orders created from Tally Prime.'
                        + (f' {len(errors)} errors: {"; ".join(errors[:3])}' if errors else ''))
        }

    # ─── FULL SYNC ──────────────────────────────────────────────

    @api.model
    def do_full_sync_odoo_to_tally(self):
        results = [self.push_customers_to_tally(), self.push_invoices_to_tally()]
        _logger.info(f"[FULL SYNC] Complete. Results: {results}")
        return results

    @api.model
    def do_full_sync_tally_to_odoo(self):
        results = [self.pull_ledgers_from_tally(), self.pull_sales_orders_from_tally()]
        _logger.info(f"[FULL SYNC] Complete. Results: {results}")
        return results