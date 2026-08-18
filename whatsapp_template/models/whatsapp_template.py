import json
import re
from odoo import models, fields, api, _
from datetime import datetime, timedelta
import logging
import requests
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class TemplateWhatsapp(models.Model):
    _name = 'template.whatsapp'
    _description = 'Template Whatsapp'
    _rec_name = 'model_id'

    model_id = fields.Many2one(
        'ir.model',
        string="Model",
        ondelete='cascade',
        required=True,
        default=lambda self: self.env['ir.model'].search([('model', '=', 'res.partner')], limit=1)
    )

    customer_ids = fields.Many2many(
        'res.partner',
        'template_whatsapp_partner_rel',
        'template_id',
        'partner_id',
        string="Customers",
        help="Select specific customers to send messages. Leave empty to send to all customers."
    )

    message = fields.Char(string="Message", help="Set dynamic message using {{customer_name}}.")
    attachment_ids = fields.Many2many('ir.attachment')
    show_attachment = fields.Boolean(compute='_compute_show_attachment', store=True)

    @api.depends('model_id')
    def _compute_show_attachment(self):
        for record in self:
            if record.model_id and record.model_id.model == 'project.project':
                record.show_attachment = True
            else:
                record.attachment_ids = [(5, 0, 0)]
                record.show_attachment = False

    def action_save_template(self):
        self.ensure_one()
        self.write({'message': self.message})
        return {'type': 'ir.actions.act_window_close'}

    def action_send_bulk_message(self):
        self.ensure_one()
        if not self.message:
            raise UserError(_("Please enter a message before sending bulk messages."))

        if self.customer_ids:
            partners = self.customer_ids.read(['id', 'name', 'phone', 'mobile'])
        else:
            partners = self.env['res.partner'].search_read(
                domain=['|', ('phone', '!=', False), ('mobile', '!=', False)],
                fields=['id', 'name', 'phone', 'mobile'],
            )

        if not partners:
            raise UserError(_("No customers found to send messages."))

        success_count = 0
        failed_count = 0
        failed_customers = []

        for partner in partners:
            phone_number = partner['phone'] or partner['mobile']
            if not phone_number:
                failed_count += 1
                failed_customers.append(partner['name'])
                continue

            try:
                variables = {'customer_name': partner['name']}
                self.send_message(phone_number, variables)
                success_count += 1
            except Exception:
                failed_count += 1
                failed_customers.append(partner['name'])

        summary_message = (
            f"Bulk WhatsApp Message Summary:\n"
            f"✓ Successfully sent: {success_count}\n"
            f"✗ Failed: {failed_count}"
        )

        if failed_customers:
            summary_message += "\n\nFailed customers:\n" + "\n".join(failed_customers[:10])
            if len(failed_customers) > 10:
                summary_message += f"\n... and {len(failed_customers) - 10} more"

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Bulk Message Sent'),
                'message': summary_message,
                'type': 'success' if success_count > 0 else 'warning',
                'sticky': True,
            }
        }

    def send_message(self, to_number, variables=None):
        self.ensure_one()
        rendered_message = self.message or ""
        if variables and isinstance(variables, dict):
            for var_name, var_value in variables.items():
                rendered_message = rendered_message.replace(f'{{{{{var_name}}}}}', str(var_value))
                rendered_message = rendered_message.replace(f'{{{var_name}}}', str(var_value))

        if variables and 'customer' in variables:
            customer = variables['customer']
            if hasattr(customer, 'name'):
                rendered_message = rendered_message.replace('{{customer.name}}', customer.name)
                rendered_message = rendered_message.replace('{customer.name}', customer.name)

        phone_number = re.sub(r'\+\d{1,3}\s*', '', str(to_number or '')).replace(" ", "")
        config_data = self.get_whatsapp_configuration()
        if not config_data:
            return
        base_url = f"http://{config_data['ip_address']}:{config_data['port']}/api/{config_data['session']}"
        try:
            token_url = f"{base_url}/{config_data['security_key']}/generate-token"
            token_response = requests.post(token_url)
            token_response.raise_for_status()
            token = token_response.json().get("token")
            if not token:
                return
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
                "Accept": "application/json"
            }
            message_url = f"{base_url}/send-message"
            attachment_url = f"{base_url}/send-file-base64"

            self._send_whatsapp_message(message_url, headers, phone_number, rendered_message)
            if self.attachment_ids:
                self._send_whatsapp_with_attachments(attachment_url, headers, phone_number, self.attachment_ids)
        except Exception as e:
            _logger.error(f"WhatsApp notification error: {e}")

    def get_whatsapp_configuration(self):
        config = self.env['manager.configuration'].search([], limit=1, order="id desc")
        if not config:
            raise UserError(_("No WhatsApp Configuration found! Please set up Configuration Manager."))
        return {
            'session': config.instance,
            'security_key': config.token,
            'ip_address': config.ip_address,
            'port': config.port
        }

    def _send_whatsapp_with_attachments(self, attachment_url, headers, phone_number, attachments):
        for attachment in attachments:
            attachment_sudo = attachment.sudo()
            if not attachment_sudo.datas:
                continue
            base64_string = attachment_sudo.datas.decode('utf-8')
            file_url = f"data:{attachment_sudo.mimetype};base64,{base64_string}"
            payload = {
                "phone": phone_number,
                "isGroup": False,
                "isViewOnce": False,
                "isLid": False,
                "fileName": attachment_sudo.name,
                "base64": file_url,
                "public": True
            }
            response = requests.post(attachment_url, headers=headers, json=payload)
            response.raise_for_status()

    def _send_whatsapp_message(self, message_url, headers, phone_number, message):
        payload = {
            "phone": phone_number,
            "isGroup": False,
            "isNewsletter": False,
            "isLid": False,
            "message": message,
            "sanitize": False
        }
        response = requests.post(message_url, json=payload, headers=headers)
        response.raise_for_status()


class NewMemberTemplate(models.Model):
    _name = 'new.member.template'
    _description = 'New Member Welcome Template'

    name = fields.Char(string="Template Name", required=True, default="New Member Welcome")
    message = fields.Text(string="Welcome Message", required=True,
                          help="Use {{member_name}} for member name, {{phone}} for phone number")
    attachment_ids = fields.Many2many('ir.attachment', string="Attachments")
    active = fields.Boolean(string="Active", default=True)

    def send_welcome_message(self, partner):
        """Send welcome message to new member"""
        self.ensure_one()
        if not partner.phone and not partner.mobile:
            return False

        phone_number = partner.phone or partner.mobile
        rendered_message = self.message.replace('{{member_name}}', partner.name or '')
        rendered_message = rendered_message.replace('{{phone}}', phone_number or '')

        try:
            config_data = self._get_whatsapp_config()
            base_url = f"http://{config_data['ip_address']}:{config_data['port']}/api/{config_data['session']}"
            token = self._generate_token(base_url, config_data['security_key'])
            if not token:
                return False

            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
                "Accept": "application/json"
            }

            cleaned_phone = re.sub(r'\+\d{1,3}\s*', '', str(phone_number)).replace(" ", "")
            message_url = f"{base_url}/send-message"
            attachment_url = f"{base_url}/send-file-base64"

            self._send_message(message_url, headers, cleaned_phone, rendered_message)
            if self.attachment_ids:
                self._send_attachments(attachment_url, headers, cleaned_phone, self.attachment_ids)
            return True
        except Exception as e:
            _logger.error(f"Failed to send welcome message: {e}")
            return False

    def _get_whatsapp_config(self):
        config = self.env['manager.configuration'].search([], limit=1, order="id desc")
        if not config:
            raise UserError(_("No WhatsApp Configuration found!"))
        return {
            'session': config.instance,
            'security_key': config.token,
            'ip_address': config.ip_address,
            'port': config.port
        }

    def _generate_token(self, base_url, security_key):
        token_url = f"{base_url}/{security_key}/generate-token"
        response = requests.post(token_url)
        response.raise_for_status()
        return response.json().get("token")

    def _send_message(self, url, headers, phone, message):
        payload = {
            "phone": phone,
            "isGroup": False,
            "isNewsletter": False,
            "isLid": False,
            "message": message,
            "sanitize": False
        }
        requests.post(url, json=payload, headers=headers).raise_for_status()

    def _send_attachments(self, url, headers, phone, attachments):
        for attachment in attachments:
            if not attachment.datas:
                continue
            payload = {
                "phone": phone,
                "isGroup": False,
                "fileName": attachment.name,
                "base64": f"data:{attachment.mimetype};base64,{attachment.datas.decode('utf-8')}",
                "public": True
            }
            requests.post(url, headers=headers, json=payload).raise_for_status()


# Tracking system for sent reminders
class ValidityReminderLog(models.Model):
    _name = 'validity.reminder.log'
    _description = 'Validity Reminder Log'
    _rec_name = 'partner_id'

    partner_id = fields.Many2one('res.partner', string="Partner", required=True, ondelete='cascade')
    membership_stop = fields.Date(string="Membership Expiry Date", required=True)
    reminder_sent_date = fields.Date(string="Reminder Sent Date", default=fields.Date.today)
    template_id = fields.Many2one('validity.reminder.template', string="Template Used")

    _sql_constraints = [
        ('unique_partner_expiry', 'unique(partner_id, membership_stop)',
         'Reminder already sent for this member and expiry date!')
    ]


class ValidityReminderTemplate(models.Model):
    _name = 'validity.reminder.template'
    _description = 'Membership Validity Reminder Template'

    name = fields.Char(string="Template Name", required=True, default="Validity Reminder")
    message = fields.Text(string="Reminder Message", required=True,
                          help="Use {{member_name}}, {{expiry_date}} for dynamic content")
    attachment_ids = fields.Many2many('ir.attachment', string="Attachments")
    days_before_expiry = fields.Integer(string="Days Before Expiry", default=30,
                                        help="Send reminder this many days before membership expires")
    active = fields.Boolean(string="Active", default=True)

    def action_send_validity_reminders(self):
        """Send validity reminders - can be called from button or cron"""
        success_count = 0
        failed_count = 0
        total_partners = 0
        skipped_count = 0

        for template in self:
            if not template.active:
                continue

            today = fields.Date.today()
            target_date = today + timedelta(days=template.days_before_expiry)

            # Find partners whose membership is expiring
            partners = self.env['res.partner'].search([
                ('membership_stop', '>=', today),
                ('membership_stop', '<=', target_date),
                '|', ('phone', '!=', False), ('mobile', '!=', False)
            ])

            total_partners += len(partners)

            for partner in partners:
                try:
                    # Check if reminder already sent for this expiry date
                    existing_log = self.env['validity.reminder.log'].search([
                        ('partner_id', '=', partner.id),
                        ('membership_stop', '=', partner.membership_stop)
                    ], limit=1)

                    if existing_log:
                        _logger.info(
                            f"Reminder already sent to {partner.name} for expiry date {partner.membership_stop}")
                        skipped_count += 1
                        continue

                    # Send reminder
                    if template.send_validity_reminder(partner):
                        # Log the sent reminder
                        (self.env['validity.reminder.log'].
                        create({
                            'partner_id': partner.id,
                            'membership_stop': partner.membership_stop,
                            'template_id': template.id
                        }))
                        success_count += 1
                    else:
                        failed_count += 1
                except Exception as e:
                    _logger.error(f"Failed to send reminder to {partner.name}: {e}")
                    failed_count += 1

        if self._context.get('from_button'):
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Validity Reminders Sent'),
                    'message': f'Found {total_partners} members.\nSuccess: {success_count}\nSkipped (already sent): {skipped_count}\nFailed: {failed_count}',
                    'type': 'success' if success_count > 0 else 'info',
                    'sticky': True,
                }
            }

    def send_validity_reminder(self, partner):
        """Send validity reminder to member"""
        self.ensure_one()
        if not partner.phone and not partner.mobile:
            return False

        phone_number = partner.phone or partner.mobile
        expiry_date = partner.membership_stop.strftime('%d/%m/%Y') if partner.membership_stop else 'N/A'

        rendered_message = self.message.replace('{{member_name}}', partner.name or '')
        rendered_message = rendered_message.replace('{{expiry_date}}', expiry_date)

        try:
            config_data = self._get_whatsapp_config()
            base_url = f"http://{config_data['ip_address']}:{config_data['port']}/api/{config_data['session']}"
            token = self._generate_token(base_url, config_data['security_key'])
            if not token:
                return False

            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
                "Accept": "application/json"
            }

            cleaned_phone = re.sub(r'\+\d{1,3}\s*', '', str(phone_number)).replace(" ", "")
            message_url = f"{base_url}/send-message"
            attachment_url = f"{base_url}/send-file-base64"

            self._send_message(message_url, headers, cleaned_phone, rendered_message)
            if self.attachment_ids:
                self._send_attachments(attachment_url, headers, cleaned_phone, self.attachment_ids)

            return True
        except Exception as e:
            _logger.error(f"Failed to send validity reminder: {e}")
            return False

    def _get_whatsapp_config(self):
        config = self.env['manager.configuration'].search([], limit=1, order="id desc")
        if not config:
            raise UserError(_("No WhatsApp Configuration found!"))
        return {
            'session': config.instance,
            'security_key': config.token,
            'ip_address': config.ip_address,
            'port': config.port
        }

    def _generate_token(self, base_url, security_key):
        token_url = f"{base_url}/{security_key}/generate-token"
        response = requests.post(token_url)
        response.raise_for_status()
        return response.json().get("token")

    def _send_message(self, url, headers, phone, message):
        payload = {
            "phone": phone,
            "isGroup": False,
            "message": message,
            "sanitize": False
        }
        requests.post(url, json=payload, headers=headers).raise_for_status()

    def _send_attachments(self, url, headers, phone, attachments):
        for attachment in attachments:
            if not attachment.datas:
                continue
            payload = {
                "phone": phone,
                "isGroup": False,
                "fileName": attachment.name,
                "base64": f"data:{attachment.mimetype};base64,{attachment.datas.decode('utf-8')}",
                "public": True
            }
            requests.post(url, headers=headers, json=payload).raise_for_status()


class MembershipInvoice(models.TransientModel):
    _inherit = "membership.invoice"

    def membership_invoice(self):
        """Override to send WhatsApp message when membership invoice is created"""
        # Get partners before creating invoice
        partners = self.env['res.partner'].browse(self._context.get('active_ids'))

        # Call original method to create invoice
        result = super(MembershipInvoice, self).membership_invoice()

        # Send WhatsApp messages using new.member.template
        template = self.env['new.member.template'].search([('active', '=', True)], limit=1)

        if template:
            for partner in partners:
                # Refresh to get latest data
                partner.invalidate_recordset(['membership_stop'])

                phone = partner.phone or partner.mobile

                if phone:
                    try:
                        _logger.info(f"Sending membership invoice message to {partner.name}")
                        template.send_welcome_message(partner)
                    except Exception as e:
                        _logger.error(f"Failed to send membership message to {partner.name}: {e}")

        return result


class ResPartner(models.Model):
    _inherit = 'res.partner'

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to send welcome message to new members"""
        partners = super(ResPartner, self).create(vals_list)

        # Use new.member.template for welcome messages
        template = self.env['new.member.template'].search([('active', '=', True)], limit=1)

        if template:
            for partner in partners:
                phone = partner.phone or partner.mobile

                if phone:
                    try:
                        _logger.info(f"Sending welcome message to new member: {partner.name}")
                        template.send_welcome_message(partner)
                    except Exception as e:
                        _logger.error(f"Failed to send welcome message to {partner.name}: {e}")

        return partners

    def write(self, vals):
        """Override write to send message ONLY when membership_stop is updated"""
        # Track old membership_stop values ONLY
        old_membership_stop = {}
        for partner in self:
            old_membership_stop[partner.id] = partner.membership_stop

        # Perform the update
        result = super(ResPartner, self).write(vals)

        # Send WhatsApp message ONLY if membership_stop was updated
        if 'membership_stop' in vals:
            template = self.env['new.member.template'].search([('active', '=', True)], limit=1)

            if template:
                for partner in self:
                    old_stop = old_membership_stop.get(partner.id)
                    new_stop = partner.membership_stop

                    # Send message if membership_stop actually changed to a new date
                    if old_stop != new_stop and new_stop:
                        phone = partner.phone or partner.mobile

                        if phone:
                            try:
                                _logger.info(f"Membership updated for {partner.name}: {old_stop} -> {new_stop}")
                                template.send_welcome_message(partner)
                            except Exception as e:
                                _logger.error(f"Failed to send message to {partner.name}: {e}")

        return result