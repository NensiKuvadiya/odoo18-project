# -*- coding: utf-8 -*-
{
    'name': "Stock Extension",
    'summary': "Advance payments with section-wise downpayment for material and services while creating Invoicing",
    'description': """
        - Creates sectioned invoice lines with descriptions
        - Tracks remaining downpayment amounts
        """,
    'author': "HSx Tech",
    'website': "https://www.hsxtech.net",
    'category': 'accounting',
    'version': '18.0.1.0.0',
    'depends': ['base', 'sale', 'stock'],
    'data': [
        'views/stock_picking_view_ext.xml',
        'views/res_users_ext.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
