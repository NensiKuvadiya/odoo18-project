# -*- coding: utf-8 -*-
from odoo import models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def action_download_word_redirect(self):
        """Form view button - single record Word download (Quotation without amount)"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/sale/download_word/{self.id}',
            'target': 'new',
        }

    def action_download_proforma_word(self):
        """Form view button - download Pro-Forma Invoice as Word"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'target': 'self',
        }

    def action_download_proforma_pdf(self):
        """Form view button - download Pro-Forma Invoice as PDF"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/sale/download_proforma_pdf/{self.id}',
            'target': 'new',
        }


from odoo import api, models

class ProductProduct(models.Model):
    _inherit = 'product.product'

    @api.depends('name', 'default_code', 'product_tmpl_id')
    @api.depends_context('display_default_code', 'seller_id', 'company_id', 'partner_id')
    def _compute_display_name(self):
        # Run parent with display_default_code=False context
        self_no_code = self.with_context(display_default_code=False)
        super(ProductProduct, self_no_code)._compute_display_name()

        # Copy computed values back to original self
        for record, record_no_code in zip(self, self_no_code):
            record.display_name = record_no_code.display_name

class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'


    @api.onchange('product_id')
    def _onchange_product_id_hsn(self):
        if self.product_id:
            hsn = self.product_id.l10n_in_hsn_code or ''

            result = self._onchange_product_id()  # Call original method

            if hsn:
                current_desc = self.name or ''
                if current_desc and hsn:
                    self.name = f"{current_desc}\nHSN/SAC: {hsn}"