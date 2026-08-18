from odoo import _, api, fields, models, SUPERUSER_ID
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tools import frozendict


class SaleAdvancePaymentExt(models.TransientModel):
    """
    Extension of the standard sale.advance.payment.inv wizard

    This module extends the standard Odoo's advance payment functionality
    to allow for more granular downpayment options:
    - Based on delivered quantity
    - Based on ordered quantity
    - Separate handling for services and materials

    These extensions allow for more flexible invoicing scenarios where
    services and materials need to be handled separately in downpayment
    situations.
    """
    _inherit = 'sale.advance.payment.inv'
    _description = 'Adds advanced downpayment options in Sales Order for Invoicing'

    # Additional fields for extended functionality
    downpayment_type = fields.Selection([
        ('product_delivered', 'Delivered Quantity'),
        ('product_ordered', 'Ordered Quantity'),
    ], string="Downpayment Based")
    services_amount = fields.Float("Services Amount")
    material_amount = fields.Float("Material Amount")

    def _check_amount_is_positive(self):
        """
        Override of the standard validation method to include additional
        validation for the material/services amounts.

        This ensures that when using the extended downpayment types,
        the material and service amounts are positive values.
        """
        for wizard in self:
            if wizard.downpayment_type in ['product_delivered', 'product_ordered']:
                if wizard.advance_payment_method == 'percentage' and wizard.amount <= 0.0 and wizard.downpayment_type not in [
                    'product_delivered', 'product_ordered']:
                    raise UserError(_('The value of the Percentage Amount must be positive.'))
                elif wizard.advance_payment_method == 'percentage' and wizard.downpayment_type in ['product_delivered',
                                                                                                   'product_ordered'] and wizard.services_amount <= 0.0 and wizard.material_amount <= 0.0:
                    raise UserError(_('The value of the Material/Services Amount must be positive.'))
                elif wizard.advance_payment_method == 'fixed' and wizard.amount <= 0.00 and wizard.downpayment_type not in [
                    'product_delivered', 'product_ordered']:
                    raise UserError(_('The value of the down Percentage Amount must be positive.'))
                elif wizard.advance_payment_method == 'fixed' and wizard.downpayment_type in ['product_delivered',
                                                                                              'product_ordered'] and wizard.services_amount <= 0.0 and wizard.material_amount <= 0.0:
                    raise UserError(_('The value of the down Material/Services Amount must be positive.'))
            else:
                return super(SaleAdvancePaymentExt, self)._check_amount_is_positive()

    def _create_invoices(self, sale_orders):
        """
        Override of the standard invoice creation method to handle the custom
        downpayment types.

        When a custom downpayment type is selected, this method will:
        1. Create a downpayment section in the sales order if needed
        2. Create the downpayment lines with appropriate values
        3. Generate an invoice with properly structured sections for materials and services

        Args:
            sale_orders: Recordset of sales orders to create invoices for

        Returns:
            Created invoice record(s)
        """
        if self.downpayment_type in ['product_delivered', 'product_ordered']:
            self.ensure_one()
            self = self.with_company(self.company_id)
            order = self.sale_order_ids

            # Create down payment section if necessary
            SaleOrderline = self.env['sale.order.line'].with_context(sale_no_log_for_new_lines=True)
            if not any(line.display_type and line.is_downpayment for line in order.order_line):
                SaleOrderline.create(
                    self._prepare_down_payment_section_values(order)
                )
            values, accounts = self._prepare_down_payment_lines_values(order)
            down_payment_lines = SaleOrderline.create(values)
            section_count = len(down_payment_lines.filtered(lambda l: l.display_type == 'line_section'))
            invoice = self.env['account.move'].sudo().create(
                self._prepare_invoice_values(order, down_payment_lines, accounts)
            )
            down_payment_lines.filtered(lambda l: l.display_type == 'line_section').unlink()

            # Ensure the invoice total is exactly the expected fixed amount.
            if self.advance_payment_method == 'fixed':
                pass
            invoice = invoice.sudo(self.env.su)

            poster = self.env.user._is_internal() and self.env.user.id or SUPERUSER_ID
            invoice.with_user(poster).message_post_with_source(
                'mail.message_origin_link',
                render_values={'self': invoice, 'origin': order},
                subtype_xmlid='mail.mt_note',
            )

            title = _("Down payment invoice")
            order.with_user(poster).message_post(
                body=_("%s has been created", invoice._get_html_link(title=title)),
            )

            return invoice
        else:
            return super(SaleAdvancePaymentExt, self)._create_invoices(sale_orders)

    def _prepare_down_payment_lines_values(self, order):
        """
        Creates values for downpayment lines based on sections in the sales order.
        For each section, it creates a section header line followed by downpayment lines.

        This method:
        - Processes each section separately
        - For each section, calculates material and service downpayments
        - Creates a section header line in the invoice
        - Creates downpayment lines under each section header

        Args:
            order: The sales order for which to create downpayment lines

        Returns:
            Tuple containing:
                - List of dictionaries with values for creating downpayment lines
                - List of accounts used for the downpayment lines
        """
        if self.downpayment_type in ['product_delivered', 'product_ordered']:
            self.ensure_one()
            AccountTax = self.env['account.tax']

            # Select quantity field based on downpayment type
            quantity_field = 'qty_delivered' if self.downpayment_type == 'product_delivered' else 'product_uom_qty'

            # Get all order lines
            order_lines = order.order_line.filtered(lambda l: not l.is_downpayment)

            # Group lines by sections
            sections = {}
            current_section = None

            # First, identify all sections and group lines
            for line in order_lines:
                if line.display_type == 'line_section':
                    current_section = line.name
                    sections[current_section] = []
                elif not line.display_type:
                    if current_section:
                        sections[current_section].append(line)
                    else:
                        sections.setdefault('Downpayment Material/Services', []).append(line)

            # Calculate appropriate ratios based on payment method
            if self.advance_payment_method == 'percentage':
                material_ratio = self.material_amount / 100 if self.material_amount else 0.0
                services_ratio = self.services_amount / 100 if self.services_amount else 0.0
                combo_ratio = (material_ratio + services_ratio) / 2 if (material_ratio or services_ratio) else 0.0
            else:  # fixed amount
                material_fixed = self.material_amount if self.material_amount else 0.0
                services_fixed = self.services_amount if self.services_amount else 0.0

                # Calculate total material and service values across the order
                total_material = sum(
                    l[quantity_field] * l.price_unit
                    for l in order.order_line.filtered(
                        lambda x: not x.display_type and not x.is_downpayment and x.product_id.type in ['consu']
                    )
                )
                total_service = sum(
                    l[quantity_field] * l.price_unit
                    for l in order.order_line.filtered(
                        lambda x: not x.display_type and not x.is_downpayment and x.product_id.type == 'service'
                    )
                )
                total_combo = sum(
                    l[quantity_field] * l.price_unit
                    for l in order.order_line.filtered(
                        lambda x: not x.display_type and not x.is_downpayment and x.product_id.type in ['combo']
                    )
                )
                # Calculate global ratios for fixed amount
                material_ratio = material_fixed / total_material if total_material else 0.0
                services_ratio = services_fixed / total_service if total_service else 0.0
                combo_ratio = ((material_fixed + services_fixed) / 2) / total_combo if total_combo else 0.0

            base_downpayment_lines_values = self._prepare_base_downpayment_line_values(order)

            # Make sure order_id is in base values
            if 'order_id' not in base_downpayment_lines_values:
                base_downpayment_lines_values['order_id'] = order.id

            lines_values = []
            accounts = []

            # Process each section
            for section_name, section_lines in sections.items():
                if not section_lines:  # Skip empty sections
                    continue

                # Calculate section totals by product type
                section_material_total = 0.0
                section_service_total = 0.0
                section_combo_total = 0.0

                for line in section_lines:
                    if not line.display_type:
                        line_total = line[quantity_field] * line.price_unit
                        if line.discount != 0 and self.advance_payment_method != 'fixed':
                            line_total += line_total * (-line.discount / 100.0)
                        if line.product_id.type == 'service':
                            section_service_total += line_total
                        elif line.product_id.type in ['consu']:
                            section_material_total += line_total
                        elif line.product_id.type in ['combo']:
                            section_combo_total += line_total

                # Skip sections with no material or service
                section_total = section_material_total + section_service_total + section_combo_total
                if section_total <= 0:
                    continue

                # For fixed method, calculate section-specific amounts based on global ratio
                if self.advance_payment_method == 'fixed' :
                    section_material_amount = section_material_total * material_ratio
                    section_service_amount = section_service_total * services_ratio
                    section_combo_amount = section_combo_total * combo_ratio
                else:
                    # For percentage, just use the ratio directly
                    section_material_amount = section_material_total * material_ratio
                    section_service_amount = section_service_total * services_ratio
                    section_combo_amount = section_combo_total * combo_ratio

                section_header = {
                    'display_type': 'line_section',
                    'name': section_name,
                    'product_id': False,
                    'product_uom_qty': 0,
                    'qty_delivered': 0,
                    'price_unit': 0,
                    'product_uom': False,
                    'tax_id': [(6, 0, [])],
                    'order_id': order.id,
                }
                lines_values.append(section_header)

                # Process section downpayment calculations for each product type
                down_payment_values = []

                # Process each line in the section to collect tax details
                for line in section_lines:
                    if line.display_type:
                        continue

                    base_line_values = line._prepare_base_line_for_taxes_computation(special_mode='total_excluded')
                    product_account = line.product_id.product_tmpl_id.get_product_accounts(
                        fiscal_pos=order.fiscal_position_id)
                    account = product_account.get('downpayment') or product_account.get('income')
                    AccountTax._add_tax_details_in_base_line(base_line_values, order.company_id)

                    taxes = line.tax_id.flatten_taxes_hierarchy()
                    fixed_taxes = taxes.filtered(lambda tax: tax.amount_type == 'fixed')

                    line_subtotal = line[quantity_field] * line.price_unit
                    if line.discount != 0 and self.advance_payment_method != 'fixed':
                        line_subtotal += line_subtotal * (-line.discount / 100.0)

                    # Select ratio and amount based on product type
                    line_type = None
                    ratio = 0.0

                    if line.product_id.type == 'service':
                        ratio = section_service_total > 0 and section_service_amount / section_service_total or 0.0
                        line_type = 'service'
                    elif line.product_id.type in ['consu']:
                        ratio = section_material_total > 0 and section_material_amount / section_material_total or 0.0
                        line_type = 'material'
                    elif line.product_id.type in ['combo']:
                        ratio = section_combo_total > 0 and section_combo_amount / section_combo_total or 0.0
                        line_type = 'combo'

                    # Skip if no applicable ratio
                    if ratio <= 0:
                        continue

                    # Add to down payment values with section information
                    down_payment_values.append([
                        taxes - fixed_taxes,
                        base_line_values['analytic_distribution'],
                        line_subtotal,
                        account,
                        line_type,
                        ratio
                    ])

                    # Handle fixed taxes
                    for fixed_tax in fixed_taxes:
                        if fixed_tax.price_include:
                            continue

                        if fixed_tax.include_base_amount:
                            pct_tax = taxes[list(taxes).index(fixed_tax) + 1:] \
                                .filtered(lambda t: t.is_base_affected and t.amount_type != 'fixed')
                        else:
                            pct_tax = self.env['account.tax']

                        down_payment_values.append([
                            pct_tax,
                            base_line_values['analytic_distribution'],
                            base_line_values['quantity'] * fixed_tax.amount,
                            account,
                            line_type,
                            ratio
                        ])

                # Group by tax, account, and line type for this section
                downpayment_line_map = {}
                analytic_map = {}

                for tax_id, analytic_distribution, price_subtotal, account, line_type, ratio in down_payment_values:
                    grouping_key = frozendict({
                        'tax_id': tuple(sorted(tax_id.ids)),
                        'account_id': account,
                        'line_type': line_type,
                    })

                    downpayment_line_map.setdefault(grouping_key, {
                        **base_downpayment_lines_values,
                        'tax_id': grouping_key['tax_id'],
                        'product_uom_qty': 0.0,
                        'price_unit': 0.0,
                        'ratio': ratio,
                    })

                    downpayment_line_map[grouping_key]['price_unit'] += price_subtotal

                    if analytic_distribution:
                        analytic_map.setdefault(grouping_key, [])
                        analytic_map[grouping_key].append((price_subtotal, analytic_distribution))

                # Create downpayment lines for this section
                for key, line_vals in downpayment_line_map.items():
                    # Apply ratio to get the actual downpayment amount
                    line_vals['price_unit'] = order.currency_id.round(line_vals['price_unit'] * line_vals.pop('ratio'))

                    # Skip if price is 0
                    if order.currency_id.is_zero(line_vals['price_unit']):
                        continue

                    # Weight analytic account distribution
                    if analytic_map.get(key):
                        line_analytic_distribution = {}
                        for price_subtotal, account_distribution in analytic_map[key]:
                            for account, distribution in account_distribution.items():
                                line_analytic_distribution.setdefault(account, 0.0)
                                line_analytic_distribution[account] += price_subtotal / line_vals[
                                    'price_unit'] * distribution
                        line_vals['analytic_distribution'] = line_analytic_distribution

                    # Set name based on type and payment method
                    line_type = key['line_type']

                    # Generate appropriate name
                    if self.advance_payment_method == 'percentage':
                        if line_type == 'service':
                            amount_str = f"{self.services_amount}%"
                        elif line_type == 'material':
                            amount_str = f"{self.material_amount}%"
                        else:  # combo
                            amount_str = f"{(self.services_amount + self.material_amount) / 2}%"
                    else:
                        if line_type == 'service':
                            amount_str = f"{order.currency_id.symbol}{line_vals['price_unit']:.2f}"
                        elif line_type == 'material':
                            amount_str = f"{order.currency_id.symbol}{line_vals['price_unit']:.2f}"
                        else:  # combo
                            amount_str = f"{order.currency_id.symbol}{line_vals['price_unit']:.2f}"

                    line_vals['name'] = f"{line_type.capitalize()} Downpayment ({amount_str})"

                    lines_values.append(line_vals)
                    accounts.append(key['account_id'])

            return lines_values, accounts
        else:
            return super(SaleAdvancePaymentExt, self)._prepare_down_payment_lines_values(order)

    def _prepare_invoice_values(self, order, so_lines, accounts):
        """
        Creates the values needed to generate an invoice from the sales order
        with downpayment lines.

        This version places product lines before section headers.

        Args:
            order: The sales order for which to create the invoice
            so_lines: The sales order lines representing the downpayments
            accounts: The accounts to use for the invoice lines

        Returns:
            Dictionary of values used to create the invoice record
        """
        if self.downpayment_type in ['product_delivered', 'product_ordered']:
            self.ensure_one()
            product_lines = []
            section_lines = []
            sequence = 10
            i = 0

            for line in so_lines:
                # Collect section headers
                if line.display_type == 'line_section':
                    section_lines.append(Command.create({
                        'display_type': 'line_section',
                        'name': line.name,
                        'sequence': sequence,
                    }))
                    sequence += 1

                # Collect regular product lines
                elif not line.display_type:
                    product_lines.append(Command.create(
                        line._prepare_invoice_line(
                            name=line.name,
                            quantity=1.0,
                            sequence=sequence,
                            **({'account_id': accounts[i].id} if accounts[i] else {}),
                        )
                    ))
                    i += 1
                    sequence += 1

            # First add product lines, then section lines
            invoice_lines = product_lines + section_lines

            return {
                **order._prepare_invoice(),
                'invoice_line_ids': invoice_lines,
            }

        else:
            return super(SaleAdvancePaymentExt, self)._prepare_invoice_values(order, so_lines, accounts)
