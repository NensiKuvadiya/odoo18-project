# -*- coding: utf-8 -*-
{
    'name': 'Marketplace Connector API Hub',
    'version': '18.0.1.0.0',
    'category': 'Sales/Sales',
    'summary': 'Multi-Channel Selling: Amazon, Flipkart, Meesho, Etsy, eBay – Orders, Stock, Pricing & Analytics',
    'description': """
        🛒 Marketplace Connector API Hub – Odoo 18
        =============================================

        Turn Odoo into a central commerce brain that manages multi-channel selling.

        🔥 Supported Marketplaces:
        --------------------------
        ✅ Amazon (SP-API) – Orders, Stock, Price, Listings
        ✅ Flipkart (Seller API) – Orders, Returns, Inventory
        ✅ Meesho (Partner API) – Orders, Stock, Auto-Accept
        ✅ Etsy (REST API) – Handmade, Images, SKU Mapping
        ✅ eBay (REST API) – Listings, Orders, Tracking

        💡 Core Features:
        -----------------
        ✅ Order Sync Engine – Auto import orders + create SO/Invoice/Delivery
        ✅ Product Sync – Push products, images, variants, SKU mapping
        ✅ Stock Sync – Real-time inventory with buffer stock
        ✅ Smart Price Engine – Rule-based markup, rounding, channel pricing
        ✅ Webhook Receiver – Real-time order/stock events
        ✅ Multi-Channel Analytics Dashboard (OWL)
        ✅ Full Audit Logging
        ✅ Multi-Company Support
        ✅ Cron-based Scheduled Sync

        🎯 Perfect for:
        - D2C brands & multi-channel sellers
        - Indian sellers (Amazon + Flipkart + Meesho)
        - Global handmade sellers (Etsy + eBay)
        - Dropshippers & large warehouses
    """,
    'author': 'Aura Odoo Tech',
    'website': 'https://www.auraodoo.tech/',
    'license': 'LGPL-3',
    
    'depends': [
        'base',
        'web',
        'sale_management',
        'sale_stock',
        'product',
        'stock',
        'contacts',
        'account',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/cron.xml',
        'data/marketplace_data.xml',
        'views/marketplace_account_views.xml',
        'views/marketplace_product_views.xml',
        'views/marketplace_order_views.xml',
        'views/marketplace_log_views.xml',
        'views/price_rule_views.xml',
        'views/stock_sync_views.xml',
        'views/dashboard_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'odoo_marketplace_connector/static/src/scss/dashboard.scss',
            'odoo_marketplace_connector/static/src/js/marketplace_dashboard.js',
            'odoo_marketplace_connector/static/src/xml/marketplace_dashboard.xml',
        ],
    },
    'images': [
        'static/description/banner.png',
    ],
    'external_dependencies': {
        'python': ['requests'],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}
