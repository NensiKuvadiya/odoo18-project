{
    'name': 'POS Cash In/Out Receipt & Session Report',
    'version': '18.0.1.0.0',
    'category': 'Point of Sale',
    'summary': 'Print receipt for Cash In/Out with reason, multilingual session Z-report',
    'description': """
        Features:
        - Print Cash In/Out receipt (thermal & A4) with reason field
        - Session Z-report language follows logged-in user language (Dutch/English/etc.)
        - Cash In/Out entries with reason shown clearly in session report
    """,
    'author': 'Custom',
    'depends': ['point_of_sale', 'account'],
    'data': [
        'security/ir.model.access.csv',
        'report/pos_session_report_template.xml',
        'report/pos_cash_inout_receipt_template.xml',
        'report/pos_report_actions.xml',
        'views/pos_session_views.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'pos_cash_receipt/static/src/js/cash_in_out_popup.js',
            'pos_cash_receipt/static/src/xml/cash_in_out_popup.xml',
            'pos_cash_receipt/static/src/css/pos_cash_receipt.css',
        ],
    },
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
