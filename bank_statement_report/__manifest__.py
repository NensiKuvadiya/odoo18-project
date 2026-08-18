# -*- coding: utf-8 -*-
{
    'name': 'Bank Statement Report',
    'version': '18.0.3.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Custom Bank Statement with Reconciliation Wizard',
    'author': 'Nensi Kuvadiya',
    'depends': ['account','base'],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_sequence.xml',
        'wizard/bank_reconcile_wizard_view.xml',
        'views/bank_statement_form_custom.xml',
        'views/bank_statement_line_list.xml',
        'views/bank_statement_views_inherit.xml',
        'views/bank_statement_menu.xml',
        'report/bank_statement_report.xml',
        'report/bank_statement_report_template.xml',
    ],
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
