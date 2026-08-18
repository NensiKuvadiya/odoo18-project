from odoo import models, api


class PosSessionReport(models.AbstractModel):
    _name = 'report.custom_pos_session_report.pos_session_report_document'
    _description = 'POS Session Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        sessions = self.env['pos.session'].browse(docids)

        report_data = []
        for session in sessions:
            # Get all currencies
            currencies = session._get_all_currencies()

            # Cash drawer summary
            cash_drawer = session._get_cash_drawer_summary()

            # Payment breakdown
            payment_breakdown = session._get_payment_breakdown()

            # Opening and closing details
            opening_details, closing_details = session._get_opening_closing_details()

            report_data.append({
                'session': session,
                'currencies': currencies,
                'cash_drawer': cash_drawer,
                'payment_breakdown': payment_breakdown,
                'opening_details': opening_details,
                'closing_details': closing_details,
            })

        return {
            'doc_ids': docids,
            'doc_model': 'pos.session',
            'docs': sessions,
            'data': report_data,
        }