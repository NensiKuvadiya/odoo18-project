from odoo import models, api
import logging

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _post(self, soft=True):
        res = super()._post(soft)

        # 1. INVOICES – mark delivery cost temp records as invoiced (for audit only, still shown on dashboard)
        invoices = self.filtered(
            lambda m: m.is_invoice(include_receipts=True) and m.move_type == 'out_invoice'
        )
        for invoice in invoices:
            sale_lines = invoice.invoice_line_ids.sale_line_ids
            if not sale_lines:
                continue

            # --- Handle GOODS product temp records (linked via picking) ---
            moves = self.env['stock.move'].search([('sale_line_id', 'in', sale_lines.ids)])
            picking_ids = moves.mapped('picking_id').ids
            if picking_ids:
                goods_temps = self.env['delivery.cost.temp'].search([
                    ('picking_id', 'in', picking_ids),
                    ('invoice_id', '=', False),
                ])
                goods_temps.write({'invoice_id': invoice.id})
                _logger.info(
                    "Marked %s goods cost temp records as invoiced for invoice %s",
                    len(goods_temps), invoice.name
                )

            # --- Handle SERVICE product temp records (linked via sale_line_id, no picking) ---
            service_line_ids = []
            for line in sale_lines:
                if line.product_id and line.product_id.product_tmpl_id:
                    if line.product_id.product_tmpl_id.type == 'service':
                        service_line_ids.append(line.id)

            if service_line_ids:
                service_temps = self.env['delivery.cost.temp'].search([
                    ('sale_line_id', 'in', service_line_ids),
                    ('picking_id', '=', False),
                    ('invoice_id', '=', False),
                ])
                service_temps.write({'invoice_id': invoice.id})
                _logger.info(
                    "Marked %s service cost temp records as invoiced for invoice %s",
                    len(service_temps), invoice.name
                )

        # 2. CREDIT NOTES / REFUNDS – restore cost visibility on dashboard
        credit_notes = self.filtered(
            lambda m: m.move_type in ('out_refund', 'out_invoice_refund')
        )
        for refund in credit_notes:
            # Case A: Refund reverses a specific invoice → restore all temp records of that invoice
            reversed_invoice = refund.reversed_entry_id
            if reversed_invoice:
                temps = self.env['delivery.cost.temp'].search([
                    ('invoice_id', '=', reversed_invoice.id)
                ])
                temps.write({'invoice_id': False})
                _logger.info(
                    "Restored %s cost temp records for credit note reversing invoice %s",
                    len(temps), reversed_invoice.name
                )

            # Case B: Direct credit note (no reversal link) – restore via sale lines
            sale_lines = refund.invoice_line_ids.sale_line_ids
            if sale_lines:
                # Goods
                moves = self.env['stock.move'].search([('sale_line_id', 'in', sale_lines.ids)])
                picking_ids = moves.mapped('picking_id').ids
                if picking_ids:
                    goods_temps = self.env['delivery.cost.temp'].search([
                        ('picking_id', 'in', picking_ids),
                        ('invoice_id', '!=', False),
                    ])
                    goods_temps.write({'invoice_id': False})

                # Service
                service_line_ids = []
                for line in sale_lines:
                    if line.product_id and line.product_id.product_tmpl_id:
                        if line.product_id.product_tmpl_id.type == 'service':
                            service_line_ids.append(line.id)

                if service_line_ids:
                    service_temps = self.env['delivery.cost.temp'].search([
                        ('sale_line_id', 'in', service_line_ids),
                        ('picking_id', '=', False),
                        ('invoice_id', '!=', False),
                    ])
                    service_temps.write({'invoice_id': False})

        return res
