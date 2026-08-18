from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo import Command


class BankReconcileWizard(models.TransientModel):
    """
    Bank Statement Reconciliation Wizard

    RECONCILIATION LOGIC (Odoo 18):
    ============================================================
    Statement Line move has 2 journal lines:
      Line 1 (Liquidity) : Bank Account      Dr/Cr  [NEVER touch]
      Line 2 (Suspense)  : Suspense Account  Cr/Dr  [Replace this]

    Fix: Replace suspense line account with invoice line account,
    then both lines are on same account -> reconcile() works!

    3 SCENARIOS:
    ============================================================
    1. Bank Amount == Invoice Amount  -> Full Reconcile
    2. Bank Amount <  Invoice Amount  -> Partial Reconcile
                                         (remaining stays open on invoice)
    3. Bank Amount >  Invoice Amount  -> Write-off Account mandatory
                                         (invoice settled + difference entry created)

    AUTO-SUGGEST PRIORITY:
    ============================================================
    1. ref match on move_id.ref OR move_id.name  -> High confidence
    2. payment memo match (Python loop, safe)     -> High confidence
    3. partner + exact amount                     -> Medium confidence
    4. partner + approx amount (+-10%)            -> Medium confidence
    5. partner only                               -> Low confidence
    """
    _name = 'bank.reconcile.wizard'
    _description = 'Bank Statement Reconciliation Wizard'

    # ── Statement Line Info (readonly display) ──────────────────
    statement_line_id = fields.Many2one(
        'account.bank.statement.line',
        string='Statement Line',
        required=True,
        readonly=True,
    )
    line_date = fields.Date(
        string='Date',
        related='statement_line_id.date',
        readonly=True,
    )
    line_label = fields.Char(
        string='Description',
        related='statement_line_id.payment_ref',
        readonly=True,
    )
    line_ref = fields.Char(
        string='Ref / Cheque No',
        related='statement_line_id.ref',
        readonly=True,
    )
    line_partner = fields.Many2one(
        'res.partner',
        string='Partner',
        related='statement_line_id.partner_id',
        readonly=True,
    )
    line_amount = fields.Monetary(
        string='Bank Amount',
        related='statement_line_id.amount',
        readonly=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='statement_line_id.currency_id',
        readonly=True,
    )
    company_id = fields.Many2one(
        'res.company',
        related='statement_line_id.company_id',
        readonly=True,
    )

    # ── Match confidence indicator ───────────────────────────────
    match_confidence = fields.Selection([
        ('high',   'High - Ref matched'),
        ('medium', 'Medium - Partner + Amount matched'),
        ('low',    'Low - Partner only matched'),
        ('none',   'No auto-match found'),
    ], string='Match Confidence', readonly=True)

    # ── Reconcile Method ─────────────────────────────────────────
    reconcile_type = fields.Selection([
        ('invoice',  'Match with Invoice / Payment'),
        ('writeoff', 'Write-off (Bank Charges / Interest)'),
    ], string='Reconcile Method', default='invoice', required=True)

    # ── Invoice / Payment match ──────────────────────────────────
    move_line_id = fields.Many2one(
        'account.move.line',
        string='Invoice / Payment Line',
        domain="[('reconciled', '=', False),"
               " ('parent_state', '=', 'posted'),"
               " ('account_id.reconcile', '=', True),"
               " ('company_id', '=', company_id)]",
    )
    matched_amount = fields.Monetary(
        string='Invoice Amount',
        compute='_compute_amounts',
        currency_field='currency_id',
    )
    difference_amount = fields.Monetary(
        string='Difference',
        compute='_compute_amounts',
        currency_field='currency_id',
    )

    # ── Write-off ────────────────────────────────────────────────
    writeoff_account_id = fields.Many2one(
        'account.account',
        string='Write-off / Charges Account',
        domain="[('deprecated', '=', False),"
               " ('account_type', 'not in', ['asset_receivable', 'liability_payable']),"
               " ('company_ids', 'parent_of', company_id)]",
        help='Bank Charges: select an Expense account\nBank Interest: select an Income account\nDo NOT use Receivable or Payable accounts.',
    )
    writeoff_label = fields.Char(
        string='Write-off Label',
        default='Bank Charges',
    )

    # ── Computed amounts ─────────────────────────────────────────
    @api.depends('move_line_id', 'line_amount')
    def _compute_amounts(self):
        for wiz in self:
            if wiz.move_line_id:
                inv_residual = abs(wiz.move_line_id.amount_residual)
                stmt_amount  = abs(wiz.line_amount)
                wiz.matched_amount    = inv_residual
                wiz.difference_amount = round(stmt_amount - inv_residual, 2)
            else:
                wiz.matched_amount    = 0.0
                wiz.difference_amount = abs(wiz.line_amount) if wiz.line_amount else 0.0

    # ── Auto-suggest ─────────────────────────────────────────────
    def _auto_suggest_match(self):
        """
        Auto-suggest the best matching invoice/payment line.

        Safe fields only (Odoo 18 verified):
        - account.move.line: move_id.ref, move_id.name, partner_id,
                             amount_residual, balance, reconciled,
                             parent_state, account_id, company_id
        - account.payment: memo field checked via Python (not ORM domain)
        """
        if not self.statement_line_id:
            return

        st = self.statement_line_id
        base_domain = [
            ('reconciled',           '=', False),
            ('parent_state',         '=', 'posted'),
            ('account_id.reconcile', '=', True),
            ('company_id',           '=', st.company_id.id),
        ]
        if st.amount > 0:
            base_domain.append(('balance', '>', 0))
        else:
            base_domain.append(('balance', '<', 0))

        stmt_amount = abs(st.amount)
        ref = (st.ref or '').strip()

        # Priority 1: move ref or name exact match
        if ref:
            domain = base_domain + [
                '|',
                ('move_id.ref',  '=', ref),
                ('move_id.name', '=', ref),
            ]
            match = self.env['account.move.line'].search(domain, limit=1)
            if match:
                self.write({'move_line_id': match.id, 'match_confidence': 'high'})
                return

        # Priority 2: Payment memo match (Python loop - safe for Odoo 18)
        # account.payment uses 'memo' field in Odoo 18, not 'ref'
        if ref:
            payments = self.env['account.payment'].search([
                ('state',      '=', 'posted'),
                ('company_id', '=', st.company_id.id),
            ])
            for payment in payments:
                pmemo = (getattr(payment, 'memo', '') or '').strip()
                if pmemo == ref and payment.move_id:
                    line = self.env['account.move.line'].search(
                        base_domain + [('move_id', '=', payment.move_id.id)],
                        limit=1
                    )
                    if line:
                        self.write({'move_line_id': line.id, 'match_confidence': 'high'})
                        return

        # Priority 3: Partner + exact amount
        if st.partner_id:
            domain = base_domain + [
                ('partner_id',      '=', st.partner_id.id),
                ('amount_residual', 'in', [stmt_amount, -stmt_amount]),
            ]
            match = self.env['account.move.line'].search(domain, limit=1)
            if match:
                self.write({'move_line_id': match.id, 'match_confidence': 'medium'})
                return

            # Priority 4: Partner + approx amount (+-10%)
            tolerance = round(stmt_amount * 0.10, 2)
            all_lines = self.env['account.move.line'].search(
                base_domain + [('partner_id', '=', st.partner_id.id)]
            )
            for line in all_lines:
                if abs(abs(line.amount_residual) - stmt_amount) <= tolerance:
                    self.write({'move_line_id': line.id, 'match_confidence': 'medium'})
                    return

            # Priority 5: Partner only
            match = self.env['account.move.line'].search(
                base_domain + [('partner_id', '=', st.partner_id.id)],
                limit=1
            )
            if match:
                self.write({'move_line_id': match.id, 'match_confidence': 'low'})
                return

        self.write({'match_confidence': 'none'})

    # ── Main reconcile action ─────────────────────────────────────
    def action_reconcile(self):
        self.ensure_one()
        st_line = self.statement_line_id

        if self.reconcile_type == 'invoice':
            if not self.move_line_id:
                raise UserError(_('Please select an Invoice or Payment to match with.'))
            self._do_invoice_reconcile(st_line)

        elif self.reconcile_type == 'writeoff':
            if not self.writeoff_account_id:
                raise UserError(_(
                    'Please select a Write-off Account.\n'
                    'For Bank Charges: select an Expense account.\n'
                    'For Bank Interest: select an Income account.'
                ))
            self._do_writeoff_reconcile(st_line)

        # Ending balance auto-update
        if st_line.statement_id:
            st_line.statement_id._compute_balance_end_real_custom()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Reconciled Successfully!'),
                'message': _('Transaction "%s" has been reconciled.') % (st_line.payment_ref or st_line.ref or ''),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    # ── Invoice match reconciliation ──────────────────────────────
    def _do_invoice_reconcile(self, st_line):
        """
        Steps:
        1. Validate amounts
        2. Replace suspense line account with invoice line account
        3. Call reconcile() - Odoo handles partial/full automatically
        4. If difference exists, create a write-off journal entry
        """
        invoice_line   = self.move_line_id
        target_account = invoice_line.account_id

        stmt_amount  = abs(st_line.amount)
        inv_residual = abs(invoice_line.amount_residual)
        difference   = round(stmt_amount - inv_residual, 2)

        # Bank > Invoice: write-off account is mandatory
        if difference > 0 and not self.writeoff_account_id:
            raise UserError(_(
                'Amount Mismatch!\n\n'
                'Bank Statement Amount : %(bank)s\n'
                'Invoice/Payment Amount: %(inv)s\n'
                'Difference            : %(diff)s\n\n'
                'The bank amount is %(diff)s more than the invoice.\n'
                'Please select a Write-off Account below to handle the difference.'
            ) % {
                'bank': '{} {:,.2f}'.format(st_line.currency_id.symbol, stmt_amount),
                'inv':  '{} {:,.2f}'.format(st_line.currency_id.symbol, inv_residual),
                'diff': '{} {:,.2f}'.format(st_line.currency_id.symbol, difference),
            })

        # Find suspense line
        _liq, suspense_lines, _other = st_line._seek_for_lines()
        if not suspense_lines:
            raise UserError(_(
                'No suspense line found on this transaction.\n'
                'It may already be reconciled.'
            ))

        # Replace suspense account with invoice account
        st_line.move_id.with_context(skip_readonly_check=True).write({
            'line_ids': [Command.update(suspense_lines.id, {
                'account_id': target_account.id,
                'partner_id': invoice_line.partner_id.id or st_line.partner_id.id or False,
            })]
        })

        updated_line = st_line.move_id.line_ids.filtered(
            lambda l: l.account_id == target_account
        )
        if not updated_line:
            raise UserError(_('Account update failed. Please check journal configuration.'))

        if difference > 0 and self.writeoff_account_id:
            # Fully reconcile invoice, then create write-off entry for difference
            (updated_line + invoice_line).reconcile()
            self._create_writeoff_entry(st_line, target_account, difference)
        else:
            # Same amount OR Bank < Invoice: Odoo handles partial automatically
            (updated_line + invoice_line).reconcile()

    def _create_writeoff_entry(self, st_line, receivable_account, difference):
        """Create a journal entry for the remaining difference amount."""
        is_receipt = st_line.amount > 0
        writeoff_move = self.env['account.move'].create({
            'journal_id': st_line.journal_id.id,
            'date': st_line.date,
            'ref': _('Write-off: ') + (st_line.payment_ref or st_line.ref or ''),
            'line_ids': [
                Command.create({
                    'account_id': receivable_account.id,
                    'partner_id': st_line.partner_id.id or False,
                    'debit':  difference if is_receipt else 0.0,
                    'credit': 0.0 if is_receipt else difference,
                    'name': self.writeoff_label or _('Write-off Difference'),
                }),
                Command.create({
                    'account_id': self.writeoff_account_id.id,
                    'partner_id': st_line.partner_id.id or False,
                    'debit':  0.0 if is_receipt else difference,
                    'credit': difference if is_receipt else 0.0,
                    'name': self.writeoff_label or _('Write-off Difference'),
                }),
            ],
        })
        writeoff_move.action_post()

    # ── Pure write-off (bank charges / interest) ──────────────────
    def _do_writeoff_reconcile(self, st_line):
        """
        Pure write-off: No matching invoice.
        The full bank amount goes to the write-off account.
        Use case: bank charges, bank interest credited directly.
        """
        writeoff_account = self.writeoff_account_id

        # Safety check: receivable/payable accounts are not valid for write-off
        if writeoff_account.account_type in ('asset_receivable', 'liability_payable'):
            raise UserError(_(
                'Invalid Write-off Account!\n\n'
                '"%s" is a receivable/payable account and cannot be used for write-off.\n\n'
                'Valid write-off accounts:\n'
                '  - Bank Charges   -> Expense account\n'
                '  - Bank Interest  -> Income account\n\n'
                'If you need to match an invoice or payment, use "Match with Invoice / Payment" instead.'
            ) % writeoff_account.name)

        _liq, suspense_lines, _other = st_line._seek_for_lines()
        if not suspense_lines:
            raise UserError(_('No suspense line found. This transaction may already be reconciled.'))

        # Replace suspense account with write-off account
        st_line.move_id.with_context(skip_readonly_check=True).write({
            'line_ids': [Command.update(suspense_lines.id, {
                'account_id': writeoff_account.id,
                'name': self.writeoff_label or _('Write-off'),
                'partner_id': st_line.partner_id.id or False,
            })]
        })

        # If write-off account is reconcilable, reconcile it
        if writeoff_account.reconcile:
            updated_line = st_line.move_id.line_ids.filtered(
                lambda l: l.account_id == writeoff_account
            )
            if updated_line:
                updated_line.reconcile()
