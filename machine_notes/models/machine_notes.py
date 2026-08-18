from odoo import models, fields

class MachineNotes(models.Model):
    _name = 'machine.notes'
    _description = 'Machine Notes'
    _rec_name = 'machine_name'


    created_by = fields.Many2one(
        'res.users',
        string="Created By",
        default=lambda self: self.env.user,
        readonly=True
    )

    date = fields.Date(
        string="Date",
        default=fields.Date.today
    )

    machine_name = fields.Char(string="Machine Name", required=True)

    ram1_notes = fields.Html(string="RAM 1 Notes")
    ram2_notes = fields.Html(string="RAM 2 Notes")
