# -*- coding: utf-8 -*-
{
    'name': 'Invoice Profit Report',
    'version': '18.0.1.0.0',
    'category': 'Accounting',
    'summary': 'Invoice Profit Report with Cost and Profit Breakdown',
    'author': 'Custom',
    'depends': ['account'],
    'data': [
        'security/ir.model.access.csv',
        'wizard/invoice_profit_report_wizard_view.xml',
        'report/invoice_profit_report_action.xml',
        'report/invoice_profit_report_template.xml',
        'views/menu_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            # 'member_card/static/src/css/report_style.css',
        ],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}