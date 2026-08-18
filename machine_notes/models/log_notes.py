from odoo import models, fields, api
import random


class LogNotes(models.Model):
    _name = 'machine.log.notes'
    _description = 'Log Notes'
    _rec_name = 'houtsoort_id'

    date = fields.Date(default=fields.Date.today)
    label = fields.Char(string='Label #', required=True,
                        default=lambda self: f"ML-{random.randint(1000000, 9999999)} A")
    houtsoort_id = fields.Many2one('houtsoort.master', string='Houtsoort', required=True)

    v1 = fields.Float('V1')
    v2 = fields.Float('V2')
    t1 = fields.Float('T1')
    t2 = fields.Float('T2')
    l = fields.Float('Length (L)')

    gem = fields.Float('Gem', compute='_compute_gem', store=True)
    m3 = fields.Float('M3', compute='_compute_m3', store=True)

    # Kalipasmeting fields
    lengte = fields.Float('Lengte')
    dikte = fields.Float('Dikte')
    kali_m3 = fields.Float('Kali M³', compute='_compute_kali_m3', store=True)

    @api.depends('v1', 'v2', 't1', 't2')
    def _compute_gem(self):
        for rec in self:
            rec.gem = (rec.v1 + rec.v2 + rec.t1 + rec.t2) / 4 if all([rec.v1, rec.v2, rec.t1, rec.t2]) else 0

    @api.depends('gem', 'l')
    def _compute_m3(self):
        for rec in self:
            rec.m3 = ((rec.gem / 100) ** 2) * rec.l * 0.7854 if rec.gem and rec.l else 0

    @api.depends('lengte', 'dikte')
    def _compute_kali_m3(self):
        for rec in self:
            if rec.lengte and rec.dikte:
                # Assuming formula: M³ = (Dikte/100)^2 * Lengte * 0.7854 (same as _compute_m3)
                rec.kali_m3 = ((rec.dikte / 100) ** 2) * rec.lengte * 0.7854
            else:
                rec.kali_m3 = 0
