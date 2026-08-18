# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class ReceivePackageWizard(models.TransientModel):
    _name = 'receive.package.wizard'
    _description = 'Receive Package Wizard'

    package_ids = fields.Many2many(
        'freight.package',
        string='Packages to Receive',
        required=True
    )
    
    receive_date = fields.Date(
        string='Receive Date',
        default=fields.Date.context_today,
        required=True
    )
    
    notes = fields.Text(string='Notes')

    def action_receive_packages(self):
        """Mark packages as received"""
        self.ensure_one()
        
        if not self.package_ids:
            raise ValidationError(_('Please select at least one package to receive.'))
        
        # Check packages are shipped
        not_shipped = self.package_ids.filtered(lambda p: p.shipping_status != 'shipped')
        if not_shipped:
            raise ValidationError(_(
                'Following packages are not shipped yet: %s'
            ) % ', '.join(not_shipped.mapped('name')))
        
        # Update package status
        self.package_ids.write({
            'shipping_status': 'received',
        })
        
        # Add notes to packages
        if self.notes:
            for package in self.package_ids:
                package.message_post(
                    body=_('Package received on %s. Notes: %s') % (
                        self.receive_date.strftime('%Y-%m-%d'),
                        self.notes
                    )
                )
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('%s package(s) marked as received.') % len(self.package_ids),
                'type': 'success',
                'sticky': False,
            }
        }
