"""
Rider Payout Management APIs
Handles payout listing, filtering, status updates, and actions

APIs:
1. Get all payouts with filters
2. Get payout details
3. Update payout status
4. Process payout
5. Add store manager deduction
6. Export payouts to CSV
"""

import frappe
import json
from datetime import datetime, timedelta, date


def serialize_dates(obj):
    """Convert date/datetime objects to strings for JSON serialization"""
    if isinstance(obj, dict):
        return {k: serialize_dates(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [serialize_dates(item) for item in obj]
    elif isinstance(obj, (datetime, date)):
        return obj.strftime("%Y-%m-%d") if isinstance(obj, date) else obj.strftime("%Y-%m-%d %H:%M:%S")
    else:
        return obj


def _get_rate_card_checks(week_number, year):
    """
    Return per-section active/inactive flags for a given payout week.
    Uses raw SQL throughout to avoid ORM issues with ALTER TABLE columns.
    Checks week-specific overrides for shift/festival/deduction bonuses.
    """
    wn, yr = int(week_number), int(year)
    checks = {}

    def _singles_flag(key, default=0):
        """Read flag from tabSingles. Defaults to 0 (inactive) if not found."""
        try:
            row = frappe.db.sql(
                "SELECT value FROM `tabSingles` "
                "WHERE doctype='Rider Incentive Settings' AND field=%s LIMIT 1",
                (key,)
            )
            if row and row[0][0] is not None:
                return int(row[0][0])
        except Exception:
            pass
        return default

    def _get_week_flag(global_key, nw_prefix, default=0):
        """Read week-specific flag first, then fall back to global flag."""
        if nw_prefix and wn and yr:
            nw_key = f'{nw_prefix}_{wn}_{yr}'
            try:
                row = frappe.db.sql(
                    "SELECT value FROM `tabSingles` "
                    "WHERE doctype='Rider Incentive Settings' AND field=%s LIMIT 1",
                    (nw_key,)
                )
                if row and row[0][0] is not None:
                    return int(row[0][0])
            except Exception:
                pass
        # Fall back to global flag
        return _singles_flag(global_key, default)

    # 1. Pay field-level flags — week-specific first, then is_active=1 fallback
    try:
        _pay = frappe.db.sql(
            "SELECT fixed_pay_active, base_pay_forward_active, base_pay_return_active "
            "FROM `tabRider Pay Settings` WHERE `week_number`=%s AND `year`=%s LIMIT 1",
            (wn, yr), as_dict=True
        )
        if not _pay:
            _pay = frappe.db.sql(
                "SELECT fixed_pay_active, base_pay_forward_active, base_pay_return_active "
                "FROM `tabRider Pay Settings` WHERE is_active=1 LIMIT 1",
                as_dict=True
            )
        _pf = _pay[0] if _pay else {}
        checks['fixed_pay_active'] = int(_pf['fixed_pay_active']) if _pf.get('fixed_pay_active') is not None else 1
        checks['base_pay_forward_active'] = int(_pf['base_pay_forward_active']) if _pf.get('base_pay_forward_active') is not None else 1
        checks['base_pay_return_active'] = int(_pf['base_pay_return_active']) if _pf.get('base_pay_return_active') is not None else 1
    except Exception:
        checks['fixed_pay_active'] = 1
        checks['base_pay_forward_active'] = 1
        checks['base_pay_return_active'] = 1

    # 2. Milestones section — any active milestone for this week
    try:
        _ms = frappe.db.sql(
            "SELECT COUNT(*) as cnt FROM `tabRider Weekly Milestone` "
            "WHERE `week_number`=%s AND `year`=%s AND is_active=1",
            (wn, yr), as_dict=True
        )
        if not _ms or int(_ms[0].get('cnt', 0)) == 0:
            _ms = frappe.db.sql(
                "SELECT COUNT(*) as cnt FROM `tabRider Weekly Milestone` WHERE is_active=1",
                as_dict=True
            )
        checks['milestones_active'] = 1 if (_ms and int(_ms[0].get('cnt', 0)) > 0) else 0
    except Exception:
        checks['milestones_active'] = 1

    # 3. On-Time Bonus — week-specific first, then is_active=1 fallback
    try:
        _ot = frappe.db.sql(
            "SELECT is_enabled FROM `tabRider Ontime Bonus Settings` "
            "WHERE `week_number`=%s AND `year`=%s LIMIT 1",
            (wn, yr), as_dict=True
        )
        if not _ot:
            _ot = frappe.db.sql(
                "SELECT is_enabled FROM `tabRider Ontime Bonus Settings` WHERE is_active=1 LIMIT 1",
                as_dict=True
            )
        _ot_row = _ot[0] if _ot else {}
        checks['ontime_bonus_active'] = (int(_ot_row['is_enabled']) if _ot_row.get('is_enabled') is not None else 1)
    except Exception:
        checks['ontime_bonus_active'] = 1

    # 4. Rating Bonus — week-specific first, then is_active=1 fallback
    try:
        _rt = frappe.db.sql(
            "SELECT is_enabled FROM `tabRider Rating Bonus Settings` "
            "WHERE `week_number`=%s AND `year`=%s LIMIT 1",
            (wn, yr), as_dict=True
        )
        if not _rt:
            _rt = frappe.db.sql(
                "SELECT is_enabled FROM `tabRider Rating Bonus Settings` WHERE is_active=1 LIMIT 1",
                as_dict=True
            )
        _rt_row = _rt[0] if _rt else {}
        checks['rating_bonus_active'] = (int(_rt_row['is_enabled']) if _rt_row.get('is_enabled') is not None else 1)
    except Exception:
        checks['rating_bonus_active'] = 1

    # 5–8. Section toggles with week-specific override support
    # Shift, Festival, and Deduction can be toggled per week; Referral is global only
    checks['shift_bonus_active'] = _get_week_flag('shift_bonus_is_enabled', 'nw_shift_en')
    checks['referral_bonus_active'] = _singles_flag('referral_bonus_is_enabled')
    checks['festival_bonus_active'] = _get_week_flag('festival_bonus_is_enabled', 'nw_festival_en')
    checks['deduction_active'] = _get_week_flag('deduction_policy_is_enabled', 'nw_deduction_en')

    return checks


@frappe.whitelist(allow_guest=True)
def get_payouts(
    page=1, 
    page_size=20, 
    search=None, 
    status=None, 
    city=None, 
    period=None,
    month=None,
    payment_method=None,
    week_no=None,
    year=None,
    week_start=None,
    sort_field="creation",
    sort_order="desc"
):
    """
    Get all payouts with pagination and filters
    
    API Path: GET /api/method/sindhiapp.rider.payout_api.get_payouts
    
    Parameters:
    - page: Page number (default 1)
    - page_size: Records per page (default 20)
    - search: Search by rider name, ID, or payout ID
    - status: Filter by status (Pending/Processing/Completed/Failed)
    - city: Filter by city
    - period: Filter by period
    - payment_method: Filter by payment method
    - sort_field: Field to sort by
    - sort_order: asc or desc
    """
    try:
        # Check if table exists
        table_exists = frappe.db.sql("SHOW TABLES LIKE 'tabRider Payout'", as_list=True)
        if not table_exists:
            # Return empty data with default filters
            return json.dumps({
                "type": "success",
                "data": {
                    "payouts": [],
                    "pagination": {
                        "page": 1,
                        "page_size": 20,
                        "total": 0,
                        "total_pages": 0
                    },
                    "filters": {
                        "cities": [],
                        "periods": [],
                        "statuses": ["Pending", "Processing", "Completed", "Failed"],
                        "payment_methods": ["Bank Transfer", "UPI", "Cash"]
                    }
                }
            })
        
        page = int(page)
        page_size = int(page_size)
        offset = (page - 1) * page_size
        
        # Build filters
        filters = []
        filter_values = []
        
        if search:
            filters.append("""
                (p.name LIKE %s OR p.rider_id LIKE %s OR p.rider_name LIKE %s
                 OR r.first_name LIKE %s OR r.last_name LIKE %s
                 OR CONCAT(r.first_name, ' ', r.last_name) LIKE %s)
            """)
            search_term = f"%{search}%"
            filter_values.extend([search_term, search_term, search_term, search_term, search_term, search_term])
        
        if status:
            filters.append("p.status = %s")
            filter_values.append(status)
        
        if city:
            filters.append("p.city = %s")
            filter_values.append(city)
        
        if period:
            filters.append("p.period = %s")
            filter_values.append(period)
        
        if payment_method:
            filters.append("p.payment_method = %s")
            filter_values.append(payment_method)

        if month:
            filters.append("p.month = %s")
            filter_values.append(month)

        # ── Week filter: direct week_start_date match (sent by JS week picker) ──
        if week_start and str(week_start).strip():
            filters.append("p.week_start_date = %s")
            filter_values.append(str(week_start).strip())
        # ── Week filter: resolve absolute week_no to week_start_date via calculator ──
        # (only used if week_start was not supplied directly)
        _live_week_start = None
        _live_week_end   = None
        if not (week_start and str(week_start).strip()) and week_no is not None and str(week_no).strip() != '':
            try:
                from sindhiapp.sindhiapp.utils.payout_week_calculator import (
                    get_payout_week_for_datetime,
                    _load_schedule_settings,
                )
                target_wno  = int(week_no)
                target_year = (
                    int(year) if (year and str(year).strip() != '' and int(year) > 0)
                    else datetime.now().year
                )
                try:
                    _ss = _load_schedule_settings()
                except Exception:
                    _ss = None
                probe = datetime(target_year, 1, 1, 12, 0, 0)
                for _ in range(60):
                    winfo = get_payout_week_for_datetime(probe, _ss)
                    if winfo['week_number'] == target_wno and winfo['year'] == target_year:
                        _live_week_start = winfo['week_start_date']
                        _live_week_end   = winfo['week_end_date']
                        break
                    probe += timedelta(weeks=1)
                if _live_week_start:
                    filters.append("p.week_start_date = %s")
                    filter_values.append(_live_week_start)
            except Exception:
                pass

        where_clause = " AND ".join(filters) if filters else "1=1"
        
        # Validate sort field
        allowed_sort_fields = [
            "name", "rider_id", "rider_name", "city", "period", 
            "base_pay", "incentives", "bonuses", "cash_settlement", "deductions", 
            "net_payout", "total_orders", "status", "scheduled_date", 
            "processed_date", "creation"
        ]
        if sort_field not in allowed_sort_fields:
            sort_field = "creation"
        
        sort_order = "DESC" if sort_order.lower() == "desc" else "ASC"
        
        # Get total count
        count_query = f"""
            SELECT COUNT(*) as total
            FROM `tabRider Payout` p
            LEFT JOIN `tabRider` r ON r.name = p.rider_id
            WHERE {where_clause}
        """
        total = frappe.db.sql(count_query, filter_values, as_dict=True)[0].get('total', 0)
        
        # Get paginated data
        data_query = f"""
            SELECT 
                p.name as payout_id,
                p.rider_id,
                TRIM(CONCAT(COALESCE(r.first_name, ''), ' ', COALESCE(r.last_name, ''))) as rider_name,
                p.city,
                p.period,
                p.week_start_date,
                p.week_end_date,
                p.base_pay,
                p.incentives,
                p.bonuses,
                p.cash_settlement,
                p.deductions,
                p.store_manager_deduction,
                p.net_payout,
                p.total_orders,
                p.total_distance_km,
                p.ontime_deliveries,
                p.average_rating,
                p.status,
                p.payment_method,
                p.account_details,
                p.scheduled_date,
                p.processed_date,
                p.remarks,
                COALESCE(p.ontime_bonus, 0)                as ontime_bonus,
                COALESCE(p.rating_bonus, 0)                as rating_bonus,
                COALESCE(p.leave_deduction, 0)             as leave_deduction,
                COALESCE(p.cash_mismatch_deduction, 0)     as cash_mismatch_deduction,
                COALESCE(p.pending_cash_collection, 0)     as pending_cash_collection,
                COALESCE(p.distance_earning, 0)            as distance_earning
            FROM `tabRider Payout` p
            LEFT JOIN `tabRider` r ON r.name = p.rider_id
            WHERE {where_clause}
            ORDER BY p.{sort_field} {sort_order}
            LIMIT %s OFFSET %s
        """
        
        payouts = frappe.db.sql(data_query, filter_values + [page_size, offset], as_dict=True)

        # ── Add absolute payout week_no to each row for display ──────────────
        try:
            from sindhiapp.sindhiapp.utils.payout_week_calculator import (
                get_payout_week_for_datetime as _gpwd,
                _load_schedule_settings as _lss,
            )
            _wss = _lss()
            _wno_cache = {}
            for _row in payouts:
                _wsd = _row.get('week_start_date')
                if _wsd:
                    _wsd_str = str(_wsd)
                    if _wsd_str not in _wno_cache:
                        try:
                            _wno_cache[_wsd_str] = _gpwd(
                                datetime.strptime(_wsd_str, "%Y-%m-%d"), _wss
                            ).get('week_number')
                        except Exception:
                            _wno_cache[_wsd_str] = None
                    _row['payout_week_no'] = _wno_cache[_wsd_str]
                else:
                    _row['payout_week_no'] = None
        except Exception:
            pass

        # Convert date objects to strings for JSON serialization
        payouts = serialize_dates(payouts)

        # --- Recalculate bonuses/earnings live for every row ---
        # Load config once for the whole page (fallback / current-week defaults)
        active_shifts = frappe.db.sql("""
            SELECT shift_name, start_time, end_time, bonus_per_hour
            FROM `tabRider Shift Bonus`
            WHERE is_active = 1
            ORDER BY start_time ASC
        """, as_dict=True)

        _pay_cfg = frappe.db.get_value(
            "Rider Pay Settings", {"is_active": 1},
            ["fixed_weekly_pay", "base_pay_per_km", "return_pay_per_km",
             "fixed_pay_active", "base_pay_forward_active", "base_pay_return_active"], as_dict=True
        ) or {}
        _fixed_pay = float(_pay_cfg.get("fixed_weekly_pay") or 0) if _pay_cfg.get("fixed_pay_active") else 0
        _bpkm      = float(_pay_cfg.get("base_pay_per_km") or 0)  if _pay_cfg.get("base_pay_forward_active") else 0
        _ret_bpkm  = float(_pay_cfg.get("return_pay_per_km") or 0) if _pay_cfg.get("base_pay_return_active") else 0

        _ontime_cfg = frappe.db.get_value(
            "Rider Ontime Bonus Settings", {"is_active": 1, "is_enabled": 1},
            ["bonus_per_delivery", "time_limit_minutes", "max_distance_km"], as_dict=True
        ) or {}
        _ot_bpd  = float(_ontime_cfg.get("bonus_per_delivery", 0) or 0)
        _ot_tlm  = float(_ontime_cfg.get("time_limit_minutes", 30) or 30)
        _ot_maxd = float(_ontime_cfg.get("max_distance_km", 10) or 10)

        _milestones = frappe.db.sql("""
            SELECT delivery_count, incentive_amount
            FROM `tabRider Weekly Milestone`
            WHERE IFNULL(delivery_count, 0) > 0
            ORDER BY delivery_count ASC
        """, as_dict=True)

        # Cache for week-specific rate cards (keyed by (week_number, year))
        _week_rate_cache = {}

        def _get_week_rates(week_number, year):
            """Return (fixed_pay, bpkm, ret_bpkm, ot_bpd, ot_tlm, ot_maxd, milestones)
            for the given week, falling back to is_active=1 defaults."""
            if not week_number or not year:
                return _fixed_pay, _bpkm, _ret_bpkm, _ot_bpd, _ot_tlm, _ot_maxd, _milestones
            key = (int(week_number), int(year))
            if key in _week_rate_cache:
                return _week_rate_cache[key]
            wn, yr = key
            week_filters = {"week_number": wn, "year": yr}
            active_filters = {"is_active": 1}

            pc = frappe.db.get_value(
                "Rider Pay Settings", week_filters,
                ["fixed_weekly_pay", "base_pay_per_km", "return_pay_per_km",
                 "fixed_pay_active", "base_pay_forward_active", "base_pay_return_active"], as_dict=True
            ) or frappe.db.get_value(
                "Rider Pay Settings", active_filters,
                ["fixed_weekly_pay", "base_pay_per_km", "return_pay_per_km",
                 "fixed_pay_active", "base_pay_forward_active", "base_pay_return_active"], as_dict=True
            ) or {}
            fp   = float(pc.get("fixed_weekly_pay") or 0) if pc.get("fixed_pay_active") else 0
            bkm  = float(pc.get("base_pay_per_km") or 0)  if pc.get("base_pay_forward_active") else 0
            rbkm = float(pc.get("return_pay_per_km") or 0) if pc.get("base_pay_return_active") else 0

            oc = frappe.db.get_value(
                "Rider Ontime Bonus Settings", {**week_filters, "is_enabled": 1},
                ["bonus_per_delivery", "time_limit_minutes", "max_distance_km"], as_dict=True
            ) or frappe.db.get_value(
                "Rider Ontime Bonus Settings", active_filters,
                ["bonus_per_delivery", "time_limit_minutes", "max_distance_km"], as_dict=True
            ) or {}
            ot_bpd  = float(oc.get("bonus_per_delivery", 0) or 0)
            ot_tlm  = float(oc.get("time_limit_minutes", 30) or 30)
            ot_maxd = float(oc.get("max_distance_km", 10) or 10)

            ms = frappe.db.sql("""
                SELECT delivery_count, incentive_amount
                FROM `tabRider Weekly Milestone`
                WHERE IFNULL(delivery_count, 0) > 0
                  AND week_number = %s AND year = %s
                ORDER BY delivery_count ASC
            """, (wn, yr), as_dict=True)
            if not ms:
                ms = _milestones  # fall back to active-week milestones

            result = (fp, bkm, rbkm, ot_bpd, ot_tlm, ot_maxd, ms)
            _week_rate_cache[key] = result
            return result

        def _fmt_t(t):
            if hasattr(t, 'total_seconds'):
                s = int(t.total_seconds())
                return f"{s // 3600:02d}:{(s % 3600) // 60:02d}"
            return str(t)[:5]

        for row in payouts:
            rider_id   = row.get('rider_id')
            week_start = row.get('week_start_date')
            week_end   = row.get('week_end_date')
            row_status = row.get('status')
            if not (rider_id and week_start and week_end):
                continue

            try:
                # Live shift bonus (always recomputed for all statuses)
                live_shift = 0.0
                if active_shifts:
                    for sh in active_shifts:
                        st  = _fmt_t(sh['start_time'])
                        et  = _fmt_t(sh['end_time'])
                        bph = float(sh.get('bonus_per_hour') or 0)
                        res = frappe.db.sql("""
                            SELECT COALESCE(SUM(actual_forward_time), 0) AS mins
                            FROM `tabDelivery_History`
                            WHERE rider_id = %(rid)s
                              AND status = 'Delivered'
                              AND DATE(date_time_delivery) BETWEEN %(ws)s AND %(we)s
                              AND actual_forward_time > 0
                              AND TIME(date_time_delivery) BETWEEN %(st)s AND %(et)s
                        """, {'rid': rider_id, 'ws': week_start, 'we': week_end,
                              'st': st + ':00', 'et': et + ':00'}, as_dict=True)
                        live_shift += round((float(res[0]['mins'] if res else 0) / 60) * bph, 2)
                live_shift = round(live_shift, 2)

                if row_status == 'Draft':
                    # Full live recompute for Draft rows — stored values may be stale/zero
                    # Use week-specific rate card when available
                    _row_wn = row.get('week_no') or row.get('week_number')
                    _row_yr = row.get('year')
                    _r_fp, _r_bpkm, _r_ret_bpkm, _r_ot_bpd, _r_ot_tlm, _r_ot_maxd, _r_ms = \
                        _get_week_rates(_row_wn, _row_yr)

                    # Distance earnings
                    _dist_row = frappe.db.sql("""
                        SELECT
                            COUNT(*) AS deliveries,
                            COALESCE(SUM(actual_forward_distance), 0) AS fwd_km,
                            COALESCE(SUM(COALESCE(actual_backward_distance, 0)), 0) AS bwd_km
                        FROM `tabDelivery_History`
                        WHERE rider_id = %(rid)s
                          AND status = 'Delivered'
                          AND DATE(date_time_delivery) BETWEEN %(ws)s AND %(we)s
                    """, {'rid': rider_id, 'ws': week_start, 'we': week_end}, as_dict=True)
                    _fwd_km = float(_dist_row[0]['fwd_km'] if _dist_row else 0)
                    _bwd_km = float(_dist_row[0]['bwd_km'] if _dist_row else 0)
                    _delivs = int(_dist_row[0]['deliveries'] if _dist_row else 0)
                    _dist_earn = round(_fwd_km * _r_bpkm + _bwd_km * _r_ret_bpkm, 2)

                    # Ontime bonus
                    _ot_row = frappe.db.sql("""
                        SELECT COUNT(*) AS qualifying
                        FROM `tabDelivery_History`
                        WHERE rider_id = %(rid)s
                          AND status = 'Delivered'
                          AND DATE(date_time_delivery) BETWEEN %(ws)s AND %(we)s
                          AND actual_forward_time > 0
                          AND actual_forward_time <= %(tl)s
                          AND IFNULL(actual_forward_distance, 0) <= %(md)s
                    """, {'rid': rider_id, 'ws': week_start, 'we': week_end,
                          'tl': _r_ot_tlm, 'md': _r_ot_maxd}, as_dict=True)
                    _live_ontime = round(int(_ot_row[0]['qualifying'] if _ot_row else 0) * _r_ot_bpd, 2)

                    # Weekly milestone incentive
                    _live_incentive = 0.0
                    for _ms in _r_ms:
                        if _delivs >= int(_ms.get('delivery_count') or 0):
                            _live_incentive += float(_ms.get('incentive_amount') or 0)
                    _live_incentive = round(_live_incentive, 2)

                    # Cash settlement from Rider Cash Submissions — query by date range
                    # (avoids period-string mismatch between payout's internal "Week 3"
                    #  and cash submission's calendar-week "Week 20 - 2026").
                    _cs_row = frappe.db.sql("""
                        SELECT COALESCE(SUM(amount_submitted), 0) AS total
                        FROM `tabRider Cash Submission`
                        WHERE rider_id = %(rid)s
                          AND submission_date BETWEEN %(ws)s AND %(we)s
                    """, {'rid': rider_id, 'ws': week_start, 'we': week_end}, as_dict=True)
                    _live_cash_set = round(float(_cs_row[0]['total'] if _cs_row else 0), 2)

                    # Sync back to DB if the stored value is out of date
                    _stored_cs = float(row.get('cash_settlement') or 0)
                    if _live_cash_set != _stored_cs and row.get('payout_id'):
                        try:
                            frappe.db.sql("""
                                UPDATE `tabRider Payout`
                                SET cash_settlement = %s, modified = NOW()
                                WHERE name = %s
                            """, (_live_cash_set, row['payout_id']))
                        except Exception:
                            pass

                    # Cash mismatch deduction from Rider Cash Wallet pending amount
                    _cw_pending = frappe.db.get_value('Rider Cash Wallet', {'rider_id': rider_id}, 'pending')
                    _live_cash_ded = round(abs(float(_cw_pending or 0)), 2)

                    _referral     = float(row.get('referral_incentive') or 0)
                    _rating_bonus = float(row.get('rating_bonus') or 0)

                    _live_base_pay   = round(_r_fp, 2)
                    _live_incentives = round(_live_incentive + _referral, 2)
                    _live_bonuses    = round(_live_ontime + live_shift + _rating_bonus, 2)
                    _live_net        = round(_live_base_pay + _dist_earn + _live_incentives + _live_bonuses - _live_cash_ded, 2)

                    row['total_orders']            = _delivs
                    row['total_distance_km']       = round(_fwd_km + _bwd_km, 2)
                    row['base_pay']                = _live_base_pay
                    row['distance_earning']        = _dist_earn
                    row['ontime_bonus']            = _live_ontime
                    row['shift_bonus']             = live_shift
                    row['incentives']              = _live_incentives
                    row['bonuses']                 = _live_bonuses
                    row['cash_settlement']         = _live_cash_set
                    row['deductions']              = _live_cash_ded
                    row['cash_mismatch_deduction'] = _live_cash_ded
                    row['net_payout']              = _live_net

                else:
                    # Non-Draft (Pending/Processing/Completed): only recalculate shift_bonus,
                    # keep all other stored authoritative values intact.
                    # cash_settlement: prefer stored if > 0; otherwise fall back to live query
                    # from tabRider Cash Submission (handles cases where sync was missed).
                    ontime_bonus    = float(row.get('ontime_bonus') or 0)
                    rating_bonus    = float(row.get('rating_bonus') or 0)
                    live_bonuses    = round(ontime_bonus + live_shift + rating_bonus, 2)
                    base_pay        = float(row.get('base_pay') or 0)
                    incentives      = float(row.get('incentives') or 0)
                    cash_settlement = float(row.get('cash_settlement') or 0)
                    if cash_settlement == 0 and week_start and week_end:
                        try:
                            _cs = frappe.db.sql("""
                                SELECT COALESCE(SUM(amount_submitted), 0) AS total
                                FROM `tabRider Cash Submission`
                                WHERE rider_id = %(rid)s
                                  AND submission_date BETWEEN %(ws)s AND %(we)s
                            """, {"rid": rider_id, "ws": week_start, "we": week_end}, as_dict=True)
                            _live_cs = round(float(_cs[0]["total"] if _cs else 0), 2)
                            if _live_cs > 0:
                                cash_settlement = _live_cs
                                row['cash_settlement'] = cash_settlement
                        except Exception:
                            pass
                    deductions      = float(row.get('deductions') or 0)
                    store_ded       = float(row.get('store_manager_deduction') or 0)
                    live_net        = round(base_pay + incentives + live_bonuses + cash_settlement - deductions - store_ded, 2)
                    row['bonuses']    = live_bonuses
                    row['net_payout'] = live_net

            except Exception:
                pass  # keep stored values on failure
        # -----------------------------------------------------------------------
        
        # Get unique values for filters
        cities = frappe.db.sql_list("SELECT DISTINCT city FROM `tabRider Payout` WHERE city IS NOT NULL AND city != ''")
        periods = frappe.db.sql_list("SELECT DISTINCT period FROM `tabRider Payout` WHERE period IS NOT NULL ORDER BY week_start_date DESC")
        months = frappe.db.sql_list("""
            SELECT DISTINCT month FROM `tabRider Payout`
            WHERE month IS NOT NULL AND month != ''
            ORDER BY STR_TO_DATE(CONCAT('01 ', month), '%d %b %Y') DESC
        """)
        
        return json.dumps({
            "type": "success",
            "data": {
                "payouts": payouts,
                "pagination": {
                    "page": page,
                    "page_size": page_size,
                    "total": total,
                    "total_pages": (total + page_size - 1) // page_size
                },
                "filters": {
                    "cities": cities,
                    "periods": periods,
                    "months": months,
                    "statuses": ["Pending", "Processing", "Completed", "Failed"],
                    "payment_methods": ["Bank Transfer", "UPI", "Cash"]
                }
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Payouts Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching payouts: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def get_payout_section_flags():
    """
    Return which payout fields are currently enabled for the active payout week.
    Reads global section flags from Rider Incentive Settings stored in tabSingles.
    Defaults to 1 (enabled) when a flag has not been explicitly set.

    API Path: GET /api/method/sindhiapp.rider.payout_api.get_payout_section_flags
    """
    try:
        flag_map = {
            'ontime_enabled':     'ontime_is_enabled',
            'shift_enabled':      'shift_bonus_is_enabled',
            'rating_enabled':     'rating_is_enabled',
            'milestones_enabled': 'milestones_is_enabled',
            'referral_enabled':   'referral_bonus_is_enabled',
        }
        flags = {}
        for flag_name, db_key in flag_map.items():
            row = frappe.db.sql(
                "SELECT value FROM `tabSingles` WHERE doctype='Rider Incentive Settings' AND field=%s LIMIT 1",
                (db_key,), as_list=True
            )
            flags[flag_name] = int(row[0][0]) if row and row[0][0] is not None else 1

        # Base pay toggles: fixed weekly pay and distance per-km
        pay_row = frappe.db.sql(
            "SELECT fixed_pay_active, base_pay_forward_active, base_pay_return_active FROM `tabRider Pay Settings` WHERE is_active=1 LIMIT 1",
            as_dict=True
        )
        if pay_row:
            flags['fixed_pay_enabled']  = 1 if pay_row[0].get('fixed_pay_active') else 0
            flags['distance_enabled']   = 1 if (
                pay_row[0].get('base_pay_forward_active') or pay_row[0].get('base_pay_return_active')
            ) else 0
        else:
            flags['fixed_pay_enabled'] = 1  # default enabled when no settings row found
            flags['distance_enabled']  = 1  # default enabled when no settings row found

        return json.dumps({"type": "success", "flags": flags})
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Payout Section Flags Failed")
        return json.dumps({"type": "error", "message": str(e)})


@frappe.whitelist(allow_guest=True)
def get_payout_details(payout_id):
    """
    Get detailed information for a specific payout
    
    API Path: GET /api/method/sindhiapp.rider.payout_api.get_payout_details
    """
    try:
        payout = frappe.db.sql("""
            SELECT 
                p.*,
                r.mobile_number as rider_mobile,
                r.email as rider_email,
                r.first_name as rider_first_name,
                r.last_name as rider_last_name,
                bd.bank_name,
                bd.account_number,
                bd.ifsc_code,
                bd.account_holder_name
            FROM `tabRider Payout` p
            LEFT JOIN `tabRider` r ON p.rider_id = r.name
            LEFT JOIN `tabRider Bank Details` bd ON p.rider_id = bd.rider_id
            WHERE p.name = %s
        """, (payout_id,), as_dict=True)
        
        if not payout:
            return json.dumps({
                "type": "error",
                "message": "Payout not found"
            })
        
        # Convert date objects to strings
        payout_data = serialize_dates(payout[0])

        # Always build rider_name from first_name + last_name to avoid stale / "undefined" values
        first = (payout_data.get('rider_first_name') or '').strip()
        last  = (payout_data.get('rider_last_name')  or '').strip()
        payout_data['rider_name'] = (first + ' ' + last).strip() or payout_data.get('rider_name') or ''

        # Recalculate shift_bonus live from tabDelivery_History to avoid stale data
        rider_id   = payout_data.get('rider_id')
        week_start = payout_data.get('week_start_date')
        week_end   = payout_data.get('week_end_date')
        if rider_id and week_start and week_end:
            try:
                live_shift_bonus = 0.0
                active_shifts = frappe.db.sql("""
                    SELECT shift_name, start_time, end_time, bonus_per_hour
                    FROM `tabRider Shift Bonus`
                    WHERE is_active = 1
                    ORDER BY start_time ASC
                """, as_dict=True)
                for sh in active_shifts:
                    def _fmt_t(t):
                        if hasattr(t, 'total_seconds'):
                            s = int(t.total_seconds())
                            return f"{s // 3600:02d}:{(s % 3600) // 60:02d}"
                        return str(t)[:5]
                    st = _fmt_t(sh['start_time'])
                    et = _fmt_t(sh['end_time'])
                    bph = float(sh.get('bonus_per_hour') or 0)
                    res = frappe.db.sql("""
                        SELECT COALESCE(SUM(actual_forward_time), 0) AS mins
                        FROM `tabDelivery_History`
                        WHERE rider_id = %(rid)s
                          AND status = 'Delivered'
                          AND DATE(date_time_delivery) BETWEEN %(ws)s AND %(we)s
                          AND actual_forward_time > 0
                          AND TIME(date_time_delivery) BETWEEN %(st)s AND %(et)s
                    """, {'rid': rider_id, 'ws': week_start, 'we': week_end,
                          'st': st + ':00', 'et': et + ':00'}, as_dict=True)
                    sh_mins = float(res[0]['mins'] if res else 0)
                    live_shift_bonus += round((sh_mins / 60) * bph, 2)
                live_shift_bonus = round(live_shift_bonus, 2)

                # For Draft payouts recalculate distance_earning live so the popup
                # matches the list view (which also does a live recalc for Drafts).
                if payout_data.get('status') == 'Draft':
                    try:
                        # Flag-aware rates — try week-specific first, then is_active=1
                        _wn = payout_data.get('week_no') or payout_data.get('week_number')
                        _yr = payout_data.get('year')
                        _pc_rows = frappe.db.sql(
                            "SELECT base_pay_per_km, return_pay_per_km, "
                            "base_pay_forward_active, base_pay_return_active "
                            "FROM `tabRider Pay Settings` "
                            "WHERE week_number=%s AND year=%s LIMIT 1",
                            (_wn, _yr), as_dict=True
                        )
                        if not _pc_rows:
                            _pc_rows = frappe.db.sql(
                                "SELECT base_pay_per_km, return_pay_per_km, "
                                "base_pay_forward_active, base_pay_return_active "
                                "FROM `tabRider Pay Settings` WHERE is_active=1 LIMIT 1",
                                as_dict=True
                            )
                        _pc = _pc_rows[0] if _pc_rows else {}
                        _fwd_active = int(_pc['base_pay_forward_active']) if _pc.get('base_pay_forward_active') is not None else 1
                        _ret_active = int(_pc['base_pay_return_active'])  if _pc.get('base_pay_return_active')  is not None else 1
                        _bpkm     = float(_pc.get('base_pay_per_km') or 0)     if _fwd_active else 0
                        _ret_bpkm = float(_pc.get('return_pay_per_km') or 0)   if _ret_active else 0

                        _dr = frappe.db.sql("""
                            SELECT
                                COALESCE(SUM(actual_forward_distance), 0)           AS fwd_km,
                                COALESCE(SUM(COALESCE(actual_backward_distance,0)), 0) AS bwd_km
                            FROM `tabDelivery_History`
                            WHERE rider_id=%s AND status='Delivered'
                              AND DATE(date_time_delivery) BETWEEN %s AND %s
                        """, (rider_id, week_start, week_end), as_dict=True)
                        _fwd_km = float(_dr[0]['fwd_km'] if _dr else 0)
                        _bwd_km = float(_dr[0]['bwd_km'] if _dr else 0)
                        payout_data['distance_earning'] = round(_fwd_km * _bpkm + _bwd_km * _ret_bpkm, 2)
                    except Exception:
                        pass  # keep stored value if live recalc fails

                # Recalculate bonuses and net_payout with live shift_bonus
                ontime_bonus = float(payout_data.get('ontime_bonus') or 0)
                rating_bonus = float(payout_data.get('rating_bonus') or 0)
                live_bonuses = round(ontime_bonus + live_shift_bonus + rating_bonus, 2)

                base_pay         = float(payout_data.get('base_pay') or 0)
                distance_earning = float(payout_data.get('distance_earning') or 0)
                incentives       = float(payout_data.get('incentives') or 0)
                deductions       = float(payout_data.get('deductions') or 0)
                store_ded        = float(payout_data.get('store_manager_deduction') or 0)
                # cash_settlement is informational only — not added to net payout
                live_net         = round(base_pay + distance_earning + incentives + live_bonuses - deductions - store_ded, 2)

                payout_data['shift_bonus'] = live_shift_bonus
                payout_data['bonuses']     = live_bonuses
                payout_data['net_payout']  = live_net
            except Exception:
                pass  # keep stored values if recalculation fails

        return json.dumps({
            "type": "success",
            "data": payout_data
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Payout Details Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching payout details: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def update_payout_status(payout_id, status, remarks=None):
    """
    Update payout status
    
    API Path: POST /api/method/sindhiapp.rider.payout_api.update_payout_status
    """
    try:
        if not frappe.db.exists("Rider Payout", payout_id):
            return json.dumps({
                "type": "error",
                "message": "Payout not found"
            })
        
        valid_statuses = ["Draft", "Pending", "Processing", "Completed", "Failed"]
        if status not in valid_statuses:
            return json.dumps({
                "type": "error",
                "message": f"Invalid status. Must be one of: {', '.join(valid_statuses)}"
            })
        
        # Use get_doc and save to ensure version tracking works for activity logs
        payout = frappe.get_doc("Rider Payout", payout_id)
        old_status = payout.status
        
        payout.status = status
        
        if status == "Completed":
            payout.processed_date = frappe.utils.today()
            # Zero out pending cash amount and recalculate net payout
            cash_ded = float(payout.cash_mismatch_deduction or 0)

            # Snapshot pending cash BEFORE zeroing so it is permanently visible
            # in the Payout Management list and view page.
            frappe.db.sql("""
                UPDATE `tabRider Payout`
                SET pending_cash_collection = %s
                WHERE name = %s
            """, (cash_ded, payout_id))

            if cash_ded > 0:
                payout.cash_mismatch_deduction = 0
                leave_ded  = float(payout.leave_deduction or 0)
                other_ded  = float(payout.other_deduction or 0)
                store_ded  = float(payout.store_manager_deduction or 0)
                new_total  = leave_ded + other_ded + store_ded
                payout.total_deductions = new_total
                payout.deductions = new_total
                payout.net_payout = (
                    float(payout.base_pay or 0) +
                    float(payout.distance_earning or 0) +
                    float(payout.incentives or 0) +
                    float(payout.bonuses or 0) - new_total
                )
                # Zero the rider's wallet pending
                wallet_name = frappe.db.get_value('Rider Cash Wallet', {'rider_id': payout.rider_id}, 'name')
                if wallet_name:
                    frappe.db.set_value('Rider Cash Wallet', wallet_name, 'pending', 0)

            # Zero remaining_amount in cash submission so app shows 0 balance.
            # Derive the period string used by tabRider Cash Submission ("Week N - YYYY")
            # as it may differ from the payout record's period field format.
            try:
                from sindhiapp.sindhiapp.utils.payout_week_calculator import get_payout_week_for_datetime as _gpw
                from datetime import datetime as _dt
                _wk_info = _gpw(_dt.strptime(str(payout.week_start_date), "%Y-%m-%d"))
                _sub_period = _wk_info["period"]
            except Exception:
                _sub_period = payout.period
            frappe.db.sql("""
                UPDATE `tabRider Cash Submission`
                SET remaining_amount = 0
                WHERE rider_id = %s AND period = %s
            """, (payout.rider_id, _sub_period))
        
        if remarks:
            payout.remarks = remarks
        
        payout.save(ignore_permissions=True)
        frappe.db.commit()

        # ── Activity log ─────────────────────────────────────────────────────
        try:
            actor = (
                'Auto (Scheduler)'
                if frappe.flags.get('in_scheduler')
                else (frappe.session.user
                      if frappe.session and frappe.session.user not in ('', 'Guest')
                      else 'Administrator')
            )
            frappe.db.sql("""
                INSERT INTO `tabComment`
                    (name, comment_type, reference_doctype, reference_name,
                     content, owner, creation, modified, modified_by, docstatus)
                VALUES (%s, 'Info', 'Rider Payout', %s, %s, %s, NOW(), NOW(), 'Administrator', 0)
            """, (
                frappe.generate_hash(length=10), payout_id,
                f"Status changed from '{old_status}' to '{status}'",
                actor
            ))
            frappe.db.commit()
        except Exception:
            pass

        # ── Notify rider when payout is marked Completed ─────────────────────
        if status == "Completed":
            try:
                rider_fcm = frappe.db.get_value("Rider", payout.rider_id, "fcm_token")
                if rider_fcm:
                    from frappe.utils.background_jobs import enqueue as _enqueue
                    _enqueue(
                        method="sindhiapp.rider.rider_order_assignment.send_fcm_notification",
                        queue="default",
                        timeout=300,
                        rider_id=payout.rider_id,
                        fcm_token=rider_fcm,
                        title="Payout Processed",
                        message="Your weekly payout has been generated. Check it out.",
                        order_payload=json.dumps({"type": "payout", "payout_id": payout_id, "sent_at": str(frappe.utils.now_datetime())})
                    )
            except Exception:
                pass

        return json.dumps({
            "type": "success",
            "message": f"Payout status updated from {old_status} to {status}"
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Update Payout Status Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error updating payout status: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def add_store_manager_deduction(payout_id, deduction_amount, reason=None):
    """
    Add deduction by store manager
    
    API Path: POST /api/method/sindhiapp.rider.payout_api.add_store_manager_deduction
    """
    try:
        if not frappe.db.exists("Rider Payout", payout_id):
            return json.dumps({
                "type": "error",
                "message": "Payout not found"
            })
        
        deduction_amount = float(deduction_amount)
        if deduction_amount < 0:
            return json.dumps({
                "type": "error",
                "message": "Deduction amount cannot be negative"
            })
        
        # Get current values
        payout = frappe.db.get_value(
            "Rider Payout", 
            payout_id, 
            ["base_pay", "incentives", "bonuses", "deductions", "store_manager_deduction", "remarks"],
            as_dict=True
        )
        
        new_store_deduction = (payout.store_manager_deduction or 0) + deduction_amount
        new_net_payout = (
            (payout.base_pay or 0) + 
            (payout.incentives or 0) + 
            (payout.bonuses or 0) - 
            (payout.deductions or 0) - 
            new_store_deduction
        )
        
        if new_net_payout < 0:
            new_net_payout = 0
        
        # Update remarks
        new_remarks = payout.remarks or ""
        if reason:
            timestamp = frappe.utils.now()
            new_remarks += f"\n[{timestamp}] Store Manager Deduction: ₹{deduction_amount} - {reason}"
        
        frappe.db.set_value("Rider Payout", payout_id, {
            "store_manager_deduction": new_store_deduction,
            "net_payout": new_net_payout,
            "remarks": new_remarks.strip(),
            "modified": frappe.utils.now()
        })
        frappe.db.commit()

        # ── Activity log ─────────────────────────────────────────────────────
        try:
            actor = (frappe.session.user
                     if frappe.session and frappe.session.user not in ('', 'Guest')
                     else 'Administrator')
            reason_text = f' — {reason}' if reason else ''
            frappe.db.sql("""
                INSERT INTO `tabComment`
                    (name, comment_type, reference_doctype, reference_name,
                     content, owner, creation, modified, modified_by, docstatus)
                VALUES (%s, 'Info', 'Rider Payout', %s, %s, %s, NOW(), NOW(), 'Administrator', 0)
            """, (
                frappe.generate_hash(length=10), payout_id,
                f'Store Manager deduction of ₹{deduction_amount:,.0f} added{reason_text}',
                actor
            ))
            frappe.db.commit()
        except Exception:
            pass

        return json.dumps({
            "type": "success",
            "message": f"Added deduction of ₹{deduction_amount}",
            "data": {
                "store_manager_deduction": new_store_deduction,
                "net_payout": new_net_payout
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Add Store Manager Deduction Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error adding deduction: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def process_payout(payout_id, payment_method=None):
    """
    Process a payout (mark as processing and initiate payment)
    
    API Path: POST /api/method/sindhiapp.rider.payout_api.process_payout
    """
    try:
        payout = frappe.db.get_value(
            "Rider Payout", 
            payout_id, 
            ["status", "net_payout", "rider_id"],
            as_dict=True
        )
        
        if not payout:
            return json.dumps({
                "type": "error",
                "message": "Payout not found"
            })
        
        if payout.status == "Completed":
            return json.dumps({
                "type": "error",
                "message": "Payout already completed"
            })
        
        if payout.net_payout <= 0:
            return json.dumps({
                "type": "error",
                "message": "Cannot process payout with zero or negative amount"
            })
        
        update_data = {
            "status": "Processing",
            "modified": frappe.utils.now()
        }
        
        if payment_method:
            update_data["payment_method"] = payment_method
            
            # Get account details based on payment method
            if payment_method == "Bank Transfer":
                bank_details = frappe.db.get_value(
                    "Rider Bank Details",
                    {"rider_id": payout.rider_id},
                    ["account_number", "bank_name"],
                    as_dict=True
                )
                if bank_details and bank_details.account_number:
                    # Mask account number
                    acc_num = bank_details.account_number
                    masked = "****" + acc_num[-4:] if len(acc_num) >= 4 else acc_num
                    update_data["account_details"] = masked
        
        frappe.db.set_value("Rider Payout", payout_id, update_data)
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Payout is now being processed"
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Process Payout Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error processing payout: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def collect_cash(payout_id, collected_amount, collected_by=None):
    """
    Mark cash collection for a payout
    
    API Path: POST /api/method/sindhiapp.rider.payout_api.collect_cash
    """
    try:
        payout = frappe.db.get_value(
            "Rider Payout", 
            payout_id, 
            ["status", "net_payout", "remarks"],
            as_dict=True
        )
        
        if not payout:
            return json.dumps({
                "type": "error",
                "message": "Payout not found"
            })
        
        collected_amount = float(collected_amount)
        
        # Update remarks
        new_remarks = payout.remarks or ""
        timestamp = frappe.utils.now()
        collector = collected_by or frappe.session.user
        new_remarks += f"\n[{timestamp}] Cash Collected: ₹{collected_amount} by {collector}"
        
        frappe.db.set_value("Rider Payout", payout_id, {
            "payment_method": "Cash",
            "status": "Completed",
            "processed_date": frappe.utils.today(),
            "remarks": new_remarks.strip(),
            "modified": frappe.utils.now()
        })
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": f"Cash collection of ₹{collected_amount} recorded"
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Collect Cash Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error recording cash collection: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def get_payout_summary():
    """
    Get summary statistics for payouts
    
    API Path: GET /api/method/sindhiapp.rider.payout_api.get_payout_summary
    """
    try:
        summary = frappe.db.sql("""
            SELECT 
                COUNT(*) as total_payouts,
                SUM(CASE WHEN status = 'Pending' THEN 1 ELSE 0 END) as pending_count,
                SUM(CASE WHEN status = 'Processing' THEN 1 ELSE 0 END) as processing_count,
                SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END) as completed_count,
                SUM(CASE WHEN status = 'Failed' THEN 1 ELSE 0 END) as failed_count,
                SUM(net_payout) as total_payout_amount,
                SUM(CASE WHEN status = 'Pending' THEN net_payout ELSE 0 END) as pending_amount,
                SUM(CASE WHEN status = 'Completed' THEN net_payout ELSE 0 END) as completed_amount
            FROM `tabRider Payout`
        """, as_dict=True)[0]
        
        return json.dumps({
            "type": "success",
            "data": summary
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Payout Summary Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching payout summary: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def bulk_update_status(payout_ids, status):
    """
    Update status for multiple payouts
    
    API Path: POST /api/method/sindhiapp.rider.payout_api.bulk_update_status
    """
    try:
        if isinstance(payout_ids, str):
            payout_ids = json.loads(payout_ids)
        
        if not payout_ids:
            return json.dumps({
                "type": "error",
                "message": "No payout IDs provided"
            })
        
        valid_statuses = ["Pending", "Processing", "Completed", "Failed"]
        if status not in valid_statuses:
            return json.dumps({
                "type": "error",
                "message": f"Invalid status. Must be one of: {', '.join(valid_statuses)}"
            })
        
        updated_count = 0
        for payout_id in payout_ids:
            if frappe.db.exists("Rider Payout", payout_id):
                update_data = {
                    "status": status,
                    "modified": frappe.utils.now()
                }
                if status == "Completed":
                    update_data["processed_date"] = frappe.utils.today()
                
                frappe.db.set_value("Rider Payout", payout_id, update_data)
                updated_count += 1
        
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": f"Updated {updated_count} payouts to {status}"
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Bulk Update Status Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error updating payouts: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def generate_demo_payouts(count=10):
    """
    Generate demo payout records for testing
    
    API Path: POST /api/method/sindhiapp.rider.payout_api.generate_demo_payouts
    """
    import random
    
    try:
        count = int(count)
        if count > 50:
            count = 50  # Limit to 50 demo records
        
        # Check if table exists, create if not
        table_exists = frappe.db.sql("SHOW TABLES LIKE 'tabRider Payout'", as_list=True)
        if not table_exists:
            # Create the table
            frappe.db.sql("""
                CREATE TABLE IF NOT EXISTS `tabRider Payout` (
                    `name` varchar(140) NOT NULL,
                    `creation` datetime(6) DEFAULT NULL,
                    `modified` datetime(6) DEFAULT NULL,
                    `modified_by` varchar(140) DEFAULT NULL,
                    `owner` varchar(140) DEFAULT NULL,
                    `docstatus` int(1) NOT NULL DEFAULT 0,
                    `idx` int(8) NOT NULL DEFAULT 0,
                    `rider_id` varchar(140) DEFAULT NULL,
                    `rider_name` varchar(140) DEFAULT NULL,
                    `city` varchar(140) DEFAULT NULL,
                    `period` varchar(140) DEFAULT NULL,
                    `week_start_date` date DEFAULT NULL,
                    `week_end_date` date DEFAULT NULL,
                    `base_pay` decimal(21,9) DEFAULT 0,
                    `incentives` decimal(21,9) DEFAULT 0,
                    `bonuses` decimal(21,9) DEFAULT 0,
                    `deductions` decimal(21,9) DEFAULT 0,
                    `store_manager_deduction` decimal(21,9) DEFAULT 0,
                    `net_payout` decimal(21,9) DEFAULT 0,
                    `total_orders` int(11) DEFAULT 0,
                    `total_distance_km` decimal(21,9) DEFAULT 0,
                    `ontime_deliveries` int(11) DEFAULT 0,
                    `average_rating` decimal(21,9) DEFAULT 0,
                    `status` varchar(140) DEFAULT 'Pending',
                    `payment_method` varchar(140) DEFAULT NULL,
                    `account_details` varchar(140) DEFAULT NULL,
                    `scheduled_date` date DEFAULT NULL,
                    `processed_date` date DEFAULT NULL,
                    `remarks` text DEFAULT NULL,
                    PRIMARY KEY (`name`),
                    KEY `rider_id` (`rider_id`),
                    KEY `status` (`status`),
                    KEY `period` (`period`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)
            frappe.db.commit()
        
        # Demo data
        demo_riders = [
            {"id": "RIDER-26-04-01-0001", "name": "Rajesh Kumar", "city": "Mumbai"},
            {"id": "RIDER-26-04-01-0002", "name": "Amit Sharma", "city": "Mumbai"},
            {"id": "RIDER-26-04-01-0003", "name": "Suresh Patel", "city": "Ahmedabad"},
            {"id": "RIDER-26-04-01-0004", "name": "Vikram Singh", "city": "Delhi"},
            {"id": "RIDER-26-04-01-0005", "name": "Mohammed Ali", "city": "Hyderabad"},
            {"id": "RIDER-26-04-01-0006", "name": "Kiran Rao", "city": "Bangalore"},
            {"id": "RIDER-26-04-01-0007", "name": "Pradeep Verma", "city": "Pune"},
            {"id": "RIDER-26-04-01-0008", "name": "Sanjay Gupta", "city": "Mumbai"},
            {"id": "RIDER-26-04-01-0009", "name": "Anil Deshmukh", "city": "Pune"},
            {"id": "RIDER-26-04-01-0010", "name": "Ravi Teja", "city": "Hyderabad"},
        ]
        
        statuses = ["Pending", "Pending", "Pending", "Processing", "Completed"]
        payment_methods = ["Bank Transfer", "UPI", "Cash"]
        
        # Generate date ranges for last 4 weeks
        today = frappe.utils.today()
        from datetime import datetime, timedelta
        today_date = datetime.strptime(today, "%Y-%m-%d")
        
        weeks = []
        for i in range(4):
            week_end = today_date - timedelta(days=(i * 7))
            week_start = week_end - timedelta(days=6)
            weeks.append({
                "start": week_start.strftime("%Y-%m-%d"),
                "end": week_end.strftime("%Y-%m-%d"),
                "period": f"{week_start.strftime('%d %b')} - {week_end.strftime('%d %b %Y')}"
            })
        
        created_count = 0
        
        for i in range(count):
            rider = demo_riders[i % len(demo_riders)]
            week = random.choice(weeks)
            
            # Check if payout already exists for this rider and period
            existing = frappe.db.exists("Rider Payout", {
                "rider_id": rider["id"],
                "period": week["period"]
            })
            
            if existing:
                continue
            
            # Generate random earning values
            base_pay = round(random.uniform(2000, 3500), 2)
            orders = random.randint(30, 120)
            distance = round(random.uniform(150, 400), 2)
            incentives = round(random.uniform(500, 2000), 2) if orders > 60 else round(random.uniform(100, 500), 2)
            bonuses = round(random.uniform(200, 800), 2) if random.random() > 0.3 else 0
            deductions = round(random.uniform(0, 300), 2) if random.random() > 0.6 else 0
            store_deduction = round(random.uniform(0, 200), 2) if random.random() > 0.8 else 0
            
            net_payout = base_pay + incentives + bonuses - deductions - store_deduction
            
            status = random.choice(statuses)
            
            # Create the payout record using Frappe ORM
            payout = frappe.get_doc({
                'doctype': 'Rider Payout',
                'rider_id': rider["id"],
                'rider_name': rider["name"],
                'city': rider["city"],
                'period': week["period"],
                'week_start_date': week["start"],
                'week_end_date': week["end"],
                'base_pay': base_pay,
                'incentives': incentives,
                'bonuses': bonuses,
                'deductions': deductions,
                'store_manager_deduction': store_deduction,
                'net_payout': net_payout,
                'total_orders': orders,
                'total_distance_km': distance,
                'ontime_deliveries': random.randint(int(orders * 0.7), orders),
                'average_rating': round(random.uniform(4.0, 5.0), 1),
                'status': status,
                'payment_method': random.choice(payment_methods),
                'scheduled_date': week["end"]
            })
            payout.insert(ignore_permissions=True)
            created_count += 1
        
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": f"Generated {created_count} demo payout records"
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Generate Demo Payouts Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error generating demo payouts: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def generate_weekly_payouts(week_start_date, week_end_date, city=None):
    """
    Generate weekly payout records by aggregating rider delivery data
    
    This function:
    1. Gets all active riders from tabRider
    2. Maps each Rider to Delivery Boys via mobile_number
    3. Queries Delivery Trip for completed deliveries in date range
    4. Calculates earnings using Rider Pay Settings
    5. Creates Rider Payout records
    
    API Path: POST /api/method/sindhiapp.rider.payout_api.generate_weekly_payouts
    
    Parameters:
    - week_start_date: Start of week (YYYY-MM-DD)
    - week_end_date: End of week (YYYY-MM-DD)
    - city: Optional city filter
    """
    try:
        from datetime import datetime
        
        # Validate dates
        try:
            start_date = datetime.strptime(week_start_date, "%Y-%m-%d")
            end_date = datetime.strptime(week_end_date, "%Y-%m-%d")
        except ValueError:
            return json.dumps({
                "type": "error",
                "message": "Invalid date format. Use YYYY-MM-DD"
            })
        
        if start_date > end_date:
            return json.dumps({
                "type": "error",
                "message": "Start date must be before end date"
            })
        
        # Format period string
        period = f"{start_date.strftime('%d %b')} - {end_date.strftime('%d %b %Y')}"
        
        # Get pay settings
        pay_settings = frappe.db.sql("""
            SELECT fixed_weekly_pay, base_pay_per_km
            FROM `tabRider Pay Settings`
            WHERE is_active = 1
            LIMIT 1
        """, as_dict=True)
        
        if not pay_settings:
            # Default values if no settings
            fixed_weekly_pay = 2250
            base_pay_per_km = 4
        else:
            fixed_weekly_pay = pay_settings[0].get('fixed_weekly_pay', 2250) or 2250
            base_pay_per_km = pay_settings[0].get('base_pay_per_km', 4) or 4
        
        # Get milestone incentives
        milestones = frappe.db.sql("""
            SELECT delivery_count, incentive_amount
            FROM `tabRider Weekly Milestone`
            ORDER BY delivery_count DESC
        """, as_dict=True)
        
        # Build rider query with optional city filter
        rider_query = """
            SELECT name as rider_id, full_name as rider_name, city, mobile_number
            FROM `tabRider`
            WHERE status = 'Active'
        """
        rider_args = []
        
        if city:
            rider_query += " AND city = %s"
            rider_args.append(city)
        
        riders = frappe.db.sql(rider_query, rider_args, as_dict=True)
        
        if not riders:
            return json.dumps({
                "type": "error",
                "message": "No active riders found" + (f" in {city}" if city else "")
            })
        
        created_count = 0
        skipped_count = 0
        error_riders = []
        
        for rider in riders:
            try:
                # Check if payout already exists for this rider and period
                existing = frappe.db.exists("Rider Payout", {
                    "rider_id": rider["rider_id"],
                    "period": period
                })
                
                if existing:
                    skipped_count += 1
                    continue
                
                # Get delivery stats by matching mobile number to Delivery Boys
                # Then query Delivery Trip for that delivery boy
                delivery_stats = frappe.db.sql("""
                    SELECT 
                        COUNT(DISTINCT dt.name) as total_trips,
                        COALESCE(SUM(dtc.total_amount_payable), 0) as total_collected,
                        COUNT(dtc.name) as total_orders
                    FROM `tabDelivery Boys` db
                    INNER JOIN `tabDelivery Trip` dt ON dt.delivery_boy = db.name
                    LEFT JOIN `tabDelivery Trip Child` dtc ON dtc.parent = dt.name
                    WHERE db.mobile_no = %s
                      AND dt.workflow_state = 'Completed'
                      AND DATE(dt.trip_date) BETWEEN %s AND %s
                """, (rider["mobile_number"], week_start_date, week_end_date), as_dict=True)
                
                stats = delivery_stats[0] if delivery_stats else {}
                total_orders = stats.get('total_orders', 0) or 0
                total_trips = stats.get('total_trips', 0) or 0
                
                # If no deliveries, still create a minimal payout record
                if total_orders == 0:
                    # Create zero payout record using Frappe ORM
                    payout = frappe.get_doc({
                        'doctype': 'Rider Payout',
                        'rider_id': rider["rider_id"],
                        'rider_name': rider["rider_name"],
                        'city': rider["city"],
                        'period': period,
                        'week_start_date': week_start_date,
                        'week_end_date': week_end_date,
                        'base_pay': 0,
                        'incentives': 0,
                        'bonuses': 0,
                        'deductions': 0,
                        'store_manager_deduction': 0,
                        'net_payout': 0,
                        'total_orders': 0,
                        'total_distance_km': 0,
                        'ontime_deliveries': 0,
                        'average_rating': 0,
                        'status': 'Pending',
                        'scheduled_date': week_end_date
                    })
                    payout.insert(ignore_permissions=True)
                    created_count += 1
                    continue
                
                # Calculate earnings
                base_pay = fixed_weekly_pay
                
                # Calculate milestone incentive
                incentives = 0
                for milestone in milestones:
                    if total_orders >= milestone.get('delivery_count', 0):
                        incentives = milestone.get('incentive_amount', 0) or 0
                        break
                
                # Estimate distance (average 3-5 km per order if not tracked)
                estimated_distance = total_orders * 4  # Rough estimate
                
                # Distance bonus
                distance_bonus = estimated_distance * base_pay_per_km
                
                # Total bonuses (including distance)
                bonuses = distance_bonus
                
                # Net payout
                net_payout = base_pay + incentives + bonuses
                
                # Create payout record
                # Create payout record using Frappe ORM
                payout = frappe.get_doc({
                    'doctype': 'Rider Payout',
                    'rider_id': rider["rider_id"],
                    'rider_name': rider["rider_name"],
                    'city': rider["city"],
                    'period': period,
                    'week_start_date': week_start_date,
                    'week_end_date': week_end_date,
                    'base_pay': base_pay,
                    'incentives': incentives,
                    'bonuses': bonuses,
                    'deductions': 0,
                    'store_manager_deduction': 0,
                    'net_payout': net_payout,
                    'total_orders': total_orders,
                    'total_distance_km': estimated_distance,
                    'ontime_deliveries': int(total_orders * 0.85),
                    'average_rating': 4.5,
                    'status': 'Pending',
                    'scheduled_date': week_end_date
                })
                payout.insert(ignore_permissions=True)
                created_count += 1
                
            except Exception as rider_error:
                error_riders.append(f"{rider['rider_id']}: {str(rider_error)}")
                continue
        
        frappe.db.commit()
        
        result_message = f"Generated {created_count} payout records"
        if skipped_count > 0:
            result_message += f", skipped {skipped_count} (already exist)"
        if error_riders:
            result_message += f", {len(error_riders)} errors"
        
        return json.dumps({
            "type": "success",
            "message": result_message,
            "data": {
                "created": created_count,
                "skipped": skipped_count,
                "errors": error_riders[:5] if error_riders else []  # Return first 5 errors
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Generate Weekly Payouts Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error generating payouts: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def clear_demo_payouts():
    """
    Clear all demo payout records (for testing purposes)
    
    API Path: POST /api/method/sindhiapp.rider.payout_api.clear_demo_payouts
    """
    try:
        # Check if table exists
        table_exists = frappe.db.sql("SHOW TABLES LIKE 'tabRider Payout'", as_list=True)
        if not table_exists:
            return json.dumps({
                "type": "success",
                "message": "No payout records to clear (table not created yet)"
            })
        
        # Delete all payout records
        frappe.db.sql("DELETE FROM `tabRider Payout`")
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "All payout records cleared"
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Clear Demo Payouts Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error clearing payouts: {str(e)}"
        })


@frappe.whitelist()
def get_rider_pending_cash(rider_id):
    """Return the pending cash amount from tabRider Cash Wallet for a given rider."""
    try:
        pending = frappe.db.get_value('Rider Cash Wallet', {'rider_id': rider_id}, 'pending')
        return {'success': True, 'pending': float(pending or 0)}
    except Exception as e:
        frappe.log_error(message=str(e), title="get_rider_pending_cash error")
        return {'success': False, 'pending': 0}


@frappe.whitelist(allow_guest=True)
def create_payout(
    rider_id,
    rider_name,
    period=None,
    week_number=1,
    month=None,
    year=None,
    status="Draft",
    # Fixed Amount
    fixed_amount=0,
    # Distance Earnings
    distance_km=0,
    rate_per_km=4,
    distance_earning=0,
    # Delivery Incentive
    deliveries_completed=0,
    deliveries_target=90,
    next_milestone_amount=0,
    weekly_incentive=0,
    # Bonuses
    ontime_deliveries=0,
    ontime_rate_per_delivery=5,
    ontime_bonus=0,
    shift_type="",
    shift_hours=0,
    shift_bonus=0,
    average_rating=0,
    total_reviews=0,
    rating_bonus=0,
    # Other Earnings
    referral_count=0,
    referral_incentive=0,
    cash_settlement=0,
    # Deductions
    leave_deduction=0,
    cash_mismatch_deduction=0,
    other_deduction=0,
    store_manager_deduction=0,
    deduction_reason="",
    # Legacy fields (computed)
    base_pay=0,
    incentives=0,
    bonuses=0,
    deductions=0,
    net_payout=0,
    total_orders=0,
    remarks=""
):
    """
    Create a new payout record with detailed breakdown
    
    API Path: POST /api/method/sindhiapp.rider.payout_api.create_payout
    
    Request Body (all amounts in INR):
    {
        "rider_id": "RIDER-260415-0001",
        "rider_name": "John Doe",
        "period": "Week 3, Apr 2026",
        "week_number": 3,
        "month": 4,
        "year": 2026,
        
        // Fixed Amount
        "fixed_amount": 2250,
        
        // Distance Earnings
        "distance_km": 12,
        "rate_per_km": 4,
        "distance_earning": 48,  // auto-calculated if 0
        
        // Delivery Incentive Progress
        "deliveries_completed": 82,
        "deliveries_target": 90,
        "next_milestone_amount": 720,
        "weekly_incentive": 422,
        
        // On-Time Bonus
        "ontime_deliveries": 14,
        "ontime_rate_per_delivery": 5,
        "ontime_bonus": 70,  // auto-calculated if 0
        
        // Shift Bonus
        "shift_type": "Night shift bonus",
        "shift_hours": 2,
        "shift_bonus": 100,
        
        // Rating Bonus
        "average_rating": 4.5,
        "total_reviews": 32,
        "rating_bonus": 150,
        
        // Other Earnings
        "referral_count": 2,
        "referral_incentive": 422,
        "cash_settlement": 422,
        
        // Deductions
        "leave_deduction": 120,
        "cash_mismatch_deduction": 50,
        "other_deduction": 0,
        "store_manager_deduction": 0,
        "deduction_reason": ""
    }
    """
    try:
        # ------------------------------------------------------------------
        # Parse `month` — JS sends the display string "May 2026".
        # The DocType's `month` Select field expects EXACTLY that string, so
        # we must NEVER overwrite `month`.  Instead we extract _month_num and
        # _year_num for all date calculations.
        # ------------------------------------------------------------------
        _MONTH_ABBR = {
            'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6,
            'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12
        }
        _today = datetime.now()
        _month_str = str(month).strip() if month else ''
        if _month_str and not _month_str.lstrip('-').isdigit():
            # e.g. "May 2026"
            _parts = _month_str.split()
            _month_num = _MONTH_ABBR.get(_parts[0][:3].lower(), _today.month)
            _year_num  = int(_parts[1]) if len(_parts) > 1 and _parts[1].isdigit() else (int(year) if year else _today.year)
        elif _month_str.lstrip('-').isdigit():
            # already numeric
            _month_num = int(_month_str)
            _year_num  = int(year) if year else _today.year
        else:
            _month_num = _today.month
            _year_num  = int(year) if year else _today.year

        # Auto-generate period if not provided
        if not period:
            _month_names = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
                            "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
            period = f"Week {week_number}, {_month_names[_month_num]} {_year_num}"

        # Ensure `month` stored in DocType is the display string "Mon YYYY"
        _MONTH_NAMES_LIST = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
                             "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        if not month or str(month).lstrip('-').isdigit():
            month = f"{_MONTH_NAMES_LIST[_month_num]} {_year_num}"
        
        # Validate rider exists
        if not frappe.db.exists("Rider", rider_id):
            return json.dumps({
                "type": "error",
                "message": f"Rider {rider_id} not found"
            })

        # Auto-fill rider_name from Rider doctype if not provided or blank
        if not rider_name:
            r = frappe.db.get_value("Rider", rider_id, ["first_name", "last_name"], as_dict=True)
            if r:
                rider_name = f"{r.first_name or ''} {r.last_name or ''}".strip() or rider_id
            else:
                rider_name = rider_id
        
        # Check for duplicate payout — if exists, we will UPDATE it instead of inserting
        existing_name = frappe.db.exists("Rider Payout", {
            "rider_id": rider_id,
            "period": period
        })
        
        # Parse numeric values
        fixed_amount = float(fixed_amount) if fixed_amount else 0
        distance_km = float(distance_km) if distance_km else 0
        rate_per_km = float(rate_per_km) if rate_per_km else 4
        distance_earning = float(distance_earning) if distance_earning else 0
        deliveries_completed = int(deliveries_completed) if deliveries_completed else 0
        deliveries_target = int(deliveries_target) if deliveries_target else 90
        next_milestone_amount = float(next_milestone_amount) if next_milestone_amount else 0
        weekly_incentive = float(weekly_incentive) if weekly_incentive else 0
        ontime_deliveries = int(ontime_deliveries) if ontime_deliveries else 0
        ontime_rate_per_delivery = float(ontime_rate_per_delivery) if ontime_rate_per_delivery else 5
        ontime_bonus = float(ontime_bonus) if ontime_bonus else 0
        shift_hours = float(shift_hours) if shift_hours else 0
        shift_bonus = float(shift_bonus) if shift_bonus else 0
        average_rating = float(average_rating) if average_rating else 0
        total_reviews = int(total_reviews) if total_reviews else 0
        rating_bonus = float(rating_bonus) if rating_bonus else 0
        referral_count = int(referral_count) if referral_count else 0
        referral_incentive = float(referral_incentive) if referral_incentive else 0
        cash_settlement = float(cash_settlement) if cash_settlement else 0
        leave_deduction = float(leave_deduction) if leave_deduction else 0
        cash_mismatch_deduction = float(cash_mismatch_deduction) if cash_mismatch_deduction else 0
        other_deduction = float(other_deduction) if other_deduction else 0
        store_manager_deduction = float(store_manager_deduction) if store_manager_deduction else 0
        week_number = int(week_number) if week_number else 1
        
        # Auto-calculate distance earning if not provided
        if distance_earning == 0 and distance_km > 0:
            distance_earning = distance_km * rate_per_km
        
        # Auto-calculate ontime bonus if not provided
        if ontime_bonus == 0 and ontime_deliveries > 0:
            ontime_bonus = ontime_deliveries * ontime_rate_per_delivery
        
        # Calculate totals
        total_deductions = leave_deduction + cash_mismatch_deduction + other_deduction + store_manager_deduction
        
        # Base pay = Fixed Amount only (distance_earning shown separately)
        base_pay = fixed_amount
        
        # Incentives = Weekly Incentive + Referral Incentive
        incentives = weekly_incentive + referral_incentive
        
        # Bonuses = On-Time Bonus + Shift Bonus + Rating Bonus
        bonuses = ontime_bonus + shift_bonus + rating_bonus
        
        # Net Payout = Base Pay + Distance Earning + Incentives + Bonuses - Deductions
        # Cash Settlement is stored separately and not added to net payout
        net_payout = base_pay + distance_earning + incentives + bonuses - total_deductions
        
        # Calculate week dates using the same custom payout_week_calculator algorithm:
        # find the week-start-day occurrence within the week-of-month range, then
        # call get_payout_week_for_datetime to get precise start/end from schedule settings.
        today = datetime.now()
        calc_year = _year_num
        calc_month = _month_num
        calc_week = int(week_number) if week_number else 1

        try:
            import calendar as _cal
            from sindhiapp.sindhiapp.utils.payout_week_calculator import (
                get_payout_week_for_datetime as _gpwd,
                _load_schedule_settings as _lss,
                WEEKDAY_MAP as _WM,
            )
            _ss = _lss()
            _wsd = _WM[_ss['week_start_day']]         # e.g. 0 for Monday
            _wed = _WM[_ss['week_end_day']]
            _wlen = (_wed - _wsd) % 7                 # days in a week span

            # Find the week-start-day that falls inside the [(calc_week-1)*7+1 .. calc_week*7] range
            _range_start = (calc_week - 1) * 7 + 1
            _month_last = _cal.monthrange(calc_year, calc_month)[1]
            _target_date = None
            for _d in range(_range_start, _range_start + 7):
                _day = min(_d, _month_last)
                _cand = date(calc_year, calc_month, _day)
                if _cand.weekday() == _wsd:
                    _target_date = _cand
                    break
            if _target_date is None:
                _target_date = date(calc_year, calc_month, min(_range_start + 3, _month_last))

            # Use the calculator to get authoritative week boundaries
            _wi = _gpwd(datetime(_target_date.year, _target_date.month, _target_date.day), _ss)
            week_start_date = date.fromisoformat(_wi['week_start_date'])
            week_end_date   = date.fromisoformat(_wi['week_end_date'])
        except Exception as _wde:
            # Fallback: simple day-range arithmetic
            try:
                frappe.log_error(message=str(_wde), title="create_payout week date fallback")
            except:
                pass
            week_start_day_num = (calc_week - 1) * 7 + 1
            try:
                week_start_date = date(calc_year, calc_month, week_start_day_num)
            except ValueError:
                week_start_date = date(calc_year, calc_month, 1)
            week_end_date = week_start_date + timedelta(days=6)
            from calendar import monthrange
            last_day = monthrange(calc_year, calc_month)[1]
            if week_end_date.day > last_day or week_end_date.month != calc_month:
                week_end_date = date(calc_year, calc_month, last_day)
        
        week_start = week_start_date.strftime("%Y-%m-%d")
        week_end = week_end_date.strftime("%Y-%m-%d")
        
        # Generate period and month labels if not provided
        if not period:
            period = f"Week {calc_week}"
        
        if not month:
            month_names = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
            month = f"{month_names[calc_month]} {calc_year}"
        
        # Build the field dict shared by both insert and update paths
        payout_fields = {
            'rider_id': rider_id,
            'rider_name': rider_name,
            'city': "",
            'period': period,
            'month': month or "",
            'week_number': week_number,
            'week_start_date': week_start,
            'week_end_date': week_end,
            'fixed_amount': fixed_amount,
            'distance_km': distance_km,
            'rate_per_km': rate_per_km,
            'distance_earning': distance_earning,
            'deliveries_completed': deliveries_completed,
            'deliveries_target': deliveries_target,
            'next_milestone_amount': next_milestone_amount,
            'weekly_incentive': weekly_incentive,
            'ontime_deliveries': ontime_deliveries,
            'ontime_rate_per_delivery': ontime_rate_per_delivery,
            'ontime_bonus': ontime_bonus,
            'shift_type': shift_type or "",
            'shift_hours': shift_hours,
            'shift_bonus': shift_bonus,
            'average_rating': average_rating,
            'total_reviews': total_reviews,
            'rating_bonus': rating_bonus,
            'referral_count': referral_count,
            'referral_incentive': referral_incentive,
            'cash_settlement': cash_settlement,
            'leave_deduction': leave_deduction,
            'cash_mismatch_deduction': cash_mismatch_deduction,
            'other_deduction': other_deduction,
            'store_manager_deduction': store_manager_deduction,
            'deduction_reason': deduction_reason or "",
            'total_deductions': total_deductions,
            'base_pay': base_pay,
            'incentives': incentives,
            'bonuses': bonuses,
            'deductions': total_deductions,
            'net_payout': net_payout,
            'total_orders': int(total_orders) if total_orders else 0,
            'status': status or 'Draft',
            'scheduled_date': week_end,
            'remarks': remarks or ""
        }

        if existing_name:
            # UPDATE existing payout record
            payout = frappe.get_doc('Rider Payout', existing_name)
            for k, v in payout_fields.items():
                setattr(payout, k, v)
            payout.save(ignore_permissions=True)
            doc_name = existing_name
            action = 'updated'
        else:
            # INSERT new payout record
            payout = frappe.get_doc({'doctype': 'Rider Payout', **payout_fields})
            payout.insert(ignore_permissions=True)
            doc_name = payout.name
            action = 'created'

        frappe.db.commit()

        # Zero out the rider's pending cash in Rider Cash Wallet since the
        # cash_mismatch_deduction has been accounted for in this payout.
        wallet_name = frappe.db.get_value('Rider Cash Wallet', {'rider_id': rider_id}, 'name')
        if wallet_name:
            frappe.db.set_value('Rider Cash Wallet', wallet_name, 'pending', 0)
            frappe.db.commit()

        return json.dumps({
            "type": "success",
            "message": f"Payout {doc_name} {action} successfully",
            "data": {
                "payout_id": doc_name,
                "net_payout": net_payout,
                "base_pay": base_pay,
                "incentives": incentives,
                "bonuses": bonuses,
                "total_deductions": total_deductions
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Create Payout Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error creating payout: {str(e)}"
        })


@frappe.whitelist()
def auto_complete_week_payouts():
    """
    Scheduled daily: once the payout week has ended (today >= week_end_date from
    Payout Schedule Settings), marks all non-completed Rider Payout records for
    that week as 'Completed', zeroes cash_mismatch_deduction, recalculates
    net_payout, and zeros Rider Cash Wallet pending for each rider.

    Catch-up logic: previously this only ran on the exact week_end_day, which
    meant that if Payout Schedule Settings were changed on or after the
    week_end_day (or if the server missed that day's cron), payouts for that week
    would never be auto-completed. Now it checks whether the week has already
    ended (today >= week_end_date) and processes any remaining non-Completed
    records, regardless of which day of the week it is.
    """
    try:
        from sindhiapp.sindhiapp.utils.payout_week_calculator import (
            get_current_payout_week
        )
        from frappe.utils import getdate

        today = date.today()

        week_info = get_current_payout_week()
        week_end_date_str = str(week_info['week_end_date'])
        week_end_date = getdate(week_end_date_str)

        # Only process once the current payout week has actually ended
        if today < week_end_date:
            return  # Week still in progress — skip

        payouts = frappe.db.sql("""
            SELECT name, rider_id, period, week_start_date,
                   cash_mismatch_deduction, leave_deduction,
                   other_deduction, store_manager_deduction,
                   base_pay, distance_earning, incentives, bonuses
            FROM `tabRider Payout`
            WHERE week_end_date = %s AND status != 'Completed'
        """, (week_end_date_str,), as_dict=True)

        if not payouts:
            return  # Nothing to process

        today_str = today.strftime('%Y-%m-%d')
        for p in payouts:
            leave_ded   = float(p.leave_deduction or 0)
            other_ded   = float(p.other_deduction or 0)
            store_ded   = float(p.store_manager_deduction or 0)
            new_total_deductions = leave_ded + other_ded + store_ded  # cash_mismatch zeroed

            base   = float(p.base_pay or 0)
            dist   = float(p.distance_earning or 0)
            inc    = float(p.incentives or 0)
            bon    = float(p.bonuses or 0)
            new_net = base + dist + inc + bon - new_total_deductions

            frappe.db.sql("""
                UPDATE `tabRider Payout`
                SET status = 'Completed',
                    cash_mismatch_deduction = 0,
                    total_deductions = %s,
                    deductions = %s,
                    net_payout = %s,
                    processed_date = %s,
                    pending_cash_collection = %s
                WHERE name = %s
            """, (new_total_deductions, new_total_deductions, new_net, today_str,
                   float(p.cash_mismatch_deduction or 0), p.name))

            wallet_name = frappe.db.get_value('Rider Cash Wallet', {'rider_id': p.rider_id}, 'name')
            if wallet_name:
                frappe.db.set_value('Rider Cash Wallet', wallet_name, 'pending', 0)

            # Zero remaining_amount in cash submission so app shows 0 balance.
            # Derive period string used by tabRider Cash Submission ("Week N - YYYY").
            try:
                from sindhiapp.sindhiapp.utils.payout_week_calculator import get_payout_week_for_datetime as _gpw
                from datetime import datetime as _dt
                _wk_info = _gpw(_dt.strptime(str(p.week_start_date), "%Y-%m-%d"))
                _sub_period = _wk_info["period"]
            except Exception:
                _sub_period = p.period
            frappe.db.sql("""
                UPDATE `tabRider Cash Submission`
                SET remaining_amount = 0
                WHERE rider_id = %s AND period = %s
            """, (p.rider_id, _sub_period))

            # Log auto-completion in payout activity timeline
            try:
                frappe.db.sql("""
                    INSERT INTO `tabComment`
                        (name, comment_type, reference_doctype, reference_name,
                         content, owner, creation, modified, modified_by, docstatus)
                    VALUES (%s, 'Info', 'Rider Payout', %s, %s,
                            'Auto (Scheduler)', NOW(), NOW(), 'Administrator', 0)
                """, (
                    frappe.generate_hash(length=10), p.name,
                    f'Payout auto-completed by end-of-week scheduler — net payout \u20b9{new_net:,.0f}'
                ))
            except Exception:
                pass

        frappe.db.commit()

        frappe.log_error(
            message=f"Auto-completed {len(payouts)} payout(s) for week ending {week_end_date_str}",
            title="Auto Complete Week Payouts"
        )
    except Exception as e:
        frappe.log_error(message=str(e), title="Auto Complete Week Payouts Failed")


@frappe.whitelist()
def complete_week_payouts_manual(week_end_date):
    """
    Admin manual trigger: immediately complete all non-Completed Rider Payout
    records whose week_end_date matches the given date.

    Use this when the scheduled auto_complete_week_payouts missed its window
    (e.g., Payout Schedule Settings were changed on or after the week_end_day).

    Args:
        week_end_date (str): ISO date string, e.g. '2026-06-03'

    Returns:
        dict: { success, completed_count, week_end_date }
    """
    try:
        from frappe.utils import getdate

        week_end_date_str = str(getdate(week_end_date))

        payouts = frappe.db.sql("""
            SELECT name, rider_id, period, week_start_date,
                   cash_mismatch_deduction, leave_deduction,
                   other_deduction, store_manager_deduction,
                   base_pay, distance_earning, incentives, bonuses
            FROM `tabRider Payout`
            WHERE week_end_date = %s AND status != 'Completed'
        """, (week_end_date_str,), as_dict=True)

        if not payouts:
            return {
                "success": True,
                "completed_count": 0,
                "week_end_date": week_end_date_str,
                "message": f"No pending payouts found for week ending {week_end_date_str}"
            }

        today_str = date.today().strftime('%Y-%m-%d')
        completed = 0
        for p in payouts:
            leave_ded = float(p.leave_deduction or 0)
            other_ded = float(p.other_deduction or 0)
            store_ded = float(p.store_manager_deduction or 0)
            new_total_deductions = leave_ded + other_ded + store_ded

            base    = float(p.base_pay or 0)
            dist    = float(p.distance_earning or 0)
            inc     = float(p.incentives or 0)
            bon     = float(p.bonuses or 0)
            new_net = base + dist + inc + bon - new_total_deductions

            frappe.db.sql("""
                UPDATE `tabRider Payout`
                SET status = 'Completed',
                    cash_mismatch_deduction = 0,
                    total_deductions = %s,
                    deductions = %s,
                    net_payout = %s,
                    processed_date = %s,
                    pending_cash_collection = %s
                WHERE name = %s
            """, (new_total_deductions, new_total_deductions, new_net, today_str,
                   float(p.cash_mismatch_deduction or 0), p.name))

            wallet_name = frappe.db.get_value('Rider Cash Wallet', {'rider_id': p.rider_id}, 'name')
            if wallet_name:
                frappe.db.set_value('Rider Cash Wallet', wallet_name, 'pending', 0)

            # Zero remaining_amount in cash submission so app shows 0 balance.
            # Derive period string used by tabRider Cash Submission ("Week N - YYYY").
            try:
                from sindhiapp.sindhiapp.utils.payout_week_calculator import get_payout_week_for_datetime as _gpw
                from datetime import datetime as _dt
                _wk_info = _gpw(_dt.strptime(str(p.week_start_date), "%Y-%m-%d"))
                _sub_period = _wk_info["period"]
            except Exception:
                _sub_period = p.period
            frappe.db.sql("""
                UPDATE `tabRider Cash Submission`
                SET remaining_amount = 0
                WHERE rider_id = %s AND period = %s
            """, (p.rider_id, _sub_period))

            completed += 1

        frappe.db.commit()

        frappe.log_error(
            message=f"Manual trigger: completed {completed} payout(s) for week ending {week_end_date_str}",
            title="Complete Week Payouts Manual"
        )
        return {
            "success": True,
            "completed_count": completed,
            "week_end_date": week_end_date_str,
            "message": f"Successfully completed {completed} payout(s) for week ending {week_end_date_str}"
        }
    except Exception as e:
        frappe.log_error(message=str(e), title="Complete Week Payouts Manual Failed")
        return {"success": False, "message": str(e)}


@frappe.whitelist(allow_guest=True)
def get_rider_payouts(rider_id, page=1, page_size=20, status=None):
    """
    Get all payouts for a specific rider (for Rider App - My Payouts screen)
    
    API Path: GET /api/method/sindhiapp.rider.payout_api.get_rider_payouts
    
    Parameters:
    - rider_id: Rider ID (required)
    - page: Page number (default 1)
    - page_size: Records per page (default 20)
    - status: Filter by status (optional)
    """
    try:
        if not rider_id:
            return json.dumps({
                "type": "error",
                "message": "rider_id is required"
            })
        
        page = int(page)
        page_size = int(page_size)
        offset = (page - 1) * page_size
        
        # Build filters
        filters = ["p.rider_id = %s"]
        filter_values = [rider_id]
        
        if status:
            filters.append("p.status = %s")
            filter_values.append(status)
        
        where_clause = " AND ".join(filters)
        
        # Get total count
        count_query = f"""
            SELECT COUNT(*) as total
            FROM `tabRider Payout` p
            WHERE {where_clause}
        """
        total = frappe.db.sql(count_query, filter_values, as_dict=True)[0].get('total', 0)
        
        # Get paginated data with all detailed fields
        data_query = f"""
            SELECT 
                p.name as payout_id,
                p.rider_id,
                p.rider_name,
                p.city,
                p.period,
                p.week_number,
                p.week_start_date,
                p.week_end_date,
                p.fixed_amount,
                p.distance_km,
                p.rate_per_km,
                p.distance_earning,
                p.deliveries_completed,
                p.deliveries_target,
                p.next_milestone_amount,
                p.weekly_incentive,
                p.ontime_deliveries,
                p.ontime_rate_per_delivery,
                p.ontime_bonus,
                p.shift_type,
                p.shift_hours,
                p.shift_bonus,
                p.average_rating,
                p.total_reviews,
                p.rating_bonus,
                p.referral_count,
                p.referral_incentive,
                p.cash_settlement,
                p.leave_deduction,
                p.cash_mismatch_deduction,
                p.other_deduction,
                p.store_manager_deduction,
                p.deduction_reason,
                p.total_deductions,
                p.base_pay,
                p.incentives,
                p.bonuses,
                p.deductions,
                p.net_payout,
                p.total_orders,
                p.status,
                p.payment_method,
                p.account_details,
                p.scheduled_date,
                p.processed_date,
                p.remarks
            FROM `tabRider Payout` p
            WHERE {where_clause}
            ORDER BY p.week_start_date DESC, p.creation DESC
            LIMIT %s OFFSET %s
        """
        
        payouts = frappe.db.sql(data_query, filter_values + [page_size, offset], as_dict=True)
        
        # Serialize dates
        payouts = serialize_dates(payouts)
        
        return json.dumps({
            "type": "success",
            "data": {
                "payouts": payouts,
                "pagination": {
                    "page": page,
                    "page_size": page_size,
                    "total": total,
                    "total_pages": (total + page_size - 1) // page_size
                }
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider Payouts Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching rider payouts: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def get_rider_payout_summary(rider_id):
    """
    Get payout summary for a specific rider (for Rider App - Dashboard/Earnings screen)
    
    API Path: GET /api/method/sindhiapp.rider.payout_api.get_rider_payout_summary
    
    Parameters:
    - rider_id: Rider ID (required)
    
    Returns:
    - total_payouts: Total number of payout records
    - total_earnings: Sum of all net payouts
    - pending_amount: Amount pending to be paid
    - completed_amount: Amount already paid
    - current_week_earnings: Earnings for current week
    - last_payout: Details of the most recent payout
    """
    try:
        if not rider_id:
            return json.dumps({
                "type": "error",
                "message": "rider_id is required"
            })
        
        # Get summary stats
        summary = frappe.db.sql("""
            SELECT 
                COUNT(*) as total_payouts,
                COALESCE(SUM(net_payout), 0) as total_earnings,
                COALESCE(SUM(CASE WHEN status = 'Pending' THEN net_payout ELSE 0 END), 0) as pending_amount,
                COALESCE(SUM(CASE WHEN status = 'Processing' THEN net_payout ELSE 0 END), 0) as processing_amount,
                COALESCE(SUM(CASE WHEN status = 'Completed' THEN net_payout ELSE 0 END), 0) as completed_amount,
                COALESCE(SUM(total_orders), 0) as total_orders,
                COALESCE(AVG(average_rating), 0) as avg_rating
            FROM `tabRider Payout`
            WHERE rider_id = %s
        """, (rider_id,), as_dict=True)[0]
        
        # Get current week boundaries dynamically from Payout Schedule Settings
        from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week as _gcpw
        _cw = _gcpw()
        week_start = _cw['week_start_date']
        week_end   = _cw['week_end_date']
        
        current_week = frappe.db.sql("""
            SELECT 
                COALESCE(SUM(net_payout), 0) as current_week_earnings,
                COALESCE(SUM(total_orders), 0) as current_week_orders
            FROM `tabRider Payout`
            WHERE rider_id = %s
              AND week_start_date >= %s
              AND week_end_date <= %s
        """, (rider_id, week_start.strftime("%Y-%m-%d"), week_end.strftime("%Y-%m-%d")), as_dict=True)[0]
        
        # Get last payout
        last_payout = frappe.db.sql("""
            SELECT 
                name as payout_id,
                period,
                net_payout,
                status,
                processed_date
            FROM `tabRider Payout`
            WHERE rider_id = %s
            ORDER BY creation DESC
            LIMIT 1
        """, (rider_id,), as_dict=True)
        
        last_payout_data = serialize_dates(last_payout[0]) if last_payout else None
        
        return json.dumps({
            "type": "success",
            "data": {
                "rider_id": rider_id,
                "total_payouts": summary.get('total_payouts', 0),
                "total_earnings": float(summary.get('total_earnings', 0)),
                "pending_amount": float(summary.get('pending_amount', 0)),
                "processing_amount": float(summary.get('processing_amount', 0)),
                "completed_amount": float(summary.get('completed_amount', 0)),
                "total_orders": int(summary.get('total_orders', 0)),
                "avg_rating": round(float(summary.get('avg_rating', 0)), 1),
                "current_week_earnings": float(current_week.get('current_week_earnings', 0)),
                "current_week_orders": int(current_week.get('current_week_orders', 0)),
                "last_payout": last_payout_data
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider Payout Summary Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching rider payout summary: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def get_rider_payout_weeks(rider_id, month=None, year=None):
    """
    Get weekly payout tabs for a rider (for Rider App - Payout History tabs)
    
    API Path: GET /api/method/sindhiapp.rider.payout_api.get_rider_payout_weeks
    
    Parameters:
    - rider_id: Rider ID (required)
    - month: Month number 1-12 (optional, defaults to current month)
    - year: Year (optional, defaults to current year)
    
    Returns weekly tabs like: Week 12 (14 Mar - 20Mar), Week 11 (7 Mar - 13 Mar), etc.
    """
    try:
        if not rider_id:
            return json.dumps({
                "type": "error",
                "message": "rider_id is required"
            })
        
        today = datetime.now()
        month = int(month) if month else today.month
        year = int(year) if year else today.year
        
        # Get all weeks for this rider in the specified month
        weeks = frappe.db.sql("""
            SELECT 
                name as payout_id,
                period,
                week_number,
                week_start_date,
                week_end_date,
                net_payout,
                status
            FROM `tabRider Payout`
            WHERE rider_id = %s
              AND MONTH(week_start_date) = %s
              AND YEAR(week_start_date) = %s
            ORDER BY week_start_date DESC
        """, (rider_id, month, year), as_dict=True)
        
        # Format week tabs
        week_tabs = []
        for w in weeks:
            start = w.get('week_start_date')
            end = w.get('week_end_date')
            
            if start and end:
                start_str = start.strftime("%d %b") if hasattr(start, 'strftime') else str(start)
                end_str = end.strftime("%d%b") if hasattr(end, 'strftime') else str(end)
                date_range = f"{start_str} - {end_str}"
            else:
                date_range = ""
            
            week_tabs.append({
                "payout_id": w.get('payout_id'),
                "week_number": w.get('week_number') or 1,
                "week_label": f"Week {w.get('week_number') or 1}",
                "date_range": date_range,
                "period": w.get('period'),
                "net_payout": float(w.get('net_payout') or 0),
                "status": w.get('status')
            })
        
        return json.dumps({
            "type": "success",
            "data": {
                "rider_id": rider_id,
                "month": month,
                "year": year,
                "weeks": week_tabs
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider Payout Weeks Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching payout weeks: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def get_rider_payout_breakdown(rider_id, payout_id=None, week_number=None, month=None, year=None):
    """
    Get detailed payout breakdown for a rider (for Rider App - Payout History detail view)
    
    API Path: GET /api/method/sindhiapp.rider.payout_api.get_rider_payout_breakdown
    
    Parameters:
    - rider_id: Rider ID (required)
    - payout_id: Specific payout ID (optional)
    - week_number: Week number 1-4 (optional, used with month/year)
    - month: Month number 1-12 (optional)
    - year: Year (optional)
    
    If payout_id is provided, returns that specific payout.
    If week_number/month/year provided, returns payout for that week.
    If neither provided, returns the most recent payout.
    
    Returns detailed breakdown matching mobile app screens:
    - Summary (Fixed Amount, Distance earnings, On-time bonus, etc.)
    - Distance Earnings details (distance, rate, total)
    - Delivery Incentive Progress (deliveries completed, target, milestone)
    - On-Time Bonus details
    - Shift Bonus details
    - Rating Bonus details
    - Deductions breakdown
    """
    try:
        if not rider_id:
            return json.dumps({
                "type": "error",
                "message": "rider_id is required"
            })
        
        # Build query to find the payout
        if payout_id:
            payout = frappe.db.sql("""
                SELECT * FROM `tabRider Payout`
                WHERE name = %s AND rider_id = %s
            """, (payout_id, rider_id), as_dict=True)
        elif week_number and month:
            # Default year to current year if not provided
            if not year:
                year = datetime.now().year
            payout = frappe.db.sql("""
                SELECT * FROM `tabRider Payout`
                WHERE rider_id = %s
                  AND week_number = %s
                  AND MONTH(week_start_date) = %s
                  AND YEAR(week_start_date) = %s
                LIMIT 1
            """, (rider_id, int(week_number), int(month), int(year)), as_dict=True)
        else:
            # Get most recent payout
            payout = frappe.db.sql("""
                SELECT * FROM `tabRider Payout`
                WHERE rider_id = %s
                ORDER BY week_start_date DESC, creation DESC
                LIMIT 1
            """, (rider_id,), as_dict=True)
        
        if not payout:
            return json.dumps({
                "type": "error",
                "message": "No payout found"
            })
        
        p = payout[0]
        
        # Calculate remaining deliveries for milestone
        deliveries_completed = int(p.get('deliveries_completed') or 0)
        deliveries_target = int(p.get('deliveries_target') or 90)
        deliveries_remaining = max(0, deliveries_target - deliveries_completed)
        
        # Format week period
        start = p.get('week_start_date')
        end = p.get('week_end_date')
        if start and end:
            start_str = start.strftime("%d %b") if hasattr(start, 'strftime') else str(start)
            end_str = end.strftime("%d%b") if hasattr(end, 'strftime') else str(end)
            date_range = f"{start_str} - {end_str}"
        else:
            date_range = ""
        
        # Build response matching mobile app format
        response = {
            "payout_id": p.get('name'),
            "rider_id": rider_id,
            "period": p.get('period'),
            "week_number": p.get('week_number') or 1,
            "week_label": f"Week {p.get('week_number') or 1}",
            "date_range": date_range,
            "status": p.get('status'),
            
            # Summary section (Image 2 - Payment Breakdown)
            "summary": {
                "fixed_amount": float(p.get('fixed_amount') or 0),
                "distance_earnings": float(p.get('distance_earning') or 0),
                "ontime_bonus": float(p.get('ontime_bonus') or 0),
                "shift_bonus": float(p.get('shift_bonus') or 0),
                "rating_bonus": float(p.get('rating_bonus') or 0),
                "incentive_progress": float(p.get('weekly_incentive') or 0),
                "cash_settlement": float(p.get('cash_settlement') or 0),
                "total_deductions": float(p.get('total_deductions') or 0),
                "total_earnings": float(p.get('net_payout') or 0)
            },
            
            # Distance Earnings detail (Image 3)
            "distance_earnings": {
                "distance_travelled_km": float(p.get('distance_km') or 0),
                "rate_per_km": float(p.get('rate_per_km') or 4),
                "total": float(p.get('distance_earning') or 0)
            },
            
            # Delivery Incentive Progress (Image 3)
            "incentive_progress": {
                "deliveries_completed": deliveries_completed,
                "deliveries_target": deliveries_target,
                "deliveries_remaining": deliveries_remaining,
                "progress_percent": round((deliveries_completed / deliveries_target * 100) if deliveries_target > 0 else 0, 1),
                "milestone_message": f"{deliveries_remaining} more deliveries to unlock ₹{p.get('next_milestone_amount') or 0}",
                "next_milestone": f"Next milestone: {deliveries_target} deliveries = ₹{p.get('next_milestone_amount') or 0}",
                "weekly_incentive": float(p.get('weekly_incentive') or 0)
            },
            
            # On-Time Bonus detail (Image 3)
            "ontime_bonus": {
                "ontime_deliveries": int(p.get('ontime_deliveries') or 0),
                "rate_per_delivery": float(p.get('ontime_rate_per_delivery') or 5),
                "bonus_earned": float(p.get('ontime_bonus') or 0)
            },
            
            # Shift Bonus detail (Image 4)
            "shift_bonus": {
                "shift_type": p.get('shift_type') or "Day shift",
                "shift_hours": float(p.get('shift_hours') or 0),
                "bonus_earned": float(p.get('shift_bonus') or 0)
            },
            
            # Customer Rating Bonus detail (Image 4)
            "rating_bonus": {
                "average_rating": float(p.get('average_rating') or 0),
                "total_reviews": int(p.get('total_reviews') or 0),
                "bonus_earned": float(p.get('rating_bonus') or 0)
            },
            
            # Referral (if any)
            "referral": {
                "referral_count": int(p.get('referral_count') or 0),
                "referral_incentive": float(p.get('referral_incentive') or 0)
            },
            
            # Deductions detail (Image 4)
            "deductions": {
                "leave_deduction": float(p.get('leave_deduction') or 0),
                "cash_mismatch": float(p.get('cash_mismatch_deduction') or 0),
                "other_deduction": float(p.get('other_deduction') or 0),
                "store_manager_deduction": float(p.get('store_manager_deduction') or 0),
                "deduction_reason": p.get('deduction_reason') or "",
                "total_deductions": float(p.get('total_deductions') or 0)
            },
            
            # Totals
            "totals": {
                "base_pay": float(p.get('base_pay') or 0),
                "incentives": float(p.get('incentives') or 0),
                "bonuses": float(p.get('bonuses') or 0),
                "deductions": float(p.get('total_deductions') or 0),
                "net_payout": float(p.get('net_payout') or 0)
            }
        }
        
        return json.dumps({
            "type": "success",
            "data": serialize_dates(response)
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider Payout Breakdown Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching payout breakdown: {str(e)}"
        })


# ============================================================================
# INDIVIDUAL BREAKDOWN APIs FOR MOBILE APP
# ============================================================================

def _get_payout_record(rider_id, payout_id=None, week_number=None, month=None, year=None):
    """
    Helper function to fetch payout record
    
    Lookup priority:
    1. payout_id - direct lookup by payout ID
    2. week_number + month - weekly lookup within a month (year defaults to current)
    3. No params - most recent payout for rider
    
    Note: week_number is 1-4 (week within month)
    """
    if payout_id:
        payout = frappe.db.sql("""
            SELECT * FROM `tabRider Payout`
            WHERE name = %s AND rider_id = %s
        """, (payout_id, rider_id), as_dict=True)
    elif week_number and month:
        # Default year to current year if not provided
        if not year:
            year = datetime.now().year
        # Week within month lookup
        payout = frappe.db.sql("""
            SELECT * FROM `tabRider Payout`
            WHERE rider_id = %s
              AND week_number = %s
              AND MONTH(week_start_date) = %s
              AND YEAR(week_start_date) = %s
            LIMIT 1
        """, (rider_id, int(week_number), int(month), int(year)), as_dict=True)
    else:
        # Most recent payout
        payout = frappe.db.sql("""
            SELECT * FROM `tabRider Payout`
            WHERE rider_id = %s
            ORDER BY week_start_date DESC, creation DESC
            LIMIT 1
        """, (rider_id,), as_dict=True)
    
    return payout[0] if payout else None


@frappe.whitelist(allow_guest=True)
def get_rider_payout_weeks(rider_id, month=None, year=None, limit=12):
    """
    Get list of available payout weeks for a rider (for mobile app week tabs)
    
    API Path: GET /api/method/sindhiapp.rider.payout_api.get_rider_payout_weeks
    
    Parameters:
    - rider_id: Rider ID (required)
    - month: Filter by month 1-12 (optional)
    - year: Filter by year e.g. 2026 (optional)
    - limit: Max weeks to return (default 12)
    
    Response:
    {
      "weeks": [
        {
          "week_number": 3,
          "month": 4,
          "year": 2026,
          "week_label": "Week 3",
          "month_label": "Apr 2026",
          "week_start_date": "2026-04-14",
          "week_end_date": "2026-04-20",
          "date_range": "14 Apr - 20 Apr",
          "payout_id": "PAY.26.04.00001",
          "status": "In Progress",
          "net_payout": 620
        },
        ...
      ]
    }
    """
    try:
        if not rider_id:
            return json.dumps({"type": "error", "message": "rider_id is required"})
        
        filters = ["rider_id = %s"]
        params = [rider_id]
        
        if month:
            filters.append("MONTH(week_start_date) = %s")
            params.append(int(month))
        
        if year:
            filters.append("YEAR(week_start_date) = %s")
            params.append(int(year))
        
        params.append(int(limit))
        where_clause = " AND ".join(filters)
        
        payouts = frappe.db.sql(f"""
            SELECT 
                name as payout_id,
                week_number,
                week_start_date,
                week_end_date,
                period,
                status,
                net_payout
            FROM `tabRider Payout`
            WHERE {where_clause}
            ORDER BY week_start_date DESC
            LIMIT %s
        """, tuple(params), as_dict=True)
        
        weeks = []
        for p in payouts:
            start_date = p.get('week_start_date')
            end_date = p.get('week_end_date')
            
            # Extract month and year from week_start_date
            p_month = start_date.month if hasattr(start_date, 'month') else None
            p_year = start_date.year if hasattr(start_date, 'year') else None
            
            # Format date range
            date_range = ""
            month_label = ""
            if start_date and end_date:
                start_str = start_date.strftime("%d %b") if hasattr(start_date, 'strftime') else str(start_date)
                end_str = end_date.strftime("%d %b") if hasattr(end_date, 'strftime') else str(end_date)
                date_range = f"{start_str} - {end_str}"
                month_label = start_date.strftime("%b %Y") if hasattr(start_date, 'strftime') else ""
            
            weeks.append({
                "week_number": int(p.get('week_number') or 0),
                "month": p_month,
                "year": p_year,
                "week_label": f"Week {p.get('week_number') or 0}",
                "month_label": month_label,
                "week_start_date": str(start_date) if start_date else None,
                "week_end_date": str(end_date) if end_date else None,
                "date_range": date_range,
                "payout_id": p.get('payout_id'),
                "period": p.get('period'),
                "status": p.get('status') or "Pending",
                "net_payout": float(p.get('net_payout') or 0)
            })
        
        return json.dumps({
            "type": "success",
            "data": {
                "rider_id": rider_id,
                "weeks": weeks
            }
        })
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider Payout Weeks Failed")
        return json.dumps({"type": "error", "message": str(e)})


@frappe.whitelist(allow_guest=True)
def get_distance_earnings(rider_id, payout_id=None, week_number=None, month=None, year=None):
    """
    Get Distance Earnings breakdown for a rider's payout
    
    API Path: GET /api/method/sindhiapp.rider.payout_api.get_distance_earnings
    
    Parameters:
    - rider_id: Rider ID (required)
    - payout_id: Specific payout ID (optional)
    - week_number: Week number 1-4 (optional)
    - month: Month number 1-12 (optional)
    - year: Year e.g. 2026 (optional)
    
    Response:
    {
      "distance_travelled_km": 12,
      "rate_per_km": 4,
      "total": 48
    }
    """
    try:
        if not rider_id:
            return json.dumps({"type": "error", "message": "rider_id is required"})
        
        p = _get_payout_record(rider_id, payout_id, week_number, month, year)
        if not p:
            return json.dumps({"type": "error", "message": "No payout found"})
        
        return json.dumps({
            "type": "success",
            "data": {
                "payout_id": p.get('name'),
                "period": p.get('period'),
                "distance_earnings": {
                    "distance_travelled_km": float(p.get('distance_km') or 0),
                    "rate_per_km": float(p.get('rate_per_km') or 4),
                    "total": float(p.get('distance_earning') or 0)
                }
            }
        })
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Distance Earnings Failed")
        return json.dumps({"type": "error", "message": str(e)})


@frappe.whitelist(allow_guest=True)
def get_incentive_progress(rider_id, payout_id=None, week_number=None, month=None, year=None):
    """
    Get Delivery Incentive Progress breakdown for a rider's payout
    
    API Path: GET /api/method/sindhiapp.rider.payout_api.get_incentive_progress
    
    Parameters:
    - rider_id: Rider ID (required)
    - payout_id: Specific payout ID (optional)
    - week_number: Week number 1-4 (optional)
    - month: Month number 1-12 (optional)
    - year: Year e.g. 2026 (optional)
    
    Response:
    {
      "deliveries_completed": 82,
      "deliveries_target": 90,
      "deliveries_remaining": 8,
      "progress_percent": 91.1,
      "milestone_message": "8 more deliveries to unlock ₹720",
      "next_milestone": "Next milestone: 90 deliveries = ₹720",
      "weekly_incentive": 422
    }
    """
    try:
        if not rider_id:
            return json.dumps({"type": "error", "message": "rider_id is required"})
        
        p = _get_payout_record(rider_id, payout_id, week_number, month, year)
        if not p:
            return json.dumps({"type": "error", "message": "No payout found"})
        
        deliveries_completed = int(p.get('deliveries_completed') or 0)
        deliveries_target = int(p.get('deliveries_target') or 90)
        deliveries_remaining = max(0, deliveries_target - deliveries_completed)
        next_milestone_amount = float(p.get('next_milestone_amount') or 0)
        
        return json.dumps({
            "type": "success",
            "data": {
                "payout_id": p.get('name'),
                "period": p.get('period'),
                "incentive_progress": {
                    "deliveries_completed": deliveries_completed,
                    "deliveries_target": deliveries_target,
                    "deliveries_remaining": deliveries_remaining,
                    "progress_percent": round((deliveries_completed / deliveries_target * 100) if deliveries_target > 0 else 0, 1),
                    "milestone_message": f"{deliveries_remaining} more deliveries to unlock ₹{next_milestone_amount}",
                    "next_milestone": f"Next milestone: {deliveries_target} deliveries = ₹{next_milestone_amount}",
                    "weekly_incentive": float(p.get('weekly_incentive') or 0)
                }
            }
        })
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Incentive Progress Failed")
        return json.dumps({"type": "error", "message": str(e)})


@frappe.whitelist(allow_guest=True)
def get_ontime_bonus(rider_id, payout_id=None, week_number=None, month=None, year=None):
    """
    Get On-Time Bonus breakdown for a rider's payout
    
    API Path: GET /api/method/sindhiapp.rider.payout_api.get_ontime_bonus
    
    Parameters:
    - rider_id: Rider ID (required)
    - payout_id: Specific payout ID (optional)
    - week_number: Week number 1-4 (optional)
    - month: Month number 1-12 (optional)
    - year: Year e.g. 2026 (optional)
    
    Response:
    {
      "ontime_deliveries": 14,
      "rate_per_delivery": 5,
      "bonus_earned": 70
    }
    """
    try:
        if not rider_id:
            return json.dumps({"type": "error", "message": "rider_id is required"})
        
        p = _get_payout_record(rider_id, payout_id, week_number, month, year)
        if not p:
            return json.dumps({"type": "error", "message": "No payout found"})
        
        return json.dumps({
            "type": "success",
            "data": {
                "payout_id": p.get('name'),
                "period": p.get('period'),
                "ontime_bonus": {
                    "ontime_deliveries": int(p.get('ontime_deliveries') or 0),
                    "rate_per_delivery": float(p.get('ontime_rate_per_delivery') or 5),
                    "bonus_earned": float(p.get('ontime_bonus') or 0)
                }
            }
        })
    except Exception as e:
        frappe.log_error(message=str(e), title="Get On-Time Bonus Failed")
        return json.dumps({"type": "error", "message": str(e)})


@frappe.whitelist(allow_guest=True)
def get_shift_bonus(rider_id, payout_id=None, week_number=None, month=None, year=None):
    """
    Get Shift Bonus breakdown for a rider's payout
    
    API Path: GET /api/method/sindhiapp.rider.payout_api.get_shift_bonus
    
    Parameters:
    - rider_id: Rider ID (required)
    - payout_id: Specific payout ID (optional)
    - week_number: Week number 1-4 (optional)
    - month: Month number 1-12 (optional)
    - year: Year e.g. 2026 (optional)
    
    Response:
    {
      "shift_type": "Night shift bonus",
      "shift_hours": 2,
      "bonus_earned": 100
    }
    """
    try:
        if not rider_id:
            return json.dumps({"type": "error", "message": "rider_id is required"})
        
        p = _get_payout_record(rider_id, payout_id, week_number, month, year)
        if not p:
            return json.dumps({"type": "error", "message": "No payout found"})
        
        return json.dumps({
            "type": "success",
            "data": {
                "payout_id": p.get('name'),
                "period": p.get('period'),
                "shift_bonus": {
                    "shift_type": p.get('shift_type') or "Day shift",
                    "shift_hours": float(p.get('shift_hours') or 0),
                    "bonus_earned": float(p.get('shift_bonus') or 0)
                }
            }
        })
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Shift Bonus Failed")
        return json.dumps({"type": "error", "message": str(e)})


@frappe.whitelist(allow_guest=True)
def get_rating_bonus(rider_id, payout_id=None, week_number=None, month=None, year=None):
    """
    Get Customer Rating Bonus breakdown for a rider's payout
    
    API Path: GET /api/method/sindhiapp.rider.payout_api.get_rating_bonus
    
    Parameters:
    - rider_id: Rider ID (required)
    - payout_id: Specific payout ID (optional)
    - week_number: Week number 1-4 (optional)
    - month: Month number 1-12 (optional)
    - year: Year e.g. 2026 (optional)
    
    Response:
    {
      "average_rating": 4.5,
      "total_reviews": 32,
      "bonus_earned": 150
    }
    """
    try:
        if not rider_id:
            return json.dumps({"type": "error", "message": "rider_id is required"})
        
        p = _get_payout_record(rider_id, payout_id, week_number, month, year)
        if not p:
            return json.dumps({"type": "error", "message": "No payout found"})
        
        return json.dumps({
            "type": "success",
            "data": {
                "payout_id": p.get('name'),
                "period": p.get('period'),
                "rating_bonus": {
                    "average_rating": float(p.get('average_rating') or 0),
                    "total_reviews": int(p.get('total_reviews') or 0),
                    "bonus_earned": float(p.get('rating_bonus') or 0)
                }
            }
        })
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rating Bonus Failed")
        return json.dumps({"type": "error", "message": str(e)})


@frappe.whitelist(allow_guest=True)
def get_deductions(rider_id, payout_id=None, week_number=None, month=None, year=None):
    """
    Get Deductions breakdown for a rider's payout
    
    API Path: GET /api/method/sindhiapp.rider.payout_api.get_deductions
    
    Parameters:
    - rider_id: Rider ID (required)
    - payout_id: Specific payout ID (optional)
    - week_number: Week number 1-4 (optional)
    - month: Month number 1-12 (optional)
    - year: Year e.g. 2026 (optional)
    
    Response:
    {
      "leave_deduction": 120,
      "cash_mismatch": 50,
      "other_deduction": 0,
      "store_manager_deduction": 0,
      "deduction_reason": "",
      "total_deductions": 170
    }
    """
    try:
        if not rider_id:
            return json.dumps({"type": "error", "message": "rider_id is required"})
        
        p = _get_payout_record(rider_id, payout_id, week_number, month, year)
        if not p:
            return json.dumps({"type": "error", "message": "No payout found"})
        
        return json.dumps({
            "type": "success",
            "data": {
                "payout_id": p.get('name'),
                "period": p.get('period'),
                "deductions": {
                    "leave_deduction": float(p.get('leave_deduction') or 0),
                    "cash_mismatch": float(p.get('cash_mismatch_deduction') or 0),
                    "other_deduction": float(p.get('other_deduction') or 0),
                    "store_manager_deduction": float(p.get('store_manager_deduction') or 0),
                    "deduction_reason": p.get('deduction_reason') or "",
                    "total_deductions": float(p.get('total_deductions') or 0)
                }
            }
        })
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Deductions Failed")
        return json.dumps({"type": "error", "message": str(e)})


@frappe.whitelist(allow_guest=True)
def get_payout_activity_logs(payout_id=None, rider_id=None):
    """
    Get activity logs for payout - shows creation and modification history
    
    API Path: GET /api/method/sindhiapp.rider.payout_api.get_payout_activity_logs
    
    Parameters:
    - payout_id: Payout ID to get activity logs for
    - rider_id: Optional rider ID to get all payout activities for a rider
    
    Returns activity logs showing creation, modifications, status changes, and deductions
    """
    try:
        if not payout_id and not rider_id:
            return json.dumps({"type": "error", "message": "payout_id or rider_id is required"})
        
        activities = []
        
        # Build filter
        filter_field = "name" if payout_id else "rider_id"
        filter_value = payout_id or rider_id
        
        # Get payout details
        payouts = frappe.db.sql(f"""
            SELECT 
                name,
                creation,
                modified,
                modified_by,
                owner,
                rider_id,
                rider_name,
                period,
                status,
                net_payout,
                store_manager_deduction,
                deduction_reason
            FROM `tabRider Payout`
            WHERE {filter_field} = %s
            ORDER BY creation DESC
            LIMIT 10
        """, (filter_value,), as_dict=True)
        
        for p in payouts:
            # Add creation activity
            activities.append({
                "type": "payout",
                "action": "created",
                "timestamp": p.creation,
                "user": p.owner or "System",
                "message": f"Payout record created for {p.period or 'this period'}",
                "details": f"Net payout: ₹{float(p.net_payout or 0):,.0f}",
                "icon": "fa-plus-circle",
                "color": "green"
            })
            
            # Add modification if different from creation
            if p.modified and p.creation and str(p.modified) != str(p.creation):
                activities.append({
                    "type": "payout",
                    "action": "modified",
                    "timestamp": p.modified,
                    "user": p.modified_by or "System",
                    "message": f"Payout record was updated",
                    "icon": "fa-edit",
                    "color": "blue"
                })
            
            # Add deduction activity if store manager deduction exists
            if float(p.store_manager_deduction or 0) > 0:
                activities.append({
                    "type": "deduction",
                    "action": "added",
                    "timestamp": p.modified or p.creation,
                    "user": p.modified_by or "System",
                    "message": f"Store manager deduction of ₹{float(p.store_manager_deduction):,.0f} was added",
                    "details": p.deduction_reason or "",
                    "icon": "fa-minus-circle",
                    "color": "red"
                })
        
        # Get version/change logs if available
        try:
            versions = frappe.db.sql("""
                SELECT 
                    v.creation,
                    v.owner,
                    v.data
                FROM `tabVersion` v
                WHERE v.docname = %s
                AND v.ref_doctype = 'Rider Payout'
                ORDER BY v.creation DESC
                LIMIT 10
            """, (payout_id,), as_dict=True)
            
            for v in versions:
                try:
                    data = json.loads(v.data) if v.data else {}
                    changed = data.get('changed', [])
                    for change in changed:
                        if len(change) >= 3:
                            field, old_val, new_val = change[0], change[1], change[2]
                            if field == 'status':
                                activities.append({
                                    "type": "status_change",
                                    "action": "updated",
                                    "timestamp": v.creation,
                                    "user": v.owner or "System",
                                    "message": f"Status changed from '{old_val}' to '{new_val}'",
                                    "icon": "fa-exchange",
                                    "color": "orange"
                                })
                except:
                    pass
        except:
            pass  # Version table may not exist
        
        # Get comments/notes
        try:
            comments = frappe.db.sql("""
                SELECT 
                    creation,
                    owner,
                    content
                FROM `tabComment`
                WHERE reference_doctype = 'Rider Payout'
                AND reference_name = %s
                AND comment_type IN ('Info', 'Comment')
                ORDER BY creation DESC
                LIMIT 10
            """, (payout_id,), as_dict=True)
            
            for c in comments:
                activities.append({
                    "type": "comment",
                    "action": "noted",
                    "timestamp": c.creation,
                    "user": c.owner or "System",
                    "details": c.content or "Action noted",
                    "icon": "fa-info-circle",
                    "color": "blue"
                })
        except:
            pass
        
        # Sort all activities by timestamp descending
        activities.sort(key=lambda x: x['timestamp'] if x['timestamp'] else '', reverse=True)
        
        # Format timestamps to relative time
        now = datetime.now()
        for a in activities:
            if a['timestamp']:
                ts = a['timestamp']
                if isinstance(ts, str):
                    ts = datetime.strptime(ts[:19], "%Y-%m-%d %H:%M:%S")
                
                diff = now - ts
                if diff.days > 30:
                    weeks = diff.days // 7
                    if weeks > 4:
                        months = diff.days // 30
                        a['time_ago'] = f"{months} month{'s' if months > 1 else ''} ago"
                    else:
                        a['time_ago'] = f"{weeks} week{'s' if weeks > 1 else ''} ago"
                elif diff.days > 0:
                    a['time_ago'] = f"{diff.days} day{'s' if diff.days > 1 else ''} ago"
                elif diff.seconds > 3600:
                    hours = diff.seconds // 3600
                    a['time_ago'] = f"{hours} hour{'s' if hours > 1 else ''} ago"
                elif diff.seconds > 60:
                    minutes = diff.seconds // 60
                    a['time_ago'] = f"{minutes} minute{'s' if minutes > 1 else ''} ago"
                else:
                    a['time_ago'] = "just now"
                    
                a['formatted_date'] = ts.strftime("%Y-%m-%d %H:%M")
            else:
                a['time_ago'] = ""
                a['formatted_date'] = ""
        
        return json.dumps({
            "type": "success",
            "data": {
                "activities": serialize_dates(activities[:15])  # Return max 15 activities
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Payout Activity Logs Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error: {str(e)}"
        })


def _compute_live_week_earnings(rider_id, week_start, week_end):
    """
    Compute a fully-detailed payout breakdown purely from live DB data for a given week.
    Returns a dict ready to embed as `payment_breakdown` in both weekly APIs.
    """
    from frappe.utils import flt as _flt

    # ── Pay Settings (values + flags in one query) ────────────────────────────
    # Use week_start_date to find the exact week's record; fall back to is_active=1.
    # frappe.db.get_value with dict filters silently fails for ALTER TABLE columns,
    # so always use raw SQL here.
    try:
        _ps_rows = frappe.db.sql(
            "SELECT fixed_weekly_pay, base_pay_per_km, return_pay_per_km, "
            "fixed_pay_active, base_pay_forward_active, base_pay_return_active "
            "FROM `tabRider Pay Settings` WHERE week_start_date=%s LIMIT 1",
            (week_start,), as_dict=True
        )
        if not _ps_rows:
            _ps_rows = frappe.db.sql(
                "SELECT fixed_weekly_pay, base_pay_per_km, return_pay_per_km, "
                "fixed_pay_active, base_pay_forward_active, base_pay_return_active "
                "FROM `tabRider Pay Settings` WHERE is_active=1 LIMIT 1",
                as_dict=True
            )
        ps = _ps_rows[0] if _ps_rows else {}
    except Exception:
        ps = {}
    fixed_weekly_pay  = _flt(ps.get("fixed_weekly_pay", 2500), 2)
    base_pay_per_km   = _flt(ps.get("base_pay_per_km", 4), 2)
    return_pay_per_km = _flt(ps.get("return_pay_per_km", 2), 2)
    _fixed_pay_active = int(ps["fixed_pay_active"]) if ps.get("fixed_pay_active") is not None else 1
    _base_fwd_active  = int(ps["base_pay_forward_active"]) if ps.get("base_pay_forward_active") is not None else 1
    _base_ret_active  = int(ps["base_pay_return_active"]) if ps.get("base_pay_return_active") is not None else 1
    if not _fixed_pay_active:
        fixed_weekly_pay = 0.0

    # ── Festival Rate Map ─────────────────────────────────────────────────────
    from sindhiapp.rider.incentive_api import get_festival_date_rates_map
    festival_rate_map = get_festival_date_rates_map()

    # ── Distance Earnings (per-day to apply festival rate overrides) ──────────
    daily_dist_rows = frappe.db.sql("""
        SELECT
            DATE(COALESCE(completed_at, created_at)) AS delivery_date,
            COUNT(*) AS day_deliveries,
            COALESCE(SUM(actual_forward_distance), 0) AS fwd_km,
            COALESCE(SUM(COALESCE(actual_backward_distance, 0)), 0) AS bwd_km,
            COALESCE(SUM(CASE WHEN actual_forward_time > 0 THEN actual_forward_time ELSE 0 END), 0) AS fwd_min
        FROM `tabDelivery_History`
        WHERE rider_id = %(rider_id)s
          AND status = 'Delivered'
          AND DATE(COALESCE(completed_at, created_at)) BETWEEN %(ws)s AND %(we)s
        GROUP BY DATE(COALESCE(completed_at, created_at))
    """, {"rider_id": rider_id, "ws": week_start, "we": week_end}, as_dict=True)

    total_deliveries = 0
    total_km         = 0.0
    total_backward_km = 0.0
    total_fwd_min    = 0.0
    forward_earning  = 0.0
    backward_earning = 0.0

    for day in daily_dist_rows:
        date_key = str(day["delivery_date"])
        festival_rates = festival_rate_map.get(date_key, {})
        eff_fwd_rate = festival_rates.get('base_pay_forward') or base_pay_per_km
        eff_ret_rate = festival_rates.get('base_pay_return') or return_pay_per_km

        day_fwd_km = _flt(day["fwd_km"], 2)
        day_bwd_km = _flt(day["bwd_km"], 2)

        total_deliveries  += int(day["day_deliveries"])
        total_km          += day_fwd_km
        total_backward_km += day_bwd_km
        total_fwd_min     += _flt(day["fwd_min"], 2)
        if _base_fwd_active:
            forward_earning   += round(day_fwd_km * eff_fwd_rate, 2)
        if _base_ret_active:
            backward_earning  += round(day_bwd_km * eff_ret_rate, 2)

    total_km          = _flt(total_km, 2)
    total_backward_km = _flt(total_backward_km, 2)
    total_fwd_min     = _flt(total_fwd_min, 2)
    forward_earning   = round(forward_earning, 2)
    backward_earning  = round(backward_earning, 2)
    distance_earning  = round(forward_earning + backward_earning, 2)

    ride_h   = int(total_fwd_min // 60)
    ride_m   = int(total_fwd_min % 60)
    ride_str = f"{ride_h}h {ride_m}min"

    # ── On-Time Bonus ──────────────────────────────────────────────────────────
    ontime_cfg = frappe.db.get_value(
        "Rider Ontime Bonus Settings", {"is_active": 1, "is_enabled": 1},
        ["bonus_per_delivery", "time_limit_minutes", "max_distance_km"], as_dict=True
    ) or {}
    bonus_per_del  = _flt(ontime_cfg.get("bonus_per_delivery", 0), 2)
    time_limit_min = _flt(ontime_cfg.get("time_limit_minutes", 30), 2)
    max_dist_km    = _flt(ontime_cfg.get("max_distance_km", 10), 2)

    ontime_count_row = frappe.db.sql("""
        SELECT COUNT(*) AS qualifying
        FROM `tabDelivery_History`
        WHERE rider_id = %(rider_id)s
          AND status = 'Delivered'
          AND DATE(COALESCE(completed_at, created_at)) BETWEEN %(ws)s AND %(we)s
          AND actual_forward_time > 0
          AND actual_forward_time <= %(tl)s
          AND IFNULL(actual_forward_distance, 0) <= %(md)s
    """, {"rider_id": rider_id, "ws": week_start, "we": week_end,
          "tl": time_limit_min, "md": max_dist_km}, as_dict=True)
    qualifying_rides = int(ontime_count_row[0]["qualifying"] if ontime_count_row else 0)
    ontime_bonus     = round(qualifying_rides * bonus_per_del, 2)

    # ── Weekly Milestone (Delivery Incentive Progress) ─────────────────────────
    milestone_data = {"milestones": [], "achieved_count": 0, "total_incentive": 0.0}
    try:
        milestone_rows = frappe.db.sql("""
            SELECT name, delivery_count, incentive_amount
            FROM `tabRider Weekly Milestone`
            WHERE IFNULL(delivery_count, 0) > 0
              AND is_active = 1
            ORDER BY delivery_count ASC
        """, as_dict=True)

        achieved_count     = 0
        total_incentive    = 0.0
        milestones_list    = []
        for m in milestone_rows:
            dc  = int(m.get("delivery_count") or 0)
            amt = _flt(m.get("incentive_amount"), 2)
            achieved = total_deliveries >= dc
            if achieved:
                achieved_count  += 1
                total_incentive += amt
            milestones_list.append({
                "delivery_count":   dc,
                "incentive_amount": amt,
                "is_achieved":      achieved,
                "progress_label":   f"{min(total_deliveries, dc)}/{dc}"
            })
        milestone_data = {
            "delivery_count":   total_deliveries,
            "milestones":       milestones_list,
            "achieved_count":   achieved_count,
            "total_incentive":  round(total_incentive, 2)
        }
    except Exception:
        pass
    weekly_incentive = milestone_data["total_incentive"]

    # ── Shift Bonus ───────────────────────────────────────────────────────────
    shift_bonus             = 0.0
    shift_details           = []
    shift_total_hours       = 0.0
    shift_total_deliveries  = 0
    try:
        # Check global shift section toggle from tabSingles
        _sf = frappe.db.sql(
            "SELECT value FROM `tabSingles` WHERE doctype='Rider Incentive Settings' AND field='shift_bonus_is_enabled'"
        )
        _shift_section_on = int(_sf[0][0]) if (_sf and _sf[0][0] is not None) else 1
        if _shift_section_on:
            active_shifts = frappe.db.sql("""
                SELECT shift_name, start_time, end_time, bonus_per_hour
                FROM `tabRider Shift Bonus`
                WHERE is_active = 1
                ORDER BY start_time ASC
            """, as_dict=True)

            for sh in active_shifts:
                st = str(sh["start_time"])[:5] if sh["start_time"] else "00:00"
                et = str(sh["end_time"])[:5]   if sh["end_time"]   else "00:00"
                # Handle timedelta from DB
                def _fmt_time(t):
                    if hasattr(t, "total_seconds"):
                        secs  = int(t.total_seconds())
                        return f"{secs // 3600:02d}:{(secs % 3600) // 60:02d}"
                    return str(t)[:5]
                st = _fmt_time(sh["start_time"])
                et = _fmt_time(sh["end_time"])
                bph = _flt(sh["bonus_per_hour"], 2)

                # Count deliveries completed within this shift window for the week
                sh_del = frappe.db.sql("""
                    SELECT COUNT(*) AS cnt,
                           COALESCE(SUM(actual_forward_time), 0) AS mins
                    FROM `tabDelivery_History`
                    WHERE rider_id = %(rid)s
                      AND status = 'Delivered'
                      AND DATE(COALESCE(completed_at, created_at)) BETWEEN %(ws)s AND %(we)s
                      AND actual_forward_time > 0
                      AND TIME(COALESCE(completed_at, created_at)) BETWEEN %(st)s AND %(et)s
                """, {"rid": rider_id, "ws": week_start, "we": week_end,
                      "st": st + ":00", "et": et + ":00"}, as_dict=True)

                sh_cnt   = int(sh_del[0]["cnt"]  if sh_del else 0)
                sh_mins  = _flt(sh_del[0]["mins"] if sh_del else 0, 2)
                sh_hours = round(sh_mins / 60, 3)
                sh_earn  = round(sh_hours * bph, 2)
                shift_total_hours      = round(shift_total_hours + sh_hours, 3)
                shift_bonus            += sh_earn
                shift_total_deliveries += sh_cnt
                shift_details.append({
                    "shift_name":           sh["shift_name"],
                    "start_time":           st,
                    "end_time":             et,
                    "bonus_per_hour":       bph,
                    "qualified_deliveries": sh_cnt,
                    "shift_hours":          sh_hours,
                    "bonus_earned":         sh_earn
                })
            shift_bonus = round(shift_bonus, 2)
    except Exception:
        pass

    # ── Customer Rating Bonus ─────────────────────────────────────────────────
    rating_bonus    = 0.0
    average_rating  = 0.0
    total_reviews   = 0
    rating_cfg      = {}
    try:
        # Use raw SQL to also fetch is_enabled (added via ALTER TABLE)
        _rt_row = frappe.db.sql(
            "SELECT minimum_rating, bonus_formula, bonus_multiplier, is_enabled "
            "FROM `tabRider Rating Bonus Settings` WHERE is_active=1 LIMIT 1",
            as_dict=True
        )
        _rt = _rt_row[0] if _rt_row else {}
        _rating_section_on = int(_rt.get("is_enabled", 1) or 1)
        rating_cfg = {
            "minimum_rating":   _flt(_rt.get("minimum_rating", 4.0), 1),
            "bonus_formula":    _rt.get("bonus_formula", "Overall Rating × Number of Reviews"),
            "bonus_multiplier": _flt(_rt.get("bonus_multiplier", 10.0), 2)
        } if _rt else {"minimum_rating": 4.0,
                       "bonus_formula": "Overall Rating × Number of Reviews",
                       "bonus_multiplier": 10.0}

        if _rating_section_on:
            # Get rating from latest payout record or Rider doctype
            rider_rating_row = frappe.db.sql("""
                SELECT average_rating, total_reviews
                FROM `tabRider Payout`
                WHERE rider_id = %(rid)s AND average_rating > 0
                ORDER BY creation DESC LIMIT 1
            """, {"rid": rider_id}, as_dict=True)

            if rider_rating_row:
                average_rating = _flt(rider_rating_row[0]["average_rating"], 1)
                total_reviews  = int(rider_rating_row[0]["total_reviews"] or 0)
            else:
                # Fallback: try Rider doctype
                try:
                    r_rating = frappe.db.get_value("Rider", rider_id, "average_rating")
                    average_rating = _flt(r_rating, 1) if r_rating else 0.0
                except Exception:
                    average_rating = 0.0

            min_rating  = _flt(rating_cfg.get("minimum_rating", 4.0), 1)
            multiplier  = _flt(rating_cfg.get("bonus_multiplier", 10.0), 2)
            formula     = rating_cfg.get("bonus_formula", "Overall Rating × Number of Reviews")

            if average_rating >= min_rating:
                if formula == "Overall Rating × Number of Reviews":
                    rating_bonus = round(average_rating * total_reviews * multiplier / 100, 2) if total_reviews else 0.0
                elif formula == "Fixed Amount per Review":
                    rating_bonus = round(total_reviews * multiplier, 2)
                elif formula == "Percentage of Delivery Pay":
                    rating_bonus = round(distance_earning * (multiplier / 100), 2)
            rating_bonus = round(rating_bonus, 2)
    except Exception:
        pass

    # ── Referral Incentive ────────────────────────────────────────────────────
    referral_incentive = 0.0
    try:
        ref_row = frappe.db.sql("""
            SELECT COALESCE(SUM(referral_incentive), 0) AS total
            FROM `tabRider Payout`
            WHERE rider_id = %(rid)s
              AND week_start_date >= %(ws)s AND week_end_date <= %(we)s
        """, {"rid": rider_id, "ws": week_start, "we": week_end}, as_dict=True)
        referral_incentive = round(_flt(ref_row[0]["total"] if ref_row else 0, 2), 2)
    except Exception:
        pass

    # ── Deductions (from payout record if exists, else zero) ──────────────────
    deductions = {
        "store_manager_deduction": 0.0,
        "leave_deduction":         0.0,
        "cash_mismatch_deduction": 0.0,
        "other_deduction":         0.0,
        "total_deductions":        0.0
    }
    # ── Cash Settlement (live from tabRider Cash Submission — source of truth) ─
    cash_settlement = 0.0
    try:
        _cs_row = frappe.db.sql("""
            SELECT COALESCE(SUM(amount_submitted), 0) AS total
            FROM `tabRider Cash Submission`
            WHERE rider_id = %(rid)s
              AND submission_date BETWEEN %(ws)s AND %(we)s
        """, {"rid": rider_id, "ws": week_start, "we": week_end}, as_dict=True)
        cash_settlement = round(float(_cs_row[0]["total"] if _cs_row else 0), 2)
    except Exception:
        pass

    try:
        ded_row = frappe.db.sql("""
            SELECT store_manager_deduction, leave_deduction,
                   cash_mismatch_deduction, other_deduction,
                   deductions AS total_deductions
            FROM `tabRider Payout`
            WHERE rider_id = %(rid)s
              AND week_start_date >= %(ws)s AND week_end_date <= %(we)s
            ORDER BY creation DESC LIMIT 1
        """, {"rid": rider_id, "ws": week_start, "we": week_end}, as_dict=True)
        if ded_row:
            _store_ded    = round(_flt(ded_row[0].get("store_manager_deduction"), 2), 2)
            _leave_ded    = round(_flt(ded_row[0].get("leave_deduction"), 2), 2)
            _cash_mis_ded = round(_flt(ded_row[0].get("cash_mismatch_deduction"), 2), 2)
            _other_ded    = round(_flt(ded_row[0].get("other_deduction"), 2), 2)
            # Always sum individual components — the stored `deductions` field can be stale
            # (e.g. store_manager_deduction added after initial payout creation won't be
            # reflected in the stored total).
            deductions = {
                "store_manager_deduction": _store_ded,
                "leave_deduction":         _leave_ded,
                "cash_mismatch_deduction": _cash_mis_ded,
                "other_deduction":         _other_ded,
                "total_deductions":        round(_store_ded + _leave_ded + _cash_mis_ded + _other_ded, 2),
            }
    except Exception:
        pass

    # ── Totals ────────────────────────────────────────────────────────────────
    total_earnings = round(
        fixed_weekly_pay + distance_earning + ontime_bonus +
        weekly_incentive + shift_bonus + rating_bonus + referral_incentive, 2
    )
    net_payout = round(total_earnings - deductions["total_deductions"], 2)

    return {
        "total_deliveries":    total_deliveries,
        "total_distance_km":   total_km,
        "total_ride_time":     ride_str,
        "payment_breakdown": {
            "fixed_amount": fixed_weekly_pay,
            "distance_earnings": {
                "total_km":           total_km,
                "total_backward_km":  total_backward_km,
                "rate_per_km":        base_pay_per_km,
                "return_rate_per_km": return_pay_per_km,
                "forward_earning":    forward_earning,
                "backward_earning":   backward_earning,
                "earning":            distance_earning
            },
            "ontime_bonus": {
                "qualifying_rides":   qualifying_rides,
                "bonus_per_delivery": bonus_per_del,
                "time_limit_minutes": time_limit_min,
                "max_distance_km":    max_dist_km,
                "total_bonus":        ontime_bonus
            },
            "delivery_incentive_progress": milestone_data,
            "shift_bonus": {
                "shifts":                     shift_details,
                "shift_hours":                shift_total_hours,
                "shift_qualified_deliveries": shift_total_deliveries,
                "total_bonus":                shift_bonus
            },
            "rating_bonus": {
                "average_rating":  average_rating,
                "total_reviews":   total_reviews,
                "minimum_rating":  _flt(rating_cfg.get("minimum_rating", 4.0), 1),
                "bonus_formula":   rating_cfg.get("bonus_formula", ""),
                "bonus_multiplier": _flt(rating_cfg.get("bonus_multiplier", 10.0), 2),
                "total_bonus":     rating_bonus
            },
            "referral_incentive": referral_incentive,
            "cash_settlement":    cash_settlement,
            "deductions":         deductions,
            "total_earnings":     total_earnings,
            "net_payout":         net_payout
        }
    }


@frappe.whitelist(allow_guest=True)
def get_rider_payouts_by_week(rider_id, week_number, year=None):
    """
    Get rider payouts for a specific week number
    Uses payout_week_calculator to properly map week numbers
    
    API Path: GET /api/method/sindhiapp.rider.payout_api.get_rider_payouts_by_week
    
    Parameters:
    - rider_id: Rider ID (required)
    - week_number: Week number (e.g., 16, 17, 18) (required)
    - year: Year (optional, defaults to current year)
    
    Example:
    /api/method/sindhiapp.rider.payout_api.get_rider_payouts_by_week?rider_id=RIDER-001&week_number=17&year=2026
    """
    try:
        from sindhiapp.sindhiapp.utils.payout_week_calculator import get_week_boundaries
        from sindhiapp.sindhiapp.doctype.payout_schedule_settings.payout_schedule_settings import get_payout_schedule_settings

        if not rider_id:
            return json.dumps({"type": "error", "message": "rider_id is required"})
        if not week_number:
            return json.dumps({"type": "error", "message": "week_number is required"})

        if not year:
            year = datetime.now().year

        year        = int(year)
        week_number = int(week_number)

        schedule_response = get_payout_schedule_settings()
        schedule_settings = schedule_response.get("data") if schedule_response.get("success") else None

        week_boundaries = get_week_boundaries(week_number, year, schedule_settings)
        week_start = week_boundaries["week_start_date"]
        week_end   = week_boundaries["week_end_date"]

        # Format week label e.g. "Week 17 (27 Apr - 1 May)"
        try:
            ws_fmt = datetime.strptime(week_start, "%Y-%m-%d").strftime("%-d %b")
            we_fmt = datetime.strptime(week_end,   "%Y-%m-%d").strftime("%-d %b")
            week_label = f"Week {week_number} ({ws_fmt} - {we_fmt})"
        except Exception:
            week_label = f"Week {week_number} ({week_start} - {week_end})"

        # Stored payout records for this week
        payouts = frappe.db.sql("""
            SELECT
                name, rider_id, rider_name, city, period, month, week_number,
                week_start_date, week_end_date, status, payment_method,
                fixed_amount, distance_km, distance_earning,
                weekly_incentive, referral_incentive,
                ontime_bonus, shift_bonus, rating_bonus, average_rating, total_reviews,
                shift_hours, cash_settlement,
                store_manager_deduction, leave_deduction, cash_mismatch_deduction, other_deduction,
                base_pay, incentives, bonuses, deductions, net_payout,
                total_orders, total_distance_km,
                scheduled_date, processed_date, creation
            FROM `tabRider Payout`
            WHERE rider_id = %(rider_id)s
              AND week_start_date >= %(week_start)s
              AND week_end_date <= %(week_end)s
            ORDER BY creation DESC
        """, {"rider_id": rider_id, "week_start": week_start, "week_end": week_end}, as_dict=True)

        # Always compute live breakdown for the week
        live = _compute_live_week_earnings(rider_id, week_start, week_end)

        # Only override live breakdown with stored payout values when the payout is
        # finalised (non-Draft). Draft payouts may contain stale data from before
        # rate-card flags were changed, so always show the live computed breakdown
        # for Draft/missing payouts — same logic as get_rider_current_week_payout.
        if payouts and payouts[0].get("status") not in (None, "Draft"):
            p = payouts[0]
            from frappe.utils import flt as _flt
            stored_fixed    = _flt(p.get("fixed_amount"), 2)
            stored_dist_km  = _flt(p.get("total_distance_km") or p.get("distance_km"), 2)
            stored_dist_earn = _flt(p.get("distance_earning"), 2)
            stored_ontime   = _flt(p.get("ontime_bonus"), 2)
            stored_weekly   = _flt(p.get("weekly_incentive"), 2)
            stored_shift    = _flt(p.get("shift_bonus"), 2)
            stored_rating   = _flt(p.get("rating_bonus"), 2)
            stored_referral = _flt(p.get("referral_incentive"), 2)
            stored_cash     = _flt(p.get("cash_settlement"), 2)
            stored_ded      = _flt(p.get("deductions"), 2)
            stored_net      = _flt(p.get("net_payout"), 2)
            stored_total    = round(
                stored_fixed + stored_dist_earn + stored_ontime +
                stored_weekly + stored_shift + stored_rating + stored_referral, 2
            )

            # Merge stored values into breakdown (keep live detail sub-objects, override amounts)
            bd = live["payment_breakdown"]
            bd["fixed_amount"] = stored_fixed
            bd["distance_earnings"]["total_km"] = stored_dist_km
            bd["distance_earnings"]["earning"]  = stored_dist_earn
            bd["ontime_bonus"]["total_bonus"]   = stored_ontime
            bd["delivery_incentive_progress"]["total_incentive"] = stored_weekly
            bd["shift_bonus"]["total_bonus"]    = stored_shift
            bd["rating_bonus"]["total_bonus"]   = stored_rating
            bd["rating_bonus"]["average_rating"] = float(p.get("average_rating") or 0)
            bd["rating_bonus"]["total_reviews"]  = int(p.get("total_reviews") or 0)
            bd["referral_incentive"]             = stored_referral
            bd["cash_settlement"]                = stored_cash
            bd["deductions"]["total_deductions"] = stored_ded
            bd["deductions"]["store_manager_deduction"] = _flt(p.get("store_manager_deduction"), 2)
            bd["deductions"]["leave_deduction"]          = _flt(p.get("leave_deduction"), 2)
            bd["deductions"]["cash_mismatch_deduction"]  = _flt(p.get("cash_mismatch_deduction"), 2) if p.get("status") != "Completed" else _flt(p.get("pending_cash_collection"), 2)
            bd["deductions"]["other_deduction"]          = _flt(p.get("other_deduction"), 2)
            bd["total_earnings"] = stored_total
            bd["net_payout"]     = stored_net

        total_net_payout = sum(float(p.get("net_payout") or 0) for p in payouts)

        return json.dumps({
            "type": "success",
            "data": {
                "week_info": {
                    "week_number":     week_number,
                    "week_label":      week_label,
                    "week_start_date": week_start,
                    "week_end_date":   week_end,
                    "year":            year
                },
                "has_payout":        len(payouts) > 0,
                "payout":            serialize_dates(payouts[0]) if payouts else None,
                "payment_breakdown": live["payment_breakdown"],
                "total_deliveries":  live["total_deliveries"],
                "total_distance_km": live["total_distance_km"],
                "total_ride_time":   live["total_ride_time"],
                "total_net_payout":  total_net_payout,
                "payout_count":      len(payouts),
                "rate_card_checks":  _get_rate_card_checks(week_number, year)
            }
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider Payouts By Week Failed")
        return json.dumps({"type": "error", "message": f"Error: {str(e)}"})


@frappe.whitelist(allow_guest=True)
def get_rider_current_week_payout(rider_id):
    """
    Get rider payout for the current week with full detailed breakdown.
    Uses payout_week_calculator to determine current week.

    API Path: GET /api/method/sindhiapp.rider.payout_api.get_rider_current_week_payout

    Parameters:
    - rider_id: Rider ID (required)

    Example:
    /api/method/sindhiapp.rider.payout_api.get_rider_current_week_payout?rider_id=RIDER-001

    Response includes:
      current_week        – week number, dates, label
      has_payout          – whether a finalized payout record exists
      payout              – the stored Rider Payout doc (if any)
      payment_breakdown   – full itemized breakdown matching the app UI:
          fixed_amount
          distance_earnings   { total_km, rate_per_km, earning }
          ontime_bonus        { qualifying_rides, bonus_per_delivery, time_limit_minutes, max_distance_km, total_bonus }
          delivery_incentive_progress { delivery_count, milestones[], achieved_count, total_incentive }
          shift_bonus         { shifts[], shift_hours, total_bonus }
          rating_bonus        { average_rating, total_reviews, minimum_rating, bonus_formula, bonus_multiplier, total_bonus }
          referral_incentive
          cash_settlement
          deductions          { store_manager_deduction, leave_deduction, cash_mismatch_deduction, other_deduction, total_deductions }
          total_earnings
          net_payout
      total_deliveries
      total_distance_km
      total_ride_time
    """
    try:
        from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week

        if not rider_id:
            return json.dumps({"type": "error", "message": "rider_id is required"})

        current_week = get_current_payout_week()
        week_number  = current_week["week_number"]
        year         = current_week["year"]
        week_start   = current_week["week_start_date"]
        week_end     = current_week["week_end_date"]

        # Format week label e.g. "Week 17 (27 Apr - 1 May)"
        try:
            ws_fmt = datetime.strptime(week_start, "%Y-%m-%d").strftime("%-d %b")
            we_fmt = datetime.strptime(week_end,   "%Y-%m-%d").strftime("%-d %b")
            week_label = f"Week {week_number} ({ws_fmt} - {we_fmt})"
        except Exception:
            week_label = f"Week {week_number} ({week_start} - {week_end})"

        # Stored payout for this week
        payouts = frappe.db.sql("""
            SELECT
                name, rider_id, rider_name, city, period, month, week_number,
                week_start_date, week_end_date, status, payment_method,
                fixed_amount, distance_km, distance_earning,
                weekly_incentive, referral_incentive,
                ontime_bonus, shift_bonus, rating_bonus, average_rating, total_reviews,
                shift_hours, cash_settlement,
                store_manager_deduction, leave_deduction, cash_mismatch_deduction, other_deduction,
                base_pay, incentives, bonuses, deductions, net_payout,
                total_orders, total_distance_km,
                scheduled_date, processed_date, creation
            FROM `tabRider Payout`
            WHERE rider_id = %(rider_id)s
              AND week_start_date >= %(week_start)s
              AND week_end_date <= %(week_end)s
            ORDER BY creation DESC
            LIMIT 1
        """, {"rider_id": rider_id, "week_start": week_start, "week_end": week_end}, as_dict=True)

        payout = serialize_dates(payouts[0]) if payouts else None

        # Reshape payout.deductions from a plain float into a structured dict
        # so the API returns all deduction fields (including deduction_reason) grouped together.
        if payout:
            payout["deductions"] = {
                "cash_settlement":         float(payout.get("cash_settlement") or 0),
                "store_manager_deduction": float(payout.get("store_manager_deduction") or 0),
                "leave_deduction":         float(payout.get("leave_deduction") or 0),
                "cash_mismatch_deduction": float(payout.get("cash_mismatch_deduction") or 0),
                "other_deduction":         float(payout.get("other_deduction") or 0),
                "deduction_reason":        payout.get("deduction_reason") or "",
                "total_deductions":        float(payout.get("deductions") or 0),
            }

        # If no payout has been generated yet (admin hasn't clicked "Generate Payouts"),
        # return null/empty values instead of live computed data
        if not payout:
            current_week_out = dict(current_week)
            current_week_out["week_label"] = week_label
            
            return json.dumps({
                "type": "success",
                "data": {
                    "current_week":      serialize_dates(current_week_out),
                    "has_payout":        False,
                    "status":            None,
                    "payout":            None,
                    "payment_breakdown": {
                        "fixed_amount": 0.0,
                        "distance_earnings": {
                            "total_km": 0.0,
                            "total_backward_km": 0.0,
                            "rate_per_km": 0.0,
                            "return_rate_per_km": 0.0,
                            "forward_earning": 0.0,
                            "backward_earning": 0.0,
                            "earning": 0.0
                        },
                        "ontime_bonus": {
                            "qualifying_rides": 0,
                            "bonus_per_delivery": 0.0,
                            "time_limit_minutes": 0.0,
                            "max_distance_km": 0.0,
                            "total_bonus": 0.0
                        },
                        "delivery_incentive_progress": {
                            "delivery_count": 0,
                            "milestones": [],
                            "achieved_count": 0,
                            "total_incentive": 0.0
                        },
                        "shift_bonus": {
                            "shifts": [],
                            "shift_hours": 0.0,
                            "shift_qualified_deliveries": 0,
                            "total_bonus": 0.0
                        },
                        "rating_bonus": {
                            "average_rating": 0.0,
                            "total_reviews": 0,
                            "minimum_rating": 0.0,
                            "bonus_formula": "",
                            "bonus_multiplier": 0.0,
                            "total_bonus": 0.0
                        },
                        "referral_incentive": 0.0,
                        "cash_settlement": 0.0,
                        "total_earnings": 0.0,
                        "net_payout": 0.0
                    },
                    "total_deliveries":  0,
                    "total_distance_km": 0.0,
                    "total_ride_time":   "0h 0min",
                    "rate_card_checks":  _get_rate_card_checks(week_number, year)
                }
            })

        # Payout exists - compute live detailed breakdown
        live = _compute_live_week_earnings(rider_id, week_start, week_end)

        # Patch the raw payout dict's cash_settlement with the live value so the
        # "payout" key in the response is consistent with payment_breakdown.
        _live_cs = live["payment_breakdown"]["cash_settlement"]
        if payout and _live_cs > 0:
            payout["cash_settlement"] = _live_cs

        # If a finalised (non-Draft) payout exists, override live totals with
        # stored authoritative values.  Draft payouts may have stale/zero data
        # so always show the live computed breakdown for Draft status.
        if payout and payout.get("status") not in (None, "Draft"):
            from frappe.utils import flt as _flt
            bd = live["payment_breakdown"]
            bd["fixed_amount"]                              = _flt(payout.get("fixed_amount"), 2)
            bd["distance_earnings"]["total_km"]             = _flt(payout.get("total_distance_km") or payout.get("distance_km"), 2)
            bd["distance_earnings"]["earning"]              = _flt(payout.get("distance_earning"), 2)
            bd["ontime_bonus"]["total_bonus"]               = _flt(payout.get("ontime_bonus"), 2)
            bd["delivery_incentive_progress"]["total_incentive"] = _flt(payout.get("weekly_incentive"), 2)
            bd["shift_bonus"]["total_bonus"]                = _flt(payout.get("shift_bonus"), 2)
            bd["rating_bonus"]["total_bonus"]               = _flt(payout.get("rating_bonus"), 2)
            bd["rating_bonus"]["average_rating"]            = float(payout.get("average_rating") or 0)
            bd["rating_bonus"]["total_reviews"]             = int(payout.get("total_reviews") or 0)
            bd["referral_incentive"]                        = _flt(payout.get("referral_incentive"), 2)
            # cash_settlement: use live value from _compute_live_week_earnings (queried from
            # tabRider Cash Submission), falling back to the stored payout value only if live = 0.
            _stored_cs = _flt(payout.get("cash_settlement"), 2)
            bd["cash_settlement"] = bd["cash_settlement"] if bd["cash_settlement"] > 0 else _stored_cs
            bd["total_earnings"] = round(
                bd["fixed_amount"] + bd["distance_earnings"]["earning"] +
                bd["ontime_bonus"]["total_bonus"] + bd["delivery_incentive_progress"]["total_incentive"] +
                bd["shift_bonus"]["total_bonus"] + bd["rating_bonus"]["total_bonus"] +
                bd["referral_incentive"], 2
            )
            bd["net_payout"] = _flt(payout.get("net_payout"), 2)

        # Remove deductions from payment_breakdown — payout.deductions already carries
        # the authoritative data; keeping both caused confusion with differing values.
        live["payment_breakdown"].pop("deductions", None)

        current_week_out = dict(current_week)
        current_week_out["week_label"] = week_label

        return json.dumps({
            "type": "success",
            "data": {
                "current_week":      serialize_dates(current_week_out),
                "has_payout":        bool(payout),
                "status":            payout.get("status") if payout else None,
                "payout":            payout,
                "payment_breakdown": live["payment_breakdown"],
                "total_deliveries":  live["total_deliveries"],
                "total_distance_km": live["total_distance_km"],
                "total_ride_time":   live["total_ride_time"],
                "rate_card_checks":  _get_rate_card_checks(week_number, year)
            }
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider Current Week Payout Failed")
        return json.dumps({"type": "error", "message": f"Error: {str(e)}"})