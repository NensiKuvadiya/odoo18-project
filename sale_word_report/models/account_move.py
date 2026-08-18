# -*- coding: utf-8 -*-
from odoo import models, fields, api


class AccountMove(models.Model):
    _inherit = 'account.move'

    # ── Signature Fields ──────────────────────────────────────────────────────
    signature = fields.Binary(
        string='Signature',
        help='Upload the authorized signatory signature image (PNG/JPG). '
             'This image will be printed on Invoice / Pro-Forma reports.',
        attachment=True,
    )
    signature_name = fields.Char(
        string='Signature Filename',
    )
    signed_by = fields.Char(
        string='Signed By (Name)',
        help='Name of the authorized signatory shown below the signature.',
    )
    signed_by_designation = fields.Char(
        string='Designation',
        help='Designation / title of the authorized signatory.',
    )

    # ── Existing action (keep as-is) ──────────────────────────────────────────
    def action_download_word_redirect(self):
        """Form view button – single record Invoice Word download"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/account/download_word/{self.id}',
            'target': 'self',
        }

from odoo import models, fields, api

class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    @api.onchange('product_id')
    def _onchange_product_id_append_hsn(self):
        if self.product_id:
            hsn = self.product_id.l10n_in_hsn_code or ''
            if hsn:
                current_name = self.name or ''
                if f'HSN/SAC: {hsn}' not in current_name:
                    self.name = f"{current_name}\nHSN/SAC: {hsn}".strip()