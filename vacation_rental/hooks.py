"""
hooks.py — Odoo module lifecycle hooks for vacation_rental

ROOT CAUSE OF InFailedSqlTransaction:
══════════════════════════════════════════════════════════════════════
Odoo uninstall flow:
  1. uninstall_hook(env) runs  ← our code
  2. Registry.new(..., update_module=True) called
  3. load_modules() → env.flush_all() → _recompute_all()
  4. _recompute_all loops env._recompute_todo (pending compute jobs)
  5. mail_thread._track_prepare reads record fields
  6. Table already deleted → psycopg2 InFailedSqlTransaction

THE FIX:
  • Use direct SQL DELETE (no ORM → no new recompute jobs added)
  • At END of hook: clear env._recompute_todo for our models
  • Call env.invalidate_all() to flush ORM record cache
  This ensures flush_all() has nothing to process for our models.
══════════════════════════════════════════════════════════════════════
"""
import logging
_logger = logging.getLogger(__name__)

# DB table names — child tables FIRST, parent LAST (FK order)
_MODULE_TABLES = [
    'vacation_refund_account_payment_rel',
    'vacation_refund_line',
    'vacation_reservation_line',
    'vacation_expense_line',
    'vacation_refund',
    'vacation_payment',
    'vacation_reservation',
    'vacation_daily_report',
    'vacation_pricing_master',
    'vacation_services_master',
    'vacation_rental_price',
    'vacation_house',
    'vacation_house_type',
    'vacation_expense_category',
]

# Model technical names (for mail cleanup + recompute clear + orphan views)
_MODULE_MODELS = [
    'vacation.reservation',
    'vacation.refund',
    'vacation.refund.line',
    'vacation.payment',
    'vacation.house',
    'vacation.house.type',
    'vacation.daily.report',
    'vacation.expense.line',
    'vacation.pricing.master',
    'vacation.services.master',
    'vacation.rental.price',
    'vacation.expense.category',
    'vacation.reservation.line',
    'vacation.property.revenue.report',
    'vacation.property.revenue.line',
    'vacation.property.refund.line',
    'vacation.refund.wizard',
    'vacation.refund.wizard.line',
    'vacation.payment.register',
]


def pre_init_hook(env):
    _logger.info("vacation_rental: pre_init_hook — cleaning before install...")
    _sql_delete_all(env)


def post_init_hook(env):
    _logger.info("vacation_rental: post_init_hook complete.")


def uninstall_hook(env):
    """
    Uninstall hook — direct SQL + recompute cache clear.
    This prevents the InFailedSqlTransaction in flush_all().
    """
    _logger.info("vacation_rental: uninstall_hook starting...")
    _sql_delete_all(env)
    _clear_recompute_cache(env)
    _logger.info("vacation_rental: uninstall_hook complete.")


# ─────────────────────────────────────────────────────────────────────────────

def _clear_recompute_cache(env):
    """
    Clear Odoo's pending recompute todo list for our models.

    After SQL DELETE, Odoo's env._recompute_todo may still contain
    Field → record_ids entries for our models. When flush_all() runs
    after uninstall it tries to recompute those → reads deleted tables
    → InFailedSqlTransaction.

    We clear those entries here so flush_all() skips our models.
    """
    try:
        # env._recompute_todo is a dict: {Field: OrderedSet(ids)}
        # Remove any field whose model is one of ours
        recompute_todo = getattr(env, '_recompute_todo', {})
        to_remove = [
            field for field in list(recompute_todo.keys())
            if hasattr(field, 'model_name') and field.model_name in _MODULE_MODELS
        ]
        for field in to_remove:
            del recompute_todo[field]
        if to_remove:
            _logger.info(
                "vacation_rental: Cleared %d pending recompute entries for module models",
                len(to_remove)
            )
    except Exception as e:
        _logger.warning("vacation_rental: recompute cache clear warning: %s", e)

    try:
        # Invalidate ORM record cache so no stale records remain
        env.invalidate_all()
        _logger.info("vacation_rental: ORM cache invalidated.")
    except Exception as e:
        _logger.warning("vacation_rental: invalidate_all warning: %s", e)


def _sql_delete_all(env):
    """Delete all vacation_rental data using direct SQL (bypasses ORM/mail tracking)."""
    cr = env.cr

    # 1. Delete mail records first (they FK-reference our tables)
    _delete_mail_records(cr)

    # 2. DELETE each table — child → parent order
    for table in _MODULE_TABLES:
        _sql_delete_table(cr, table)

    # 3. Orphan view cleanup (ORM safe — ir.ui.view has no mail.thread)
    _clean_orphan_views(env)

    # 4. VACREG journal cleanup
    _clean_vacreg_journal(env)


def _delete_mail_records(cr):
    """Remove mail tracking/message/activity rows that reference our model records."""
    models_tuple = tuple(_MODULE_MODELS)
    steps = [
        ('mail_tracking_value',
         "DELETE FROM mail_tracking_value WHERE mail_message_id IN "
         "(SELECT id FROM mail_message WHERE model IN %s)"),
        ('mail_message',
         "DELETE FROM mail_message WHERE model IN %s"),
        ('mail_activity',
         "DELETE FROM mail_activity WHERE res_model IN %s"),
    ]
    for label, sql in steps:
        sp = 'vr_mail_' + label
        try:
            cr.execute("SAVEPOINT %s" % sp)
            cr.execute(sql, [models_tuple])
            _logger.info("vacation_rental: Cleaned %s (%d rows)", label, cr.rowcount)
            cr.execute("RELEASE SAVEPOINT %s" % sp)
        except Exception as e:
            _logger.warning("vacation_rental: %s cleanup warning: %s", label, e)
            try:
                cr.execute("ROLLBACK TO SAVEPOINT %s" % sp)
            except Exception:
                pass


def _sql_delete_table(cr, table_name):
    """DELETE all rows from a table with savepoint safety."""
    sp = 'vr_del_' + table_name
    try:
        cr.execute("SAVEPOINT %s" % sp)
        cr.execute(
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_schema='public' AND table_name=%s",
            [table_name]
        )
        if cr.fetchone():
            cr.execute("DELETE FROM %s" % table_name)
            if cr.rowcount:
                _logger.info(
                    "vacation_rental: Deleted %d rows from '%s'",
                    cr.rowcount, table_name
                )
        cr.execute("RELEASE SAVEPOINT %s" % sp)
    except Exception as e:
        _logger.warning("vacation_rental: Could not delete '%s': %s", table_name, e)
        try:
            cr.execute("ROLLBACK TO SAVEPOINT %s" % sp)
        except Exception:
            pass


def _clean_vacreg_journal(env):
    try:
        journal = env['account.journal'].sudo().search(
            [('code', '=', 'VACREG'), ('company_id', '=', env.company.id)], limit=1
        )
        if journal:
            posted = env['account.move'].sudo().search_count(
                [('journal_id', '=', journal.id), ('state', '=', 'posted')]
            )
            if not posted:
                journal.sudo().unlink()
    except Exception as e:
        _logger.warning("vacation_rental: VACREG journal cleanup warning: %s", e)


def _clean_orphan_views(env):
    try:
        registered_ids = set(
            env['ir.model.data'].sudo().search([
                ('module', '=', 'vacation_rental'),
                ('model', '=', 'ir.ui.view'),
            ]).mapped('res_id')
        )
        all_views = env['ir.ui.view'].sudo().search([('model', 'in', _MODULE_MODELS)])
        orphans = all_views.filtered(lambda v: v.id not in registered_ids)
        if orphans:
            _logger.info(
                "vacation_rental: Removing %d orphaned views: %s",
                len(orphans), orphans.mapped('name')
            )
            orphans.unlink()
    except Exception as e:
        _logger.warning("vacation_rental: Orphan view cleanup warning: %s", e)
