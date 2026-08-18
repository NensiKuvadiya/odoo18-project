from odoo import models, fields, api
import random


class TimberMeasurements(models.Model):
    _name = 'timber.measurement'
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
    label_number = fields.Char(string='Label Number', required=True,
                               default=lambda self: f"ML-{random.randint(1000000, 9999999)}")
    species_id = fields.Many2one('houtsoorts.masters', string='Species', required=True)

    # Measurements - Voet (Feet)
    voet_1 = fields.Float(string='Voet 1', digits=(10, 2))
    voet_2 = fields.Float(string='Voet 2', digits=(10, 2))

    # Measurements - Top
    top_1 = fields.Float(string='Top 1', digits=(10, 2))
    top_2 = fields.Float(string='Top 2', digits=(10, 2))

    # Length
    length = fields.Float(string='Length', digits=(10, 2))

    # Weight (Density based on species)
    weight = fields.Float(string='Weight (kg)',
                          compute='_compute_weight',
                          store=True, digits=(10, 2))

    # Density factor (can be customized per species)
    density_kg_per_m3 = fields.Float(string='Density (kg/m³)', default=800,
                                     help='Wood density in kg per cubic meter')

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

    # Linked inventory product
    product_id = fields.Many2one('product.product', string='Product', readonly=True, copy=False)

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
                # Volume in cubic meters = π * (diameter/2)^2 * length
                # Simplified: (diameter/100)^2 * length * 0.7854
                rec.volume = ((rec.average_diameter / 100) ** 2) * rec.length * 0.7854
            else:
                rec.volume = 0

    @api.depends('volume', 'density_kg_per_m3')
    def _compute_weight(self):
        for rec in self:
            if rec.volume and rec.density_kg_per_m3:
                # Weight = Volume * Density
                rec.weight = rec.volume * rec.density_kg_per_m3
            else:
                rec.weight = 0

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            # Create product with weight and volume information
            product_tmpl = self.env['product.template'].create({
                'name': rec.label_number,
                'type': 'consu',
                'description': self._build_product_description(rec),
                'default_code': rec.label_number,
                'volume': rec.volume,  # Volume in m³
                'weight': rec.weight,  # Weight in kg
            })
            rec.product_id = product_tmpl.product_variant_id.id
        return records

    def write(self, vals):
        res = super().write(vals)
        # Sync product description when measurement fields change
        measurement_fields = {
            'label_number', 'species_id', 'voet_1', 'voet_2', 'top_1', 'top_2',
            'length', 'average_diameter', 'volume', 'weight', 'density_kg_per_m3',
            'terno', 'vvb', 'kente_ken', 'chauffeur_id', 'date', 'h', 'r', 'lc',
        }
        if measurement_fields & set(vals.keys()):
            for rec in self:
                if rec.product_id:
                    # Update product template with latest volume and weight
                    product_vals = {
                        'description': self._build_product_description(rec),
                        'volume': rec.volume,
                        'weight': rec.weight,
                    }
                    if 'label_number' in vals:
                        product_vals.update({
                            'name': rec.label_number,
                            'default_code': rec.label_number,
                        })

                    rec.product_id.product_tmpl_id.write(product_vals)
        return res

    def _build_product_description(self, rec):
        lines = [
            f"Label: {rec.label_number}",
            f"Species: {rec.species_id.name if rec.species_id else ''}",
            f"Date: {rec.date}",
            f"Terno: {rec.terno or ''}",
            f"VVB: {rec.vvb or ''}",
            f"Kente Ken: {rec.kente_ken or ''}",
            f"Chauffeur: {rec.chauffeur_id.name if rec.chauffeur_id else ''}",
            f"Voet 1: {rec.voet_1}  Voet 2: {rec.voet_2}",
            f"Top 1: {rec.top_1}  Top 2: {rec.top_2}",
            f"Length: {rec.length}",
            f"Average Diameter: {rec.average_diameter} cm",
            f"Volume (m³): {rec.volume:.3f}",
            f"Weight (kg): {rec.weight:.2f}",
            f"Density: {rec.density_kg_per_m3} kg/m³",
            f"H: {rec.h or ''}  R: {rec.r or ''}  LC: {rec.lc or ''}",
        ]
        return "\n".join(lines)