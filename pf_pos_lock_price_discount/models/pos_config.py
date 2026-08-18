# -*- coding: utf-8 -*-
from odoo import models, fields, api
import secrets

class PosConfig(models.Model):
    _inherit = 'pos.config'

    price_lock_password = fields.Char(string='Price Lock Password')
    discount_lock_password = fields.Char(string='Discount Lock Password')
    lock_price = fields.Boolean(string='Lock Price', default=False)
    lock_discount = fields.Boolean(string='Lock Discount', default=False)

    allow_barcode_price_lock = fields.Boolean(string="Allow Barcode Price Lock", default=False)
    allow_barcode_discount_lock = fields.Boolean(string="Allow Barcode Discount Lock", default=False)

    price_lock_barcode_code = fields.Char(string="Price Lock Barcode Code")
    discount_lock_barcode_code = fields.Char(string="Discount Lock Barcode Code")

    allow_barcode_manager_lock = fields.Boolean(string="Manager Barcode to Remove Item from Cart", default=False)
    manager_lock_barcode_code = fields.Char(string="Manager Lock Barcode Code")

    # NEW: Refund barcode fields
    allow_barcode_refund_lock = fields.Boolean(string="Manager Barcode for Refunds", default=False)
    refund_lock_barcode_code = fields.Char(string="Refund Lock Barcode Code")

    def _get_pos_config_fields(self):
        """Extend to include lock fields in POS frontend"""
        fields = super(PosConfig, self)._get_pos_config_fields()
        fields.extend([
            'lock_price',
            'lock_discount',
            'price_lock_password',
            'discount_lock_password',
            'allow_barcode_price_lock',
            'allow_barcode_discount_lock',
            'price_lock_barcode_code',
            'discount_lock_barcode_code',
            'allow_barcode_manager_lock',
            'manager_lock_barcode_code',
            'allow_barcode_refund_lock',  # NEW
            'refund_lock_barcode_code'    # NEW
        ])
        return fields


# -*- coding: utf-8 -*-
from odoo import models, api


class PosSession(models.Model):
    _inherit = 'pos.session'

    def _loader_params_res_users(self):
        """Add groups_id field to user data loader"""
        result = super()._loader_params_res_users()

        # Ensure groups_id is in the fields list
        if 'groups_id' not in result['search_params']['fields']:
            result['search_params']['fields'].append('groups_id')

        return result

    def _get_pos_ui_res_users(self, params):
        """Add is_manager and role fields based on Odoo's POS groups"""
        users = super()._get_pos_ui_res_users(params)

        # Use Odoo's built-in POS manager group
        manager_group = self.env.ref('point_of_sale.group_pos_manager', raise_if_not_found=False)
        user_group = self.env.ref('point_of_sale.group_pos_user', raise_if_not_found=False)

        for user_data in users:
            user_record = self.env['res.users'].browse(user_data['id'])

            # Check if user is POS Manager (Administrator)
            is_manager = False
            if manager_group and user_record:
                is_manager = manager_group.id in user_record.groups_id.ids

            # Add manager info to user data
            user_data['is_manager'] = is_manager
            user_data['role'] = 'manager' if is_manager else 'user'

            # Optional: Add detailed group info for debugging
            user_data[
                'has_pos_user_group'] = user_group and user_group.id in user_record.groups_id.ids if user_group and user_record else False
            user_data['has_pos_manager_group'] = is_manager

        return users