from odoo import models, fields


class ResCompany(models.Model):
    _inherit = 'res.company'

    notes = fields.Html('Terms and Condition')

    # Invoice - booking type specific Terms & Conditions
    invoice_terms_house = fields.Html('Invoice - House Booking Terms & Conditions')
    invoice_terms_camping = fields.Html('Invoice - Camping Booking Terms & Conditions')
    invoice_terms_walk_in = fields.Html('Invoice - Walk-in Booking Terms & Conditions')

    # Receipt - booking type specific Terms & Conditions
    receipt_terms_house = fields.Html('Receipt - House Booking Terms & Conditions')
    receipt_terms_camping = fields.Html('Receipt - Camping Booking Terms & Conditions')
    receipt_terms_walk_in = fields.Html('Receipt - Walk-in Booking Terms & Conditions')

    invoice_predefined_note = fields.Html(
        string='Invoice Predefined Note',
        help='This note will appear on all invoices (plain text, no formatting)'
    )