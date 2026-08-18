# -*- coding: utf-8 -*-
# Part of Softhealer Technologies.

{
    "name": "POS local export report",
    "author": "Nensi Kuvadiya",
    "website": "https://www.odoo.com",
    "category": "Point of Sale",
    "summary": "",
    "description": "Download Local and Export Report.",
    "version": "18.0.0.6",
    "depends": [ "sale",],
    "application": True,
    "data": [
        "security/ir.model.access.csv",
        "views/res_company_views.xml",
        "views/sale_order.xml",
        "views/account_move.xml",
        "report/ir_actions_sale_order_report.xml",
        "report/ir_actions_invoice_local_report.xml",
        "report/ir_actions_sale_order_export_report.xml",
        "report/ir_actions_invoice_order_export_report.xml",
        "views/res_config_settings_views.xml"
    ],
    'post_init_hook': '_create_web_qr_code',

    "assets": {
        "point_of_sale._assets_pos": [

        ],

    },
    "auto_install": False,
    "installable": True,
}
