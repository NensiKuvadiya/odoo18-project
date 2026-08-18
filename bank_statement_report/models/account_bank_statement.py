from odoo import api, fields, models, _
from odoo.exceptions import UserError


class AccountBankStatement(models.Model):
    _inherit = 'account.bank.statement'

    # ─────────────────────────────────────────────────────────────
    # Ending Balance: balance_start + sum(ALL lines amount)
    # ─────────────────────────────────────────────────────────────
    balance_end_real = fields.Monetary(
        string='Ending Balance',
        compute='_compute_balance_end_real_custom',
        store=True,
        readonly=False,
        help='Auto-updates: Opening Balance + Sum of all reconciled transactions.',
    )

    @api.depends('line_ids.is_reconciled', 'line_ids.amount', 'balance_start')
    def _compute_balance_end_real_custom(self):
        for statement in self:
            reconciled_lines = statement.line_ids.filtered(lambda l: l.is_reconciled)
            reconciled_total = sum(reconciled_lines.mapped('amount'))
            statement.balance_end_real = statement.balance_start + reconciled_total

    journal_id = fields.Many2one(
        comodel_name='account.journal',
        compute='_compute_journal_id',
        store=True,
        readonly=False,
        check_company=True,
        domain="[('type', 'in', ['bank', 'cash', 'credit'])]",
    )

    unreconciled_lines_count = fields.Integer(
        string='To Reconcile',
        compute='_compute_unreconciled_lines_count',
    )

    @api.depends('line_ids.journal_id')
    def _compute_journal_id(self):
        for statement in self:
            journals = statement.line_ids.journal_id
            if journals:
                statement.journal_id = journals[0]

    @api.depends('line_ids.is_reconciled')
    def _compute_unreconciled_lines_count(self):
        for statement in self:
            statement.unreconciled_lines_count = len(
                statement.line_ids.filtered(lambda l: not l.is_reconciled)
            )

    def action_open_statement_lines(self):
        self.ensure_one()
        return {
            'name': 'Bank Transactions',
            'type': 'ir.actions.act_window',
            'res_model': 'account.bank.statement.line',
            'view_mode': 'list',
            'views': [(self.env.ref('bank_statement_report.view_bank_statement_line_list_custom').id, 'list')],
            'domain': [('statement_id', '=', self.id)],
            'context': {
                'default_statement_id': self.id,
                'default_journal_id': self.journal_id.id,
            },
        }

    def action_open_reconcile(self):
        self.ensure_one()
        unreconciled = self.line_ids.filtered(lambda l: not l.is_reconciled)
        if not unreconciled:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('All Reconciled! ✅'),
                    'message': _('All statement lines are already reconciled.'),
                    'type': 'success',
                    'sticky': False,
                },
            }
        return {
            'name': _('Transactions to Reconcile'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.bank.statement.line',
            'view_mode': 'list',
            'views': [(self.env.ref('bank_statement_report.view_bank_statement_line_list_custom').id, 'list')],
            'domain': [
                ('statement_id', '=', self.id),
                ('is_reconciled', '=', False),
            ],
            'context': {
                'default_statement_id': self.id,
                'default_journal_id': self.journal_id.id,
            },
        }

    @api.model
    def create(self, vals):
        if not vals.get('name') or vals.get('name') == '/':
            seq = self.env['ir.sequence'].next_by_code('account.bank.statement')
            vals['name'] = seq or '/'
        return super().create(vals)

class AccountBankStatementLine(models.Model):
    _inherit = 'account.bank.statement.line'

    def write(self, vals):
        if 'move_id' in vals and vals.get('move_id'):
            self = self.with_context(bypass_move_draft_check=True)
        return super().write(vals)

    def action_reconcile_line(self):
        """
        Open Reconcile button → Wizard .

        RULE: ref (Cheque No / UTR) is MANDATORY.
              User must enter it manually — no auto-fill.
              If blank → UserError, wizard does NOT open.
        """
        self.ensure_one()

        if self.is_reconciled:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Already Reconciled'),
                    'message': _('This transaction is already reconciled.'),
                    'type': 'info',
                    'sticky': False,
                },
            }

        # ─────────────────────────────────────────────────────────
        # VALIDATION: ref is required — user must enter manually.
        # No auto-fill. If blank → block with clear error message.
        # ─────────────────────────────────────────────────────────
        if not self.ref:
            raise UserError(_(
                'Reference / Cheque No is required before reconciling.\n\n'
                'Please enter the Ref / Cheque No for this transaction '
                '(e.g., Cheque Number, NEFT/RTGS/IMPS Reference,or Payment Reference) '
                'and try again.'
            ))

        # Wizard create with best auto-suggestion
        wizard = self.env['bank.reconcile.wizard'].create({
            'statement_line_id': self.id,
        })
        wizard._auto_suggest_match()

        return {
            'name': _('Reconcile: %s') % (self.payment_ref or self.ref or self.name or ''),
            'type': 'ir.actions.act_window',
            'res_model': 'bank.reconcile.wizard',
            'view_mode': 'form',
            'res_id': wizard.id,
            'target': 'new',
            'context': {'default_statement_line_id': self.id},
        }

    def action_undo_reconciliation(self):
        self.ensure_one()
        return super().action_undo_reconciliation()


class AccountMove(models.Model):
    _inherit = 'account.move'

    def write(self, vals):
        if self.env.context.get('bypass_move_draft_check'):
            self = self.with_context(skip_readonly_check=True)
        if 'date' in vals and self.env.context.get('is_statement_line'):
            self = self.with_context(skip_readonly_check=True)
        return super().write(vals)