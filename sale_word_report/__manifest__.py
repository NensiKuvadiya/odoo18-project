# -*- coding: utf-8 -*-
{
    'name': 'Sale Word Report - NEOXEN',
    'version': '18.0.1.0.0',
    'category': 'Sales',
    'summary': 'Download Quotation and Invoice as Word (.docx) document',
    'description': """
        Adds a "Download as Word" option in Quotation and Invoice print menu.
        Generates a professional .docx file in NEOXEN INSTRUMENTS format.
    """,
    'author': 'Nensi Kuvadiya',
    'depends': ['sale', 'account','product'],
    'data': [
        'views/sale_order_word_template.xml',
        'views/sale_order_views.xml',
        'views/account_move_views.xml',
    ],
    'assets': {
        'web.assets_backend': [],
    },
    'installable': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
