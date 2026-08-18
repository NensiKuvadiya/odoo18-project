# from docutils.parsers.rst.directives.misc import Class
# from pyasn1_modules.rfc5652 import Signature

from odoo import models, fields, api


class MemberCard(models.Model):
    _name = 'member.card'
    _description = 'Member Card'
    _rec_name = 'member_name'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # Member Information
    member_name = fields.Char(string='Member Name', required=True, tracking=True)
    lid_no = fields.Char(string='Lid No.', required=True, copy=False, tracking=True)
    member_id = fields.Char(string='ID', required=True, tracking=True)
    birth_date = fields.Date(string='Geb. (Birth Date)', required=True, tracking=True)
    photo = fields.Binary(string='Photo', attachment=True)

    # Firearms Information
    firearm_lines = fields.One2many('member.card.firearm', 'member_card_id', string='Firearms')

    # Validity Period
    valid_from = fields.Date(string='Vanaf (Valid From)', required=True, tracking=True)
    issue_date = fields.Date(string='Afgifte (Issue Date)', required=True, tracking=True)
    valid_until = fields.Date(string='Valid Until', required=True, tracking=True)

    # Signatures
    holder_signature = fields.Binary(string='Holder Signature', attachment=True)
    chairman_name = fields.Char(string='Chairman Name', default='J. Sookdew Sing')
    is_manager = fields.Boolean("Manager")
    # Status
    state = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'Active'),
        ('expired', 'Expired'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', required=True, tracking=True)

    @api.model
    def _generate_lid_no(self):
        """Generate next Lid number"""
        last_member = self.search([], order='lid_no desc', limit=1)
        if last_member and last_member.lid_no:
            try:
                last_number = int(last_member.lid_no)
                return str(last_number + 1)
            except ValueError:
                return '1012024'
        return '1012024'

    def action_activate(self):
        """Activate member card"""
        self.write({'state': 'active'})

    def action_cancel(self):
        """Cancel member card"""
        self.write({'state': 'cancelled'})

    def action_set_to_draft(self):
        """Set card back to draft"""
        self.write({'state': 'draft'})

    def action_print_card(self):
        """Print member card"""
        return self.env.ref('member_card.action_report_member_card').report_action(self)


class MemberCardFirearm(models.Model):
    _name = 'member.card.firearm'
    _description = 'Member Card Firearm'
    _rec_name = 'firearm_model'

    member_card_id = fields.Many2one('member.card', string='Member Card', required=True, ondelete='cascade')
    firearm_model = fields.Char(string='Firearm Model', required=True)
    caliber = fields.Char(string='Caliber')
    serial_number = fields.Char(string='Serial Number')
    permit_number = fields.Char(string='Permit Number')

    display_text = fields.Char(string='Display Text', compute='_compute_display_text', store=True)

    @api.depends('firearm_model', 'caliber', 'serial_number', 'permit_number')
    def _compute_display_text(self):
        """Generate display text for the card"""
        for record in self:
            parts = []
            if record.firearm_model:
                parts.append(record.firearm_model)
            if record.caliber:
                parts.append(record.caliber)
            if record.serial_number:
                parts.append(record.serial_number)
            if record.permit_number:
                parts.append(record.permit_number)
            record.display_text = ' '.join(parts)

class MenuSignature(models.Model):
    _name = 'menu.signature'
    _description = 'Signature'

    signature = fields.Binary("Signature")