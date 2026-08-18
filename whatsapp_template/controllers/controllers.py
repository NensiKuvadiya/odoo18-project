# -*- coding: utf-8 -*-
# from odoo import http


# class WhatsappTemplate(http.Controller):
#     @http.route('/whatsapp_template/whatsapp_template', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/whatsapp_template/whatsapp_template/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('whatsapp_template.listing', {
#             'root': '/whatsapp_template/whatsapp_template',
#             'objects': http.request.env['whatsapp_template.whatsapp_template'].search([]),
#         })

#     @http.route('/whatsapp_template/whatsapp_template/objects/<model("whatsapp_template.whatsapp_template"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('whatsapp_template.object', {
#             'object': obj
#         })

