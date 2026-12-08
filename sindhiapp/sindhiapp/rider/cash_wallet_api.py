"""
Rider Cash Wallet Management APIs
Handles cash wallet listing, submissions, and verification

APIs:
1. Get all cash wallets with filters
2. Get cash wallet details
3. Submit cash
4. Verify submission
5. Get submission history
6. Export cash wallets to CSV
"""

import frappe
import json
from datetime import datetime, timedelta, date


def serialize_dates(obj):
    """Convert date/datetime/timedelta objects to strings for JSON serialization"""
    if isinstance(obj, dict):
        return {k: serialize_dates(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [serialize_dates(item) for item in obj]
    elif isinstance(obj, datetime):
        return obj.strftime("%Y-%m-%d %H:%M:%S")
    elif isinstance(obj, date):
        return obj.strftime("%Y-%m-%d")
    elif isinstance(obj, timedelta):
        # MariaDB returns TIME columns as timedelta — convert to HH:MM:SS string
        total_seconds = int(obj.total_seconds())
        hours, remainder = divmod(abs(total_seconds), 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    else:
        return obj


@frappe.whitelist(allow_guest=True)
def get_payout_weeks_for_cash_wallet(count=20):
    """
    Returns current week number and a list of recent payout weeks for the
    Cash Wallet page week-filter dropdown.
    Reuses the same Payout Schedule Settings logic as everywhere else.
    """
    try:
        from sindhiapp.sindhiapp.utils.payout_week_calculator import (
            get_payout_week_for_datetime,
            _load_schedule_settings,
        )
        from datetime import datetime as _dt, timedelta as _td

        now = _dt.now()
        try:
            schedule_settings = _load_schedule_settings()
        except Exception:
            schedule_settings = None

        seen_keys = set()
        weeks = []

        for i in range(int(count)):
            probe = now - _td(weeks=i)
            winfo = get_payout_week_for_datetime(probe, schedule_settings)
            key = f"{winfo['year']}-W{winfo['week_number']:02d}"
            if key in seen_keys:
                continue
            seen_keys.add(key)

            start = winfo["week_start_date"]
            end   = winfo["week_end_date"]
            wno   = winfo["week_number"]
            yr    = winfo["year"]

            try:
                start_fmt = _dt.strptime(start, "%Y-%m-%d").strftime("%-d %b")
                end_fmt   = _dt.strptime(end,   "%Y-%m-%d").strftime("%-d %b")
            except Exception:
                start_fmt = start
                end_fmt   = end

            label = (
                f"Week {wno} ({yr}) — Current ({start_fmt} to {end_fmt})"
                if i == 0 else
                f"Week {wno} ({yr}) — {start_fmt} to {end_fmt}"
            )

            weeks.append({
                "week_no":         wno,
                "year":            yr,
                "week_start_date": start,
                "week_end_date":   end,
                "label":           label,
                "key":             key,
            })

        current = weeks[0] if weeks else {}
        # complete_week_end = end date to target when "Complete Week" is pressed.
        # During a normal week this equals current_week_end.  During the gap
        # period (today > last week's end), we still want the button to complete
        # the LAST ENDED week's payouts, not the upcoming week.
        complete_week_end = current.get("week_end_date")

        # Gap detection: if today is after the current week's end date we are in
        # the gap period between weeks (e.g. Thursday when the week ends Wednesday).
        # Advance "current" to the upcoming payout week so the Payout page header
        # and default filter show the correct week instead of the just-finished one.
        if current:
            today_date = now.date()
            curr_end_date = _dt.strptime(current['week_end_date'], "%Y-%m-%d").date()
            if today_date > curr_end_date:
                # Capture the just-ended week's end date BEFORE we replace current.
                # The "Complete Week" button must target this week, not the upcoming one.
                complete_week_end = current['week_end_date']

                # Probe the next week: current week_start + 7 days always lands
                # inside the following payout week regardless of week length.
                curr_start_date = _dt.strptime(current['week_start_date'], "%Y-%m-%d").date()
                next_probe = _dt.combine(curr_start_date + _td(days=7), _dt.min.time())
                nwinfo = get_payout_week_for_datetime(next_probe, schedule_settings)
                nwno  = nwinfo['week_number']
                nyr   = nwinfo['year']
                nstart = nwinfo['week_start_date']
                nend   = nwinfo['week_end_date']
                nkey  = f"{nyr}-W{nwno:02d}"

                try:
                    ns_fmt = _dt.strptime(nstart, "%Y-%m-%d").strftime("%-d %b")
                    ne_fmt = _dt.strptime(nend,   "%Y-%m-%d").strftime("%-d %b")
                except Exception:
                    ns_fmt = nstart
                    ne_fmt = nend

                # Relabel the previously "Current" week to a plain date-range label
                try:
                    os_fmt = _dt.strptime(current['week_start_date'], "%Y-%m-%d").strftime("%-d %b")
                    oe_fmt = _dt.strptime(current['week_end_date'],   "%Y-%m-%d").strftime("%-d %b")
                except Exception:
                    os_fmt = current['week_start_date']
                    oe_fmt = current['week_end_date']
                weeks[0]['label'] = (
                    f"Week {current['week_no']} ({current['year']}) — {os_fmt} to {oe_fmt}"
                )

                # Prepend the upcoming week as the new current (deduplicate if present)
                if nkey not in {w['key'] for w in weeks}:
                    weeks.insert(0, {
                        "week_no":         nwno,
                        "year":            nyr,
                        "week_start_date": nstart,
                        "week_end_date":   nend,
                        "label":           f"Week {nwno} ({nyr}) — Current ({ns_fmt} to {ne_fmt})",
                        "key":             nkey,
                    })

                current = weeks[0]

        return {
            "success":            True,
            "current_week_no":    current.get("week_no"),
            "current_year":       current.get("year"),
            "current_week_start": current.get("week_start_date"),
            "current_week_end":   current.get("week_end_date"),
            "complete_week_end":  complete_week_end,
            "weeks":              weeks,
        }

    except Exception as e:
        frappe.log_error(str(e), "get_payout_weeks_for_cash_wallet")
        return {"success": False, "message": str(e), "weeks": []}


@frappe.whitelist(allow_guest=True)
def get_cash_wallets(
    page=1, 
    page_size=20, 
    search=None, 
    status=None, 
    city=None,
    week_no=None,
    year=None,
    week_start=None,
    week_end=None,
    sort_field="creation",
    sort_order="desc"
):
    """
    Get all cash wallets with pagination and filters
    
    API Path: GET /api/method/sindhiapp.rider.cash_wallet_api.get_cash_wallets
    
    Parameters:
    - page: Page number (default 1)
    - page_size: Records per page (default 20)
    - search: Search by rider name or ID
    - status: Filter by status
    - city: Filter by city
    - week_no: Payout week number filter
    - year: Year for week filter
    - week_start: (optional) Week start date 'YYYY-MM-DD' — skips probe loop when provided
    - week_end: (optional) Week end date 'YYYY-MM-DD' — skips probe loop when provided
    - sort_field: Field to sort by
    - sort_order: asc or desc
    """
    try:
        # Check if table exists
        table_exists = frappe.db.sql("SHOW TABLES LIKE 'tabRider Cash Wallet'", as_list=True)
        if not table_exists:
            return json.dumps({
                "type": "success",
                "data": {
                    "wallets": [],
                    "pagination": {
                        "page": 1,
                        "page_size": 20,
                        "total": 0,
                        "total_pages": 0
                    },
                    "filters": {
                        "cities": [],
                        "statuses": ["Submitted", "Partially Submitted", "Settled", "Verified", "Pending"]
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
                (w.rider_id LIKE %s OR w.rider_name LIKE %s)
            """)
            search_term = f"%{search}%"
            filter_values.extend([search_term, search_term])
        
        if status:
            filters.append("w.status = %s")
            filter_values.append(status)
        
        if city:
            filters.append("w.city = %s")
            filter_values.append(city)

        if week_no is not None and str(week_no).strip() != "":
            filters.append("w.week_no = %s")
            filter_values.append(int(week_no))

        # Apply year filter only when week_no is also filtered.
        # Include records with year = 0 / NULL (pre-migration records that
        # haven't had year populated yet) so they still appear correctly.
        if (year is not None and str(year).strip() != "" and int(year) > 0
                and week_no is not None and str(week_no).strip() != ""):
            filters.append("(w.year = %s OR w.year = 0 OR w.year IS NULL)")
            filter_values.append(int(year))

        where_clause = " AND ".join(filters) if filters else "1=1"
        
        # Validate sort field
        allowed_sort_fields = [
            "name", "rider_id", "rider_name", "city", "cod_collected", 
            "submitted", "pending", "today_collection", "this_week_collection",
            "total_orders", "cod_orders", "status", "last_submission_date", 
            "total_submissions", "creation"
        ]
        if sort_field not in allowed_sort_fields:
            sort_field = "creation"
        
        sort_order = "DESC" if sort_order.lower() == "desc" else "ASC"

        # ── Derive live period label when week_no filter is active ────────────
        # The wallet's stored `submitted` may be stale (pre-migration records
        # have cumulative totals across all weeks).  When we know which payout
        # week is being viewed we can compute the correct submitted/pending
        # directly from tabRider Cash Submission for that period.
        live_period     = None
        live_week_start = None
        live_week_end   = None
        if week_no is not None and str(week_no).strip() != "":
            target_wno  = int(week_no)
            target_year = (
                int(year) if (year and str(year).strip() != "" and int(year) > 0)
                else datetime.now().year
            )

            # Fast path: frontend already computed exact dates from get_payout_weeks_for_cash_wallet
            if week_start and week_end:
                try:
                    from sindhiapp.sindhiapp.utils.payout_week_calculator import (
                        _load_schedule_settings,
                    )
                    try:
                        schedule_settings = _load_schedule_settings()
                    except Exception:
                        schedule_settings = None

                    period_month = datetime.strptime(week_start, "%Y-%m-%d").strftime("%m")
                    live_period     = f"Week {target_wno} - {target_year}"
                    live_week_start = week_start
                    live_week_end   = week_end
                except Exception:
                    pass

            # Fallback: derive dates via payout week calculator probe loop
            if not live_period:
                try:
                    from sindhiapp.sindhiapp.utils.payout_week_calculator import (
                        get_payout_week_for_datetime,
                        _load_schedule_settings,
                    )
                    try:
                        schedule_settings = _load_schedule_settings()
                    except Exception:
                        schedule_settings = None

                    probe = datetime(target_year, 1, 1, 12, 0, 0)
                    for _ in range(60):
                        winfo = get_payout_week_for_datetime(probe, schedule_settings)
                        if winfo["week_number"] == target_wno and winfo["year"] == target_year:
                            live_period     = winfo["period"]
                            live_week_start = winfo["week_start_date"]
                            live_week_end   = winfo["week_end_date"]
                            break
                        probe = probe + timedelta(weeks=1)
                except Exception:
                    pass

            # Last-resort fallback: use simple ISO-week approximation so we always
            # show riders with COD orders even if the payout week calculator fails.
            if not live_period:
                try:
                    from datetime import date as _date, timedelta as _td
                    jan1 = _date(target_year, 1, 1)
                    # Find first Monday on or after Jan 1
                    days_to_mon = (7 - jan1.weekday()) % 7
                    first_mon = jan1 + _td(days=days_to_mon)
                    w_start = first_mon + _td(weeks=(target_wno - 1))
                    w_end   = w_start + _td(days=6)
                    live_period     = f"Week {target_wno} - {target_year}"
                    live_week_start = str(w_start)
                    live_week_end   = str(w_end)
                except Exception:
                    pass

        # ── When a specific payout week is selected, base the query on tabRider so
        # we can also surface riders who have COD cash collected that week but no
        # manually-created wallet record yet.
        if live_period:
            target_week_no = int(week_no)
            target_year = (
                int(year) if (year and str(year).strip() != "" and int(year) > 0)
                else datetime.now().year
            )

            # Build filters adapted for the rider-centric query (no w. prefix for search/status/city)
            live_and_filters = []
            live_filter_values_extra = []

            if search:
                s = f"%{search}%"
                live_and_filters.append(
                    "(r.name LIKE %s OR TRIM(CONCAT(COALESCE(r.first_name,''), ' ', COALESCE(r.last_name,''))) LIKE %s)"
                )
                live_filter_values_extra.extend([s, s])

            if status:
                live_and_filters.append("COALESCE(w.status, 'Pending') = %s")
                live_filter_values_extra.append(status)

            if city:
                live_and_filters.append("COALESCE(w.city, r.city) = %s")
                live_filter_values_extra.append(city)

            # Base WHERE: active riders who have a wallet record OR COD orders in this week
            live_base_where = (
                "r.status = 'Active' AND "
                "(w.name IS NOT NULL OR cod_agg.assigned_rider IS NOT NULL)"
            )
            live_where = live_base_where
            if live_and_filters:
                live_where += " AND " + " AND ".join(live_and_filters)

            # Reusable JOIN fragments (parameters: live_week_start, live_week_end for cod_agg)
            wallet_join = f"""
                LEFT JOIN `tabRider Cash Wallet` w
                    ON w.rider_id COLLATE utf8mb4_unicode_ci = r.name COLLATE utf8mb4_unicode_ci
                    AND w.week_no = {target_week_no}
                    AND (w.year = {target_year} OR w.year = 0 OR w.year IS NULL)"""

            cod_join = """
                LEFT JOIN (
                    SELECT
                        o.assigned_rider,
                        COALESCE(SUM(o.total_amount_payable), 0) AS cod_collected,
                        COUNT(DISTINCT o.name)                   AS total_orders
                    FROM `tabOrder` o
                    LEFT JOIN `tabDelivery_History` dh ON dh.order_id = o.name
                    WHERE o.payment_status = 'Cash Collected'
                      AND DATE(COALESCE(dh.date_time_delivery, o.delivery_date, o.creation))
                          BETWEEN %s AND %s
                    GROUP BY o.assigned_rider
                ) cod_agg ON cod_agg.assigned_rider COLLATE utf8mb4_unicode_ci = r.name COLLATE utf8mb4_unicode_ci"""

            sub_join = """
                LEFT JOIN (
                    SELECT
                        rider_id,
                        COALESCE(SUM(amount_submitted), 0) AS live_submitted,
                        COUNT(*)                           AS live_count,
                        MAX(submission_date)               AS last_sub_date
                    FROM `tabRider Cash Submission`
                    WHERE period = %s
                    GROUP BY rider_id
                ) sub_agg ON sub_agg.rider_id COLLATE utf8mb4_unicode_ci = r.name COLLATE utf8mb4_unicode_ci"""

            # Count query
            count_query = f"""
                SELECT COUNT(*) as total
                FROM `tabRider` r
                {wallet_join}
                {cod_join}
                WHERE {live_where}
            """
            count_values = [live_week_start, live_week_end] + live_filter_values_extra
            total = frappe.db.sql(count_query, count_values, as_dict=True)[0].get('total', 0)

            # Map sort_field to safe alias used in SELECT below
            live_sort_map = {
                "rider_id": "rider_id", "name": "rider_id",
                "rider_name": "rider_name", "city": "city",
                "cod_collected": "cod_collected", "submitted": "submitted",
                "pending": "pending", "status": "status",
                "last_submission_date": "last_submission_date",
                "total_submissions": "total_submissions",
                "total_orders": "total_orders", "cod_orders": "cod_orders",
                "creation": "creation",
            }
            live_sort_field = live_sort_map.get(sort_field, "rider_id")

            data_query = f"""
                SELECT
                    w.name                                                                 AS wallet_id,
                    r.name                                                                 AS rider_id,
                    TRIM(CONCAT(COALESCE(r.first_name, ''), ' ', COALESCE(r.last_name, ''))) AS rider_name,
                    COALESCE(w.city, r.city)                                               AS city,
                    COALESCE(cod_agg.cod_collected, w.cod_collected, 0)                   AS cod_collected,
                    COALESCE(sub_agg.live_submitted, w.submitted, 0)                      AS submitted,
                    GREATEST(0,
                        COALESCE(cod_agg.cod_collected, w.cod_collected, 0)
                        - COALESCE(sub_agg.live_submitted, w.submitted, 0)
                    )                                                                      AS pending,
                    COALESCE(w.today_collection, 0)                                        AS today_collection,
                    COALESCE(w.this_week_collection, 0)                                    AS this_week_collection,
                    COALESCE(cod_agg.total_orders, w.total_orders, 0)                     AS total_orders,
                    COALESCE(cod_agg.total_orders, w.cod_orders, 0)                       AS cod_orders,
                    COALESCE(sub_agg.last_sub_date, w.last_submission_date)               AS last_submission_date,
                    COALESCE(w.status, 'Pending')                                         AS status,
                    COALESCE(w.verified_by, '-')                                           AS verified_by,
                    COALESCE(sub_agg.live_count, w.total_submissions, 0)                  AS total_submissions,
                    COALESCE(w.week_no, {target_week_no})                                 AS week_no,
                    COALESCE(w.year, {target_year})                                       AS year,
                    COALESCE(NULLIF(w.period, ''), %s)                                    AS period,
                    w.week_start_date,
                    w.week_end_date,
                    COALESCE(w.creation, r.creation)                                      AS creation,
                    COALESCE(w.is_complete, 0)                                            AS is_complete,
                    COALESCE(w.cod_collected, 0)                                          AS stored_cod_collected,
                    COALESCE(w.submitted, 0)                                              AS stored_submitted,
                    COALESCE(w.total_orders, 0)                                           AS stored_total_orders
                FROM `tabRider` r
                {wallet_join}
                {cod_join}
                {sub_join}
                WHERE {live_where}
                ORDER BY {live_sort_field} {sort_order}
                LIMIT %s OFFSET %s
            """
            # Parameter order: period (SELECT), week_start/end (cod_join), period (sub_join),
            # extra live filters, page_size, offset
            query_values = (
                [live_period, live_week_start, live_week_end, live_period]
                + live_filter_values_extra
                + [page_size, offset]
            )

        else:
            # No week filter — show only wallet records (original behaviour)
            count_query = f"""
                SELECT COUNT(*) as total
                FROM `tabRider Cash Wallet` w
                WHERE {where_clause}
            """
            total = frappe.db.sql(count_query, filter_values, as_dict=True)[0].get('total', 0)

            data_query = f"""
                SELECT
                    w.name as wallet_id,
                    w.rider_id,
                    TRIM(CONCAT(COALESCE(r.first_name, ''), ' ', COALESCE(r.last_name, ''))) as rider_name,
                    w.city,
                    w.cod_collected,
                    w.submitted,
                    w.pending,
                    w.today_collection,
                    w.this_week_collection,
                    w.total_orders,
                    w.cod_orders,
                    w.last_submission_date,
                    w.status,
                    w.verified_by,
                    w.total_submissions,
                    w.week_no,
                    w.year,
                    w.period,
                    w.week_start_date,
                    w.week_end_date,
                    COALESCE(w.is_complete, 0) AS is_complete
                FROM `tabRider Cash Wallet` w
                LEFT JOIN `tabRider` r ON r.name COLLATE utf8mb4_unicode_ci = w.rider_id COLLATE utf8mb4_unicode_ci
                WHERE {where_clause}
                ORDER BY w.{sort_field} {sort_order}
                LIMIT %s OFFSET %s
            """
            query_values = filter_values + [page_size, offset]
        
        wallets = frappe.db.sql(data_query, query_values, as_dict=True)

        # ── Auto-unlock when live data changed after the wallet was locked ────
        # toggle_cash_wallet_complete now syncs live cod/submitted/orders into the
        # stored snapshot at lock time, so stored values == live values right after
        # locking.  Only genuinely NEW data (new orders / submissions that arrived
        # after the lock) will cause cod_live != cod_stored and trigger an unlock.
        if live_period:
            for w in wallets:
                try:
                    wallet_id = w.get('wallet_id')
                    if not wallet_id:
                        # Derived rider row (no persisted wallet yet) — unlocked in display only.
                        w['is_complete'] = 0
                        continue

                    if int(w.get('is_complete') or 0) != 1:
                        continue

                    cod_live = float(w.get('cod_collected') or 0)
                    sub_live = float(w.get('submitted') or 0)
                    ord_live = int(float(w.get('total_orders') or 0))

                    cod_stored = float(w.get('stored_cod_collected') or 0)
                    sub_stored = float(w.get('stored_submitted') or 0)
                    ord_stored = int(float(w.get('stored_total_orders') or 0))

                    changed = (
                        abs(cod_live - cod_stored) > 0.0001 or
                        abs(sub_live - sub_stored) > 0.0001 or
                        ord_live != ord_stored
                    )
                    if changed:
                        frappe.db.sql("""
                            UPDATE `tabRider Cash Wallet`
                            SET is_complete = 0, modified = NOW()
                            WHERE name = %s AND is_complete = 1
                        """, (wallet_id,))
                        w['is_complete'] = 0
                except Exception:
                    pass

        # Remove internal-only helper fields
        for w in wallets:
            w.pop('stored_cod_collected', None)
            w.pop('stored_submitted', None)
            w.pop('stored_total_orders', None)

        # ── Auto-compute status from live amounts (do NOT override Verified) ──
        # pending = 0 and cod > 0  → Settled
        # submitted > 0 (partial)  → Submitted
        # nothing submitted yet    → Pending
        for w in wallets:
            if w.get('status') == 'Verified':
                continue
            cod  = float(w.get('cod_collected') or 0)
            sub  = float(w.get('submitted')     or 0)
            pend = float(w.get('pending')       or 0)
            if cod > 0 and pend <= 0:
                w['status'] = 'Settled'
            elif sub > 0:
                w['status'] = 'Partially Submitted'
            else:
                w['status'] = 'Pending'

        # Convert date objects to strings
        wallets = serialize_dates(wallets)
        
        # Get unique values for filters
        cities = frappe.db.sql_list("SELECT DISTINCT city FROM `tabRider Cash Wallet` WHERE city IS NOT NULL AND city != ''")
        
        return json.dumps({
            "type": "success",
            "data": {
                "wallets": wallets,
                "pagination": {
                    "page": page,
                    "page_size": page_size,
                    "total": total,
                    "total_pages": (total + page_size - 1) // page_size
                },
                "filters": {
                    "cities": cities,
                    "statuses": ["Submitted", "Partially Submitted", "Settled", "Verified", "Pending"]
                }
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Cash Wallets Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching cash wallets: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def get_cash_wallet_details(rider_id, week_no=None, year=None):
    """
    Get cash wallet details for a rider, optionally scoped to a specific week and year.

    If week_no is provided, returns the wallet for that week.
    If year is also provided, further scopes to that year (including legacy year=0/NULL records).
    Otherwise returns the most recent wallet.

    API Path: GET /api/method/sindhiapp.rider.cash_wallet_api.get_cash_wallet_details
    """
    try:
        if not rider_id:
            return json.dumps({
                "type": "error",
                "message": "Rider ID is required"
            })

        rider_id = str(rider_id).strip()

        # Build week + year filter
        week_filter = ""
        params = [rider_id, rider_id]
        if week_no is not None and str(week_no).strip() != "":
            week_filter = "AND w.week_no = %s"
            params.append(int(week_no))
        if year is not None and str(year).strip() != "" and int(year) > 0:
            week_filter += " AND (w.year = %s OR w.year = 0 OR w.year IS NULL)"
            params.append(int(year))

        wallet = frappe.db.sql(f"""
            SELECT
                w.name as wallet_id,
                w.rider_id,
                w.rider_name,
                w.city,
                w.cod_collected,
                w.submitted,
                w.pending,
                w.today_collection,
                w.this_week_collection,
                w.total_orders,
                w.cod_orders,
                w.last_submission_date,
                w.status,
                w.verified_by,
                w.total_submissions,
                w.week_no,
                w.year,
                w.period_month,
                w.week_start_date,
                w.week_end_date,
                w.period,
                COALESCE(w.is_complete, 0) AS is_complete
            FROM `tabRider Cash Wallet` w
            WHERE (w.rider_id = %s OR w.name = %s)
              {week_filter}
            ORDER BY w.creation DESC
            LIMIT 1
        """, params, as_dict=True)

        if not wallet:
            return json.dumps({
                "type": "error",
                "message": f"Cash wallet not found for rider {rider_id}"
                           + (f" week {week_no}" if week_no else "")
            })

        wallet = wallet[0]
        actual_rider_id = wallet.get("rider_id") or rider_id
        wallet_period   = wallet.get("period", "")

        # Get submission history for this wallet's period
        sub_filter = "WHERE s.rider_id = %s"
        sub_params = [actual_rider_id]
        if wallet_period:
            sub_filter += " AND s.period = %s"
            sub_params.append(wallet_period)

        submissions = frappe.db.sql(f"""
            SELECT
                s.name as submission_id,
                s.submission_date,
                s.submission_time,
                s.total_this_week,
                s.amount_submitted,
                s.remaining_amount,
                s.status,
                s.verified_by,
                s.period
            FROM `tabRider Cash Submission` s
            {sub_filter}
            ORDER BY s.submission_date DESC, s.submission_time DESC
            LIMIT 20
        """, sub_params, as_dict=True)

        wallet["submissions"] = serialize_dates(submissions)
        wallet = serialize_dates(wallet)

        return json.dumps({
            "type": "success",
            "data": wallet
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Cash Wallet Details Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching details: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def submit_cash(
    rider_id,
    amount,
    period=None,
    total_this_week=0,
    week_start=None,
    week_end=None,
    verified_by=None,
    remarks=None
):
    """
    Submit cash for a rider — week-wise model.

    Finds or creates the tabRider Cash Wallet record for this rider + payout week,
    records the submission in tabRider Cash Submission, then recomputes
    cod_collected / submitted / pending from the DB.
    """
    try:
        if not rider_id or not amount:
            return json.dumps({
                "type": "error",
                "message": "Rider ID and amount are required"
            })

        amount = float(amount)
        total_this_week = float(total_this_week) if total_this_week else 0.0

        # ── Derive payout week info ──────────────────────────────────────────
        from sindhiapp.sindhiapp.utils.payout_week_calculator import (
            get_payout_week_for_datetime,
            _load_schedule_settings,
        )
        now = datetime.now()
        try:
            schedule_settings = _load_schedule_settings()
        except Exception:
            schedule_settings = None
        winfo = get_payout_week_for_datetime(now, schedule_settings)

        week_no      = winfo["week_number"]
        year         = winfo["year"]
        period       = period or winfo["period"]
        week_start   = week_start or winfo["week_start_date"]
        week_end     = week_end   or winfo["week_end_date"]
        try:
            period_month = datetime.strptime(week_start, "%Y-%m-%d").strftime("%m")
        except Exception:
            period_month = now.strftime("%m")

        # ── Find or create week-wise wallet record ───────────────────────────
        wallet_name = f"RCW-{rider_id}-{year}-{period_month}-W{week_no}"
        wallet_exists = frappe.db.exists("Rider Cash Wallet", wallet_name)

        # ── Block if wallet is locked (is_complete = 1) ──────────────────────
        if wallet_exists:
            is_locked = frappe.db.get_value("Rider Cash Wallet", wallet_name, "is_complete") or 0
            if int(is_locked) == 1:
                return json.dumps({
                    "type": "error",
                    "message": "Cash collection is locked for this rider for this week. Please unlock it first."
                })

        rider_info = frappe.db.get_value(
            "Rider", rider_id, ["full_name", "city"], as_dict=True
        ) or {}

        if not wallet_exists:
            frappe.db.sql("""
                INSERT INTO `tabRider Cash Wallet`
                    (name, rider_id, rider_name, city,
                     cod_collected, submitted, pending,
                     today_collection, this_week_collection,
                     total_orders, cod_orders, total_submissions,
                     status, verified_by,
                     week_no, year, period_month,
                     week_start_date, week_end_date, period,
                     creation, modified, modified_by, owner, docstatus)
                VALUES
                    (%s, %s, %s, %s,
                     0, 0, 0,
                     0, 0,
                     0, 0, 0,
                     'Pending', '',
                     %s, %s, %s,
                     %s, %s, %s,
                     NOW(), NOW(), 'Administrator', 'Administrator', 0)
            """, (wallet_name, rider_id,
                  rider_info.get("full_name", ""),
                  rider_info.get("city", ""),
                  week_no, year, period_month,
                  week_start, week_end, period))
            frappe.db.commit()

        # ── Total already submitted for this period (before this submission) ─
        existing = frappe.db.sql("""
            SELECT COALESCE(SUM(amount_submitted), 0) AS total
            FROM `tabRider Cash Submission`
            WHERE rider_id = %s AND period = %s
        """, (rider_id, period), as_dict=True)
        already_submitted = float(existing[0]["total"] or 0) if existing else 0.0

        remaining_amount = max(0.0, total_this_week - (already_submitted + amount))

        # ── Create submission record ─────────────────────────────────────────
        submission = frappe.get_doc({
            "doctype": "Rider Cash Submission",
            "rider_id": rider_id,
            "cash_wallet_id": wallet_name,
            "submission_date": now.strftime("%Y-%m-%d"),
            "submission_time": now.strftime("%H:%M:%S"),
            "period": period,
            "total_this_week": total_this_week,
            "amount_submitted": amount,
            "remaining_amount": remaining_amount,
            "status": "Submitted",
            "verified_by": verified_by or "",
            "remarks": remarks or "",
        })
        submission.insert(ignore_permissions=True)
        frappe.db.commit()

        # ── Recompute wallet figures from DB (source of truth) ───────────────
        _recalculate_week_wallet(
            wallet_name, rider_id, week_start, week_end, period
        )
        frappe.db.commit()

        # ── Auto-sync payout record's cash_settlement ────────────────────────
        fresh_submitted = frappe.db.get_value('Rider Cash Wallet', wallet_name, 'submitted') or 0
        _sync_payout_cash_settlement(rider_id, period, float(fresh_submitted), week_start, week_end)
        frappe.db.commit()

        return json.dumps({
            "type": "success",
            "message": f"Cash submission of ₹{amount} recorded successfully",
            "data": {
                "submission_id": submission.name,
                "wallet_id": wallet_name,
                "amount": amount,
                "remaining": remaining_amount,
            },
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Submit Cash Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error submitting cash: {str(e)}",
        })


def _recalculate_week_wallet(wallet_name, rider_id, week_start, week_end, period):
    """
    Recompute cod_collected / submitted / pending / totals for a week-wise wallet
    record and persist it.  week_start / week_end are 'YYYY-MM-DD' strings.
    """
    # COD collected for this week = sum of COD orders delivered in this date range
    cod_result = frappe.db.sql("""
        SELECT COALESCE(SUM(o.total_amount_payable), 0) AS total
        FROM `tabOrder` o
        LEFT JOIN `tabDelivery_History` dh ON dh.order_id = o.name
        WHERE o.assigned_rider = %s
          AND o.payment_status = 'Cash Collected'
          AND DATE(dh.date_time_delivery) BETWEEN %s AND %s
    """, (rider_id, week_start, week_end), as_dict=True)
    cod_collected = float(cod_result[0]["total"] or 0) if cod_result else 0.0

    # Submitted = total of all submissions for this period
    sub_result = frappe.db.sql("""
        SELECT COALESCE(SUM(amount_submitted), 0) AS total
        FROM `tabRider Cash Submission`
        WHERE rider_id = %s AND period = %s
    """, (rider_id, period), as_dict=True)
    submitted = float(sub_result[0]["total"] or 0) if sub_result else 0.0
    pending   = max(0.0, cod_collected - submitted)

    sub_count = frappe.db.count("Rider Cash Submission", {
        "rider_id": rider_id, "period": period
    })

    last_sub = frappe.db.sql("""
        SELECT MAX(submission_date) AS last_date
        FROM `tabRider Cash Submission`
        WHERE rider_id = %s AND period = %s
    """, (rider_id, period), as_dict=True)
    last_submission_date = last_sub[0]["last_date"] if last_sub else None

    current_wallet = frappe.db.get_value(
        "Rider Cash Wallet",
        wallet_name,
        ["cod_collected", "submitted", "pending", "total_submissions", "status", "is_complete"],
        as_dict=True,
    ) or {}

    data_changed = (
        abs(float(current_wallet.get("cod_collected") or 0) - cod_collected) > 0.0001
        or abs(float(current_wallet.get("submitted") or 0) - submitted) > 0.0001
        or abs(float(current_wallet.get("pending") or 0) - pending) > 0.0001
        or int(current_wallet.get("total_submissions") or 0) != int(sub_count or 0)
    )

    status = "Pending"
    if cod_collected > 0 and submitted >= cod_collected:
        status = "Settled"
    elif submitted > 0:
        status = "Submitted"

    frappe.db.sql("""
        UPDATE `tabRider Cash Wallet`
        SET cod_collected        = %s,
            submitted            = %s,
            pending              = %s,
            total_submissions    = %s,
            last_submission_date = %s,
            status               = %s,
            is_complete          = %s,
            modified             = NOW()
        WHERE name = %s
    """, (cod_collected, submitted, pending,
          sub_count, last_submission_date, status,
          0 if data_changed else int(current_wallet.get("is_complete") or 0),
          wallet_name))


def _sync_payout_cash_settlement(rider_id, period, submitted_amount, week_start=None, week_end=None):
    """
    After a cash submission, update cash_settlement and net_payout in the
    matching tabRider Payout record for this rider + week.

    Matching strategy (in order):
      1. rider_id + week_start_date + week_end_date  (most precise)
      2. rider_id + period string (fallback)
    """
    try:
        existing = None

        # Strategy 1: match by exact week date boundaries
        if week_start and week_end:
            rows = frappe.db.sql("""
                SELECT name, base_pay, incentives, bonuses, deductions, store_manager_deduction
                FROM `tabRider Payout`
                WHERE rider_id = %s
                  AND week_start_date = %s
                  AND week_end_date   = %s
                LIMIT 1
            """, (rider_id, week_start, week_end), as_dict=True)
            if rows:
                existing = rows[0]

        # Strategy 2: fall back to period string match
        if not existing:
            existing = frappe.db.get_value(
                'Rider Payout',
                {'rider_id': rider_id, 'period': period},
                ['name', 'base_pay', 'incentives', 'bonuses', 'deductions', 'store_manager_deduction'],
                as_dict=True
            )

        if not existing:
            frappe.logger().info(
                f"_sync_payout_cash_settlement: no payout found for "
                f"{rider_id} week {week_start}–{week_end} / {period}, skipping"
            )
            return

        base_pay   = float(existing.get('base_pay') or 0)
        incentives = float(existing.get('incentives') or 0)
        bonuses    = float(existing.get('bonuses') or 0)
        deductions = float(existing.get('deductions') or 0)
        store_ded  = float(existing.get('store_manager_deduction') or 0)
        new_net    = round(base_pay + incentives + bonuses + float(submitted_amount) - deductions - store_ded, 2)
        frappe.db.sql("""
            UPDATE `tabRider Payout`
            SET cash_settlement = %s,
                net_payout      = %s,
                modified        = NOW()
            WHERE name = %s
        """, (submitted_amount, new_net, existing['name']))
        frappe.logger().info(
            f"Synced payout {existing['name']} for {rider_id} "
            f"week {week_start}–{week_end}: cash_settlement={submitted_amount}, net_payout={new_net}"
        )
    except Exception as _e:
        frappe.log_error(str(_e), "Sync Payout Cash Settlement Failed")


@frappe.whitelist(allow_guest=True)
def verify_submission(submission_id, verified_by=None):
    """
    Verify a cash submission and update the linked week-wise wallet status.

    API Path: POST /api/method/sindhiapp.rider.cash_wallet_api.verify_submission
    """
    try:
        if not submission_id:
            return json.dumps({
                "type": "error",
                "message": "Submission ID is required"
            })

        # Get submission details
        sub = frappe.db.get_value(
            "Rider Cash Submission",
            submission_id,
            ["rider_id", "cash_wallet_id", "period"],
            as_dict=True,
        )

        # Update submission status
        frappe.db.sql("""
            UPDATE `tabRider Cash Submission`
            SET status = 'Verified',
                verified_by = %s,
                verified_date = NOW()
            WHERE name = %s
        """, (verified_by or "Store Manager", submission_id))

        if sub and sub.get("cash_wallet_id"):
            # Check if all submissions for this wallet's period are verified
            wallet_id = sub["cash_wallet_id"]
            period    = sub.get("period", "")
            rider_id  = sub["rider_id"]

            pending_count = frappe.db.count("Rider Cash Submission", {
                "rider_id": rider_id,
                "period": period,
                "status": ["in", ["Submitted", "Pending"]],
            })

            if pending_count == 0:
                frappe.db.sql("""
                    UPDATE `tabRider Cash Wallet`
                    SET status = 'Verified',
                        verified_by = %s,
                        modified = NOW()
                    WHERE name = %s
                """, (verified_by or "Store Manager", wallet_id))

        frappe.db.commit()

        return json.dumps({
            "type": "success",
            "message": "Submission verified successfully"
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Verify Submission Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error verifying submission: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def settle_wallet(rider_id, wallet_id=None, verified_by=None):
    """
    Mark a week-wise wallet as settled.
    If wallet_id is provided, settles that specific week's wallet.
    Otherwise settles the most recent wallet for the rider.

    API Path: POST /api/method/sindhiapp.rider.cash_wallet_api.settle_wallet
    """
    try:
        if not rider_id:
            return json.dumps({
                "type": "error",
                "message": "Rider ID is required"
            })

        # Resolve target wallet
        if not wallet_id:
            row = frappe.db.sql("""
                SELECT name, period FROM `tabRider Cash Wallet`
                WHERE rider_id = %s ORDER BY creation DESC LIMIT 1
            """, (rider_id,), as_dict=True)
            if not row:
                return json.dumps({"type": "error", "message": "No wallet found for rider"})
            wallet_id = row[0]["name"]
            period    = row[0].get("period", "")
        else:
            period = frappe.db.get_value("Rider Cash Wallet", wallet_id, "period") or ""

        frappe.db.sql("""
            UPDATE `tabRider Cash Wallet`
            SET status = 'Settled', verified_by = %s, modified = NOW()
            WHERE name = %s
        """, (verified_by or "Store Manager", wallet_id))

        # Settle all submissions for this period
        if period:
            frappe.db.sql("""
                UPDATE `tabRider Cash Submission`
                SET status = 'Settled'
                WHERE rider_id = %s AND period = %s AND status != 'Settled'
            """, (rider_id, period))

        frappe.db.commit()

        return json.dumps({
            "type": "success",
            "message": "Wallet settled successfully"
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Settle Wallet Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error settling wallet: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def update_wallet_status(rider_id, status, wallet_id=None, verified_by=None):
    """
    Update the status of a specific week-wise wallet record.
    If wallet_id is omitted, updates the most recent wallet for the rider.

    API Path: POST /api/method/sindhiapp.rider.cash_wallet_api.update_wallet_status
    """
    try:
        if not rider_id or not status:
            return json.dumps({
                "type": "error",
                "message": "Rider ID and status are required"
            })

        valid_statuses = ["Submitted", "Settled", "Verified", "Pending"]
        if status not in valid_statuses:
            return json.dumps({
                "type": "error",
                "message": f"Invalid status. Must be one of: {', '.join(valid_statuses)}"
            })

        if not wallet_id:
            row = frappe.db.sql("""
                SELECT name FROM `tabRider Cash Wallet`
                WHERE rider_id = %s ORDER BY creation DESC LIMIT 1
            """, (rider_id,), as_dict=True)
            if not row:
                return json.dumps({"type": "error", "message": "No wallet found for rider"})
            wallet_id = row[0]["name"]

        frappe.db.sql("""
            UPDATE `tabRider Cash Wallet`
            SET status = %s, verified_by = %s, modified = NOW()
            WHERE name = %s
        """, (status, verified_by or "", wallet_id))

        frappe.db.commit()

        return json.dumps({
            "type": "success",
            "message": f"Wallet status updated to {status}"
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Update Wallet Status Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error updating status: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def get_submission_history(rider_id, page=1, page_size=20):
    """
    Get submission history for a rider
    
    API Path: GET /api/method/sindhiapp.rider.cash_wallet_api.get_submission_history
    """
    try:
        if not rider_id:
            return json.dumps({
                "type": "error",
                "message": "Rider ID is required"
            })
        
        page = int(page)
        page_size = int(page_size)
        offset = (page - 1) * page_size
        
        # Get total count
        total = frappe.db.count("Rider Cash Submission", {"rider_id": rider_id})
        
        # Get submissions
        submissions = frappe.db.sql("""
            SELECT 
                s.name as submission_id,
                s.submission_date,
                s.submission_time,
                s.period,
                s.total_this_week,
                s.amount_submitted,
                s.remaining_amount,
                s.status,
                s.verified_by,
                s.verified_date
            FROM `tabRider Cash Submission` s
            WHERE s.rider_id = %s
            ORDER BY s.submission_date DESC, s.submission_time DESC
            LIMIT %s OFFSET %s
        """, (rider_id, page_size, offset), as_dict=True)
        
        submissions = serialize_dates(submissions)
        
        return json.dumps({
            "type": "success",
            "data": {
                "submissions": submissions,
                "pagination": {
                    "page": page,
                    "page_size": page_size,
                    "total": total,
                    "total_pages": (total + page_size - 1) // page_size
                }
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Submission History Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching history: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def get_riders_for_cash_settlement():
    """
    Get list of riders for cash settlement dropdown
    
    API Path: GET /api/method/sindhiapp.rider.cash_wallet_api.get_riders_for_cash_settlement
    """
    try:
        # Check if Rider table exists
        table_exists = frappe.db.sql("SHOW TABLES LIKE 'tabRider'", as_list=True)
        if not table_exists:
            return json.dumps({
                "type": "success",
                "data": []
            })
        
        riders = frappe.db.sql("""
            SELECT 
                r.name as rider_id,
                TRIM(CONCAT(COALESCE(r.first_name, ''), ' ', COALESCE(r.last_name, ''))) as rider_name,
                r.city,
                COALESCE(w.cod_collected, 0) as cod_collected,
                COALESCE(w.submitted, 0) as submitted,
                COALESCE(w.pending, 0) as pending,
                COALESCE(w.today_collection, 0) as today_collection,
                COALESCE(w.total_orders, 0) as total_orders,
                COALESCE(w.cod_orders, 0) as cod_orders
            FROM `tabRider` r
            LEFT JOIN `tabRider Cash Wallet` w ON w.rider_id = r.name
            WHERE r.status = 'Active'
            ORDER BY r.first_name, r.last_name
        """, as_dict=True)
        
        return json.dumps({
            "type": "success",
            "data": riders
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Riders Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching riders: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def create_or_update_cash_wallet(
    rider_id,
    cod_collected=0,
    submitted=0,
    today_collection=0,
    this_week_collection=0,
    total_orders=0,
    cod_orders=0
):
    """
    Create or update a cash wallet for a rider
    
    API Path: POST /api/method/sindhiapp.rider.cash_wallet_api.create_or_update_cash_wallet
    """
    try:
        if not rider_id:
            return json.dumps({
                "type": "error",
                "message": "Rider ID is required"
            })
        
        cod_collected = float(cod_collected) if cod_collected else 0
        submitted = float(submitted) if submitted else 0
        today_collection = float(today_collection) if today_collection else 0
        this_week_collection = float(this_week_collection) if this_week_collection else 0
        total_orders = int(total_orders) if total_orders else 0
        cod_orders = int(cod_orders) if cod_orders else 0
        
        pending = cod_collected - submitted
        
        # Check if wallet exists
        existing = frappe.db.exists("Rider Cash Wallet", {"rider_id": rider_id})
        
        if existing:
            # Update existing
            frappe.db.sql("""
                UPDATE `tabRider Cash Wallet`
                SET 
                    cod_collected = %s,
                    submitted = %s,
                    pending = %s,
                    today_collection = %s,
                    this_week_collection = %s,
                    total_orders = %s,
                    cod_orders = %s,
                    is_complete = 0,
                    modified = NOW()
                WHERE rider_id = %s
            """, (cod_collected, submitted, pending, today_collection, 
                  this_week_collection, total_orders, cod_orders, rider_id))
            
            frappe.db.commit()
            
            return json.dumps({
                "type": "success",
                "message": "Cash wallet updated successfully"
            })
        else:
            # Create new
            wallet = frappe.get_doc({
                "doctype": "Rider Cash Wallet",
                "rider_id": rider_id,
                "cod_collected": cod_collected,
                "submitted": submitted,
                "pending": pending,
                "today_collection": today_collection,
                "this_week_collection": this_week_collection,
                "total_orders": total_orders,
                "cod_orders": cod_orders,
                "status": "Pending"
            })
            wallet.insert(ignore_permissions=True)
            
            return json.dumps({
                "type": "success",
                "message": "Cash wallet created successfully",
                "data": {"wallet_id": wallet.name}
            })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Create/Update Cash Wallet Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def generate_demo_cash_wallets(count=10):
    """
    Generate demo cash wallet data for testing
    
    API Path: POST /api/method/sindhiapp.rider.cash_wallet_api.generate_demo_cash_wallets
    """
    try:
        import random
        
        # Get active riders
        riders = frappe.db.sql("""
            SELECT name, full_name, city
            FROM `tabRider`
            WHERE status = 'Active'
            LIMIT %s
        """, (int(count),), as_dict=True)
        
        if not riders:
            return json.dumps({
                "type": "error",
                "message": "No active riders found"
            })
        
        created = 0
        statuses = ["Submitted", "Settled", "Verified", "Pending"]
        
        for rider in riders:
            # Check if wallet already exists
            if frappe.db.exists("Rider Cash Wallet", {"rider_id": rider['name']}):
                continue
            
            cod_collected = random.randint(5000, 50000)
            submitted = random.randint(0, int(cod_collected * 0.8))
            pending = cod_collected - submitted
            today = random.randint(500, 3000)
            this_week = random.randint(2000, 20000)
            total_orders = random.randint(50, 300)
            cod_orders = random.randint(30, total_orders)
            
            wallet = frappe.get_doc({
                "doctype": "Rider Cash Wallet",
                "rider_id": rider['name'],
                "rider_name": rider['full_name'],
                "city": rider['city'],
                "cod_collected": cod_collected,
                "submitted": submitted,
                "pending": pending,
                "today_collection": today,
                "this_week_collection": this_week,
                "total_orders": total_orders,
                "cod_orders": cod_orders,
                "status": random.choice(statuses),
                "verified_by": "Store Manager" if random.random() > 0.3 else "",
                "total_submissions": random.randint(5, 25),
                "last_submission_date": (datetime.now() - timedelta(days=random.randint(0, 7))).strftime("%Y-%m-%d")
            })
            wallet.insert(ignore_permissions=True)
            created += 1
            
            # Create some submissions
            for i in range(random.randint(2, 5)):
                sub_date = datetime.now() - timedelta(days=random.randint(0, 14))
                submission = frappe.get_doc({
                    "doctype": "Rider Cash Submission",
                    "rider_id": rider['name'],
                    "cash_wallet_id": wallet.name,
                    "submission_date": sub_date.strftime("%Y-%m-%d"),
                    "submission_time": f"{random.randint(9, 21)}:{random.randint(0, 59):02d}:00",
                    "period": f"Week {(sub_date.day - 1) // 7 + 1}",
                    "total_this_week": random.randint(5000, 15000),
                    "amount_submitted": random.randint(200, 1000),
                    "remaining_amount": random.randint(100, 500),
                    "status": random.choice(["Submitted", "Verified", "Settled"]),
                    "verified_by": "Store Manager"
                })
                submission.flags.ignore_permissions = True
                submission.flags.ignore_links = True
                frappe.db.sql("""
                    INSERT INTO `tabRider Cash Submission` 
                    (name, creation, modified, modified_by, owner, docstatus,
                     rider_id, cash_wallet_id, submission_date, submission_time,
                     period, total_this_week, amount_submitted, remaining_amount,
                     status, verified_by)
                    VALUES (%s, NOW(), NOW(), %s, %s, 0, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    f"RCS-{sub_date.strftime('%Y%m%d')}-{random.randint(10000, 99999)}",
                    frappe.session.user, frappe.session.user,
                    rider['name'], wallet.name, sub_date.strftime("%Y-%m-%d"),
                    f"{random.randint(9, 21)}:{random.randint(0, 59):02d}:00",
                    f"Week {(sub_date.day - 1) // 7 + 1}",
                    random.randint(5000, 15000), random.randint(200, 1000),
                    random.randint(100, 500),
                    random.choice(["Submitted", "Verified", "Settled"]),
                    "Store Manager"
                ))
        
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": f"Created {created} demo cash wallets"
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Generate Demo Cash Wallets Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def get_rider_cod_orders(rider_id, pay_date=None, week_no=None, year=None, page=1, page_size=50):
    """
    Get COD order details for a rider for the Cash Settlement dialog.

    When week_no + year are provided, data is scoped to that specific payout week:
      - orders filtered by delivery date within that week's date range
      - required_collect and total_submitted computed for that period only

    When no week is provided, defaults to the current payout week.
    """
    try:
        if not rider_id:
            return json.dumps({"type": "error", "message": "Rider ID is required"})

        # ── Resolve the target payout week ────────────────────────────────────
        week_start = None
        week_end   = None
        period     = None

        if week_no is not None and str(week_no).strip() != "":
            # Caller supplied a specific week — derive its boundaries via calculator
            try:
                from sindhiapp.sindhiapp.utils.payout_week_calculator import (
                    get_payout_week_for_datetime,
                    _load_schedule_settings,
                )
                target_wno  = int(week_no)
                target_year = (
                    int(year)
                    if (year and str(year).strip() != "" and int(year) > 0)
                    else datetime.now().year
                )
                try:
                    schedule_settings = _load_schedule_settings()
                except Exception:
                    schedule_settings = None

                probe = datetime(target_year, 1, 1, 12, 0, 0)
                for _ in range(60):
                    winfo = get_payout_week_for_datetime(probe, schedule_settings)
                    if winfo["week_number"] == target_wno and winfo["year"] == target_year:
                        week_start = winfo["week_start_date"]
                        week_end   = winfo["week_end_date"]
                        period     = winfo["period"]
                        break
                    probe = probe + timedelta(weeks=1)
            except Exception:
                pass

        if not period:
            # Fallback: use current payout week
            try:
                from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week
                wk = get_current_payout_week()
                week_start = wk["week_start_date"]
                week_end   = wk["week_end_date"]
                period     = wk["period"]
            except Exception:
                today = date.today()
                week_start = str(today - timedelta(days=today.weekday()))
                week_end   = str(today + timedelta(days=6 - today.weekday()))
                period = f"Week {today.isocalendar()[1]} - {today.year}"

        rider = frappe.db.get_value("Rider", rider_id, ["full_name", "city"], as_dict=True)
        if not rider:
            return json.dumps({"type": "error", "message": f"Rider {rider_id} not found"})

        # ── Fetch COD orders scoped to the selected week's date range ─────────
        # Sort ASC (oldest first) for FIFO allocation
        orders = frappe.db.sql("""
            SELECT
                dh.name                                                           AS delivery_id,
                dh.delivery_code,
                o.name                                                            AS order_id,
                COALESCE(dh.pickup_location, 'Store')                             AS pickup,
                COALESCE(dh.delivery_location, o.address_line1, '')              AS delivery_address,
                COALESCE(NULLIF(dh.actual_forward_distance, 0), dh.distance_km, 0) AS distance_km,
                dh.date_time_delivery,
                DATE(dh.date_time_delivery)                                       AS delivery_date,
                TIME(dh.date_time_delivery)                                       AS delivery_time,
                COALESCE(o.total_amount_payable, 0)                               AS order_value,
                COALESCE(o.total_amount_payable, 0)                               AS cod_collected,
                o.payment_status,
                o.workflow_state                                                  AS order_status
            FROM `tabOrder` o
            LEFT JOIN `tabDelivery_History` dh ON dh.order_id = o.name
            WHERE o.assigned_rider = %s
              AND o.payment_status = 'Cash Collected'
              AND DATE(COALESCE(dh.date_time_delivery, o.delivery_date, o.creation)) BETWEEN %s AND %s
            ORDER BY COALESCE(dh.date_time_delivery, o.delivery_date, o.creation) ASC
        """, (rider_id, week_start, week_end), as_dict=True)

        # ── Required collect = total COD for this rider within the week ───────
        req_result = frappe.db.sql("""
            SELECT COALESCE(SUM(o.total_amount_payable), 0) AS total
            FROM `tabOrder` o
            LEFT JOIN `tabDelivery_History` dh ON dh.order_id = o.name
            WHERE o.assigned_rider = %s
              AND o.payment_status = 'Cash Collected'
              AND DATE(COALESCE(dh.date_time_delivery, o.delivery_date, o.creation)) BETWEEN %s AND %s
        """, (rider_id, week_start, week_end), as_dict=True)
        required_collect = float(req_result[0]["total"] or 0) if req_result else 0.0

        # ── Total submitted for this period (from tabRider Cash Submission) ───
        sub_result = frappe.db.sql("""
            SELECT COALESCE(SUM(amount_submitted), 0) AS total
            FROM `tabRider Cash Submission`
            WHERE rider_id = %s
              AND period    = %s
        """, (rider_id, period), as_dict=True)
        total_submitted = float(sub_result[0]["total"] or 0) if sub_result else 0.0

        remaining_collection = max(0.0, required_collect - total_submitted)

        # ── FIFO allocation: distribute total_submitted across orders (oldest first)
        # Each order gets submitted = min(cod_collected, remaining_pool)
        # Status: "Submitted" if fully covered, "Partially Submitted" if partial, "Pending" if none
        allocation_pool = total_submitted
        for order in orders:
            order_amt = float(order.get("cod_collected") or 0)
            if allocation_pool <= 0:
                order["submitted"]    = 0.0
                order["remaining"]    = order_amt
                order["order_status"] = "Pending"
            elif allocation_pool >= order_amt:
                order["submitted"]    = order_amt
                order["remaining"]    = 0.0
                order["order_status"] = "Submitted"
                allocation_pool      -= order_amt
            else:
                order["submitted"]    = round(allocation_pool, 2)
                order["remaining"]    = round(order_amt - allocation_pool, 2)
                order["order_status"] = "Partially Submitted"
                allocation_pool       = 0.0

        # ── Settlement history scoped to this period ──────────────────────────
        history = frappe.db.sql("""
            SELECT
                submission_date,
                submission_time,
                amount_submitted,
                remaining_amount,
                total_this_week,
                period,
                verified_by,
                status
            FROM `tabRider Cash Submission`
            WHERE rider_id = %s
              AND period    = %s
            ORDER BY submission_date DESC, submission_time DESC
            LIMIT 20
        """, (rider_id, period), as_dict=True)

        return json.dumps({
            "type": "success",
            "data": {
                "rider": {
                    "rider_id":   rider_id,
                    "rider_name": rider.full_name,
                    "city":       rider.city,
                },
                "orders": serialize_dates(orders),
                "week_info": {
                    "week_start": week_start,
                    "week_end":   week_end,
                    "period":     period,
                    "week_no":    week_no,
                    "year":       year,
                },
                "totals": {
                    "required_collect":     required_collect,
                    "total_submitted":      total_submitted,
                    "remaining_collection": remaining_collection,
                },
                "history": serialize_dates(history),
            },
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider COD Orders Failed")
        return json.dumps({"type": "error", "message": f"Error: {str(e)}"})


@frappe.whitelist(allow_guest=False)
def get_rider_weekly_milestones(rider_id):
    """
    Rider-app API: returns current-week delivery milestone progress for a rider.

    Shows every milestone tier, which ones are achieved, progress toward the next
    unachieved milestone, and the total incentive earned so far this week.

    API Path: GET /api/method/sindhiapp.rider.cash_wallet_api.get_rider_weekly_milestones
    Params:
        rider_id (str): e.g. "RIDER-260408-0001"

    Response (success):
    {
        "type": "success",
        "data": {
            "rider_id": "RIDER-260408-0001",
            "week_info": {
                "week_start": "2026-05-18",
                "week_end":   "2026-05-24",
                "period":     "Week 20 - 2026",
                "week_label": "18 May – 24 May"
            },
            "completed_this_week": 68,
            "next_milestone": {
                "delivery_count":    90,
                "incentive_amount":  720.0,
                "remaining":         22,
                "label":             "22 more to unlock ₹720 bonus"
            },
            "milestones": [
                {
                    "delivery_count":   50,
                    "incentive_amount": 250.0,
                    "progress":         50,
                    "progress_label":   "50/50",
                    "is_achieved":      true,
                    "status":           "Achieved"
                },
                ...
            ],
            "achieved_count":          2,
            "total_milestone_earning": 580.0
        }
    }
    """
    try:
        if not rider_id:
            return json.dumps({"type": "error", "message": "rider_id is required"})

        rider_id = str(rider_id).strip()

        if not frappe.db.exists("Rider", rider_id):
            return json.dumps({"type": "error", "message": f"Rider {rider_id} not found"})

        # ── Resolve current payout week ───────────────────────────────────────
        week_number = None
        year        = None
        try:
            from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week
            wk = get_current_payout_week()
            week_start  = wk["week_start_date"]
            week_end    = wk["week_end_date"]
            period      = wk["period"]
            week_number = wk.get("week_number")
            year        = wk.get("year")
        except Exception:
            today = date.today()
            week_start = str(today - timedelta(days=today.weekday()))
            week_end   = str(today + timedelta(days=6 - today.weekday()))
            period     = f"Week {today.isocalendar()[1]} - {today.year}"

        try:
            from datetime import datetime as _dt
            ws_label = _dt.strptime(week_start, "%Y-%m-%d").strftime("%d %b")
            we_label = _dt.strptime(week_end,   "%Y-%m-%d").strftime("%d %b")
            week_label = f"{ws_label} – {we_label}"
        except Exception:
            week_label = f"{week_start} – {week_end}"

        # ── Count deliveries this week using date_time_delivery ───────────────
        count_result = frappe.db.sql("""
            SELECT COUNT(*) AS total
            FROM `tabDelivery_History`
            WHERE rider_id = %s
              AND status = 'Delivered'
              AND DATE(date_time_delivery) BETWEEN %s AND %s
        """, (rider_id, week_start, week_end), as_dict=True)
        completed_this_week = int(count_result[0]["total"] or 0) if count_result else 0

        # ── Fetch milestone tiers for current week only ──────────────────────
        # Primary: week-specific active milestones (week_number + year + is_active=1)
        # Fallback: any active milestone (pre-migration records without week stamp)
        milestone_rows = []
        if week_number and year:
            try:
                milestone_rows = frappe.db.sql("""
                    SELECT name, delivery_count, incentive_amount
                    FROM `tabRider Weekly Milestone`
                    WHERE IFNULL(delivery_count, 0) > 0
                      AND is_active = 1
                      AND week_number = %s
                      AND year = %s
                    ORDER BY delivery_count ASC
                """, (week_number, year), as_dict=True)
            except Exception:
                milestone_rows = []
        if not milestone_rows:
            milestone_rows = frappe.db.sql("""
                SELECT name, delivery_count, incentive_amount
                FROM `tabRider Weekly Milestone`
                WHERE IFNULL(delivery_count, 0) > 0
                  AND is_active = 1
                ORDER BY delivery_count ASC
            """, as_dict=True)

        milestones = []
        achieved_count = 0
        total_milestone_earning = 0.0
        next_milestone = None          # first unachieved tier

        for row in milestone_rows:
            required  = int(row.get("delivery_count") or 0)
            incentive = float(row.get("incentive_amount") or 0)
            achieved  = completed_this_week >= required

            if achieved:
                achieved_count += 1
                total_milestone_earning += incentive

            milestones.append({
                "delivery_count":   required,
                "incentive_amount": round(incentive, 2),
                "progress":         min(completed_this_week, required),
                "progress_label":   f"{min(completed_this_week, required)}/{required}",
                "is_achieved":      achieved,
                "status":           "Achieved" if achieved else "---"
            })

            if not achieved and next_milestone is None:
                remaining = required - completed_this_week
                next_milestone = {
                    "delivery_count":   required,
                    "incentive_amount": round(incentive, 2),
                    "remaining":        remaining,
                    "label":            f"{remaining} more to unlock ₹{int(incentive) if incentive == int(incentive) else incentive} bonus"
                }

        return json.dumps({
            "type": "success",
            "data": {
                "rider_id":                rider_id,
                "week_info": {
                    "week_start":  week_start,
                    "week_end":    week_end,
                    "period":      period,
                    "week_label":  week_label,
                },
                "completed_this_week":      completed_this_week,
                "next_milestone":           next_milestone,
                "milestones":               milestones,
                "achieved_count":           achieved_count,
                "total_milestone_earning":  round(total_milestone_earning, 2),
            }
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider Weekly Milestones Failed")
        return json.dumps({"type": "error", "message": f"Error: {str(e)}"})


@frappe.whitelist(allow_guest=False)
def get_rider_cash_balance(rider_id):
    """
    Rider-app API: returns the current-week cash balance for the given rider.

    The "Cash Balance" shown in the app = total COD collected this week
    minus whatever has already been deposited (remaining_collection).

    API Path: GET /api/method/sindhiapp.rider.cash_wallet_api.get_rider_cash_balance
    Params:
        rider_id (str): e.g. "RIDER-260407-0004"

    Response (success):
    {
        "type": "success",
        "data": {
            "rider_id": "RIDER-260407-0004",
            "cash_balance": 722.0,          ← remaining_collection  (show in app)
            "required_collect": 922.0,      ← total COD this week
            "total_submitted": 200.0,       ← already deposited this week
            "week_start": "2026-05-11",
            "week_end":   "2026-05-17",
            "period":     "Week 20 - 2026"
        }
    }
    """
    try:
        if not rider_id:
            return json.dumps({"type": "error", "message": "rider_id is required"})

        rider_id = str(rider_id).strip()

        if not frappe.db.exists("Rider", rider_id):
            return json.dumps({"type": "error", "message": f"Rider {rider_id} not found"})

        # ── Resolve current payout week ───────────────────────────────────────
        try:
            from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week
            wk = get_current_payout_week()
            week_start = wk["week_start_date"]
            week_end   = wk["week_end_date"]
            period     = wk["period"]
        except Exception:
            today = date.today()
            week_start = str(today - timedelta(days=today.weekday()))
            week_end   = str(today + timedelta(days=6 - today.weekday()))
            period     = f"Week {today.isocalendar()[1]} - {today.year}"

        # ── Total COD collected by rider this week ────────────────────────────
        req_result = frappe.db.sql("""
            SELECT COALESCE(SUM(o.total_amount_payable), 0) AS total
            FROM `tabOrder` o
            LEFT JOIN `tabDelivery_History` dh ON dh.order_id = o.name
            WHERE o.assigned_rider = %s
              AND o.payment_status = 'Cash Collected'
              AND DATE(COALESCE(dh.date_time_delivery, o.delivery_date, o.creation))
                  BETWEEN %s AND %s
        """, (rider_id, week_start, week_end), as_dict=True)
        required_collect = float(req_result[0]["total"] or 0) if req_result else 0.0

        # ── Total already submitted this period ───────────────────────────────
        sub_result = frappe.db.sql("""
            SELECT COALESCE(SUM(amount_submitted), 0) AS total
            FROM `tabRider Cash Submission`
            WHERE rider_id = %s
              AND period    = %s
        """, (rider_id, period), as_dict=True)
        total_submitted = float(sub_result[0]["total"] or 0) if sub_result else 0.0

        # ── Use remaining_amount from DB if a submission record exists ────────
        rem_result = frappe.db.sql("""
            SELECT remaining_amount
            FROM `tabRider Cash Submission`
            WHERE rider_id = %s
              AND period    = %s
            ORDER BY creation DESC
            LIMIT 1
        """, (rider_id, period), as_dict=True)

        # ── Check if payout is Completed for this week ───────────────────────
        payout_completed_row = frappe.db.sql("""
            SELECT name FROM `tabRider Payout`
            WHERE rider_id        = %s
              AND week_start_date = %s
              AND week_end_date   = %s
              AND status          = 'Completed'
            LIMIT 1
        """, (rider_id, week_start, week_end), as_dict=True)

        if payout_completed_row:
            # Payout is Completed — pending cash has been settled via payout
            required_collect = 0.0

        if rem_result and not payout_completed_row:
            cash_balance = max(0.0, float(rem_result[0]["remaining_amount"] or 0))
        else:
            cash_balance = max(0.0, required_collect - total_submitted)

        return json.dumps({
            "type": "success",
            "data": {
                "rider_id":        rider_id,
                "cash_balance":    round(cash_balance, 2),
                "required_collect": round(required_collect, 2),
                "total_submitted": round(total_submitted, 2),
                "week_start":      week_start,
                "week_end":        week_end,
                "period":          period,
            }
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider Cash Balance Failed")
        return json.dumps({"type": "error", "message": f"Error: {str(e)}"})


@frappe.whitelist(allow_guest=False)
def get_rider_net_payout(rider_id):
    """
    Rider-app API: returns the net_payout for the CURRENT payout week of a rider.

    Priority:
      1. If a finalized tabRider Payout record exists for the current week → return it.
      2. Otherwise compute live earnings from tabDelivery_History for the current week.

    API Path: GET /api/method/sindhiapp.rider.cash_wallet_api.get_rider_net_payout
    Params:
        rider_id (str): e.g. "RIDER-260408-0001"

    Response (success):
    {
        "type": "success",
        "data": {
            "rider_id":        "RIDER-260408-0001",
            "payout_id":       "PAY2605-00242",   // null when live
            "total_earnings":  3808.94,
            "net_payout":      3808.94,
            "base_pay":        2300.0,
            "incentives":      0.0,
            "bonuses":         0.0,
            "cash_settlement": 0.0,
            "deductions":      0.0,
            "store_manager_deduction": 0.0,
            "period":          "Week 21 - 2026",
            "week_start":      "2026-05-25",
            "week_end":        "2026-05-31",
            "week_number":     21,
            "is_live":         true   // false when from finalized record
        }
    }
    """
    try:
        if not rider_id:
            return json.dumps({"type": "error", "message": "rider_id is required"})

        rider_id = str(rider_id).strip()

        if not frappe.db.exists("Rider", rider_id):
            return json.dumps({"type": "error", "message": f"Rider {rider_id} not found"})

        # ── 1. Resolve current payout week ───────────────────────────────────
        try:
            from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week
            wk = get_current_payout_week()
            cur_week_start  = wk["week_start_date"]
            cur_week_end    = wk["week_end_date"]
            cur_week_number = wk["week_number"]
            cur_period      = wk["period"]
        except Exception:
            today = date.today()
            cur_week_start  = str(today - timedelta(days=today.weekday()))
            cur_week_end    = str(today + timedelta(days=6 - today.weekday()))
            cur_week_number = today.isocalendar()[1]
            cur_period      = f"Week {cur_week_number} - {today.year}"

        # ── 2. Check for a finalized payout record for the current week ───────
        rows = frappe.db.sql("""
            SELECT
                name,
                period,
                week_start_date,
                week_end_date,
                net_payout,
                base_pay,
                incentives,
                bonuses,
                cash_settlement,
                deductions,
                store_manager_deduction
            FROM `tabRider Payout`
            WHERE rider_id = %s AND week_start_date = %s
            LIMIT 1
        """, (rider_id, cur_week_start), as_dict=True)

        if rows:
            # Finalized record exists for this week — return stored values
            r = rows[0]
            base_pay                = float(r.get("base_pay") or 0)
            incentives              = float(r.get("incentives") or 0)
            bonuses                 = float(r.get("bonuses") or 0)
            cash_settlement         = float(r.get("cash_settlement") or 0)
            deductions              = float(r.get("deductions") or 0)
            store_manager_deduction = float(r.get("store_manager_deduction") or 0)
            net_payout              = float(r.get("net_payout") or 0)
            total_earnings          = round(net_payout + deductions + store_manager_deduction - cash_settlement, 2)

            return json.dumps({
                "type": "success",
                "data": {
                    "rider_id":                rider_id,
                    "payout_id":               r.get("name"),
                    "total_earnings":          total_earnings,
                    "net_payout":              net_payout,
                    "base_pay":                base_pay,
                    "incentives":              incentives,
                    "bonuses":                 bonuses,
                    "cash_settlement":         cash_settlement,
                    "deductions":              deductions,
                    "store_manager_deduction": store_manager_deduction,
                    "period":                  r.get("period"),
                    "week_start":              str(r.get("week_start_date") or ""),
                    "week_end":                str(r.get("week_end_date") or ""),
                    "week_number":             cur_week_number,
                    "is_live":                 False,
                }
            })

        # ── 3. No finalized record yet — compute live from delivery history ───
        from frappe.utils import flt as _flt

        # Pay settings
        pay_settings = frappe.db.get_value(
            "Rider Pay Settings",
            {"is_active": 1},
            ["fixed_weekly_pay", "base_pay_per_km", "return_pay_per_km"],
            as_dict=True
        )
        fixed_weekly_pay  = _flt(pay_settings.get("fixed_weekly_pay",  2500) if pay_settings else 2500, 2)
        base_pay_per_km   = _flt(pay_settings.get("base_pay_per_km",   4)    if pay_settings else 4,    2)
        return_pay_per_km = _flt(pay_settings.get("return_pay_per_km", 2)    if pay_settings else 2,    2)

        # Distance earnings from delivery history
        dh_rows = frappe.db.sql("""
            SELECT
                COALESCE(SUM(actual_forward_distance),               0) AS total_fwd_km,
                COALESCE(SUM(COALESCE(actual_backward_distance, 0)), 0) AS total_bwd_km
            FROM `tabDelivery_History`
            WHERE rider_id = %s
              AND status = 'Delivered'
              AND DATE(date_time_delivery) BETWEEN %s AND %s
        """, (rider_id, cur_week_start, cur_week_end), as_dict=True)

        total_fwd_km = _flt(dh_rows[0]["total_fwd_km"] if dh_rows else 0, 3)
        total_bwd_km = _flt(dh_rows[0]["total_bwd_km"] if dh_rows else 0, 3)
        distance_earning = round(
            total_fwd_km * base_pay_per_km + total_bwd_km * return_pay_per_km, 2
        )

        # Ontime bonus
        ontime_bonus = 0.0
        try:
            ontime_settings = frappe.db.get_value(
                "Rider Ontime Bonus Settings",
                {"is_active": 1, "is_enabled": 1},
                ["bonus_per_delivery", "time_limit_minutes", "max_distance_km"],
                as_dict=True
            )
            if ontime_settings:
                bonus_per_del  = _flt(ontime_settings.get("bonus_per_delivery",  0))
                time_limit     = _flt(ontime_settings.get("time_limit_minutes",  30))
                max_dist       = _flt(ontime_settings.get("max_distance_km",     10))
                ot_row = frappe.db.sql("""
                    SELECT COUNT(*) AS qualifying
                    FROM `tabDelivery_History`
                    WHERE rider_id = %s
                      AND status = 'Delivered'
                      AND DATE(date_time_delivery) BETWEEN %s AND %s
                      AND actual_forward_time > 0
                      AND actual_forward_time <= %s
                      AND IFNULL(actual_forward_distance, 0) <= %s
                """, (rider_id, cur_week_start, cur_week_end, time_limit, max_dist), as_dict=True)
                ontime_bonus = round(_flt(ot_row[0].get("qualifying", 0)) * bonus_per_del, 2) if ot_row else 0.0
        except Exception:
            ontime_bonus = 0.0

        # Incentives / rating / referral / deductions from Rider Earnings
        re_row = frappe.db.sql("""
            SELECT incentives, rating_bonus, refer_earn, deductions
            FROM `tabRider Earnings`
            WHERE rider_id = %s AND week_no = %s
            ORDER BY modified DESC LIMIT 1
        """, (rider_id, cur_week_number), as_dict=True)

        incentives   = _flt(re_row[0].get("incentives",   0) if re_row else 0, 2)
        rating_bonus = _flt(re_row[0].get("rating_bonus", 0) if re_row else 0, 2)
        refer_earn   = _flt(re_row[0].get("refer_earn",   0) if re_row else 0, 2)
        deductions   = _flt(re_row[0].get("deductions",   0) if re_row else 0, 2)

        # Cash settlement: approved submissions for the current week period
        cs_row = frappe.db.sql("""
            SELECT COALESCE(SUM(amount_submitted), 0) AS total
            FROM `tabRider Cash Submission`
            WHERE rider_id = %s
              AND submission_date BETWEEN %s AND %s
              AND status = 'Approved'
        """, (rider_id, cur_week_start, cur_week_end), as_dict=True)
        cash_settlement = round(_flt(cs_row[0]["total"] if cs_row else 0, 2), 2)

        # SPR / shift bonus (identical logic to get_rider_earning_history_complete)
        spr_bonus = 0.0
        try:
            _active_shifts = frappe.db.sql("""
                SELECT shift_name, start_time, end_time, bonus_per_hour
                FROM `tabRider Shift Bonus`
                WHERE is_active = 1
                ORDER BY start_time ASC
            """, as_dict=True)
            for _sh in _active_shifts:
                def _fmt_t(t):
                    if hasattr(t, "total_seconds"):
                        s = int(t.total_seconds())
                        return f"{s // 3600:02d}:{(s % 3600) // 60:02d}"
                    return str(t)[:5]
                _st  = _fmt_t(_sh["start_time"])
                _et  = _fmt_t(_sh["end_time"])
                _bph = float(_sh.get("bonus_per_hour") or 0)
                _sh_res = frappe.db.sql("""
                    SELECT COALESCE(SUM(actual_forward_time), 0) AS mins
                    FROM `tabDelivery_History`
                    WHERE rider_id = %s
                      AND status = 'Delivered'
                      AND DATE(date_time_delivery) BETWEEN %s AND %s
                      AND actual_forward_time > 0
                      AND TIME(date_time_delivery) BETWEEN %s AND %s
                """, (rider_id, cur_week_start, cur_week_end,
                      _st + ":00", _et + ":00"), as_dict=True)
                _sh_mins = float(_sh_res[0]["mins"] if _sh_res else 0)
                spr_bonus += round((_sh_mins / 60) * _bph, 2)
            spr_bonus = round(spr_bonus, 2)
        except Exception:
            spr_bonus = 0.0

        # Cash mismatch deduction from pending wallet balance
        cw_pending = _flt(frappe.db.get_value("Rider Cash Wallet", {"rider_id": rider_id}, "pending") or 0, 2)
        cash_mismatch_deduction = round(abs(cw_pending), 2)

        bonuses          = round(ontime_bonus + spr_bonus + rating_bonus + refer_earn, 2)
        total_deductions = round(deductions + cash_mismatch_deduction, 2)
        total_earnings   = round(fixed_weekly_pay + distance_earning + incentives + bonuses + cash_settlement, 2)
        net_payout       = round(total_earnings - total_deductions, 2)

        return json.dumps({
            "type": "success",
            "data": {
                "rider_id":                rider_id,
                "payout_id":               None,
                "total_earnings":          total_earnings,
                "net_payout":              net_payout,
                "base_pay":                round(fixed_weekly_pay, 2),
                "incentives":              round(incentives, 2),
                "bonuses":                 bonuses,
                "cash_settlement":         cash_settlement,
                "deductions":              total_deductions,
                "store_manager_deduction": 0.0,
                "period":                  cur_period,
                "week_start":              cur_week_start,
                "week_end":                cur_week_end,
                "week_number":             cur_week_number,
                "is_live":                 True,
            }
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider Net Payout Failed")
        return json.dumps({"type": "error", "message": f"Error: {str(e)}"})


@frappe.whitelist(allow_guest=True)
def get_cash_wallet_activity_logs(rider_id=None):
    """
    Get activity logs for cash wallet - shows creation and modification history
    
    API Path: GET /api/method/sindhiapp.rider.cash_wallet_api.get_cash_wallet_activity_logs
    
    Parameters:
    - rider_id: Rider ID to get activity logs for
    
    Returns activity logs showing creation, modifications, and settlements
    """
    try:
        if not rider_id:
            return json.dumps({"type": "error", "message": "rider_id is required"})
        
        activities = []
        
        # Get rider creation info first
        try:
            rider_info = frappe.db.sql("""
                SELECT creation, modified, modified_by, owner, full_name
                FROM `tabRider`
                WHERE name = %s
            """, (rider_id,), as_dict=True)
            
            if rider_info:
                rider = rider_info[0]
                # Add rider creation activity
                activities.append({
                    "type": "rider",
                    "action": "created",
                    "timestamp": rider.creation,
                    "user": rider.owner or "System",
                    "message": f"Rider profile was created",
                    "icon": "fa-user-plus",
                    "color": "green"
                })
                
                # Add rider modification if different from creation
                if rider.modified and rider.creation and str(rider.modified) != str(rider.creation):
                    activities.append({
                        "type": "rider",
                        "action": "edited",
                        "timestamp": rider.modified,
                        "user": rider.modified_by or "System",
                        "message": f"Rider profile was updated",
                        "icon": "fa-user-edit",
                        "color": "blue"
                    })
        except:
            pass
        
        # Get cash submissions history
        try:
            submissions = frappe.db.sql("""
                SELECT 
                    name,
                    creation,
                    modified,
                    modified_by,
                    owner,
                    amount_submitted,
                    submission_date,
                    submission_time,
                    verified_by
                FROM `tabRider Cash Submission`
                WHERE rider_id = %s
                ORDER BY creation DESC
                LIMIT 20
            """, (rider_id,), as_dict=True)
            
            for s in submissions:
                # Add creation activity
                activities.append({
                    "type": "settlement",
                    "action": "created",
                    "timestamp": s.creation,
                    "user": s.owner or s.verified_by or "System",
                    "message": f"Cash settlement of ₹{float(s.amount_submitted or 0):,.0f} was submitted",
                    "icon": "fa-money",
                    "color": "green"
                })
                
                # Add modification if different from creation
                if s.modified and s.creation and str(s.modified) != str(s.creation):
                    activities.append({
                        "type": "settlement",
                        "action": "modified",
                        "timestamp": s.modified,
                        "user": s.modified_by or "System",
                        "message": f"Cash settlement record was updated",
                        "icon": "fa-edit",
                        "color": "blue"
                    })
        except:
            pass  # Table may not exist
        
        # Get wallet status changes from comments if available
        try:
            comments = frappe.db.sql("""
                SELECT 
                    creation,
                    owner,
                    content
                FROM `tabComment`
                WHERE reference_doctype = 'Rider Cash Wallet'
                AND reference_name = %s
                AND comment_type = 'Info'
                ORDER BY creation DESC
                LIMIT 10
            """, (rider_id,), as_dict=True)
            
            for c in comments:
                activities.append({
                    "type": "status_change",
                    "action": "updated",
                    "timestamp": c.creation,
                    "user": c.owner or "System",
                    "message": c.content or "Status was updated",
                    "icon": "fa-info-circle",
                    "color": "orange"
                })
        except:
            pass  # Comments table may not exist or have different structure
        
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
        frappe.log_error(message=str(e), title="Get Cash Wallet Activity Logs Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def toggle_cash_wallet_complete(rider_id, week_no, year, is_complete):
    """
    Lock or unlock cash collection for a rider for a specific payout week.

    When is_complete=1 the wallet is locked — no new cash submissions can be
    recorded for that rider/week until it is unlocked (is_complete=0).
    The lock is per-wallet-record, so it resets automatically each new week
    because a new wallet record is created for every payout week.

    API Path: POST /api/method/sindhiapp.rider.cash_wallet_api.toggle_cash_wallet_complete

    Parameters:
    - rider_id   : Rider ID (required)
    - week_no    : Payout week number (required)
    - year       : Year of the payout week (required)
    - is_complete: 1 to lock, 0 to unlock
    """
    try:
        if not rider_id or week_no is None or year is None:
            return json.dumps({
                "type": "error",
                "message": "rider_id, week_no, and year are required"
            })

        rider_id    = str(rider_id).strip()
        week_no     = int(week_no)
        year        = int(year)
        is_complete = int(is_complete)

        if is_complete not in (0, 1):
            return json.dumps({
                "type": "error",
                "message": "is_complete must be 0 or 1"
            })

        # Find the wallet record for this rider + week
        wallet = frappe.db.sql("""
            SELECT name, period, week_start_date, week_end_date
            FROM `tabRider Cash Wallet`
            WHERE rider_id = %s
              AND week_no  = %s
              AND (year = %s OR year = 0 OR year IS NULL)
            ORDER BY creation DESC
            LIMIT 1
        """, (rider_id, week_no, year), as_dict=True)

        if not wallet:
            # Create week-wise wallet row on-demand so admin can lock before first submission.
            week_start = None
            week_end = None
            period = f"Week {week_no} - {year}"
            try:
                weeks_payload = get_payout_weeks_for_cash_wallet(count=80)
                if weeks_payload and weeks_payload.get("success"):
                    for wk in (weeks_payload.get("weeks") or []):
                        if int(wk.get("week_no") or 0) == week_no and int(wk.get("year") or 0) == year:
                            week_start = wk.get("week_start_date")
                            week_end = wk.get("week_end_date")
                            break
            except Exception:
                pass

            try:
                period_month = datetime.strptime(week_start, "%Y-%m-%d").strftime("%m") if week_start else datetime.now().strftime("%m")
            except Exception:
                period_month = datetime.now().strftime("%m")

            wallet_name = f"RCW-{rider_id}-{year}-{period_month}-W{week_no}"
            rider_info = frappe.db.get_value(
                "Rider", rider_id, ["full_name", "city"], as_dict=True
            ) or {}

            frappe.db.sql("""
                INSERT INTO `tabRider Cash Wallet`
                    (name, rider_id, rider_name, city,
                     cod_collected, submitted, pending,
                     today_collection, this_week_collection,
                     total_orders, cod_orders, total_submissions,
                     status, verified_by, is_complete,
                     week_no, year, period_month,
                     week_start_date, week_end_date, period,
                     creation, modified, modified_by, owner, docstatus)
                VALUES
                    (%s, %s, %s, %s,
                     0, 0, 0,
                     0, 0,
                     0, 0, 0,
                     'Pending', '', %s,
                     %s, %s, %s,
                     %s, %s, %s,
                     NOW(), NOW(), 'Administrator', 'Administrator', 0)
            """, (
                wallet_name, rider_id,
                rider_info.get("full_name", ""),
                rider_info.get("city", ""),
                is_complete,
                week_no, year, period_month,
                week_start, week_end, period,
            ))
        else:
            wallet_name    = wallet[0]["name"]
            wallet_period  = wallet[0].get("period") or ""
            wallet_wstart  = wallet[0].get("week_start_date") or week_start
            wallet_wend    = wallet[0].get("week_end_date")   or week_end

            if is_complete == 1:
                # Sync live snapshot into stored fields so the auto-unlock logic
                # in get_cash_wallets only fires when NEW data arrives after this
                # lock, not immediately because stored values are stale.
                try:
                    live_cod = live_orders = live_submitted = 0
                    if wallet_wstart and wallet_wend:
                        cod_res = frappe.db.sql("""
                            SELECT COALESCE(SUM(o.total_amount_payable), 0) AS cod,
                                   COUNT(DISTINCT o.name)                   AS orders
                            FROM `tabOrder` o
                            LEFT JOIN `tabDelivery_History` dh ON dh.order_id = o.name
                            WHERE o.assigned_rider = %s
                              AND o.payment_status = 'Cash Collected'
                              AND DATE(COALESCE(dh.date_time_delivery, o.delivery_date, o.creation))
                                  BETWEEN %s AND %s
                        """, (rider_id, wallet_wstart, wallet_wend), as_dict=True)
                        if cod_res:
                            live_cod    = float(cod_res[0].get("cod")    or 0)
                            live_orders = int(float(cod_res[0].get("orders") or 0))
                    if wallet_period:
                        sub_res = frappe.db.sql("""
                            SELECT COALESCE(SUM(amount_submitted), 0) AS submitted
                            FROM `tabRider Cash Submission`
                            WHERE rider_id = %s AND period = %s
                        """, (rider_id, wallet_period), as_dict=True)
                        if sub_res:
                            live_submitted = float(sub_res[0].get("submitted") or 0)
                    frappe.db.sql("""
                        UPDATE `tabRider Cash Wallet`
                        SET is_complete   = 1,
                            cod_collected = %s,
                            total_orders  = %s,
                            cod_orders    = %s,
                            submitted     = %s,
                            pending       = GREATEST(0, %s - %s),
                            modified      = NOW()
                        WHERE name = %s
                    """, (live_cod, live_orders, live_orders,
                           live_submitted, live_cod, live_submitted,
                           wallet_name))
                except Exception:
                    # Fallback: just set the lock flag without snapshot sync
                    frappe.db.sql("""
                        UPDATE `tabRider Cash Wallet`
                        SET is_complete = 1, modified = NOW()
                        WHERE name = %s
                    """, (wallet_name,))
            else:
                frappe.db.sql("""
                    UPDATE `tabRider Cash Wallet`
                    SET is_complete = %s, modified = NOW()
                    WHERE name = %s
                """, (is_complete, wallet_name))

        # ── Activity log ─────────────────────────────────────────────────────
        try:
            actor = (
                'Auto (Scheduler)'
                if frappe.flags.get('in_scheduler')
                else (frappe.session.user
                      if frappe.session and frappe.session.user not in ('', 'Guest')
                      else 'Administrator')
            )
            action_label = 'locked' if is_complete == 1 else 'unlocked'
            frappe.db.sql("""
                INSERT INTO `tabComment`
                    (name, comment_type, reference_doctype, reference_name,
                     content, owner, creation, modified, modified_by, docstatus)
                VALUES (%s, 'Info', 'Rider Cash Wallet', %s, %s, %s, NOW(), NOW(), 'Administrator', 0)
            """, (
                frappe.generate_hash(length=10), rider_id,
                f'Cash wallet {action_label} for Week {week_no} ({year})',
                actor
            ))
        except Exception:
            pass

        frappe.db.commit()

        action = "locked" if is_complete == 1 else "unlocked"
        return json.dumps({
            "type": "success",
            "message": f"Cash wallet {action} successfully for rider {rider_id} week {week_no}",
            "data": {
                "wallet_id":   wallet_name,
                "rider_id":    rider_id,
                "week_no":     week_no,
                "year":        year,
                "is_complete": is_complete
            }
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Toggle Cash Wallet Complete Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def lock_all_cash_wallets_for_week(week_no, year, is_complete=1):
    """
    Lock all rider cash wallets for a given week/year.
    This is used by the universal checkbox on Cash Wallet list page.
    """
    try:
        if week_no is None or year is None:
            return json.dumps({
                "type": "error",
                "message": "week_no and year are required"
            })

        week_no = int(week_no)
        year = int(year)
        is_complete = int(is_complete)

        if is_complete != 1:
            return json.dumps({
                "type": "error",
                "message": "Only lock operation is allowed for this endpoint"
            })

        week_start = None
        week_end = None
        weeks_payload = get_payout_weeks_for_cash_wallet(count=80)
        if weeks_payload and weeks_payload.get("success"):
            for wk in (weeks_payload.get("weeks") or []):
                if int(wk.get("week_no") or 0) == week_no and int(wk.get("year") or 0) == year:
                    week_start = wk.get("week_start_date")
                    week_end = wk.get("week_end_date")
                    break

        rider_ids = set()

        wallet_riders = frappe.db.sql("""
            SELECT DISTINCT rider_id
            FROM `tabRider Cash Wallet`
            WHERE week_no = %s
              AND (year = %s OR year = 0 OR year IS NULL)
              AND rider_id IS NOT NULL
              AND rider_id != ''
        """, (week_no, year), as_dict=True)
        for row in wallet_riders:
            rider_ids.add(str(row.get("rider_id") or "").strip())

        if week_start and week_end:
            cod_riders = frappe.db.sql("""
                SELECT DISTINCT o.assigned_rider AS rider_id
                FROM `tabOrder` o
                LEFT JOIN `tabDelivery_History` dh ON dh.order_id = o.name
                WHERE o.payment_status = 'Cash Collected'
                  AND o.assigned_rider IS NOT NULL
                  AND o.assigned_rider != ''
                  AND DATE(COALESCE(dh.date_time_delivery, o.delivery_date, o.creation))
                      BETWEEN %s AND %s
            """, (week_start, week_end), as_dict=True)
            for row in cod_riders:
                rider_ids.add(str(row.get("rider_id") or "").strip())

        rider_ids = [r for r in rider_ids if r]
        if not rider_ids:
            return json.dumps({
                "type": "success",
                "message": "No rider cash wallets found to lock for this week",
                "data": {"locked_count": 0}
            })

        locked_count = 0
        failures = []
        for rider_id in rider_ids:
            try:
                resp = toggle_cash_wallet_complete(rider_id, week_no, year, 1)
                parsed = json.loads(resp) if isinstance(resp, str) else resp
                if parsed.get("type") == "success":
                    locked_count += 1
                else:
                    failures.append({"rider_id": rider_id, "message": parsed.get("message", "Unknown error")})
            except Exception as row_err:
                failures.append({"rider_id": rider_id, "message": str(row_err)})

        if failures:
            return json.dumps({
                "type": "success",
                "message": f"Locked {locked_count} wallet(s). {len(failures)} wallet(s) failed.",
                "data": {
                    "locked_count": locked_count,
                    "failed_count": len(failures),
                    "failures": failures[:20]
                }
            })

        return json.dumps({
            "type": "success",
            "message": f"Locked all cash wallets for Week {week_no} ({year}) successfully",
            "data": {"locked_count": locked_count}
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Lock All Cash Wallets For Week Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def are_all_cash_wallets_locked_for_week(week_no, year):
    """
    Returns whether all cash-settlement wallets are locked for a given payout week.
    Used by Payout Management before generating payouts.
    """
    try:
        if week_no is None or year is None:
            return json.dumps({
                "type": "error",
                "message": "week_no and year are required"
            })

        week_no = int(week_no)
        year = int(year)

        # Only check existing wallet records — not live COD orders.
        # The lock operation (lock_all_cash_wallets_for_week) already creates wallet
        # records for every COD rider at the time of locking.  Pulling fresh COD
        # orders here would add riders who placed orders AFTER the lock, making the
        # checkbox flip back to unchecked on every hard refresh even though the lock
        # was genuinely complete.
        total_result = frappe.db.sql("""
            SELECT COUNT(DISTINCT rider_id) AS total_count
            FROM `tabRider Cash Wallet`
            WHERE week_no = %s
              AND (year = %s OR year = 0 OR year IS NULL)
              AND rider_id IS NOT NULL
              AND rider_id != ''
        """, (week_no, year), as_dict=True)

        total_count = int((total_result[0].get("total_count") if total_result else 0) or 0)

        if total_count == 0:
            return json.dumps({
                "type": "success",
                "data": {
                    "all_locked": True,
                    "total_wallets": 0,
                    "locked_wallets": 0,
                    "unlocked_wallets": 0,
                }
            })

        locked_result = frappe.db.sql("""
            SELECT COUNT(DISTINCT rider_id) AS locked_count
            FROM `tabRider Cash Wallet`
            WHERE week_no = %s
              AND (year = %s OR year = 0 OR year IS NULL)
              AND is_complete = 1
              AND rider_id IS NOT NULL
              AND rider_id != ''
        """, (week_no, year), as_dict=True)

        locked_count = int((locked_result[0].get("locked_count") if locked_result else 0) or 0)
        unlocked_count = max(0, total_count - locked_count)

        return json.dumps({
            "type": "success",
            "data": {
                "all_locked": locked_count >= total_count,
                "total_wallets": total_count,
                "locked_wallets": locked_count,
                "unlocked_wallets": unlocked_count,
            }
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Check Cash Wallet Lock Status Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error: {str(e)}"
        })


def auto_lock_and_refresh_cash_wallets_end_of_week():
    """
    Scheduled daily — runs BEFORE auto_complete_week_payouts.

    On the payout week's last day (today >= week_end_date):
      1. Locks all unlocked cash wallets for the closing week so that every
         rider's pending cash balance is finalised.
      2. Refreshes cash_mismatch_deduction + net_payout on every non-Completed
         Rider Payout row for the closing week so auto_complete_week_payouts
         sees accurate figures at completion time.

    The lock step is skipped if all wallets are already locked (respects
    manual admin decisions and avoids fighting auto-unlock on re-runs).
    The payout-refresh step always executes (idempotent).
    """
    try:
        from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week
        from frappe.utils import getdate

        today = date.today()
        week_info = get_current_payout_week()
        week_end_date_str = str(week_info['week_end_date'])
        week_end_date = getdate(week_end_date_str)
        week_no = week_info['week_number']
        year = week_info['year']

        # Only process on / after the week's final day (mirrors auto_complete_week_payouts guard)
        if today < week_end_date:
            return

        # ── Step 1: Lock all unlocked cash wallets ──────────────────────────
        # Skip if everything is already locked so we don't fight the auto-unlock
        # mechanism on subsequent daily runs after the initial end-of-week lock.
        check_raw = are_all_cash_wallets_locked_for_week(week_no, year)
        check_data = json.loads(check_raw) if isinstance(check_raw, str) else check_raw
        all_already_locked = (
            check_data.get('type') == 'success' and
            check_data.get('data', {}).get('all_locked')
        )

        locked_count = 0
        if not all_already_locked:
            lock_raw = lock_all_cash_wallets_for_week(week_no, year, is_complete=1)
            lock_data = json.loads(lock_raw) if isinstance(lock_raw, str) else lock_raw
            if lock_data.get('type') == 'success':
                locked_count = lock_data.get('data', {}).get('locked_count', 0)

        # ── Step 2: Refresh cash_mismatch_deduction in non-Completed payouts ──
        payouts = frappe.db.sql("""
            SELECT name, rider_id, base_pay, distance_earning, incentives, bonuses,
                   leave_deduction, other_deduction, store_manager_deduction
            FROM `tabRider Payout`
            WHERE week_end_date = %s
              AND status != 'Completed'
        """, (week_end_date_str,), as_dict=True)

        refreshed_count = 0
        for p in payouts:
            try:
                wallet = frappe.db.sql("""
                    SELECT COALESCE(pending, 0) AS pending
                    FROM `tabRider Cash Wallet`
                    WHERE rider_id = %s
                      AND week_no = %s
                      AND (year = %s OR year = 0 OR year IS NULL)
                    ORDER BY creation DESC
                    LIMIT 1
                """, (p.rider_id, week_no, year), as_dict=True)

                cash_ded  = round(abs(float((wallet[0].get('pending') if wallet else 0) or 0)), 2)
                leave_ded = float(p.leave_deduction or 0)
                other_ded = float(p.other_deduction or 0)
                store_ded = float(p.store_manager_deduction or 0)
                total_ded = round(leave_ded + cash_ded + other_ded + store_ded, 2)

                base = float(p.base_pay or 0)
                dist = float(p.distance_earning or 0)
                inc  = float(p.incentives or 0)
                bon  = float(p.bonuses or 0)
                net  = round(base + dist + inc + bon - total_ded, 2)

                frappe.db.sql("""
                    UPDATE `tabRider Payout`
                    SET cash_mismatch_deduction = %s,
                        total_deductions        = %s,
                        deductions              = %s,
                        net_payout              = %s,
                        modified                = NOW()
                    WHERE name = %s
                """, (cash_ded, total_ded, total_ded, net, p.name))
                refreshed_count += 1

                # Log in payout activity timeline
                try:
                    frappe.db.sql("""
                        INSERT INTO `tabComment`
                            (name, comment_type, reference_doctype, reference_name,
                             content, owner, creation, modified, modified_by, docstatus)
                        VALUES (%s, 'Info', 'Rider Payout', %s, %s,
                                'Auto (Scheduler)', NOW(), NOW(), 'Administrator', 0)
                    """, (
                        frappe.generate_hash(length=10), p.name,
                        f'Deductions refreshed by end-of-week scheduler '
                        f'\u2014 cash pending \u20b9{cash_ded:,.0f}, net payout \u20b9{net:,.0f}'
                    ))
                except Exception:
                    pass

            except Exception as row_err:
                frappe.log_error(
                    message=f"Failed to refresh payout {p.name} for rider {p.rider_id}: {str(row_err)}",
                    title="Auto Lock Cash Wallets — Payout Refresh Row Error"
                )

        if refreshed_count > 0 or locked_count > 0:
            frappe.db.commit()

        frappe.log_error(
            message=(
                f"Auto end-of-week cash wallet lock complete for "
                f"Week {week_no} ({year}) on {today}. "
                f"Wallets locked: {locked_count}. "
                f"Payouts refreshed: {refreshed_count}."
            ),
            title="Auto Lock Cash Wallets End Of Week"
        )

    except Exception as e:
        frappe.log_error(message=str(e), title="Auto Lock Cash Wallets End Of Week Failed")
