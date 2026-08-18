{
    'name': 'Delivery Cost Shadow for Project Profitability',
    'version': '18.0.1.1.1',
    'category': 'Project/Project',
    'summary': 'Show delivery + service costs in Project Dashboard immediately, auto-clean after invoicing.',
    'author': 'Techkhedut Inc.',
    'website': 'https://techkhedut.com',
    'license': 'LGPL-3',
    'depends': [
        'sale_project',
        'stock_account',
        'account',
        'purchase',
        'sale_management',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/delivery_cost_temp_views.xml',
        'views/stock_return_confirm_wizard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'delivery_cost_shadow_dashboard/static/src/css/project_dashboard.css',
            'delivery_cost_shadow_dashboard/static/src/js/profitability_patch.js',
            'delivery_cost_shadow_dashboard/static/src/js/add_po_margin_column.js',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
    'description': """
        Delivery Cost Shadow for Project Profitability
        ==============================================
        This module solves the Odoo 18 Anglo-Saxon double-counting problem and
        adds SERVICE product cost visibility to the Project Profitability Dashboard.

        **Key Features**

            **Real-time cost visibility** – Delivery validated → goods cost appears instantly.
            When Sale Order is confirmed → service product cost appears instantly.

            **Full decimal precision** – All cost, revenue and profit values shown with
            full decimal places (no rounding artifacts).

            **Service product cost** – Service products have no delivery, so their cost
            is injected at SO confirmation time. Cost = standard_price * qty.
            If standard_price = 0, falls back to sale price after discount.

            **Discount / Margin handling** – Discount is reflected in price_subtotal
            (revenue side). Cost uses standard_price so margin = revenue - cost is accurate.

            **No double counting** – Temp records are hidden when invoice is posted
            (goods: matched via picking, service: matched via sale_line_id).

            **Credit note support** – If invoice is reversed, cost reappears on dashboard.

            **Cancel handling** – SO cancel / delivery cancel removes temp records cleanly.

        **Compatibility**
        - Odoo 18 Enterprise
        - Anglo-Saxon accounting activated
    """,
}