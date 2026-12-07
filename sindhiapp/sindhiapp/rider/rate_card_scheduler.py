"""
Rate Card Weekly Rollover Scheduler
====================================
Runs daily (via hooks.py scheduler_events).

Logic:
  1. Determine the current payout-week (week_number + year).
  2. For each rate-card table, check if a record already exists for this week.
  3. If NOT, copy the most-recent previous week's records into new rows tagged
     with the current week, mark them is_active=1, and mark the previous ones
     is_active=0.

This way every payout week gets its own snapshot of the rate card, and payout
calculations can look up the exact rate card that was in effect for that week.

Single-record tables (one active row):
  - Rider Pay Settings
  - Rider Ontime Bonus Settings
  - Rider Rating Bonus Settings
  - Rider Referral Bonus Settings
  - Rider Festival Bonus Settings
  - Rider Deduction Settings

Multi-record tables (multiple rows per week, identified by is_active):
  - Rider Weekly Milestone
  - Rider Shift Bonus
  - Rider Deduction Rule
"""

import frappe
import json
from datetime import datetime


# ---------------------------------------------------------------------------
# Week resolution helper
# ---------------------------------------------------------------------------

def _get_activation_week():
    """
    Return the payout-week info the rate-card scheduler should target for
    activation and rollover.

    Normally this is identical to get_current_payout_week().  However, when
    today is PAST the week_end_date (the 'gap' period between payout weeks),
    the standard calculator still points to the week that just ended (because
    it always looks backward to the last week_start_day).  In that case we
    advance to the NEXT configured week so the rate card transitions as soon as
    the previous week ends — not on the next week_start_day.

    Example (Mon–Wed schedule):
      Week 22: Jun 1–3.  On Thursday Jun 4, get_current_payout_week() returns
      Week 22 (last Monday = Jun 1, week_end = Jun 3).  But today (Jun 4) >
      week_end (Jun 3), so we compute the next week_start_day occurrence:
        days_to_next_monday = (0 - 3) % 7 = 4  →  next_start = Jun 8
      get_payout_week_for_datetime(Jun 8) → Week 23 (Jun 8–10).
      The scheduler therefore activates Week 23 on Thursday Jun 4 instead of
      waiting until Monday Jun 8.

    Back-to-back weeks (e.g. Mon–Sun) have no gap, so today is never > week_end
    before the next week_start — the adjustment never triggers.
    """
    from sindhiapp.sindhiapp.utils.payout_week_calculator import (
        get_current_payout_week, get_payout_week_for_datetime,
        WEEKDAY_MAP, _load_schedule_settings,
    )
    from datetime import date as _date, datetime as _dt, timedelta as _td
    from frappe.utils import getdate

    week_info = get_current_payout_week()
    week_end_date = getdate(str(week_info['week_end_date']))
    today = _date.today()

    if today <= week_end_date:
        # Week still in progress — use current week as-is
        return week_info

    # --- Gap period: today is past the week_end_date ---
    # Compute the next occurrence of week_start_day from today.
    settings = _load_schedule_settings()
    week_start_weekday = WEEKDAY_MAP[settings['week_start_day']]
    days_to_next = (week_start_weekday - today.weekday()) % 7
    # days_to_next == 0 means today IS the week_start_day → next week starts today
    next_start = today + _td(days=days_to_next)
    next_week_info = get_payout_week_for_datetime(
        _dt.combine(next_start, _dt.min.time())
    )
    return next_week_info


# ---------------------------------------------------------------------------
# Entry point called by the scheduler
# ---------------------------------------------------------------------------

def auto_rollover_rate_card():
    """Daily cron: roll rate-card settings forward into the current payout week."""
    # First pass: ensure is_active=1 points to the correct week (handles pre-created drafts
    # and records saved with week_number=0 via manual admin actions).
    activate_current_week_rate_card()

    try:
        # Use gap-aware week resolution: if today is past the week_end_date we advance
        # to the next configured week so the rate card transitions without waiting for
        # the next week_start_day to arrive (e.g. Mon–Wed week: activates on Thursday
        # instead of waiting until next Monday).
        week_info = _get_activation_week()
    except Exception as e:
        frappe.log_error(message=str(e), title="Rate Card Rollover: get_current_payout_week failed")
        return

    current_week = week_info.get("week_number")
    current_year = week_info.get("year")
    current_week_start = week_info.get("week_start_date")

    if not current_week or not current_year:
        frappe.log_error(message="week_info missing week_number or year", title="Rate Card Rollover Skipped")
        return

    _rollover_single_record_table(
        "Rider Pay Settings", current_week, current_year, current_week_start,
        fields=["settings_name", "fixed_weekly_pay", "base_pay_per_km", "return_pay_per_km", "distance_source"]
    )
    _rollover_single_record_table(
        "Rider Ontime Bonus Settings", current_week, current_year, current_week_start,
        fields=["bonus_per_delivery", "time_limit_minutes", "max_distance_km", "is_enabled"]
    )
    _rollover_single_record_table(
        "Rider Rating Bonus Settings", current_week, current_year, current_week_start,
        fields=["minimum_rating", "bonus_formula", "bonus_multiplier"]
    )
    _rollover_single_record_table(
        "Rider Referral Bonus Settings", current_week, current_year, current_week_start,
        fields=["bonus_amount", "condition", "min_active_days"]
    )
    _rollover_single_record_table(
        "Rider Festival Bonus Settings", current_week, current_year, current_week_start,
        fields=["selected_festivals", "festivals_list", "festivals_data", "double_incentives"]
    )
    _rollover_single_record_table(
        "Rider Deduction Settings", current_week, current_year, current_week_start,
        fields=["cash_leakage_rule", "cash_leakage_percentage"]
    )

    _rollover_multi_record_table(
        "Rider Weekly Milestone", current_week, current_year, current_week_start,
        fields=["delivery_count", "incentive_amount"]
    )
    _rollover_multi_record_table(
        "Rider Shift Bonus", current_week, current_year, current_week_start,
        fields=["shift_name", "start_time", "end_time", "bonus_per_hour"]
    )
    _rollover_multi_record_table(
        "Rider Deduction Rule", current_week, current_year, current_week_start,
        fields=["leaves_count", "deduction_percentage"]
    )

    # Apply any pre-planned section flags the admin set for this week
    _apply_nw_section_flags(current_week, current_year)

    # Log the auto-rollover so it appears in the Rate Card activity timeline
    try:
        frappe.db.sql("""
            INSERT INTO `tabComment`
                (name, comment_type, reference_doctype, reference_name,
                 content, owner, creation, modified, modified_by, docstatus)
            VALUES (%s, 'Info', 'Rate Card', 'rate-card', %s,
                    'Auto (Scheduler)', NOW(), NOW(), 'Administrator', 0)
        """, (
            frappe.generate_hash(length=10),
            f'Auto (Scheduler): Rate card rolled over for Week {current_week} ({current_year})'
        ))
    except Exception:
        pass

    frappe.db.commit()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _rollover_single_record_table(doctype, week_number, year, week_start_date, fields):
    """Copy the most-recent active record into a new record for the current week (if absent).
    If a pre-created draft for this week exists (is_active=0), activate it instead of copying.
    Uses raw SQL for week_number/year/is_active lookups because those columns were added via
    ALTER TABLE and are invisible to the Frappe ORM dict-filter API."""
    try:
        # Check if a record for this week already exists (raw SQL — ALTER TABLE columns)
        _ex = frappe.db.sql(
            f"SELECT name, is_active FROM `tab{doctype}` WHERE week_number=%s AND year=%s LIMIT 1",
            (week_number, year)
        )
        # Fallback: match by week_start_date for manually-created records with week_number=0
        if not _ex and week_start_date:
            _ex = frappe.db.sql(
                f"SELECT name, is_active FROM `tab{doctype}` "
                f"WHERE week_start_date=%s AND (week_number=0 OR week_number IS NULL) LIMIT 1",
                (str(week_start_date),)
            )
        existing = _ex[0][0] if _ex else None
        if existing:
            existing_active = int(_ex[0][1] or 0)
            if existing_active:
                return  # Already have an active record for this week — nothing to do
            # Pre-created draft found — activate it and deactivate the current active record
            _pa = frappe.db.sql(
                f"SELECT name FROM `tab{doctype}` WHERE is_active=1 LIMIT 1"
            )
            prev_active = _pa[0][0] if _pa else None
            if prev_active and prev_active != existing:
                frappe.db.sql(
                    f"UPDATE `tab{doctype}` SET is_active = 0 WHERE name = %s",
                    (prev_active,)
                )
            frappe.db.sql(
                f"UPDATE `tab{doctype}` SET is_active = 1, week_number = %s, year = %s WHERE name = %s",
                (week_number, year, existing)
            )
            return

        # Get the most recent active (or any) record from a previous week
        prev = frappe.db.sql(
            f"""
            SELECT * FROM `tab{doctype}`
            WHERE is_active = 1
            ORDER BY year DESC, week_number DESC, creation DESC
            LIMIT 1
            """,
            as_dict=True
        )
        if not prev:
            # No previous data — nothing to copy
            return

        prev_rec = prev[0]
        prev_name = prev_rec.get("name")

        # Create new doc with copied field values
        new_doc = frappe.new_doc(doctype)
        for f in fields:
            if f in prev_rec:
                setattr(new_doc, f, prev_rec[f])

        new_doc.is_active = 1
        new_doc.week_number = week_number
        new_doc.year = year
        new_doc.week_start_date = str(week_start_date) if week_start_date else None
        new_doc.insert(ignore_permissions=True)

        # Deactivate the previous record
        frappe.db.sql(
            f"UPDATE `tab{doctype}` SET is_active = 0 WHERE name = %s",
            (prev_name,)
        )

    except Exception as e:
        frappe.log_error(
            message=str(e),
            title=f"Rate Card Rollover: {doctype} single-record failed"
        )


def _rollover_multi_record_table(doctype, week_number, year, week_start_date, fields):
    """Copy all active records from the most-recent week into new records for the current week.
    If pre-created drafts for this week exist (is_active=0), activate them instead of copying.
    Uses raw SQL for week_number/year/is_active lookups — ALTER TABLE columns."""
    try:
        # Check if records for this week already exist (raw SQL)
        _ec = frappe.db.sql(
            f"SELECT name, is_active FROM `tab{doctype}` WHERE week_number=%s AND year=%s",
            (week_number, year)
        )
        # Fallback: match by week_start_date for manually-created records with week_number=0
        if not _ec and week_start_date:
            _ec = frappe.db.sql(
                f"SELECT name, is_active FROM `tab{doctype}` "
                f"WHERE week_start_date=%s AND (week_number=0 OR week_number IS NULL)",
                (str(week_start_date),)
            )
        existing_count = len(_ec)
        if existing_count > 0:
            active_count = sum(1 for r in _ec if int(r[1] or 0) > 0)
            if active_count > 0:
                return  # Already have active records for this week — nothing to do
            # Pre-created drafts found — activate them and deactivate current active records
            prev_active = frappe.db.sql(
                f"SELECT name FROM `tab{doctype}` WHERE is_active = 1",
                as_dict=False
            )
            if prev_active:
                placeholders = ", ".join(["%s"] * len(prev_active))
                frappe.db.sql(
                    f"UPDATE `tab{doctype}` SET is_active = 0 WHERE name IN ({placeholders})",
                    tuple(r[0] for r in prev_active)
                )
            draft_names = [r[0] for r in _ec]
            placeholders = ", ".join(["%s"] * len(draft_names))
            frappe.db.sql(
                f"UPDATE `tab{doctype}` SET is_active = 1, week_number = %s, year = %s "
                f"WHERE name IN ({placeholders})",
                [week_number, year] + draft_names
            )
            return

        # Get all active records (from the most recent previous week)
        prev_records = frappe.db.sql(
            f"""
            SELECT * FROM `tab{doctype}`
            WHERE is_active = 1
            ORDER BY creation DESC
            """,
            as_dict=True
        )
        if not prev_records:
            return

        prev_names = [r["name"] for r in prev_records]

        # Insert new records for current week
        for rec in prev_records:
            new_doc = frappe.new_doc(doctype)
            for f in fields:
                if f in rec:
                    setattr(new_doc, f, rec[f])

            new_doc.is_active = 1
            new_doc.week_number = week_number
            new_doc.year = year
            new_doc.week_start_date = str(week_start_date) if week_start_date else None
            new_doc.insert(ignore_permissions=True)

        # Deactivate previous records
        if prev_names:
            placeholders = ", ".join(["%s"] * len(prev_names))
            frappe.db.sql(
                f"UPDATE `tab{doctype}` SET is_active = 0 WHERE name IN ({placeholders})",
                tuple(prev_names)
            )

    except Exception as e:
        frappe.log_error(
            message=str(e),
            title=f"Rate Card Rollover: {doctype} multi-record failed"
        )


# ---------------------------------------------------------------------------
# Utility: fetch rate-card settings for a specific payout week
# (used by payout_api.py to get week-accurate rates)
# ---------------------------------------------------------------------------

def get_rate_card_for_week(week_number, year):
    """
    Return all rate-card settings for a given payout week.
    Falls back to is_active=1 records (pre-migration or same-week) if no
    week-specific data exists.

    Returns a dict with keys:
        pay_settings, milestones, ontime_bonus, rating_bonus,
        shift_bonuses, referral_bonus, festival_bonus,
        deduction_rules, deduction_settings
    """
    week_number = int(week_number)
    year = int(year)
    filters_week = {"week_number": week_number, "year": year}
    filters_active = {"is_active": 1}

    def _get_single(doctype, fields, w_filters, a_filters):
        """Fetch one record by week-specific filters, fall back to active-record filter.
        Uses raw SQL to guarantee correct backtick-quoting of reserved-word column
        names (e.g. `year`) and to bypass Frappe ORM meta limitations for columns
        added via ALTER TABLE (not present in DocType JSON)."""
        table = f"tab{doctype}"
        field_cols = ', '.join(f'`{f}`' for f in fields)
        w_clauses = ' AND '.join(f'`{k}`=%s' for k in w_filters)
        recs = frappe.db.sql(
            f"SELECT {field_cols} FROM `{table}` WHERE {w_clauses} LIMIT 1",
            list(w_filters.values()), as_dict=True
        )
        if recs:
            return recs[0]
        a_clauses = ' AND '.join(f'`{k}`=%s' for k in a_filters)
        recs = frappe.db.sql(
            f"SELECT {field_cols} FROM `{table}` WHERE {a_clauses} LIMIT 1",
            list(a_filters.values()), as_dict=True
        )
        return recs[0] if recs else None

    def _get_all(doctype, fields, w_filters, a_filters):
        """Fetch all records by week-specific filters, fall back to active-record filter.
        Uses raw SQL for the same reasons as _get_single.

        Special case for Rider Deduction Rule: rules added via the admin UI before
        this fix had week_number=0/NULL even though they are active for the current
        week.  When week-specific rows are found we SUPPLEMENT them with any
        untagged (week_number=0 OR NULL) is_active=1 rows whose leaves_count is not
        already covered by the week-specific set.  This ensures all rules are picked
        up without duplicating any entry.
        """
        table = f"tab{doctype}"
        field_cols = ', '.join(f'`{f}`' for f in fields)
        w_clauses = ' AND '.join(f'`{k}`=%s' for k in w_filters)
        recs = frappe.db.sql(
            f"SELECT {field_cols} FROM `{table}` WHERE {w_clauses}",
            list(w_filters.values()), as_dict=True
        )
        if recs:
            # For Rider Deduction Rule, also pull in any untagged (week_number=0/NULL)
            # is_active=1 rows that are not already represented in the week-specific set.
            if doctype == "Rider Deduction Rule":
                covered_lc = {float(r.get('leaves_count', 0)) for r in recs}
                untagged = frappe.db.sql(
                    f"SELECT {field_cols} FROM `{table}` "
                    f"WHERE is_active=1 AND (week_number=0 OR week_number IS NULL)",
                    as_dict=True
                )
                for u in untagged:
                    if float(u.get('leaves_count', 0)) not in covered_lc:
                        recs.append(u)
            return recs
        a_clauses = ' AND '.join(f'`{k}`=%s' for k in a_filters)
        recs = frappe.db.sql(
            f"SELECT {field_cols} FROM `{table}` WHERE {a_clauses}",
            list(a_filters.values()), as_dict=True
        )
        return recs

    pay_settings = _get_single(
        "Rider Pay Settings",
        ["name", "settings_name", "fixed_weekly_pay", "base_pay_per_km",
         "return_pay_per_km", "distance_source", "week_number", "year", "week_start_date",
         "fixed_pay_active", "base_pay_forward_active", "base_pay_return_active"],
        filters_week, filters_active
    )

    milestones = _get_all(
        "Rider Weekly Milestone",
        ["name", "delivery_count", "incentive_amount", "week_number", "year", "week_start_date"],
        filters_week, filters_active
    )

    ontime_bonus = _get_single(
        "Rider Ontime Bonus Settings",
        ["name", "bonus_per_delivery", "time_limit_minutes", "max_distance_km",
         "is_enabled", "week_number", "year", "week_start_date"],
        filters_week, filters_active
    )

    rating_bonus = _get_single(
        "Rider Rating Bonus Settings",
        ["name", "minimum_rating", "bonus_formula", "bonus_multiplier",
         "week_number", "year", "week_start_date"],
        filters_week, filters_active
    )

    shift_bonuses = _get_all(
        "Rider Shift Bonus",
        ["name", "shift_name", "start_time", "end_time", "bonus_per_hour",
         "week_number", "year", "week_start_date"],
        filters_week, filters_active
    )

    referral_bonus = _get_single(
        "Rider Referral Bonus Settings",
        ["name", "bonus_amount", "condition", "min_active_days",
         "week_number", "year", "week_start_date"],
        filters_week, filters_active
    )

    festival_bonus = _get_single(
        "Rider Festival Bonus Settings",
        ["name", "selected_festivals", "festivals_list", "festivals_data",
         "double_incentives", "week_number", "year", "week_start_date"],
        filters_week, filters_active
    )

    deduction_rules = _get_all(
        "Rider Deduction Rule",
        ["name", "leaves_count", "deduction_percentage", "week_number", "year", "week_start_date"],
        filters_week, filters_active
    )

    deduction_settings = _get_single(
        "Rider Deduction Settings",
        ["name", "cash_leakage_rule", "cash_leakage_percentage",
         "week_number", "year", "week_start_date"],
        filters_week, filters_active
    )

    # Read per-week section flags saved in tabSingles
    _flag_keys = {
        'milestones': f'nw_milestones_en_{week_number}_{year}',
        'ontime':     f'nw_ontime_en_{week_number}_{year}',
        'festival':   f'nw_festival_en_{week_number}_{year}',
        'shift':      f'nw_shift_en_{week_number}_{year}',
        'deduction':  f'nw_deduction_en_{week_number}_{year}',
    }
    section_flags = {}
    try:
        for section, key in _flag_keys.items():
            row = frappe.db.sql(
                "SELECT value FROM `tabSingles` WHERE doctype='Rider Incentive Settings' AND field=%s LIMIT 1",
                (key,), as_list=True
            )
            if row:
                section_flags[section] = int(row[0][0])
    except Exception:
        section_flags = {}

    return {
        "pay_settings": pay_settings,
        "milestones": milestones,
        "ontime_bonus": ontime_bonus,
        "rating_bonus": rating_bonus,
        "shift_bonuses": shift_bonuses,
        "referral_bonus": referral_bonus,
        "festival_bonus": festival_bonus,
        "deduction_rules": deduction_rules,
        "deduction_settings": deduction_settings,
        "section_flags": section_flags,
    }


# ---------------------------------------------------------------------------
# Apply pre-planned section flags when a new week activates
# ---------------------------------------------------------------------------

def _apply_nw_section_flags(week_number, year):
    """
    When a new week starts, apply any section enable/disable flags the admin
    pre-configured for that week via the 'Generate Next Week' modal.

    Reads per-week keys from tabSingles and copies them to the global flags
    (also in tabSingles) that the incentive UI and payout engine read.
    """
    try:
        # Map: per-week draft key → global flag key
        flag_map = {
            f'nw_milestones_en_{week_number}_{year}': 'milestones_is_enabled',
            f'nw_ontime_en_{week_number}_{year}':     'ontime_is_enabled',
            f'nw_rating_en_{week_number}_{year}':     'rating_is_enabled',
            f'nw_shift_en_{week_number}_{year}':      'shift_bonus_is_enabled',
            f'nw_referral_en_{week_number}_{year}':   'referral_bonus_is_enabled',
            f'nw_festival_en_{week_number}_{year}':   'festival_bonus_is_enabled',
            f'nw_deduction_en_{week_number}_{year}':  'deduction_policy_is_enabled',
        }
        for nw_key, global_key in flag_map.items():
            result = frappe.db.sql(
                "SELECT value FROM `tabSingles` WHERE doctype='Rider Incentive Settings' AND field=%s",
                (nw_key,),
                as_dict=False
            )
            if result:
                # Copy the pre-planned value to the live global flag
                frappe.db.sql(
                    """INSERT INTO `tabSingles` (doctype, field, value)
                       VALUES ('Rider Incentive Settings', %s, %s)
                       ON DUPLICATE KEY UPDATE value = VALUES(value)""",
                    (global_key, result[0][0])
                )
    except Exception as e:
        frappe.log_error(message=str(e), title="Rate Card Rollover: apply NW section flags failed")


# ---------------------------------------------------------------------------
# Activate current week's rate card (is_active shift)
# ---------------------------------------------------------------------------

_SINGLE_TABLES = [
    "Rider Pay Settings",
    "Rider Ontime Bonus Settings",
    "Rider Rating Bonus Settings",
    "Rider Referral Bonus Settings",
    "Rider Festival Bonus Settings",
    "Rider Deduction Settings",
]
_MULTI_TABLES = [
    "Rider Weekly Milestone",
    "Rider Shift Bonus",
    "Rider Deduction Rule",
]


@frappe.whitelist()
def activate_current_week_rate_card():
    """
    Ensure is_active = 1 always points to the current payout week.

    Called automatically at the start of auto_rollover_rate_card (daily cron)
    and available as a whitelisted API for manual admin trigger.

    Uses _get_activation_week() so that during the gap period (today after
    week_end_date but before next week_start_day) the NEXT configured week is
    activated immediately rather than waiting for week_start_day to arrive.

    Detection order (per table):
      1. week_number + year match current/next week
      2. week_start_date match (handles manually-saved records with week_number = 0)
    On activation: stamps correct week_number/year on any record that had 0.
    """
    try:
        week_info = _get_activation_week()
    except Exception as e:
        frappe.log_error(message=str(e), title="activate_current_week_rate_card: week_info failed")
        return {"success": False, "message": str(e)}

    current_week = int(week_info.get("week_number") or 0)
    current_year = int(week_info.get("year") or 0)
    week_start   = str(week_info.get("week_start_date") or "")

    if not current_week or not current_year or not week_start:
        return {"success": False, "message": "Could not determine current week"}

    changed = []
    for doctype in _SINGLE_TABLES:
        result = _activate_single_table(doctype, current_week, current_year, week_start)
        if result:
            changed.append(doctype)
    for doctype in _MULTI_TABLES:
        result = _activate_multi_table(doctype, current_week, current_year, week_start)
        if result:
            changed.append(doctype)

    if changed:
        frappe.db.commit()
        frappe.log_error(
            message=f"Activated week {current_week}/{current_year} for: {', '.join(changed)}",
            title="activate_current_week_rate_card: updated"
        )

    return {"success": True, "week_number": current_week, "year": current_year, "changed": changed}


def _activate_single_table(doctype, week_number, year, week_start):
    """Activate the record that belongs to the current payout week.
    Returns True if any DB change was made."""
    try:
        # 1. Try exact week_number + year match
        rows = frappe.db.sql(
            f"SELECT name, is_active FROM `tab{doctype}` WHERE week_number=%s AND year=%s LIMIT 1",
            (week_number, year)
        )
        # 2. Fallback: week_start_date match for records saved with week_number=0
        if not rows:
            rows = frappe.db.sql(
                f"SELECT name, is_active FROM `tab{doctype}` "
                f"WHERE week_start_date=%s AND (week_number IS NULL OR week_number=0) LIMIT 1",
                (week_start,)
            )
        if not rows:
            return False  # No record for this week yet — rollover will handle it

        current_name   = rows[0][0]
        already_active = int(rows[0][1] or 0)

        # Deactivate all records that are NOT this week's record
        frappe.db.sql(
            f"UPDATE `tab{doctype}` SET is_active=0 WHERE name != %s AND is_active=1",
            (current_name,)
        )
        # Activate + stamp correct week stamp if needed
        if not already_active:
            frappe.db.sql(
                f"UPDATE `tab{doctype}` SET is_active=1, week_number=%s, year=%s WHERE name=%s",
                (week_number, year, current_name)
            )
            return True
        # Even if already active, fix week_number=0 stamping
        frappe.db.sql(
            f"UPDATE `tab{doctype}` SET week_number=%s, year=%s "
            f"WHERE name=%s AND (week_number IS NULL OR week_number=0)",
            (week_number, year, current_name)
        )
        return False
    except Exception as e:
        frappe.log_error(message=str(e), title=f"_activate_single_table: {doctype}")
        return False


def _activate_multi_table(doctype, week_number, year, week_start):
    """Activate all records that belong to the current payout week.
    Returns True if any DB change was made."""
    try:
        # 1. Records with exact week_number + year
        rows = frappe.db.sql(
            f"SELECT name, is_active FROM `tab{doctype}` WHERE week_number=%s AND year=%s",
            (week_number, year)
        )
        # 2. Fallback: week_start_date for records saved with week_number=0
        if not rows:
            rows = frappe.db.sql(
                f"SELECT name, is_active FROM `tab{doctype}` "
                f"WHERE week_start_date=%s AND (week_number IS NULL OR week_number=0)",
                (week_start,)
            )
        if not rows:
            return False

        current_names  = [r[0] for r in rows]
        already_active = all(int(r[1] or 0) > 0 for r in rows)

        # Deactivate all records that are NOT this week's records
        if current_names:
            placeholders = ", ".join(["%s"] * len(current_names))
            frappe.db.sql(
                f"UPDATE `tab{doctype}` SET is_active=0 "
                f"WHERE name NOT IN ({placeholders}) AND is_active=1",
                current_names
            )
        # Activate current week's records + fix week stamp
        if current_names:
            placeholders = ", ".join(["%s"] * len(current_names))
            frappe.db.sql(
                f"UPDATE `tab{doctype}` SET is_active=1, week_number=%s, year=%s "
                f"WHERE name IN ({placeholders})",
                [week_number, year] + current_names
            )

        return not already_active
    except Exception as e:
        frappe.log_error(message=str(e), title=f"_activate_multi_table: {doctype}")
        return False
