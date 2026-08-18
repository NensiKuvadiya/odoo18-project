from odoo import fields, models, api

class ExpenseCategory(models.Model):
    _name = 'expense.category'
    _description = 'Expense Category Master'

    name = fields.Char(string='Category Name', required=True)

