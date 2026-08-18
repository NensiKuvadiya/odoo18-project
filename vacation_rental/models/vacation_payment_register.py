from odoo import models, fields, api, _
from odoo.exceptions import UserError


class VacationPaymentRegister(models.TransientModel):
    _name = 'vacation.payment.register'
    _description = 'Register Payment for Reservation'

    reservation_id = fields.Many2one('vacation.reservation', string='Reservation',
                                     required=True, readonly=True)
    partner_id = fields.Many2one('res.partner', string='Guest Name', readonly=True)

    payment_date = fields.Date(string='Payment Date', required=True,
                               default=fields.Date.today)
    amount = fields.Float(string='Amount', required=True)

    change_amount = fields.Float(
        string='Change to Return',
        compute='_compute_change_amount',
        store=False,
        digits=(16, 2),
        help='Change amount to return to customer (Amount Received - Amount Due)',
    )
    payment_method = fields.Selection([
        ('bank_transfer', 'Bank Transfer'),
        ('cash', 'Cash'),
        ('card', 'Card'),
    ], string='Payment Method', default='bank_transfer', required=True)

    reference = fields.Char(string='Reference')
    notes = fields.Text(string='Notes')

    # Info fields (display only)
    total_amount = fields.Float(related='reservation_id.total_amount',
                                string='Total Amount', readonly=True)
    amount_paid = fields.Float(related='reservation_id.amount_paid',
                               string='Already Paid', readonly=True)
    amount_residual = fields.Float(related='reservation_id.amount_residual',
                                   string='Amount Due', readonly=True)
    company_id = fields.Many2one('res.company', string='Company',
                                 default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', string='Currency',
                                  related='company_id.currency_id', store=True)

    @api.depends('amount', 'amount_residual')
    def _compute_change_amount(self):
        """
        Change = Amount entered by cashier - Amount due to pay
        Only positive when customer gives more cash than needed.
        Shows 0.00 when amount <= residual (no change needed).
        """
        for rec in self:
            diff = (rec.amount or 0.0) - (rec.amount_residual or 0.0)
            rec.change_amount = diff if diff > 0 else 0.0

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        # Try all possible context keys where reservation_id might come from
        reservation_id = (
                self.env.context.get('default_reservation_id') or
                self.env.context.get('active_id')
        )
        if reservation_id:
            reservation = self.env['vacation.reservation'].browse(reservation_id)
            if reservation.exists():
                if reservation.guest_name:
                    res['partner_id'] = reservation.guest_name.id
                # Normal payment: pre-fill with amount due
                if not self.env.context.get('is_vacation_refund'):
                    if reservation.amount_residual > 0:
                        res['amount'] = reservation.amount_residual
        return res

    def _get_or_create_vacation_journal(self):
        journal = self.env['account.journal'].search([
            ('code', '=', 'VACREG'),
            ('company_id', '=', self.company_id.id),
        ], limit=1)
        if not journal:
            acct = self.env['account.account'].search([
                ('account_type', 'in', ['asset_cash', 'asset_current', 'asset_bank']),
            ], limit=1)
            if not acct:
                raise UserError(_('No cash or bank account found.'))
            journal = self.env['account.journal'].create({
                'name': 'Vacation Registration',
                'code': 'VACREG',
                'type': 'cash',
                'company_id': self.company_id.id,
                'default_account_id': acct.id,
            })
        return journal

    def _create_account_payment(self, journal, is_refund, amount):
        """
        Create and post account.payment.

        NORMAL PAYMENT:  inbound  (customer pays → company receives)
        REFUND PAYMENT:  outbound (company pays back → company sends)

        Odoo 18 uses 'memo' field; older versions use 'ref'.
        """
        payment_type = 'outbound' if is_refund else 'inbound'

        vals = {
            'payment_type': payment_type,
            'partner_type': 'customer',
            'partner_id': self.partner_id.id if self.partner_id else False,
            'amount': abs(amount),
            'date': self.payment_date,
            'journal_id': journal.id,
        }

        # Odoo 18 = memo, Odoo 16/17 = ref
        payment_fields = self.env['account.payment']._fields
        ref_text = self.reference or ''
        if 'memo' in payment_fields:
            vals['memo'] = ref_text
        elif 'ref' in payment_fields:
            vals['ref'] = ref_text

        # Payment method line
        if is_refund and journal.outbound_payment_method_line_ids:
            vals['payment_method_line_id'] = journal.outbound_payment_method_line_ids[0].id
        elif not is_refund and journal.inbound_payment_method_line_ids:
            vals['payment_method_line_id'] = journal.inbound_payment_method_line_ids[0].id

        payment = self.env['account.payment'].create(vals)
        payment.action_post()
        return payment

    def action_create_payment(self):
        """
        Register payment or refund payout.

        NORMAL PAYMENT (amount > 0):
          → vacation.payment created (positive)
          → account.payment INBOUND (customer → company)
          → amount_paid increases, amount_residual decreases

        REFUND PAYOUT (amount < 0, is_vacation_refund=True):
          → NO new vacation.payment (refund already handled quantity update in action_confirm)
          → account.payment OUTBOUND (company → customer) — SEND type
          → Links journal entry to refund record
          → Marks refund as 'paid'
        """
        self.ensure_one()
        is_refund = self.env.context.get('is_vacation_refund', False) or self.amount < 0

        # ── Validation ───
        if not is_refund and self.amount <= 0:
            raise UserError(_('Payment amount must be greater than zero!'))

        reservation = self.reservation_id
        journal = self._get_or_create_vacation_journal()
        refund_amount = abs(self.amount)

        if is_refund:
            # ── REFUND PAYOUT ──────────────────────────────────────────────
            # account.payment OUTBOUND = company SENDS money to customer
            try:
                ap = self._create_account_payment(journal, True, refund_amount)

                # Link journal entry to refund record and mark as paid
                refund_id = self.env.context.get('refund_id')
                if refund_id:
                    refund = self.env['vacation.refund'].browse(refund_id)
                    if refund.exists():
                        if ap.move_id:
                            refund.account_move_id = ap.move_id.id
                        refund.write({'state': 'paid'})
                        refund.message_post(
                            body=_('Refund payout of %.2f processed via %s.\nJournal: %s') % (
                                refund_amount,
                                self.payment_method,
                                ap.move_id.name if ap.move_id else 'N/A',
                            )
                        )
            except Exception as e:
                raise UserError(_('Could not create refund payment: %s') % str(e))

            # Recompute reservation amounts
            reservation._compute_amounts()
            reservation._compute_payment_state()

            # Close wizard with success notification
            # (wizard was opened with target='new' so just close it)
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('✅ Refund Paid'),
                    'message': _(
                        'Refund of %.2f paid to customer.\n'
                        'Payment Type: Outbound (Send)\n'
                        'Method: %s'
                    ) % (refund_amount, self.payment_method),
                    'type': 'success',
                    'sticky': True,
                    'next': {'type': 'ir.actions.act_window_close'},
                },
            }
        else:
            # ── NORMAL PAYMENT ─────────────────────────────────────────────
            # RULE:
            #   vacation.payment.amount = FULL amount customer gave (e.g. ₹2,600)
            #   change_amount           = change returned (e.g. ₹100)
            #
            # _compute_amounts uses formula:
            #   residual = max(0, total - amount_paid + total_change_given)
            #   = max(0, 2500 - 2600 + 100) = 0  ✅ correct when fully paid
            #
            # Pachhal thi table (₹100) add kare:
            #   residual = max(0, 2600 - 2600 + 100) = 100  ✅ correct due
            change = self.change_amount  # = amount - residual (if > 0)

            # 1. Create vacation.payment — store FULL amount customer gave
            vp = self.env['vacation.payment'].create({
                'reservation_id': reservation.id,
                'payment_date': self.payment_date,
                'amount': self.amount,            # ← full amount customer gave (e.g. 2600)
                'payment_method': self.payment_method,
                'reference': self.reference,
                'notes': self.notes,
                'partner_id': self.partner_id.id if self.partner_id else False,
                'change_amount': change,          # ← change returned to customer (e.g. 100)
            })
            vp.action_post()

            # 2. account.payment INBOUND — record full amount
            try:
                memo_parts = [self.reference or reservation.name]
                if change > 0:
                    memo_parts.append('Change returned: %.2f' % change)
                original_ref = self.reference
                self.reference = ' | '.join(filter(None, memo_parts))
                self._create_account_payment(journal, False, self.amount)
                self.reference = original_ref
            except Exception:
                pass

            # 3. Update reservation state
            reservation._compute_amounts()
            reservation._compute_payment_state()
            if reservation.amount_residual <= 0.01:
                reservation.action_set_paid()
            # 4. Check iface_print_auto from POS config
            auto_print = False
            if 'pos.config' in self.env:
                pos_config = self.env['pos.config'].search(
                    [('company_id', '=', self.env.company.id)], limit=1
                )
                auto_print = pos_config.iface_print_auto if pos_config else False
            # ALWAYS close wizard via vacation_auto_print client action.
            # do_print=True  → JS opens small popup with HTML receipt → window.print()
            report = self.env.ref('vacation_rental.action_report_reservation_receipt')
            return {
                'type': 'ir.actions.client',
                'tag': 'vacation_auto_print',
                'params': {
                    'report_name': report.report_name,
                    'record_id': reservation.id,
                    'do_print': auto_print,
                },
            }