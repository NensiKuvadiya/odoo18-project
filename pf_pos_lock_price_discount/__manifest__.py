# -*- coding: utf-8 -*-
{
    'name': "POS Lock Price & Discount",
    'version': '18.0.1.0.0',
    'category': 'Point of Sale',
    'sequence': 10,
    'summary': "Allows shops to manually lock price and discount modifications in the POS.",
    'license': 'OPL-1',
    'description': """
    This module allows shops to apply manual locks on price and discount.
    Key Features:
    - Password-Protected Price & Discount in POS
    - Prevents Unauthorized Changes
    - Customizable Security
    - Dynamic Password Configuration Per Shop
    """,
    'author': "Prefortune Technologies LLP",
    'website': "https://www.prefortune.com/",
    'maintainer': 'Prefortune Technologies LLP',
    "support": "odoo@prefortune.com",
    'currency': 'EUR',
	'price': '',
    'depends': ['base', 'point_of_sale', 'web'],
    'data': [
        'views/res_config_settings_views.xml',
        'security/group.xml',
    ],
    'assets': {
        'point_of_sale.assets_prod': [
            'pf_pos_lock_price_discount/static/src/js/pos_lock.js'
        ],
    },
    "images": ["static/description/banner.png"],
    'installable' : True,
    'application': True,
    'auto_install' : False,
}

