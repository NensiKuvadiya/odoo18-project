from odoo import models, fields, api
import random


class TimberMeasurements(models.Model):
    _name = 'timber.measurements'
    _description = 'Timber Measurements'
    _rec_name = 'label_number'

    # Basic Information
    date = fields.Date(string='DATE', default=fields.Date.today, required=True)
    terno = fields.Char(string='TERNO')
    vvb = fields.Char(string='VVB')
    kente_ken = fields.Char(string='KENTE KEN')

    # Chauffeur from contacts
    chauffeur_id = fields.Many2one('res.partner', string='CHAUFFEUR',
                                   domain=[('is_company', '=', False)])

    # Label and Species
    label_number = fields.Char(string='Label Number', required=True,default=lambda self: f"ML-{random.randint(1000000, 9999999)}")
    species_id = fields.Many2one('houtsoort.master', string='Species', required=True)

    # Measurements - Voet (Feet)
    voet_1 = fields.Float(string='Voet 1', digits=(10, 2))
    voet_2 = fields.Float(string='Voet 2', digits=(10, 2))

    # Measurements - Top
    top_1 = fields.Float(string='Top 1', digits=(10, 2))
    top_2 = fields.Float(string='Top 2', digits=(10, 2))

    # Length
    length = fields.Float(string='Length', digits=(10, 2))

    # Computed Fields
    average_diameter = fields.Float(string='Average Diameter',
                                    compute='_compute_average_diameter',
                                    store=True, digits=(10, 2))
    volume = fields.Float(string='Volume (m³)',
                          compute='_compute_volume',
                          store=True, digits=(10, 3))

    # Additional fields
    h = fields.Char(string='H')
    r = fields.Char(string='R')
    lc = fields.Char(string='LC')

    @api.depends('voet_1', 'voet_2', 'top_1', 'top_2')
    def _compute_average_diameter(self):
        for rec in self:
            if all([rec.voet_1, rec.voet_2, rec.top_1, rec.top_2]):
                rec.average_diameter = (rec.voet_1 + rec.voet_2 + rec.top_1 + rec.top_2) / 4
            else:
                rec.average_diameter = 0

    @api.depends('average_diameter', 'length')
    def _compute_volume(self):
        for rec in self:
            if rec.average_diameter and rec.length:
                # Volume formula: (diameter/100)^2 * length * 0.7854
                rec.volume = ((rec.average_diameter / 100) ** 2) * rec.length * 0.7854
            else:
                rec.volume = 0