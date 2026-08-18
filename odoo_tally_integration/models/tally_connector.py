# -*- coding: utf-8 -*-
import requests
import xml.etree.ElementTree as ET
import logging
import re
from datetime import datetime

_logger = logging.getLogger(__name__)


class TallyConnector:
    """
    Core connector for Odoo <-> Tally XML communication.
    Uses Tally's built-in XML HTTP Server (default port 9000).
    """

    def __init__(self, host, port, company_name):
        self.host = host
        self.port = port
        self.company_name = company_name
        self.base_url = f"http://{host}:{port}"
        self.timeout = 30

    # ----------------------------------------------------------
    # Helpers
    # ----------------------------------------------------------

    @staticmethod
    def _escape_xml(value):
        """Escape special XML characters in text values."""
        if not value:
            return ''
        value = str(value)
        value = value.replace('&', '&amp;')
        value = value.replace('<', '&lt;')
        value = value.replace('>', '&gt;')
        value = value.replace('"', '&quot;')
        value = value.replace("'", '&apos;')
        return value

    @staticmethod
    def _format_date(date_obj):
        """
        Format date for Tally Prime.
        Tally Prime requires DD-MM-YYYY format.
        e.g. 22-02-2026
        """
        if date_obj:
            return date_obj.strftime('%d-%m-%Y')
        return datetime.now().strftime('%d-%m-%Y')

    def _send_request(self, xml_data):
        """Send XML to Tally and return raw response text."""
        _logger.info("Tally Request to %s:\n%s", self.base_url, xml_data)
        try:
            response = requests.post(
                self.base_url,
                data=xml_data.encode('utf-8'),
                headers={'Content-Type': 'text/xml; charset=utf-8'},
                timeout=self.timeout,
            )
            _logger.info("Tally Response [%s]:\n%s", response.status_code, response.text)
            response.raise_for_status()
            return response.text
        except requests.exceptions.ConnectionError as e:
            raise ConnectionError(
                f"Cannot connect to Tally at {self.base_url}.\n"
                f"Make sure Tally is open and XML Server is enabled (F12 > Advanced Config).\n"
                f"Detail: {e}"
            )
        except requests.exceptions.Timeout:
            raise TimeoutError(f"Tally did not respond within {self.timeout}s. Try again.")
        except Exception as e:
            raise Exception(f"Tally HTTP error: {e}")

    def _parse_response(self, response_text):
        """
        Parse Tally XML response.
        Tally returns errors in LINEERROR, IMPORTRESULT/ERRORS, or as plain text.
        """
        if not response_text or not response_text.strip():
            raise Exception("Tally returned an empty response.")

        stripped = response_text.strip()
        if not stripped.startswith('<'):
            raise Exception(f"Tally returned non-XML response: {stripped[:300]}")

        try:
            clean = re.sub(r'<\?xml[^>]+\?>', '', stripped).strip()
            root = ET.fromstring(clean)
        except ET.ParseError as e:
            raise Exception(f"Tally XML parse error: {e}\nRaw: {stripped[:500]}")

        # Check every known Tally error element
        for tag in ('LINEERROR', 'IMPORTERROR', 'ERROR'):
            el = root.find(f'.//{tag}')
            if el is not None and el.text and el.text.strip():
                raise Exception(f"Tally Error: {el.text.strip()}")

        # Check EXCEPTIONS count (Tally Prime uses EXCEPTIONS not ERRORS)
        for tag in ('EXCEPTIONS', 'ERRORS'):
            el = root.find(f'.//{tag}')
            if el is not None and el.text and el.text.strip() not in ('0', ''):
                err_msg = root.find('.//IMPORTMESSAGE') or root.find('.//MESSAGE')
                msg = (err_msg.text.strip()
                       if err_msg is not None and err_msg.text
                       else f"Tally reported {el.text} {tag.lower()}.")
                raise Exception(f"Tally Import Failed: {msg}")

        return root

    # ----------------------------------------------------------
    # TALLY LEDGER AUTO-CREATE
    # ----------------------------------------------------------

    def _ledger_exists(self, ledger_name):
        """
        Check if a ledger already exists in Tally.
        NOTE: 'List of Ledgers' report does not work in Tally EDU / some versions.
        We always return False so create_ledger_in_tally() tries to create/alter it.
        Tally safely returns ALTERED=1 if the ledger already exists — no harm done.
        """
        return False

    def create_ledger_in_tally(self, ledger_name, parent_group, address='', email='', phone=''):
        """
        Create a ledger (customer/vendor/account) in Tally if it does not exist.
        Returns (success: bool, message: str)
        """
        if self._ledger_exists(ledger_name):
            _logger.info("Tally Ledger already exists: %s", ledger_name)
            return True, f"Ledger '{ledger_name}' already exists in Tally."

        company = self._escape_xml(self.company_name)
        name = self._escape_xml(ledger_name)
        parent = self._escape_xml(parent_group)

        # Optional contact fields
        address_xml = f'<ADDRESS>{self._escape_xml(address)}</ADDRESS>' if address else ''
        email_xml = f'<EMAIL>{self._escape_xml(email)}</EMAIL>' if email else ''
        phone_xml = f'<CONTACTNUMBERS.LIST><CONTACTNUMBER>{self._escape_xml(phone)}</CONTACTNUMBER></CONTACTNUMBERS.LIST>' if phone else ''

        xml = f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Import Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <IMPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>All Masters</REPORTNAME>
        <STATICVARIABLES>
          <SVCURRENTCOMPANY>{company}</SVCURRENTCOMPANY>
        </STATICVARIABLES>
      </REQUESTDESC>
      <REQUESTDATA>
        <TALLYMESSAGE xmlns:UDF="TallyUDF">
          <LEDGER NAME="{name}" ACTION="Create">
            <NAME>{name}</NAME>
            <PARENT>{parent}</PARENT>
            {address_xml}
            {email_xml}
            {phone_xml}
            <OPENINGBALANCE>0</OPENINGBALANCE>
          </LEDGER>
        </TALLYMESSAGE>
      </REQUESTDATA>
    </IMPORTDATA>
  </BODY>
</ENVELOPE>"""
        try:
            response_text = self._send_request(xml)
            root = self._parse_response(response_text)
            created_el = root.find('.//CREATED')
            altered_el = root.find('.//ALTERED')
            created = int(created_el.text.strip()) if created_el is not None and created_el.text else 0
            altered = int(altered_el.text.strip()) if altered_el is not None and altered_el.text else 0
            if created > 0 or altered > 0:
                _logger.info("Tally Ledger created: %s under %s", ledger_name, parent_group)
                return True, f"Ledger '{ledger_name}' created in Tally under '{parent_group}'."
            else:
                # Sometimes Tally returns 0 but no error — treat as ok if no exception raised
                _logger.info("Tally Ledger create returned 0 created but no error: %s", ledger_name)
                return True, f"Ledger '{ledger_name}' processed in Tally (may already exist)."
        except Exception as e:
            _logger.warning("Could not create Tally ledger '%s': %s", ledger_name, e)
            return False, str(e)

    def ensure_ledger(self, ledger_name, parent_group, address='', email='', phone=''):
        """
        Ensure a ledger exists in Tally. Create if missing.
        Returns (success: bool, message: str)
        """
        return self.create_ledger_in_tally(ledger_name, parent_group, address, email, phone)

    def ensure_party_ledger(self, partner, is_customer=True):
        """
        Ensure customer or vendor ledger exists in Tally.
        Uses Sundry Debtors for customers, Sundry Creditors for vendors.
        """
        name = partner.name or 'Unknown Party'
        parent = 'Sundry Debtors' if is_customer else 'Sundry Creditors'
        address = partner.street or ''
        email = partner.email or ''
        phone = partner.phone or partner.mobile or ''
        return self.ensure_ledger(name, parent, address=address, email=email, phone=phone)

    def ensure_sales_ledger(self, ledger_name):
        """Ensure a sales income ledger exists in Tally under 'Sales Account' (Tally Prime standard group)."""
        return self.ensure_ledger(ledger_name, 'Sales Accounts')

    def ensure_purchase_ledger(self, ledger_name):
        """Ensure a purchase expense ledger exists in Tally under 'Purchase Account' (Tally Prime standard group)."""
        return self.ensure_ledger(ledger_name, 'Purchase Accounts')

    def ensure_tax_ledger(self, ledger_name, is_output=True):
        """Ensure a tax ledger exists in Tally under Duties & Taxes."""
        return self.ensure_ledger(ledger_name, 'Duties & Taxes')

    # ----------------------------------------------------------
    # ODOO → TALLY : Build Voucher XML
    # ----------------------------------------------------------

    def build_sales_voucher_xml(self, invoice, config):
        """Build Sales Voucher XML for a Customer Invoice."""
        # FIX: Tally Prime requires DD-MM-YYYY date format
        inv_date       = self._format_date(invoice.invoice_date)
        partner_name   = self._escape_xml(invoice.partner_id.name or 'Unknown Party')
        voucher_number = self._escape_xml(invoice.name or invoice.ref or 'INV')
        company_name   = self._escape_xml(self.company_name)
        sales_ledger   = self._escape_xml(config.sales_ledger or 'Sales Account')
        tax_ledger     = self._escape_xml(config.tax_ledger or 'Output GST')

        # Line-item ledger entries (Sales / Income side — credit)
        ledger_entries = ''
        for line in invoice.invoice_line_ids:
            if not line.display_type:
                amt = line.price_subtotal
                ledger_entries += f"""
            <ALLLEDGERENTRIES.LIST>
              <LEDGERNAME>{sales_ledger}</LEDGERNAME>
              <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>
              <LEDGERFROMITEM>No</LEDGERFROMITEM>
              <REMOVEZEROENTRIES>No</REMOVEZEROENTRIES>
              <AMOUNT>-{amt:.2f}</AMOUNT>
            </ALLLEDGERENTRIES.LIST>"""

        # Tax ledger entries (credit side)
        for tax_line in invoice.line_ids:
            if tax_line.tax_line_id and tax_line.price_subtotal:
                tax_amt = abs(tax_line.price_subtotal)
                ledger_entries += f"""
            <ALLLEDGERENTRIES.LIST>
              <LEDGERNAME>{tax_ledger}</LEDGERNAME>
              <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>
              <LEDGERFROMITEM>No</LEDGERFROMITEM>
              <REMOVEZEROENTRIES>No</REMOVEZEROENTRIES>
              <AMOUNT>-{tax_amt:.2f}</AMOUNT>
            </ALLLEDGERENTRIES.LIST>"""

        total = invoice.amount_total

        # Fallback: agar koi line items na hoy to Sales ledger ma full amount mukho
        if not ledger_entries.strip():
            ledger_entries = f"""
            <ALLLEDGERENTRIES.LIST>
              <LEDGERNAME>{sales_ledger}</LEDGERNAME>
              <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>
              <LEDGERFROMITEM>No</LEDGERFROMITEM>
              <REMOVEZEROENTRIES>No</REMOVEZEROENTRIES>
              <AMOUNT>-{total:.2f}</AMOUNT>
            </ALLLEDGERENTRIES.LIST>"""

        xml = f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Import Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <IMPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Vouchers</REPORTNAME>
        <STATICVARIABLES>
          <SVCURRENTCOMPANY>{company_name}</SVCURRENTCOMPANY>
        </STATICVARIABLES>
      </REQUESTDESC>
      <REQUESTDATA>
        <TALLYMESSAGE xmlns:UDF="TallyUDF">
          <VOUCHER VCHTYPE="Sales" ACTION="Create">
            <DATE>{inv_date}</DATE>

            <NARRATION>Invoice synced from Odoo: {voucher_number}</NARRATION>
            <VOUCHERTYPENAME>Sales</VOUCHERTYPENAME>
            <REFERENCE>{voucher_number}</REFERENCE>
            <PARTYLEDGERNAME>{partner_name}</PARTYLEDGERNAME>
            <ALLLEDGERENTRIES.LIST>
              <LEDGERNAME>{partner_name}</LEDGERNAME>
              <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>
              <LEDGERFROMITEM>No</LEDGERFROMITEM>
              <REMOVEZEROENTRIES>No</REMOVEZEROENTRIES>
              <AMOUNT>{total:.2f}</AMOUNT>
            </ALLLEDGERENTRIES.LIST>
            {ledger_entries}
          </VOUCHER>
        </TALLYMESSAGE>
      </REQUESTDATA>
    </IMPORTDATA>
  </BODY>
</ENVELOPE>"""
        return xml

    def build_purchase_voucher_xml(self, bill, config):
        """Build Purchase Voucher XML for a Vendor Bill."""
        # FIX: Tally Prime requires DD-MM-YYYY date format
        bill_date       = self._format_date(bill.invoice_date)
        partner_name    = self._escape_xml(bill.partner_id.name or 'Unknown Vendor')
        voucher_number  = self._escape_xml(bill.name or bill.ref or 'BILL')
        company_name    = self._escape_xml(self.company_name)
        purchase_ledger = self._escape_xml(config.purchase_ledger or 'Purchase Account')
        tax_ledger      = self._escape_xml(config.tax_ledger or 'Input GST')

        ledger_entries = ''
        for line in bill.invoice_line_ids:
            if not line.display_type:
                amt = line.price_subtotal
                ledger_entries += f"""
            <ALLLEDGERENTRIES.LIST>
              <LEDGERNAME>{purchase_ledger}</LEDGERNAME>
              <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>
              <LEDGERFROMITEM>No</LEDGERFROMITEM>
              <REMOVEZEROENTRIES>No</REMOVEZEROENTRIES>
              <AMOUNT>{amt:.2f}</AMOUNT>
            </ALLLEDGERENTRIES.LIST>"""

        for tax_line in bill.line_ids:
            if tax_line.tax_line_id and tax_line.price_subtotal:
                tax_amt = abs(tax_line.price_subtotal)
                ledger_entries += f"""
            <ALLLEDGERENTRIES.LIST>
              <LEDGERNAME>{tax_ledger}</LEDGERNAME>
              <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>
              <LEDGERFROMITEM>No</LEDGERFROMITEM>
              <REMOVEZEROENTRIES>No</REMOVEZEROENTRIES>
              <AMOUNT>{tax_amt:.2f}</AMOUNT>
            </ALLLEDGERENTRIES.LIST>"""

        total = bill.amount_total

        # Fallback: agar koi line items na hoy to Purchase ledger ma full amount mukho
        if not ledger_entries.strip():
            ledger_entries = f"""
            <ALLLEDGERENTRIES.LIST>
              <LEDGERNAME>{purchase_ledger}</LEDGERNAME>
              <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>
              <LEDGERFROMITEM>No</LEDGERFROMITEM>
              <REMOVEZEROENTRIES>No</REMOVEZEROENTRIES>
              <AMOUNT>{total:.2f}</AMOUNT>
            </ALLLEDGERENTRIES.LIST>"""

        xml = f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Import Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <IMPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Vouchers</REPORTNAME>
        <STATICVARIABLES>
          <SVCURRENTCOMPANY>{company_name}</SVCURRENTCOMPANY>
        </STATICVARIABLES>
      </REQUESTDESC>
      <REQUESTDATA>
        <TALLYMESSAGE xmlns:UDF="TallyUDF">
          <VOUCHER VCHTYPE="Purchase" ACTION="Create">
            <DATE>{bill_date}</DATE>

            <NARRATION>Bill synced from Odoo: {voucher_number}</NARRATION>
            <VOUCHERTYPENAME>Purchase</VOUCHERTYPENAME>
            <PARTYLEDGERNAME>{partner_name}</PARTYLEDGERNAME>
            <ALLLEDGERENTRIES.LIST>
              <LEDGERNAME>{partner_name}</LEDGERNAME>
              <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>
              <LEDGERFROMITEM>No</LEDGERFROMITEM>
              <REMOVEZEROENTRIES>No</REMOVEZEROENTRIES>
              <AMOUNT>-{total:.2f}</AMOUNT>
            </ALLLEDGERENTRIES.LIST>
            {ledger_entries}
          </VOUCHER>
        </TALLYMESSAGE>
      </REQUESTDATA>
    </IMPORTDATA>
  </BODY>
</ENVELOPE>"""
        return xml

    def _auto_create_ledgers_for_invoice(self, invoice, config):
        """
        Auto-create all required ledgers in Tally before pushing a voucher.
        This prevents EXCEPTIONS due to missing ledgers.
        Returns list of (ledger_name, success, message)
        """
        results = []
        is_customer = invoice.move_type == 'out_invoice'

        # Track which ledgers we've already processed (avoid double-create with wrong parent)
        processed = set()

        # 1. Party ledger (customer or vendor)
        partner = invoice.partner_id
        if partner and partner.name:
            ok, msg = self.ensure_party_ledger(partner, is_customer=is_customer)
            results.append((partner.name, ok, msg))
            processed.add((partner.name or '').strip().lower())

        # 2. Sales / Purchase ledger
        if is_customer:
            sales_ledger = (config.sales_ledger or 'Sales').strip()
            if sales_ledger.lower() not in processed:
                ok, msg = self.ensure_sales_ledger(sales_ledger)
                results.append((sales_ledger, ok, msg))
                processed.add(sales_ledger.lower())
        else:
            purchase_ledger = (config.purchase_ledger or 'Purchase').strip()
            if purchase_ledger.lower() not in processed:
                ok, msg = self.ensure_purchase_ledger(purchase_ledger)
                results.append((purchase_ledger, ok, msg))
                processed.add(purchase_ledger.lower())

        # 3. Tax ledger (only if invoice has actual tax lines)
        has_tax = any(
            line.tax_line_id and line.price_subtotal
            for line in invoice.line_ids
        )
        if has_tax:
            tax_ledger = (config.tax_ledger or 'Output GST').strip()
            if tax_ledger.lower() not in processed:
                ok, msg = self.ensure_tax_ledger(tax_ledger, is_output=is_customer)
                results.append((tax_ledger, ok, msg))
                processed.add(tax_ledger.lower())

        # 4. Round-off ledger — only if it is different from all other ledgers
        roundoff = getattr(config, 'roundoff_ledger', None)
        if roundoff:
            roundoff = roundoff.strip()
        if roundoff and roundoff.lower() not in processed:
            ok, msg = self.ensure_ledger(roundoff, 'Indirect Expenses')
            results.append((roundoff, ok, msg))
            processed.add(roundoff.lower())

        return results

    def push_invoice_to_tally(self, invoice, config):
        """
        Push a single invoice/bill to Tally.
        Auto-creates missing ledgers (party, sales/purchase, tax) before pushing.
        Returns (success: bool, message: str, xml_sent: str, xml_response: str)
        """
        xml = ''
        response_text = ''
        try:
            # ── Step 1: Auto-create ledgers ──────────────────────────────
            _logger.info("Tally: Auto-creating ledgers for %s", invoice.name)
            ledger_results = self._auto_create_ledgers_for_invoice(invoice, config)
            for ledger_name, ok, msg in ledger_results:
                if not ok:
                    _logger.warning("Tally ledger create warning for '%s': %s", ledger_name, msg)
                else:
                    _logger.info("Tally ledger ready: %s — %s", ledger_name, msg)

            # ── Step 2: Push voucher ──────────────────────────────────────
            if invoice.move_type == 'out_invoice':
                xml = self.build_sales_voucher_xml(invoice, config)
            elif invoice.move_type == 'in_invoice':
                xml = self.build_purchase_voucher_xml(invoice, config)
            else:
                return False, f"Unsupported move type: {invoice.move_type}", xml, response_text

            response_text = self._send_request(xml)
            self._parse_response(response_text)
            return True, "Successfully pushed to Tally", xml, response_text

        except Exception as e:
            _logger.error("Tally push failed for %s: %s", invoice.name, e)
            return False, str(e), xml, response_text

    # ----------------------------------------------------------
    # TALLY → ODOO : Fetch Vouchers
    # ----------------------------------------------------------

    def fetch_vouchers_xml(self, from_date, to_date, voucher_type='Sales'):
        """Fetch vouchers from Tally for a date range."""
        # For export requests, Tally accepts DD-MM-YYYY as well
        from_str = from_date.strftime('%d-%m-%Y')
        to_str   = to_date.strftime('%d-%m-%Y')
        company  = self._escape_xml(self.company_name)

        xml = f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Voucher Register</REPORTNAME>
        <STATICVARIABLES>
          <SVCURRENTCOMPANY>{company}</SVCURRENTCOMPANY>
          <SVFROMDATE>{from_str}</SVFROMDATE>
          <SVTODATE>{to_str}</SVTODATE>
          <VOUCHERTYPENAME>{voucher_type}</VOUCHERTYPENAME>
        </STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""
        response_text = self._send_request(xml)
        root = self._parse_response(response_text)
        return root, response_text

    def fetch_ledgers_xml(self):
        """Fetch all ledger names from Tally."""
        company = self._escape_xml(self.company_name)
        xml = f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>List of Ledgers</REPORTNAME>
        <STATICVARIABLES>
          <SVCURRENTCOMPANY>{company}</SVCURRENTCOMPANY>
        </STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""
        response_text = self._send_request(xml)
        root = self._parse_response(response_text)
        ledgers = []
        for ledger in root.findall('.//LEDGER'):
            name = ledger.get('NAME') or ''
            name_el = ledger.find('NAME')
            if not name and name_el is not None:
                name = name_el.text or ''
            parent_el = ledger.find('PARENT')
            ledgers.append({
                'name': name,
                'parent': parent_el.text if parent_el is not None else '',
            })
        return ledgers, response_text