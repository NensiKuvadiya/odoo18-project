{
    'name': 'POS Session Report',
    'version': '18.0.1.0.0',
    'category': 'Point of Sale',
    'summary': 'Custom POS Session Report with Cash Drawer and Payment Breakdown',
    'description': """
        Custom POS Session Report
        =========================
        * Cash Drawer Summary
        * Payment Method Breakdown
        * Multi-currency support
        * Opening and Closing bill counts
        * Receipt and Normal printer support
    """,
    'author': 'Your Company',
    'website': 'https://www.yourcompany.com',
    'depends': ['point_of_sale'],
    'data': [
        'security/ir.model.access.csv',
        'report/pos_session_report_template.xml',
        'views/pos_session_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}