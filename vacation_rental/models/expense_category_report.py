from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)

class ExpenseCategoryReportWizard(models.TransientModel):
    _name = 'vacation.expense.category.report.wizard'
    _description = 'Expense Category Report Wizard'

    # Date Range Selection
    date_from = fields.Date(string='Date From', required=True)
    date_to = fields.Date(string='Date To', required=True)
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
    )
    # Optional Filters
    category_ids = fields.Many2many(
        'expense.category',
        string='Categories',
        help='Leave empty to include all categories'
    )
    house_ids = fields.Many2many(
        'vacation.house',
        string='Properties',
        help='Leave empty to include all properties'
    )

    # Report Lines - STORED as One2many
    report_line_ids = fields.One2many(
        'vacation.expense.category.report.line',
        'wizard_id',
        string='Report Lines',
        compute='_compute_report_lines',
        store=True
    )

    # Summary Fields
    total_expenses = fields.Float(
        string='Total Expenses',
        compute='_compute_summary',
        store=True
    )
    total_categories = fields.Integer(
        string='Total Categories',
        compute='_compute_summary',
        store=True
    )
    total_houses = fields.Integer(
        string='Total Houses',
        compute='_compute_summary',
        store=True
    )

    @api.depends('date_from', 'date_to', 'category_ids', 'house_ids')
    def _compute_report_lines(self):
        """Generate report lines - Show ALL expenses, booking_type/property blank if not set"""
        for wizard in self:
            # Clear existing lines first
            wizard.report_line_ids.unlink()

            lines = []

            # Build domain for ALL expense lines in date range
            domain = [
                ('daily_report_id.report_date', '>=', wizard.date_from),
                ('daily_report_id.report_date', '<=', wizard.date_to)
            ]

            if wizard.category_ids:
                domain.append(('category', 'in', wizard.category_ids.ids))

            # Get ALL expense lines in date range
            expense_lines = self.env['vacation.expense.line'].search(domain)

            # Group by (category_id, booking_type or False, house_id or False)
            category_house_data = {}

            for expense in expense_lines:
                # Use expense's booking_type and property_id (can be False/None)
                booking_type = expense.booking_type if expense.booking_type else False
                house = expense.property_id if expense.property_id else False

                # Apply house filter if specified (only if expense has property)
                if wizard.house_ids and house and house not in wizard.house_ids:
                    continue

                # Create unique key: (category_id, booking_type, house_id)
                # All three can be False for general expenses
                key = (expense.category.id, booking_type, house.id if house else False)

                if key not in category_house_data:
                    category_house_data[key] = {
                        'category_id': expense.category.id,
                        'category_name': expense.category.name,
                        'house_id': house.id if house else False,
                        'house_name': house.name if house else '',
                        'house_code': house.code if house else '',
                        'booking_type': booking_type,  # Can be False
                        'total_amount': 0.0,
                        'expense_count': 0,
                    }

                # Add expense amount
                category_house_data[key]['total_amount'] += expense.amount
                category_house_data[key]['expense_count'] += 1

            # Create report lines (with or without booking_type/property)
            for data in category_house_data.values():
                lines.append((0, 0, {
                    'category_id': data['category_id'],
                    'category_name': data['category_name'],
                    'house_id': data['house_id'] if data['house_id'] else False,
                    'house_name': data['house_name'],
                    'house_code': data['house_code'],
                    'booking_type': data['booking_type'],
                    'total_amount': data['total_amount'],
                    'expense_count': data['expense_count']
                }))

            wizard.report_line_ids = lines

    @api.depends('report_line_ids', 'report_line_ids.total_amount')
    def _compute_summary(self):
        """Calculate summary statistics"""
        for wizard in self:
            wizard.total_expenses = sum(wizard.report_line_ids.mapped('total_amount'))
            wizard.total_categories = len(wizard.report_line_ids.mapped('category_id'))
            # Count only lines with actual houses (not blank)
            wizard.total_houses = len(wizard.report_line_ids.filtered(lambda l: l.house_id).mapped('house_id'))

    def action_generate_pdf(self):
        """Generate PDF Report - Keep wizard open - WITH DEBUGGING"""
        self.ensure_one()

        if not self.report_line_ids:
            raise UserError(_('No expense data found for the selected date range!'))

        try:
            # Generate PDF
            report_action = self.env.ref('vacation_rental.action_report_expense_category')
            # Generate the report
            pdf_content = report_action.report_action(self)
            # Return the PDF directly for download
            return pdf_content

        except Exception as e:
            raise UserError(_('Error generating PDF: %s') % str(e))

    def action_generate_excel(self):
        """Generate Excel Report - Keep wizard open"""
        self.ensure_one()

        if not self.report_line_ids:
            raise UserError(_('No expense data found for the selected date range!'))

        return {
            'type': 'ir.actions.act_url',
            'url': f'/vacation_rental/expense_category_excel/{self.id}',
            'target': 'new',
        }


class ExpenseCategoryReportLine(models.TransientModel):
    _name = 'vacation.expense.category.report.line'
    _description = 'Expense Category Report Line'
    _order = 'category_name, booking_type, house_name'

    wizard_id = fields.Many2one(
        'vacation.expense.category.report.wizard',
        string='Wizard',
        required=True,
        ondelete='cascade'
    )

    # Category Info
    category_id = fields.Many2one('expense.category', string='Category')
    category_name = fields.Char(string='Category Name')

    # House Info (Can be blank)
    house_id = fields.Many2one('vacation.house', string='Property')
    house_name = fields.Char(string='Property Name')
    house_code = fields.Char(string='Property Code')

    # Booking Type (Can be blank)
    booking_type = fields.Selection([
        ('house', 'House'),
        ('camping', 'Camping'),
        ('walk_in', 'Walk-in')
    ], string='Booking Type', store=True)

    # Expense Details
    total_amount = fields.Float(string='Total Amount')
    expense_count = fields.Integer(string='Number of Expenses')
    average_expense = fields.Float(
        string='Average Expense',
        compute='_compute_average',
        store=True
    )


    @api.depends('total_amount', 'expense_count')
    def _compute_average(self):
        for line in self:
            line.average_expense = line.total_amount / line.expense_count if line.expense_count > 0 else 0.0