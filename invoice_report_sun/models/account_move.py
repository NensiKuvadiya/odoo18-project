# -*- coding: utf-8 -*-
from odoo import models, fields, api, _


class AccountMove(models.Model):
    _inherit = 'account.move'

    vessel_name = fields.Char(string="Vessel Name")
    freight_term = fields.Selection(
        [('prepaid', 'Prepaid'), ('collect', 'Collect')],
        string="Freight", default='collect'
    )
    contract_nr = fields.Char(string="Contract Nr.")

    def _get_report_base_filename(self):
        self.ensure_one()
        return _('Invoice') + ' - %s' % (self.name)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    vessel_name = fields.Char(string="Vessel Name")
    freight_term = fields.Selection(
        [('prepaid', 'Prepaid'), ('collect', 'Collect')],
        string="Freight", default='collect'
    )

    def _prepare_invoice(self):
        """Auto-transfer fields from Sale Order → Invoice"""
        invoice_vals = super()._prepare_invoice()
        invoice_vals['vessel_name'] = self.vessel_name
        invoice_vals['freight_term'] = self.freight_term
        invoice_vals['contract_nr'] = self.name  # SO name = Contract ref
        return invoice_vals