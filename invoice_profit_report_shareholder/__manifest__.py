# -*- coding: utf-8 -*-
{
    'name': 'Invoice Profit Report',
    'version': '18.0.1.1.0',
    'category': 'Accounting',
    'summary': 'Invoice Profit Report with Cost, Profit Breakdown and Shareholder Payment Filter',
    'author': 'Custom',
    'depends': ['account'],
    'data': [
        'security/ir.model.access.csv',
        'data/shareholder_options.xml',
        'wizard/invoice_profit_report_shareholder_wizard_view.xml',
        'report/invoice_profit_report_shareholder_action.xml',
        'report/invoice_profit_report_shareholder_template.xml',
        'views/menu_views.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}