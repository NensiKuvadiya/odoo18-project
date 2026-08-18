from odoo import http, fields
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal


class PortalQuotationController(CustomerPortal):


    @http.route('/my/quotations', type='http', auth="user", website=True)
    def portal_my_quotations(self, **kw):
        partner = request.env.user.partner_id
        orders = request.env['sale.order'].sudo().search([
            ('partner_id', '=', partner.id)
        ])
        return request.render('customer_portal.portal_my_quotations_list', {
            'orders': orders,
        })

    # Open quotation form
    @http.route('/portal/create/quotation', type='http', auth="user", website=True)
    def portal_create_quotation(self, **kw):
        partner = request.env.user.partner_id
        products = request.env['product.product'].sudo().search([
            ('sale_ok', '=', True)
        ])
        return request.render('customer_portal.portal_create_quotation_form', {
            'partner': partner,
            'products': products,
        })

    # Submit quotation
    @http.route('/portal/submit/quotation', type='http', auth="user", website=True)
    def portal_submit_quotation(self, **post):
        partner = request.env.user.partner_id
        product = request.env['product.product'].sudo().browse(int(post.get('product')))
        qty = float(post.get('quantity'))
        price = float(post.get('price'))
        date = post.get('date')

        order = request.env['sale.order'].sudo().create({
            'partner_id': partner.id,
            'date_order': date if date else fields.Datetime.now(),
        })

        line = request.env['sale.order.line'].sudo().create({
            'order_id': order.id,
            'product_id': product.id,
            'product_uom_qty': qty,
            'price_unit': price,
        })

        line.sudo().write({'price_unit': price})

        return request.redirect('/my/quotations')