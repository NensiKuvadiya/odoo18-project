# -*- coding: utf-8 -*-
# Part of Softhealer Technologies.
{
    "name": "Point Of Sale Multi Currency Pricelist",
    "author": "Softhealer Technologies",
    "website": "https://www.softhealer.com",
    "support": "support@softhealer.com",
    "category": "Point Of Sale",
    "license": "OPL-1",
    "summary": "POS Different Currency POS Multi-Currency Point Of Sale Multi Pricelist Point Of Sale Various Currency Pricelist POS Multi-Currency Payment POS Multiple Currency Pricelist POS Pricelist Management POS Multi Currency Pricelist Odoo POS Multi Pricelist POS Multi Currency Pricelist Multi Currency Pricelist on POS Different Currency Pricelist Point of Sale Multi Pricelist Point of Sale multi currency Price-list Multi currency pricelist on POS Pricelist POS Multi Currencies Pricelist Multi-Currency facility to your customers in POS Multi Currency Payment In Multi Currency Multiple currency Point Of Sale Different Currency Point Of Sale Multi-Currency Point Of Sale Multiple Pricelist POS Various Currency Pricelist Point Of Sale Multi-Currency Payment Point Of Sale Multiple Currency Pricelist Point Of Sale Pricelist Management Point Of Sale  Multi Currency Pricelist Odoo Point Of Sale Multi Pricelist Point Of Sale Multi Currency Pricelist Multi Currency Pricelist on Point Of Sale",
    "description": """ This module helps in point of sale (POS) functionality by allowing users to use multiple currencies. Normally, Odoo's POS supports only one currency, but with this module, you can have different currencies for your price lists. When a user selects a different currency's price list, the prices displayed in the POS will adjust accordingly. You can print receipts showing the prices in the selected currency. Additionally, during payment, you can choose to pay in the currency of the selected price list, or you can even change the currency during the payment process. Essentially, it makes managing multiple currencies in the POS much simpler and more flexible.""",
    "version": "16.0.3",
    "depends": ["point_of_sale"],
    "application": True,
    "data": [
        "views/res_config_settings_view.xml",
        "views/pos_order_view.xml",
    ],
    'assets': {'point_of_sale.assets': [
        'sh_pos_multi_pricelist/static/src/js/**/*',
        'sh_pos_multi_pricelist/static/src/xml/**/*',
        'sh_pos_multi_pricelist/static/src/scss/**/*',
        'sh_pos_multi_pricelist/static/src/css/**/*',
    ],
    },
    "auto_install": False,
    "installable": True,
    "price": 40,
    "currency": "EUR",
    "images": ['static/description/background.png', ],

}
