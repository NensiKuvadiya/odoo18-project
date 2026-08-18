# -*- coding: utf-8 -*-
"""
TALLY MIXIN
============
Adds Tally Prime sync status tracking fields to
Account Move (Invoice), Account Payment, and Res Partner models.
"""

from odoo import models, fields


class AccountMoveTallyMixin(models.Model):
    _inherit = 'account.move'

    tally_synced = fields.Boolean(
        string='Synced to Tally',
        default=False,
        help='This invoice has been pushed to Tally Prime'
    )
    tally_sync_date = fields.Datetime(string='Tally Sync Date', readonly=True)
    tally_voucher_no = fields.Char(string='Tally Voucher No', readonly=True)


class AccountPaymentTallyMixin(models.Model):
    _inherit = 'account.payment'

    tally_synced = fields.Boolean(
        string='Synced to Tally',
        default=False,
    )
    tally_sync_date = fields.Datetime(string='Tally Sync Date', readonly=True)


class ResPartnerTallyMixin(models.Model):
    _inherit = 'res.partner'

    tally_ledger_name = fields.Char(
        string='Tally Ledger Name',
        help='Exact ledger name in Tally Prime (if different from Odoo contact name)'
    )
    tally_synced = fields.Boolean(string='Synced to Tally', default=False)
