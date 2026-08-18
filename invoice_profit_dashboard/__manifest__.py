{
    'name': 'Invoice Profit Dashboard',
    'version': '18.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Internal profit margin dashboard on invoices',
    'description': """
        Adds a "Profit Dashboard" button on Customer Invoices.
        Shows cost price, invoice price, profit margin and actual profit per line item.
        Accounts for credit notes (returns) to show true net profit.
        FOR INTERNAL USE ONLY.
    """,
    'author': 'Internal',
    'depends': ['account', 'product', 'stock'],
    'data': [
        'security/ir.model.access.csv',
        'views/account_move_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'invoice_profit_dashboard/static/src/js/profit_dashboard.js',
            'invoice_profit_dashboard/static/src/css/profit_dashboard.css',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}