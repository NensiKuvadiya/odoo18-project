from odoo import models, fields, api


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def get_payment_term_name(self):
        """
        Returns a localized payment instruction message based on the user's language.
        """
        user_lang = self.env.user.lang or 'en_US'
        for rec in self:
            term = rec.payment_term_id.with_context(
                lang=user_lang).name if rec.payment_term_id else ''

            if user_lang == 'nl_NL':
                return (
                    f"Beste klant, gelieve het factuurbedrag uitsluitend per bank over te maken binnen netto {term} "
                    "na de factuurdatum o.v.v. het factuurnummer. Uit veiligheidsoverwegingen kunnen wij op ons kantoor helaas "
                    "geen contant geld accepteren en rekenen op uw begrip in deze. Wij danken u voor het in de N.V. Beta Group "
                    "gestelde vertrouwen en uw opdracht."
                )
            else:
                return (
                    f"Dear customer, please transfer the invoice amount by bank transfer only within {term} "
                    "after the invoice date o.v.v. the invoice number. Unfortunately, for security reasons, we cannot accept "
                    "cash at our office and count on your understanding in this. We thank you for the trust you have placed in "
                    "N.V. Beta Group and your order."
                )

    def get_rep_name(self):
        user = self.env.user
        first = ""
        second = ""
        if user:
            first = user.name.split(' ')[0]
            second = user.name.split(' ')[1]
        name = f"""{first}{second}"""
        return name
