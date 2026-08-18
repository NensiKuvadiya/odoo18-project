from odoo import models, fields, api
import json
from ast import literal_eval


class ProjectProjectExt(models.Model):
    _inherit = 'project.project'
    _description = 'Project Project Extension'

    def _get_stat_buttons(self):
        buttons = super(ProjectProjectExt, self)._get_stat_buttons()
        buttons.append({
            'icon': 'fa fa-list',
            'number': self.account_id.balance,
            'text': self.env._('Materials'),
            'action_type': 'object',
            'action': 'action_view_stock_serials',
            'additional_context': json.dumps({
                'active_id': self.id,
            }),
            'show': 25,
            'sequence': 456,
        })
        return buttons

    def get_panel_data(self):
        panel_data = super().get_panel_data()
        self.ensure_one()
        if not self.env.user.has_group('project.group_project_user'):
            return {}
        show_profitability = self._show_profitability()
        panel_data = {
            'user': self._get_user_values(),
            'buttons': sorted(self._get_stat_buttons(), key=lambda k: k['sequence']),
            'currency_id': self.currency_id.id,
            'show_project_profitability_helper': show_profitability and self._show_profitability_helper(),
            'show_milestones': self.allow_milestones,
        }
        if self.allow_milestones:
            panel_data['milestones'] = self._get_milestones()
        if show_profitability:
            profitability_items = self.with_context(active_test=False)._get_profitability_items()
            if self._get_profitability_sequence_per_invoice_type() and profitability_items and 'revenues' in profitability_items and 'costs' in profitability_items:  # sort the data values
                profitability_items['revenues']['data'] = sorted(profitability_items['revenues']['data'], key=lambda k: k['sequence'])
                profitability_items['costs']['data'] = sorted(profitability_items['costs']['data'], key=lambda k: k['sequence'])
            panel_data['profitability_items'] = profitability_items
            panel_data['profitability_labels'] = self._get_profitability_labels()
            buttons = panel_data.get('buttons', [])
            button_with_sequence = next((btn for btn in buttons if btn.get('sequence') == 456), None)
            if button_with_sequence:
                if panel_data.get("profitability_items", {}).get("costs", {}).get('total',{}):
                    revenues_data = panel_data.get("profitability_items", {}).get("costs", {}).get('total',{})
                    materials_item = revenues_data.get("billed")
                    if materials_item:
                        button_with_sequence['number']  = round(materials_item, 2)
                    else:
                        button_with_sequence['number'] = 0
                else:
                    button_with_sequence['number'] = 0
        return panel_data

    def action_view_stock_serials(self):

        # Initialize an empty recordset to store all outgoing pickings
        all_outgoing_pickings = self.env['stock.picking']

        # Get outgoing pickings from sale order(s)
        sale_id = self.sale_order_id
        for sale in sale_id:
            picking_ids = sale.picking_ids.filtered(lambda l: l.picking_type_id.code == 'outgoing')
            all_outgoing_pickings |= picking_ids

        # Get outgoing pickings from project
        picking_delivery = self.env['stock.picking'].search([
            ('project_id', '=', self.id),
            ('picking_type_id.code', '=', 'outgoing')
        ])

        # Combine both sets of pickings
        combined_pickings = all_outgoing_pickings | picking_delivery

        account_id_str = str(self.account_id.id)
        pickings_with_analytic = self.env['stock.picking'].search([
            ('move_ids.delivery_analytic_distribution', 'like', account_id_str)
        ])

        # Use the filtered pickings with analytic distributions
        picking_id_list = pickings_with_analytic | combined_pickings
        scraps = self.env['stock.scrap'].search([('picking_id', '=', self.id)])
        domain = [('id', 'in', (picking_id_list.move_ids).stock_valuation_layer_ids.ids)]
        action = self.env["ir.actions.actions"]._for_xml_id("stock_account.stock_valuation_layer_action")
        context = literal_eval(action['context'])
        context.update(self.env.context)
        context['no_at_date'] = True
        return dict(action, domain=domain, context=context)
