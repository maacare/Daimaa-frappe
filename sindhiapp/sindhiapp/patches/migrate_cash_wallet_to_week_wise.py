"""
Patch: migrate_cash_wallet_to_week_wise

Restructures tabRider Cash Wallet from one-record-per-rider to
one-record-per-rider-per-week (like tabRider Earnings).

Steps:
1. Add new columns (year, period_month, week_start_date, week_end_date, period)
   to tabRider Cash Wallet if they don't exist.
2. For each unique (rider_id, period) in tabRider Cash Submission, create a
   new week-wise wallet record with correct cod_collected / submitted / pending.
3. Update tabRider Cash Submission.cash_wallet_id to point to the new records.
4. Remove old cumulative single-per-rider wallet records.
"""

import frappe
from datetime import datetime


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _add_column_if_missing(table, column, col_def):
    """Add a column to a raw DB table if it does not already exist.

    `table` must be the raw DB table name e.g. 'tabRider Cash Wallet'.
    Uses SHOW COLUMNS directly to avoid frappe.db.has_column(), which
    expects a DocType name (without 'tab') and would incorrectly try to
    look up 'tabtabRider Cash Wallet' when given 'tabRider Cash Wallet'.
    """
    existing = frappe.db.sql(
        f"SHOW COLUMNS FROM `{table}` LIKE %s", (column,), as_list=True
    )
    if not existing:
        frappe.db.sql(f"ALTER TABLE `{table}` ADD COLUMN `{column}` {col_def}")
        frappe.db.commit()


def _parse_period(period_str):
    """
    Parse a period string like 'Week 19 - 2026' → (19, 2026).
    Returns (None, None) if parsing fails.
    """
    try:
        parts = period_str.replace("Week ", "").split(" - ")
        week_no = int(parts[0].strip())
        year = int(parts[1].strip())
        return week_no, year
    except Exception:
        return None, None


def _get_week_dates(week_no, year, schedule_settings):
    """
    Derive week_start_date and week_end_date for a given week_no / year using
    the payout week calculator.  Returns (week_start_str, week_end_str).
    """
    from sindhiapp.sindhiapp.utils.payout_week_calculator import (
        get_payout_week_for_datetime,
        WEEKDAY_MAP,
    )
    from datetime import timedelta as _td, date as _date

    try:
        # Load schedule settings once (passed in)
        week_start_day = WEEKDAY_MAP.get(
            schedule_settings.get("week_start_day", "Monday"), 0
        ) if schedule_settings else 0
        week_end_day = WEEKDAY_MAP.get(
            schedule_settings.get("week_end_day", "Sunday"), 6
        ) if schedule_settings else 6
        week_len = (week_end_day - week_start_day) % 7

        # Find a date that falls in the desired week.
        # Start probing from Jan 1 of that year.
        jan1 = _date(year, 1, 1)
        # Find first week-start on or after Jan 1
        j1wd = jan1.weekday()
        if j1wd <= week_start_day:
            first_week_start = jan1 + _td(days=(week_start_day - j1wd))
        else:
            first_week_start = jan1 + _td(days=(7 - j1wd + week_start_day))

        # week_no is 1-based
        target_week_start = first_week_start + _td(weeks=(week_no - 1))
        target_week_end = target_week_start + _td(days=week_len)

        # Verify using get_payout_week_for_datetime
        mid = target_week_start + _td(days=1)
        check_dt = datetime(mid.year, mid.month, mid.day, 12, 0, 0)
        winfo = get_payout_week_for_datetime(check_dt, schedule_settings)
        if winfo["week_number"] == week_no and winfo["year"] == year:
            return winfo["week_start_date"], winfo["week_end_date"]

        # Fallback: return our computed values
        return str(target_week_start), str(target_week_end)
    except Exception:
        # Last-resort fallback
        from datetime import timedelta as _td2, date as _d2
        jan1 = _d2(year, 1, 1)
        week_start = jan1 + _td2(weeks=(week_no - 1))
        week_end = week_start + _td2(days=6)
        return str(week_start), str(week_end)


# ─────────────────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────────────────

def execute():
    # ── Step 1: Add new columns ──────────────────────────────────────────────
    _add_column_if_missing("tabRider Cash Wallet", "year",            "INT NOT NULL DEFAULT 0")
    _add_column_if_missing("tabRider Cash Wallet", "period_month",    "VARCHAR(2) NOT NULL DEFAULT ''")
    _add_column_if_missing("tabRider Cash Wallet", "week_start_date", "DATE NULL")
    _add_column_if_missing("tabRider Cash Wallet", "week_end_date",   "DATE NULL")
    _add_column_if_missing("tabRider Cash Wallet", "period",          "VARCHAR(50) NOT NULL DEFAULT ''")
    # week_no was added by the previous patch; ensure it exists
    _add_column_if_missing("tabRider Cash Wallet", "week_no",         "INT NOT NULL DEFAULT 0")

    # ── Step 2: Load schedule settings once ─────────────────────────────────
    try:
        from sindhiapp.sindhiapp.utils.payout_week_calculator import _load_schedule_settings
        schedule_settings = _load_schedule_settings()
    except Exception:
        schedule_settings = None

    # ── Step 3: Gather unique (rider_id, period) from tabRider Cash Submission ─
    combos = frappe.db.sql("""
        SELECT DISTINCT rider_id, period
        FROM `tabRider Cash Submission`
        WHERE period IS NOT NULL AND period != ''
        ORDER BY rider_id, period
    """, as_dict=True)

    created_wallets = {}  # key: (rider_id, week_no, year) → wallet_name

    for combo in combos:
        rider_id = combo["rider_id"]
        period   = combo["period"]

        week_no, year = _parse_period(period)
        if week_no is None:
            continue

        cache_key = (rider_id, week_no, year)
        if cache_key in created_wallets:
            continue

        # Derive week dates
        week_start_str, week_end_str = _get_week_dates(week_no, year, schedule_settings)
        try:
            week_start_dt = datetime.strptime(week_start_str, "%Y-%m-%d")
            period_month = week_start_dt.strftime("%m")   # "01" … "12"
        except Exception:
            period_month = "01"

        # Build expected wallet name
        wallet_name = f"RCW-{rider_id}-{year}-{period_month}-W{week_no}"

        # ── Compute COD collected for this week ──────────────────────────────
        cod_result = frappe.db.sql("""
            SELECT COALESCE(SUM(o.total_amount_payable), 0) AS total
            FROM `tabOrder` o
            LEFT JOIN `tabDelivery_History` dh ON dh.order_id = o.name
            WHERE o.assigned_rider = %s
              AND o.payment_status = 'Cash Collected'
              AND DATE(dh.date_time_delivery) BETWEEN %s AND %s
        """, (rider_id, week_start_str, week_end_str), as_dict=True)
        cod_collected = float(cod_result[0]["total"] or 0) if cod_result else 0.0

        # ── Compute submitted for this period ────────────────────────────────
        sub_result = frappe.db.sql("""
            SELECT COALESCE(SUM(amount_submitted), 0) AS total
            FROM `tabRider Cash Submission`
            WHERE rider_id = %s AND period = %s
        """, (rider_id, period), as_dict=True)
        submitted = float(sub_result[0]["total"] or 0) if sub_result else 0.0
        pending   = max(0.0, cod_collected - submitted)

        # ── Count orders and submissions for this week ───────────────────────
        order_counts = frappe.db.sql("""
            SELECT
                COUNT(DISTINCT o.name) AS total_orders,
                COUNT(DISTINCT CASE WHEN o.payment_type = 'Cash' THEN o.name END) AS cod_orders
            FROM `tabOrder` o
            LEFT JOIN `tabDelivery_History` dh ON dh.order_id = o.name
            WHERE o.assigned_rider = %s
              AND DATE(dh.date_time_delivery) BETWEEN %s AND %s
        """, (rider_id, week_start_str, week_end_str), as_dict=True)
        total_orders = int(order_counts[0]["total_orders"] or 0) if order_counts else 0
        cod_orders   = int(order_counts[0]["cod_orders"] or 0) if order_counts else 0

        sub_count = frappe.db.count("Rider Cash Submission", {
            "rider_id": rider_id, "period": period
        })

        last_sub = frappe.db.sql("""
            SELECT MAX(submission_date) AS last_date
            FROM `tabRider Cash Submission`
            WHERE rider_id = %s AND period = %s
        """, (rider_id, period), as_dict=True)
        last_submission_date = last_sub[0]["last_date"] if last_sub else None

        # Determine wallet status
        status = "Pending"
        if submitted >= cod_collected and cod_collected > 0:
            status = "Settled"
        elif submitted > 0:
            status = "Submitted"

        # ── Create or update the week-wise wallet record ─────────────────────
        if frappe.db.exists("Rider Cash Wallet", wallet_name):
            # Update in case figures changed
            frappe.db.sql("""
                UPDATE `tabRider Cash Wallet`
                SET cod_collected      = %s,
                    submitted          = %s,
                    pending            = %s,
                    total_orders       = %s,
                    cod_orders         = %s,
                    total_submissions  = %s,
                    last_submission_date = %s,
                    status             = %s,
                    week_no            = %s,
                    year               = %s,
                    period_month       = %s,
                    week_start_date    = %s,
                    week_end_date      = %s,
                    period             = %s,
                    modified           = NOW()
                WHERE name = %s
            """, (cod_collected, submitted, pending,
                  total_orders, cod_orders, sub_count,
                  last_submission_date, status,
                  week_no, year, period_month,
                  week_start_str, week_end_str, period,
                  wallet_name))
        else:
            # Fetch rider info for city/name
            rider_info = frappe.db.get_value(
                "Rider", rider_id, ["full_name", "city"], as_dict=True
            ) or {}

            frappe.db.sql("""
                INSERT INTO `tabRider Cash Wallet`
                    (name, rider_id, rider_name, city,
                     cod_collected, submitted, pending,
                     today_collection, this_week_collection,
                     total_orders, cod_orders,
                     total_submissions, last_submission_date,
                     status, verified_by,
                     week_no, year, period_month,
                     week_start_date, week_end_date, period,
                     creation, modified, modified_by, owner, docstatus)
                VALUES
                    (%s, %s, %s, %s,
                     %s, %s, %s,
                     0, 0,
                     %s, %s,
                     %s, %s,
                     %s, '',
                     %s, %s, %s,
                     %s, %s, %s,
                     NOW(), NOW(), 'Administrator', 'Administrator', 0)
            """, (wallet_name, rider_id,
                  rider_info.get("full_name", ""),
                  rider_info.get("city", ""),
                  cod_collected, submitted, pending,
                  total_orders, cod_orders,
                  sub_count, last_submission_date,
                  status,
                  week_no, year, period_month,
                  week_start_str, week_end_str, period))

        frappe.db.commit()
        created_wallets[cache_key] = wallet_name

    # ── Step 4: Update tabRider Cash Submission.cash_wallet_id ──────────────
    for (rider_id, week_no, year), wallet_name in created_wallets.items():
        # Derive period string from wallet name context
        period = frappe.db.get_value("Rider Cash Wallet", wallet_name, "period")
        if period:
            frappe.db.sql("""
                UPDATE `tabRider Cash Submission`
                SET cash_wallet_id = %s
                WHERE rider_id = %s AND period = %s
            """, (wallet_name, rider_id, period))

    frappe.db.commit()

    # ── Step 5: Remove old cumulative single-per-rider wallet records ────────
    # Old records have period = '' (not yet set by this migration) and
    # their name follows the old pattern RCW-{rider_id}-{#####}
    # We identify them: period is empty AND name is NOT in our created set.
    new_wallet_names = list(created_wallets.values())

    old_records = frappe.db.sql("""
        SELECT name FROM `tabRider Cash Wallet`
        WHERE (period IS NULL OR period = '')
    """, as_dict=True)

    for rec in old_records:
        if rec["name"] not in new_wallet_names:
            try:
                frappe.db.sql(
                    "DELETE FROM `tabRider Cash Wallet` WHERE name = %s",
                    (rec["name"],)
                )
            except Exception:
                pass

    frappe.db.commit()
    frappe.log_error(
        f"migrate_cash_wallet_to_week_wise: created/updated {len(created_wallets)} week-wise wallet records, "
        f"removed {len(old_records)} old records.",
        "Migration Info"
    )
