# -*- coding: utf-8 -*-
{
    'name': 'Odoo Tally Prime Sync',
    'version': '18.0.2.0.0',
    'category': 'Accounting',
    'summary': 'Sync data between Odoo 18 and Tally Prime',
    'description': """
        Two-way sync between Odoo 18 and Tally Prime.
        Supports:
        - Customers / Vendors → Tally Prime Ledgers
        - Invoices → Sales / Purchase Vouchers
        - Credit Notes → Credit Note Vouchers
        - Debit Notes → Debit Note Vouchers
        - Tally Prime Ledgers → Odoo Contacts
        - Tally Prime Sales Vouchers → Odoo Sale Orders

        Fixed for Tally Prime:
        - Uses TALLYREQUEST = "Import Data" (required by Tally Prime)
        - Correct Tally Prime voucher XML structure
        - Correct debit/credit amount sign convention
        - Auto-creates product and tax ledgers before pushing invoices
    """,
    'author': 'Your Company',
    'depends': ['base', 'account', 'stock'],
    'data': [
        'security/ir.model.access.csv',
        # 'data/ir_cron.xml',
        'views/tally_config_views.xml',
        'views/sync_wizard_views.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
