# -*- coding: utf-8 -*-
# from odoo import http


# class CustomPosSessionReport(http.Controller):
#     @http.route('/custom_pos_session_report/custom_pos_session_report', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/custom_pos_session_report/custom_pos_session_report/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('custom_pos_session_report.listing', {
#             'root': '/custom_pos_session_report/custom_pos_session_report',
#             'objects': http.request.env['custom_pos_session_report.custom_pos_session_report'].search([]),
#         })

#     @http.route('/custom_pos_session_report/custom_pos_session_report/objects/<model("custom_pos_session_report.custom_pos_session_report"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('custom_pos_session_report.object', {
#             'object': obj
#         })

