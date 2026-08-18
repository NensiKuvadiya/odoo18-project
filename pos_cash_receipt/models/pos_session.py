from odoo import models


class PosDailyReport(models.TransientModel):
    _inherit = 'pos.daily.sales.reports.wizard'

    def generate_report_a4(self):
        """Print A4 format receipt for the selected session."""
        data = {
            'date_start': False,
            'date_stop': False,
            'config_ids': self.pos_session_id.config_id.ids,
            'session_ids': self.pos_session_id.ids,
        }
        return self.env.ref('pos_cash_receipt.pos_session_sales_details').report_action([], data=data)
