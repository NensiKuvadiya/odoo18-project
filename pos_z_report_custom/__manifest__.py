# -*- coding: utf-8 -*-
{
    'name': 'POS Z-Report Custom Format',
    'version': '18.0.1.0.0',
    'category': 'Point of Sale',
    'summary': 'Overrides POS Session Report: Cash In/Out as Credit/Debit/Reason table',
    'depends': ['point_of_sale'],
    'data': [
        'views/pos_session_sales_details_inherit.xml',
    ],
    'installable': True,
    'license': 'LGPL-3',
}
