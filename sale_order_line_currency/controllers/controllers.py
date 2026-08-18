# -*- coding: utf-8 -*-
# from odoo import http


# class SaleOrderLineCurrency(http.Controller):
#     @http.route('/sale_order_line_currency/sale_order_line_currency', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/sale_order_line_currency/sale_order_line_currency/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('sale_order_line_currency.listing', {
#             'root': '/sale_order_line_currency/sale_order_line_currency',
#             'objects': http.request.env['sale_order_line_currency.sale_order_line_currency'].search([]),
#         })

#     @http.route('/sale_order_line_currency/sale_order_line_currency/objects/<model("sale_order_line_currency.sale_order_line_currency"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('sale_order_line_currency.object', {
#             'object': obj
#         })

