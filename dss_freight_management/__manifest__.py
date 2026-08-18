# -*- coding: utf-8 -*-
{
    'name': 'DSS Freight Management System',
    'version': '18.0.1.0.0',
    'category': 'Inventory/Warehouse',
    'summary': 'Complete Freight and Cargo Management for Air and Ocean Shipments',
    'description': """
        DSS International Freight Management System
        ===========================================
        
        Features:
        ---------
        * Air Freight Package Management
        * Ocean Freight Package Management
        * Package Registration and Tracking
        * Shipment Manifest Creation
        * Pallet Management
        * Barcode Scanning and Label Printing
        * Dashboard with Real-time Statistics
        * Multi-carrier Support
        * Consignee Management
        * Package Status Tracking (Warehouse, Shipped, On Hold)
        
        Company: DSS International
        Address: 2495 W 80th St Unit 1A, Hialeah, FL 33016
    """,
    'author': 'DSS International',
    'website': 'https://www.dssinternational.com',
    'depends': [
        'base',
        'stock',
        'web',
        'barcodes',
        'product',
        'contacts',
    ],
    'data': [
        # Security
        'security/freight_security.xml',
        'security/ir.model.access.csv',
        
        # Data
        'data/package_sequence.xml',
        
        # Views
        'views/freight_package_views.xml',
        'views/freight_shipment_views.xml',
        'views/freight_pallet_views.xml',
        # 'views/freight_dashboard_views.xml',
        'views/freight_menus.xml',

        # Reports
        'reports/package_label_report.xml',
        'reports/shipment_manifest_report.xml',
        'reports/report_templates.xml',
        
        # Wizards
        'wizards/ship_package_wizard_views.xml',
        'wizards/receive_package_wizard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            # 'dss_freight_management/static/src/css/freight_dashboard.css',
            # 'dss_freight_management/static/src/js/freight_dashboard.js',
        ],
    },
    'images': [
        'static/description/icon.png',
        'static/description/banner.png',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
}
