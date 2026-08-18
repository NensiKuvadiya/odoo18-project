# -*- coding: utf-8 -*-
{
    'name': "Whatsapp Template",
    'summary': "Sending Bulk message",
    'description': """
If you need to send bulk message to all customer then use this module
    """,
    'author': "BRO-SIS",
    'website': "https://www.yourcompany.com",
    'category': 'Whatsapp',
    'version': '0.1',
    'depends': ['base','membership'],
    'data': [
        'security/ir.model.access.csv',
        'views/configuration_manager_views.xml',
        'views/whatsapp_template_views.xml',
        'views/whatsapp_message_views.xml',
        'views/res_partners.xml',
        'views/barcode_report.xml',
        'data/ir_cron.xml',
        'wizard/whatsapp_authenticate_views.xml',
    ],

}
