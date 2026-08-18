from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError



class VacationRefund(models.Model):
    _name = 'vacation.refund'
    _description = 'Vacation Refund'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'refund_date desc, id desc'

    name = fields.Char(
        string='Refund Number', required=True, copy=False,
        readonly=True, default=lambda self: _('New')
    )
    reservation_id = fields.Many2one(
        'vacation.reservation', string='Reservation',
        required=True, ondelete='restrict', tracking=True,
    )
    guest_name = fields.Many2one(
        'res.partner', string='Guest Name',
        related='reservation_id.guest_name', store=True, readonly=True
    )
    phone = fields.Char(
        string='Phone', related='reservation_id.phone', store=True, readonly=True
    )
    refund_date = fields.Date(
        string='Refund Date', required=True,
        default=fields.Date.today, tracking=True
    )
    reason = fields.Text(string='Reason for Refund')

    # FIX: Track which user processed this refund.
    cashier_id = fields.Many2one(
        'res.users',
        string='Processed By',
        default=lambda self: self.env.user,
        tracking=True,
        help='The user who processed this refund. Used for user-wise daily report filtering.'
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('paid', 'Paid'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', required=True, tracking=True)

    # NEW FIELDS FOR 75/25 SPLIT
    amount_paid_by_customer = fields.Float(
        string='Amount Paid by Customer',
        compute='_compute_refund_amounts', store=True,
        help='Total amount customer paid (from reservation)'
    )
    refund_percentage = fields.Float(
        string='Refund Percentage',
        default=75.0,
        help='Percentage of paid amount to refund (default 75%)'
    )
    admin_percentage = fields.Float(
        string='Administration Percentage',
        default=25.0,
        help='Percentage kept as administration cost (default 25%)'
    )
    refund_amount_to_customer = fields.Float(
        string='Refund Amount to Customer',
        compute='_compute_refund_amounts', store=True,
        help='75% of paid amount - to be returned to customer'
    )
    admin_cost_kept = fields.Float(
        string='Administration Cost Kept',
        compute='_compute_refund_amounts', store=True,
        help='25% of paid amount - kept by company'
    )
    total_refund_amount = fields.Float(
        string='Total Refund Amount',
        compute='_compute_refund_amounts', store=True
    )

    # Remove line_ids - no longer needed
    # line_ids = fields.One2many('vacation.refund.line', 'refund_id', string='Refund Lines')

    account_move_id = fields.Many2one(
        'account.move', string='Journal Entry', readonly=True, copy=False
    )

    # Track all account.payment records created for this refund
    refund_payment_ids = fields.Many2many(
        'account.payment',
        'vacation_refund_account_payment_rel',
        'refund_id', 'payment_id',
        string='Refund Payments',
        readonly=True, copy=False
    )
    refund_payment_count = fields.Integer(
        string='Refund Payments',
        compute='_compute_refund_payment_count',
        store=True
    )

    company_id = fields.Many2one(
        'res.company', string='Company', default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='company_id.currency_id', store=True
    )

    # Read-only info from reservation
    total_paid = fields.Float(
        related='reservation_id.amount_paid', readonly=True, store=False,
        string='Total Paid')
    amount_paid = fields.Float(
        related='reservation_id.amount_paid', readonly=True, store=False,
        string='Amount Paid')
    amount_residual = fields.Float(
        related='reservation_id.amount_residual', readonly=True, store=False,
        string='Amount Due')
    reservation_total = fields.Float(
        related='reservation_id.total_amount', readonly=True, store=False,
        string='Reservation Total')
    cash_to_return = fields.Float(
        compute='_compute_cash_to_return', store=False,
        string='Cash to Return to Customer')
    refund_payment_amount = fields.Float(
        compute='_compute_cash_to_return', store=False)

    @api.depends('reservation_id.amount_paid', 'refund_percentage')
    def _compute_refund_amounts(self):
        """Calculate refund amounts based on paid amount"""
        for rec in self:
            paid_amount = rec.reservation_id.amount_paid if rec.reservation_id else 0
            rec.amount_paid_by_customer = paid_amount
            rec.refund_amount_to_customer = (paid_amount * rec.refund_percentage) / 100
            rec.admin_cost_kept = (paid_amount * rec.admin_percentage) / 100
            rec.total_refund_amount = rec.refund_amount_to_customer

    @api.depends('total_refund_amount', 'reservation_id.amount_paid',
                 'reservation_id.total_amount', 'state')
    def _compute_cash_to_return(self):
        """
        Cash company needs to physically return to customer.
        Now it's simply the refund_amount_to_customer.
        """
        for rec in self:
            if not rec.reservation_id:
                rec.cash_to_return = 0.0
                rec.refund_payment_amount = 0.0
                continue

            if rec.state in ('confirmed', 'paid'):
                rec.cash_to_return = rec.refund_amount_to_customer
                rec.refund_payment_amount = rec.refund_amount_to_customer
            else:
                rec.cash_to_return = rec.refund_amount_to_customer
                rec.refund_payment_amount = rec.refund_amount_to_customer

    @api.depends('refund_payment_ids')
    def _compute_refund_payment_count(self):
        for rec in self:
            rec.refund_payment_count = len(rec.refund_payment_ids)

    @api.onchange('reservation_id')
    def _onchange_reservation_id(self):
        """Auto-calculate refund amounts when reservation changes"""
        if not self.reservation_id:
            self.refund_amount_to_customer = 0
            self.admin_cost_kept = 0
            self.total_refund_amount = 0
            return

        paid_amount = self.reservation_id.amount_paid
        self.refund_amount_to_customer = (paid_amount * self.refund_percentage) / 100
        self.admin_cost_kept = (paid_amount * self.admin_percentage) / 100
        self.total_refund_amount = self.refund_amount_to_customer

    @api.model
    def create(self, vals):
        if 'name' not in vals or not vals['name']:
            vals['name'] = _('New')
        return super().create(vals)

    def unlink(self):
        for rec in self:
            if rec.state not in ('draft', 'cancelled'):
                raise UserError(_('Cannot delete a confirmed or paid refund.'))
        return super().unlink()

    def _get_or_create_vacation_journal(self):
        journal = self.env['account.journal'].search([
            ('code', '=', 'VACREG'),
            ('company_id', '=', self.env.company.id),
        ], limit=1)
        if not journal:
            acct = self.env['account.account'].search([
                ('account_type', 'in', ['asset_cash', 'asset_current', 'asset_bank'])
            ], limit=1)
            if not acct:
                raise UserError(_('No cash/bank account found.'))
            journal = self.env['account.journal'].create({
                'name': 'Vacation Registration',
                'code': 'VACREG',
                'type': 'cash',
                'company_id': self.env.company.id,
                'default_account_id': acct.id,
            })
        return journal

    def action_confirm(self):
        """
        Confirm the refund:
        1. Assign sequence number
        2. Update reservation state to cancelled
        3. Update reservation amounts (amount_refunded)
        """
        for rec in self:
            if rec.total_refund_amount <= 0:
                raise UserError(_('Total refund amount must be greater than zero.'))

            # Assign sequence number only on confirm
            if rec.name == _('New') or not rec.name:
                rec.name = self.env['ir.sequence'].next_by_code('vacation.refund') or _('New')

            reservation = rec.reservation_id

            # Set refund state = confirmed FIRST
            rec.state = 'confirmed'

            # Update reservation state to cancelled (since full refund is being processed)
            if reservation.state != 'cancelled':
                reservation.write({'state': 'cancelled'})

            # Recompute reservation amounts
            reservation._compute_amounts()
            reservation._compute_payment_state()

            rec.message_post(
                body=_(
                    'Refund %s confirmed.\n'
                    'Amount Paid by Customer: %.2f\n'
                    'Refund to Customer (75%%): %.2f\n'
                    'Administration Cost Kept (25%%): %.2f\n'
                    'Click "Payment" button to process cash payout.'
                ) % (
                         rec.name,
                         rec.amount_paid_by_customer,
                         rec.refund_amount_to_customer,
                         rec.admin_cost_kept,
                     )
            )

    def action_register_refund_payment(self):
        """
        Create outbound account.payment for the refund amount (75% of paid amount)
        """
        self.ensure_one()
        if self.state == 'draft':
            raise UserError(_('Please confirm the refund first.'))
        if self.state == 'paid':
            raise UserError(_('This refund has already been paid.'))
        if self.total_refund_amount <= 0:
            raise UserError(_('Refund amount must be greater than zero.'))

        reservation = self.reservation_id
        refund_amount = self.cash_to_return

        if reservation.amount_paid <= 0:
            raise UserError(_(
                'No payment received on this reservation yet.\n'
                'Cannot process refund without prior payment.'
            ))

        # Get or create the Vacation Registration journal
        journal = self.env['account.journal'].search([
            ('code', '=', 'VACREG'),
            ('company_id', '=', self.env.company.id),
        ], limit=1)
        if not journal:
            acct = self.env['account.account'].search([
                ('account_type', 'in', ['asset_cash', 'asset_current', 'asset_bank']),
            ], limit=1)
            if not acct:
                raise UserError(_('No cash/bank account found. Please set up Chart of Accounts.'))
            journal = self.env['account.journal'].create({
                'name': 'Vacation Registration',
                'code': 'VACREG',
                'type': 'cash',
                'company_id': self.env.company.id,
                'default_account_id': acct.id,
            })

        partner = reservation.guest_name

        ap_vals = {
            'payment_type': 'outbound',
            'partner_type': 'customer',
            'partner_id': partner.id if partner else False,
            'amount': refund_amount,
            'date': fields.Date.today(),
            'journal_id': journal.id,
        }

        payment_fields = self.env['account.payment']._fields
        memo_text = _('Refund %s (75%% of paid amount) — %s') % (self.name, reservation.name)
        if 'memo' in payment_fields:
            ap_vals['memo'] = memo_text
        elif 'ref' in payment_fields:
            ap_vals['ref'] = memo_text

        if journal.outbound_payment_method_line_ids:
            ap_vals['payment_method_line_id'] = journal.outbound_payment_method_line_ids[0].id

        # Create the payment
        ap = self.env['account.payment'].create(ap_vals)

        # Link to this refund
        self.account_move_id = ap.move_id.id if ap.move_id else False
        self.write({
            'state': 'paid',
            'refund_payment_ids': [(4, ap.id)],
        })

        self.message_post(
            body=_('Refund payment %s created (draft). Amount: %.2f (75%% of paid amount) — Please post it.') % (
                ap.name, refund_amount)
        )

        # Recompute reservation
        reservation._compute_amounts()
        reservation._compute_payment_state()

        # Open the account.payment form directly
        return {
            'name': _('Refund Payment — %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'account.payment',
            'view_mode': 'form',
            'res_id': ap.id,
            'target': 'current',
        }

    def action_view_refund_payments(self):
        """Open list of account.payment records created for this refund"""
        self.ensure_one()
        return {
            'name': _('Refund Payments — %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'account.payment',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.refund_payment_ids.ids)],
            'context': {},
        }

    def action_cancel(self):
        for rec in self:
            if rec.state in ('confirmed', 'paid'):
                raise UserError(_('Cannot cancel a confirmed/paid refund. Contact manager.'))
            rec.state = 'cancelled'

    def action_reset_draft(self):
        self.state = 'draft'

    def action_print_refund_receipt(self):
        return self.env.ref('vacation_rental.action_report_refund_receipt').report_action(self)
