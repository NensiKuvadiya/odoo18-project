# -*- coding: utf-8 -*-
# Copyright (C) Softhealer Technologies.
from odoo import models, api, _, fields
from odoo.exceptions import ValidationError


class PosPayment(models.Model):
	_inherit = "pos.payment"

	sh_currency_id = fields.Many2one('res.currency', 'POS Currency')
	currency = fields.Char("currency")
	account_currency = fields.Monetary("Amount (POS Currency)", currency_field='sh_currency_id',
									help='Amount in POS currency')
