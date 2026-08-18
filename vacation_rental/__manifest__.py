{
    'name': 'Vacation Home Rental Management',
    'version': '18.0.1.0.0',
    'category': 'Real Estate',
    'summary': 'Manage vacation home and camping rentals with reservations',
    'description': """
        Vacation Home Rental Management System
        ======================================
        * Manage multiple houses (NH-8, GH-10, MH-7, HW) and camping spots
        * Handle reservations with different durations
        * Track payments (fully paid, deposit, reserved)
        * Daily revenue and expense tracking
        * Cash register management
        * Additional services: parking, furniture rental, BBQ sets
        * Beautiful Kanban views with status indicators
        * Receipt printing
        * Daily and period reports
        * POS-style refund system with journal entries
    """,
    'author': 'Nensi Kuvadiya',
    'website': 'https://www.yourcompany.com',
    'depends': ['base', 'mail', 'web', 'account'],
    'data': [
        'security/vacation_rental_security.xml',
        'security/ir.model.access.csv',
        'data/vacation_rental_data.xml',
        'data/category_data.xml',
        'views/res_company_views.xml',
        'views/vacation_rental_views.xml',
        'views/vacation_house_views.xml',
        'views/vacation_payment_views.xml',
        'views/vacation_refund_views.xml',
        'views/vacation_pricing.xml',
        'views/daily_report_views.xml',
        'views/vacation_service_price.xml',
        'views/expense_category_views.xml',
        'views/dashboard_views.xml',
        # 'views/vacation_edit_warning_wizard_views.xml',
        'views/expense_category_report_views.xml',
        'views/profit_loss_report_views.xml',
        'views/property_revenue_report_views.xml',
        'views/menu_views.xml',
        'reports/reservation_receipt_template.xml',
        'reports/daily_report_template.xml',
        'reports/reservation_invoice_template.xml',
        'reports/refund_receipt_template.xml',
        'reports/print_recipt_report.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'vacation_rental/static/src/css/vacation_rental.css',
            'vacation_rental/static/src/js/auto_print.js',
            'vacation_rental/static/src/js/dashboard_date_filter.js',
            'vacation_rental/static/src/css/vacation_rental_dashboard.css',
            'vacation_rental/static/src/js/calendar_date_click.js',
            'vacation_rental/static/src/js/calendar_sort_order.js',
            'vacation_rental/static/src/js/reservation_edit_warning.js',
            'vacation_rental/static/src/js/hide_delete_button.js',
            # 'vacation_rental/static/src/js/calendar_global_search.js',

        ],
    },
    # ---- Lifecycle hooks ----
    'pre_init_hook': 'pre_init_hook',
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',

    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
