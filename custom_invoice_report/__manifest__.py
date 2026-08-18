# -*- coding: utf-8 -*-
{
    'name': "Invoice Report Custom",

    'summary': "Invoice report",

    'description': """
Invoice report format    """,

    'author': "Nensi Kuvadiya",
    'website': "https://www.yourcompany.com",
    'category': 'Uncategorized',
    'version': '18.0.1.0.0',

    # any module necessary for this one to work correctly
    'depends': ['base'],

    # always loaded
    'data': [
        'security/ir.model.access.csv',
        'views/res_company_views.xml',
        'report/custom_invoice_report.xml',
        'report/custom_quotation_report.xml',
    ],

}

