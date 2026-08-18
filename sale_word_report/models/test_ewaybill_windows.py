#!/usr/bin/env python3
# ════════════════════════════════════════════════════════════════════════════════
# WINDOWS STANDALONE - E-WAY BILL TEST (NO ODOO SHELL NEEDED)
# ════════════════════════════════════════════════════════════════════════════════
#
# File: test_ewaybill_windows.py
#
# Usage:
#   1. Save this file in E:\odoo-18.0\test_ewaybill_windows.py
#   2. Open PowerShell
#   3. cd E:\odoo-18.0
#   4. python test_ewaybill_windows.py nenu_18_db
#
# ════════════════════════════════════════════════════════════════════════════════

import sys
import os
import json
import base64
from datetime import datetime, timedelta

# Add odoo path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    if len(sys.argv) < 2:
        print("\n" + "=" * 80)
        print("USAGE: python test_ewaybill_windows.py DATABASE_NAME")
        print("=" * 80)
        print("\nExample:")
        print("  python test_ewaybill_windows.py nenu_18_db")
        print("\n" + "=" * 80 + "\n")
        sys.exit(1)

    db_name = sys.argv[1]
    print("\n" + "=" * 80)
    print(f"E-WAY BILL TEST - DATABASE: {db_name}")
    print("=" * 80)

    try:
        # Initialize Odoo environment
        print("\n[INIT] Loading Odoo environment...")
        import odoo
        from odoo.api import Environment
        from odoo.tools import config

        # Setup config
        config.set_xmlrpc_port(8069)
        registry = odoo.registry(db_name)

        with registry.cursor() as cr:
            env = Environment(cr, odoo.SUPERUSER_ID, {})
            print("  ✓ Odoo environment loaded")

            # ─────────────────────────────────────────────────────────────────────
            # STEP 1: Find test invoice
            # ─────────────────────────────────────────────────────────────────────

            print("\n[STEP 1] Finding test invoice...")

            invoice = env['account.move'].search([
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
            ], limit=1)

            if not invoice:
                print("  ✗ No posted invoice found!")
                print("  → Create an invoice manually and post it first")
                return False

            print(f"  ✓ Found invoice: {invoice.name}")
            print(f"    Invoice ID: {invoice.id}")

            # ─────────────────────────────────────────────────────────────────────
            # STEP 2: Check EDI format
            # ─────────────────────────────────────────────────────────────────────

            print("\n[STEP 2] Checking EDI format...")

            edi_format = env.ref(
                'l10n_in_edi_ewaybill.edi_in_ewaybill_json_1_03',
                raise_if_not_found=False
            )

            if not edi_format:
                print("  ⚠ E-waybill module not found")
                print("  → Will test with fake EDI format")

                # Create dummy format for testing
                edi_format = env['account.edi.format'].search([
                    ('code', '=', 'in_ewaybill_1_03')
                ], limit=1)

                if not edi_format:
                    print("  ✗ No e-waybill format exists")
                    print("  → Install l10n_in_edi_ewaybill module first")
                    return False

            print(f"  ✓ Using EDI format: {edi_format.name}")

            # ─────────────────────────────────────────────────────────────────────
            # STEP 3: Create mock EDI document
            # ─────────────────────────────────────────────────────────────────────

            print("\n[STEP 3] Creating mock e-waybill EDI document...")

            test_eway_bill_no = 123456789012

            mock_response = {
                "data": {
                    "ewayBillNo": test_eway_bill_no,
                    "validUpto": (datetime.now() + timedelta(days=30)).strftime('%d/%m/%Y'),
                    "ackNo": 1234567890,
                    "ackDt": datetime.now().strftime('%d/%m/%Y %H:%M:%S'),
                },
                "success": True
            }

            json_bytes = json.dumps(mock_response).encode()
            json_b64 = base64.b64encode(json_bytes).decode()

            attachment = env['ir.attachment'].create({
                'name': f'ewaybill_{invoice.name}.json',
                'type': 'binary',
                'datas': json_b64,
                'res_model': 'account.edi.document',
            })
            print(f"  ✓ Created attachment: {attachment.name}")

            edi_doc = env['account.edi.document'].create({
                'edi_format_id': edi_format.id,
                'move_id': invoice.id,
                'state': 'sent',
                'attachment_id': attachment.id,
            })
            print(f"  ✓ Created EDI document: ID {edi_doc.id}")

            # ─────────────────────────────────────────────────────────────────────
            # STEP 4: Test fetch function
            # ─────────────────────────────────────────────────────────────────────

            print("\n[STEP 4] Testing e-waybill fetch function...")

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
                except Exception as e:
                    print(f"    ! Exception: {str(e)}")
                    return ''

                return ''

            fetched_no = _get_ewaybill_number_from_edi(invoice)

            print(f"  Fetched number: '{fetched_no}'")

            if fetched_no == str(test_eway_bill_no):
                print(f"  ✓ SUCCESS! Number matches: {test_eway_bill_no}")
                success = True
            else:
                print(f"  ✗ MISMATCH! Expected {test_eway_bill_no} got {fetched_no}")
                success = False

            # ─────────────────────────────────────────────────────────────────────
            # STEP 5: Summary
            # ─────────────────────────────────────────────────────────────────────

            print("\n" + "=" * 80)
            print("TEST SUMMARY")
            print("=" * 80)
            print(f"Invoice: {invoice.name} (ID: {invoice.id})")
            print(f"EDI Document: {edi_doc.id}")
            print(f"E-waybill Number: {fetched_no}")
            print(f"Test Status: {'✓ PASSED' if success else '✗ FAILED'}")

            if success:
                print("\nNEXT STEPS:")
                print(f"1. Go to: http://localhost:8069/web#id={invoice.id}&view_type=form&model=account.move")
                print("2. Click 'Download Word'")
                print(f"3. Check if e-waybill number '{fetched_no}' appears in document")

            print("=" * 80 + "\n")

            return success

    except ImportError as e:
        print(f"\n✗ Import Error: {str(e)}")
        print("  → Make sure you're in odoo-18.0 directory")
        print("  → And Odoo dependencies are installed")
        return False

    except Exception as e:
        print(f"\n✗ Error: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)