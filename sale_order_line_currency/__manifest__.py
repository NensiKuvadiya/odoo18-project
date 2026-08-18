# -*- coding: utf-8 -*-
{
    'name': 'Sale Order Line Custom Currency',
    'version': '18.0.1.0.0',
    'summary': 'Manage individual currencies and prices per sale order line.',
    'description': """
        Sale Order Line Custom Currency
        ================================
        This module allows you to:
        - Set a specific currency (e.g., USD) for individual line items like shipping.
        - Automatically convert negotiated prices to company currency (INR).
        - Maintain original negotiated prices during the invoicing process.

        Features:
        ---------
        * Set different currency for each sale order line
        * Automatic conversion to order currency
        * Negotiated price tracking
        * Invoice integration with currency mapping
        * Custom PDF reports showing negotiated prices
    """,
    'author': 'Nensi Kuvadiya',
    'category': 'Sales',
    'depends': ['sale_management', 'account'],
    'data': [
        'views/sale_order_views.xml',
        'views/sale_order_options.xml',
        'views/account_move_views.xml',
        'report/sale_report_templates.xml',
    ],
    'assets': {
        'web.assets_backend': [
            # 'sale_order_line_currency/static/src/js/sale_order.js',
        ],
    },
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
    'auto_install': False,
}