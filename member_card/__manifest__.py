{
    'name': 'Member Card Management',
    'version': '18.0.1.0.0',
    'category': 'Membership',
    'summary': 'Generate and manage member cards with firearms information',
    'description': """
        Member Card Management System
        ==============================
        * Create and manage member records
        * Generate printable member cards
        * Track firearms information
        * Manage membership validity periods
    """,
    'author': 'odoobuilders',
    'depends': ['base', 'web','mail'],
    'data': [
        'security/ir.model.access.csv',
        'views/member_card_views.xml',
        'reports/member_card_report.xml',
        'reports/member_card_template.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'member_card/static/src/css/member_card.css',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}