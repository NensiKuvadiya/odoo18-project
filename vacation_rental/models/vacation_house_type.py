from odoo import models, fields, api


class VacationPropertyType(models.Model):
    _name = 'vacation.property.type'
    _description = 'Vacation Property Type Master'
    _order = 'sequence, name'

    name = fields.Char(string='Property Type Name', required=True, translate=True)
    code = fields.Char(string='Code', required=True,
                       help='Unique code for property type (e.g., house, camping, walk_in)')
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(string='Active', default=True)
    description = fields.Text(string='Description')
    color = fields.Integer(string='Color Index', default=0)

    # Icon for display
    icon = fields.Char(string='Icon', default='fa-home',
                       help='FontAwesome icon class (e.g., fa-home, fa-tree, fa-walking)')

    # Configuration flags
    requires_house_type = fields.Boolean(string='Requires House Type', default=False,
                                         help='If checked, house_type field will be required for this property type')
    requires_capacity = fields.Boolean(string='Requires Capacity', default=False)
    requires_price = fields.Boolean(string='Requires Base Price', default=False)

    # Counting
    property_count = fields.Integer(string='Properties', compute='_compute_property_count')

    _sql_constraints = [
        ('code_unique', 'unique(code)', 'Property type code must be unique!'),
    ]

    def _compute_property_count(self):
        for rec in self:
            rec.property_count = self.env['vacation.house'].search_count([
                ('property_type_id', '=', rec.id)
            ])

    def action_view_properties(self):
        """View all properties of this type"""
        self.ensure_one()
        return {
            'name': f'{self.name} Properties',
            'type': 'ir.actions.act_window',
            'res_model': 'vacation.house',
            'view_mode': 'list,kanban,form',
            'domain': [('property_type_id', '=', self.id)],
            'context': {'default_property_type_id': self.id}
        }