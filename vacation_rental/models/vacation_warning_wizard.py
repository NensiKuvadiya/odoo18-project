from odoo import models, fields, api, _


class VacationEditWarningWizard(models.TransientModel):
    _name = 'vacation.edit.warning.wizard'
    _description = 'Edit Confirmed Reservation Warning'

    reservation_id = fields.Many2one('vacation.reservation', string='Reservation')
    message = fields.Text(string='Warning', readonly=True)
    vals_json = fields.Text(string='Pending Changes (JSON)', readonly=True)

    def action_confirm_edit(self):
        """User confirmed — apply the pending write vals"""
        import json
        self.ensure_one()

        if self.vals_json and self.reservation_id:
            vals = json.loads(self.vals_json)
            # Call super write directly to avoid recursion
            self.reservation_id.sudo().with_context(skip_edit_warning=True).write(vals)

            # Audit log
            self.reservation_id.message_post(
                body=_('<b>⚠️ Edited after confirmation</b> by <b>%s</b>') % self.env.user.name,
                message_type='notification',
                subtype_xmlid='mail.mt_note',
            )
        return {'type': 'ir.actions.act_window_close'}