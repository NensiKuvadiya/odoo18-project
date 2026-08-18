# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
import logging

_logger = logging.getLogger(__name__)


class BarcodeScannerWizard(models.TransientModel):
    _name = 'barcode.scanner.wizard'
    _description = 'Barcode Scanner Wizard'

    step = fields.Selection([
        ('select_method', 'Select Method'),
        ('scan_camera', 'Scan with Camera'),
        ('enter_manual', 'Enter Manually'),
    ], string='Step', default='select_method', required=True)

    barcode = fields.Char(string='Barcode/Package ID')

    def action_scan_camera(self):
        """Open camera scanner"""
        self.ensure_one()
        self.write({'step': 'scan_camera', 'barcode': False})
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'barcode.scanner.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'context': self.env.context,
        }

    def action_enter_manual(self):
        """Open manual entry"""
        self.ensure_one()
        self.write({'step': 'enter_manual', 'barcode': False})
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'barcode.scanner.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'context': self.env.context,
        }

    def action_back_to_method(self):
        """Go back to method selection"""
        self.ensure_one()
        self.write({'step': 'select_method', 'barcode': False})
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'barcode.scanner.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'context': self.env.context,
        }

    def action_process_barcode(self):
        """Process the scanned/entered barcode"""
        self.ensure_one()

        if not self.barcode:
            raise UserError(_('Please enter or scan a barcode!'))

        # Clean the barcode (remove ALL non-digits)
        barcode_clean = ''.join(filter(str.isdigit, self.barcode))

        package_model = self.env['air.freight.package']

        # ===== STEP 1: Search by barcode_clean field =====
        package = package_model.search([('barcode_clean', '=', barcode_clean)], limit=1)
        if package:
            return self._open_package(package)

        # ===== STEP 2: Manual comparison with all packages =====
        all_packages = package_model.search([])

        for pkg in all_packages:
            if pkg.barcode_number:
                # Clean database barcode
                db_clean = ''.join(filter(str.isdigit, pkg.barcode_number))

                # Exact match after cleaning
                if barcode_clean == db_clean:
                    return self._open_package(pkg)

                # Check if warehouse receipt number is in the barcode
                warehouse_digits = ''.join(filter(str.isdigit, pkg.warehouse_receipt_number or ''))
                if warehouse_digits and warehouse_digits in barcode_clean:
                    return self._open_package(pkg)

        # ===== STEP 3: Try warehouse receipt number match =====
        warehouse_digits = ''.join(filter(str.isdigit, self.barcode))

        if len(warehouse_digits) >= 6:
            # Try last 8 digits
            last_8 = warehouse_digits[-8:] if len(warehouse_digits) >= 8 else warehouse_digits

            package = package_model.search([
                ('warehouse_receipt_number', 'ilike', last_8)
            ], limit=1)

            if package:
                return self._open_package(package)

        # List ALL packages with their barcodes for debugging
        all_packages = package_model.search([])
        for p in all_packages:
            db_clean = ''.join(filter(str.isdigit, p.barcode_number or ''))

        raise UserError(_(
            'Package not found!\n\n'
            'Scanned barcode: %s\n'
            'Digits only: %s\n\n'
            'DEBUG INFO:\n'
            'The scanner successfully read your barcode, but no matching package exists in the database.\n\n'
            'Current packages:\n%s\n\n'
            'Possible solutions:\n'
            '1. Create a test package first\n'
            '2. Verify barcode generation is working\n'
            '3. Check if barcode_clean field is computed correctly\n'
            '4. Print and scan a barcode from an existing package'
        ) % (
                            self.barcode,
                            barcode_clean,
                            '\n'.join([f"• {p.warehouse_receipt_number} → Barcode: {p.barcode_number or 'NONE'}"
                                       for p in all_packages[:10]])
                        ))

    def _open_package(self, package):
        """Open the package form"""
        return {
            'type': 'ir.actions.act_window',
            'name': _('Package: %s') % package.warehouse_receipt_number,
            'res_model': 'air.freight.package',
            'res_id': package.id,
            'view_mode': 'form',
            'target': 'main',
            'views': [(False, 'form')],
        }