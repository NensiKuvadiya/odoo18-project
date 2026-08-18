# -*- coding: utf-8 -*-
{
    'name': 'Sun Timber Invoice Report - Multi Language',
    'version': '18.0.1.1.0',
    'category': 'Accounting',
    'summary': 'Custom Commercial Invoice Report with Multi-Language Support',
    'description': """
        Custom invoice report template for Sun Timber N.V.
        ====================================================
        
        Features:
        ---------
        * Commercial invoice layout with orange branding
        * Multi-language support (English, Dutch)
        * Automatic language detection based on user preferences
        * Custom fields: Vessel Name, Freight Terms, Contract Number
        * Professional PDF output
        * Custom header and footer sections
        
        When a user downloads an invoice, it automatically appears in their language:
        - Dutch users see: FACTUUR
        - English users see: INVOICE
    """,
    'author': 'Nensi Kuvadiya',
    'website': 'https://www.suntimber.com',
    'depends': ['account', 'sale'],
    'data': [
        'security/ir.model.access.csv',
        'views/account_move_views.xml',
        'views/res_company_views.xml',
        'reports/invoice_report_template.xml',
        'reports/quotation_report.xml',

    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
