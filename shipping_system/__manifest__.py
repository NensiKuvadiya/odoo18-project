# -*- coding: utf-8 -*-
{
    'name': 'DSS Freight Management System',
    'version': '18.0.1.0.0',
    'category': 'Inventory/Delivery',
    'summary': 'Air & Ocean Freight Warehouse and Shipping Management',
    'description': """
        DSS International Freight Management System
        ============================================
        * Air Warehouse Package Management
        * Ocean Warehouse Package Management
        * Package Tracking with Barcode/QR Scanning
        * Shipment Manifest Management
        * Bulk Shipping Operations
        * Package Status Management (On Hold, Shipped, In Warehouse)
        * Comprehensive Reporting
    """,
    'author': 'DSS International',
    'website': 'https://www.dssinternational.com',
    'depends': [
        'base',
        'stock',
        'delivery',
        'mail',
        'barcodes',
        'web',
        'base_import',
    ],
    'data': [
        'security/ir.model.access.csv',
        'demo/demo.xml',
        'data/mail_templates.xml',
        'views/register_packages.xml',
        'views/air_freight_package_view.xml',
        'views/air_freight_shipment_view.xml',
        'views/dashboard_view.xml',
        'wizard/ship_packeges_wizard_views.xml',
        'wizard/barcode_scanner_wizard.xml',
        'wizard/scan_package_wizard_views.xml',
        'report/package_label_report.xml',
        'report/manifest_reports.xml',
        'views/menu_view.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'https://cdn.jsdelivr.net/npm/@ericblade/quagga2@1.8.4/dist/quagga.min.js',
            'shipping_system/static/src/css/freight_management.css',
            'shipping_system/static/src/js/barcode_scanner.js',
            'shipping_system/static/src/js/freight_dashboard.js',
            'shipping_system/static/src/xml/barcode_scanner.xml',
            'shipping_system/static/src/xml/dashboard_template.xml',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}