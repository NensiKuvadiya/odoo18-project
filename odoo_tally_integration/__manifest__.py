# -*- coding: utf-8 -*-
{
    'name': 'Odoo Tally Integration',
    'version': '18.0.1.0.0',
    'category': 'Accounting',
    'summary': 'Bidirectional sync between Odoo 18 and Tally ERP',
    'description': """
        Odoo 18 Tally Integration Module
        ==================================
        - Push Invoices from Odoo to Tally (Sales and Purchase Vouchers)
        - Pull Vouchers from Tally into Odoo as Draft Invoices
        - Sync Customers/Vendors via Tally Ledgers
        - Real-time or Scheduled Cron sync support
        - Full XML request/response logging
        - Webhook endpoint for Tally push notifications
        - Compatible with Odoo 18 (Python 3.12)
    """,
    'author': 'Your Company',
    'website': 'https://www.yourcompany.com',
    'depends': ['account', 'base', 'mail','sale'],
    'data': [
        'security/ir.model.access.csv',
        # 'data/tally_sync_cron.xml',
        # Views must load before menus (menus reference action IDs)
        'views/tally_config_views.xml',
        'views/tally_log_views.xml',
        'views/account_move_views.xml',
        # 'views/sale_order_views.xml',
        'wizards/tally_sync_wizard_views.xml',
        # Menu loads last so all actions are already registered
        'views/menu_views.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
