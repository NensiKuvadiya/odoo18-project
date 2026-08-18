# -*- coding: utf-8 -*-
{
    'name': "Sale Order Extension",
    'summary': "Advance payments with section-wise downpayment for material and services while creating Invoicing",
    'description': """
        Adds advanced downpayment options in Sales Orders:
        - Toggle between Delivered and Ordered Quantity
        - Set Material and Services percentages
        - Creates sectioned invoice lines with descriptions
        - Tracks remaining downpayment amounts
        """,
    'author': "HSx Tech",
    'website': "https://www.hsxtech.com",
    'category': 'accounting',
    'version': '18.0.1.0.0',
    'depends': ['sale_management'],
    'data': [
        'wizard/sale_advance_payment_view.xml',
    ],
    'installable': True,
    'application': False,
}
