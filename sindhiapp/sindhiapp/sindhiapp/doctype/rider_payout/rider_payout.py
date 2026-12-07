# Copyright (c) 2026, Sindhiapp and contributors
# For license information, please see license.txt

import frappe
import calendar
from frappe.model.document import Document
from datetime import datetime
from frappe.utils import flt
from sindhiapp.sindhiapp.utils.payout_week_calculator import get_payout_week_for_datetime, get_deliveries_for_payout_week


def _get_week_distance_and_earning(rider_id, week_start, week_end, base_pay_per_km, return_pay_per_km=2):
    """
    Returns (total_deliveries, total_distance_km, distance_earning) using
    actual GPS-tracked forward + backward distance.
    Forward km billed at base_pay_per_km, backward km at return_pay_per_km.
    Uses date_time_delivery (consistent with Rider Earnings page).
    """
    rows = frappe.db.sql("""
        SELECT
            COUNT(*) as total_deliveries,
            COALESCE(SUM(actual_forward_distance), 0) as total_fwd_km,
            COALESCE(SUM(COALESCE(actual_backward_distance, 0)), 0) as total_bwd_km
        FROM `tabDelivery_History`
        WHERE rider_id = %(rider_id)s
            AND status = 'Delivered'
            AND DATE(date_time_delivery) BETWEEN %(week_start)s AND %(week_end)s
    """, {'rider_id': rider_id, 'week_start': week_start, 'week_end': week_end}, as_dict=True)
    total_deliveries = rows[0]['total_deliveries'] if rows else 0
    total_fwd_km = flt(rows[0]['total_fwd_km'] if rows else 0, 4)
    total_bwd_km = flt(rows[0]['total_bwd_km'] if rows else 0, 4)
    total_distance_km = round(total_fwd_km + total_bwd_km, 4)
    distance_earning = round(total_fwd_km * base_pay_per_km + total_bwd_km * return_pay_per_km, 2)
    return total_deliveries, total_distance_km, distance_earning


def _get_week_ontime_bonus(rider_id, week_start, week_end):
    """
    Calculates on-time bonus for a specific week using actual_forward_time from DB.
    Uses date_time_delivery (consistent with Rider Earnings page).
    """
    try:
        ontime_settings = frappe.db.get_value(
            "Rider Ontime Bonus Settings",
            {"is_active": 1, "is_enabled": 1},
            ["bonus_per_delivery", "time_limit_minutes", "max_distance_km"],
            as_dict=True
        )
        if not ontime_settings:
            return 0
        bonus_per_delivery = flt(ontime_settings.get('bonus_per_delivery', 0))
        time_limit = flt(ontime_settings.get('time_limit_minutes', 30))
        max_distance = flt(ontime_settings.get('max_distance_km', 110))
        result = frappe.db.sql("""
            SELECT COUNT(*) as qualifying
            FROM `tabDelivery_History`
            WHERE rider_id = %(rider_id)s
                AND status = 'Delivered'
                AND DATE(date_time_delivery) BETWEEN %(week_start)s AND %(week_end)s
                AND actual_forward_time > 0
                AND actual_forward_time <= %(time_limit)s
                AND IFNULL(actual_forward_distance, 0) <= %(max_distance)s
        """, {
            'rider_id': rider_id, 'week_start': week_start, 'week_end': week_end,
            'time_limit': time_limit, 'max_distance': max_distance
        }, as_dict=True)
        qualifying = flt(result[0].get('qualifying', 0)) if result else 0
        return round(qualifying * bonus_per_delivery, 2)
    except Exception:
        return 0


def _get_week_shift_bonus(rider_id, week_start, week_end):
    """
    Calculates shift bonus for a specific week using tabRider Shift Bonus schedules.
    Matches TIME(date_time_delivery) against shift time ranges (consistent with Rider Earnings page).
    """
    try:
        active_shifts = frappe.db.sql("""
            SELECT shift_name, start_time, end_time, bonus_per_hour
            FROM `tabRider Shift Bonus`
            WHERE is_active = 1
        """, as_dict=True)
        if not active_shifts:
            return 0

        def _fmt_time(t):
            if hasattr(t, 'total_seconds'):
                secs = int(t.total_seconds())
                return f"{secs // 3600:02d}:{(secs % 3600) // 60:02d}:00"
            return str(t)[:8] if len(str(t)) >= 8 else str(t) + ":00"

        total = 0.0
        for shift in active_shifts:
            st = _fmt_time(shift['start_time'])
            et = _fmt_time(shift['end_time'])
            bph = flt(shift['bonus_per_hour'], 2)
            result = frappe.db.sql("""
                SELECT COALESCE(SUM(actual_forward_time), 0) AS total_mins
                FROM `tabDelivery_History`
                WHERE rider_id = %s
                  AND status = 'Delivered'
                  AND actual_forward_time > 0
                  AND DATE(date_time_delivery) BETWEEN %s AND %s
                  AND TIME(date_time_delivery) BETWEEN %s AND %s
            """, (rider_id, week_start, week_end, st, et), as_dict=True)
            total_mins = flt(result[0]['total_mins'] if result else 0, 2)
            total += round((total_mins / 60) * bph, 2)
        return round(total, 2)
    except Exception:
        return 0


def _get_week_weekly_incentive(rider_id, week_start, week_end):
    """
    Calculate weekly milestone incentive for the week.
    Checks delivery count + distance against tabRider Weekly Milestone tiers.
    Returns the highest achieved milestone's incentive_amount (or 0 if none achieved).
    """
    try:
        rows = frappe.db.sql("""
            SELECT
                COUNT(*) AS delivery_count,
                COALESCE(SUM(actual_forward_distance), 0) AS total_km
            FROM `tabDelivery_History`
            WHERE rider_id = %s
              AND status = 'Delivered'
              AND DATE(date_time_delivery) BETWEEN %s AND %s
        """, (rider_id, week_start, week_end), as_dict=True)
        if not rows:
            return 0
        delivery_count = int(rows[0].get('delivery_count') or 0)
        total_km = flt(rows[0].get('total_km') or 0, 2)

        # tabRider Weekly Milestone has delivery_count and incentive_amount
        milestones = frappe.db.sql("""
            SELECT delivery_count, incentive_amount
            FROM `tabRider Weekly Milestone`
            ORDER BY delivery_count DESC
        """, as_dict=True)

        for m in milestones:
            required = int(m.get('delivery_count') or 0)
            if delivery_count >= required:
                return flt(m.get('incentive_amount') or 0, 2)
        return 0
    except Exception:
        return 0


def _get_period_cash_settlement(rider_id, period):
    """
    Get total cash submitted by rider for the current week period from tabRider Cash Submission.
    """
    try:
        result = frappe.db.sql("""
            SELECT COALESCE(SUM(amount_submitted), 0) AS total
            FROM `tabRider Cash Submission`
            WHERE rider_id = %s AND period = %s
        """, (rider_id, period), as_dict=True)
        return flt(result[0]['total'] if result else 0, 2)
    except Exception:
        return 0


class RiderPayout(Document):
    def before_save(self):
        # Auto-calculate week information if not set
        if not self.week_number or not self.week_start_date:
            self.auto_calculate_week_info()
        
        # Calculate net payout (cash_settlement stored separately, not added to net)
        self.net_payout = (
            (self.base_pay or 0) +
            (self.distance_earning or 0) +
            (self.incentives or 0) + 
            (self.bonuses or 0) -
            (self.deductions or 0) - 
            (self.store_manager_deduction or 0)
        )
    
    def validate(self):
        # Ensure net payout is not negative
        if self.net_payout < 0:
            self.net_payout = 0
    
    def auto_calculate_week_info(self):
        """
        Auto-calculate week number, period, and week dates based on current date
        Uses payout schedule settings (Monday-Sunday, etc.)
        """
        try:
            # Use scheduled_date if available, otherwise use current date
            reference_date = self.scheduled_date or datetime.now()
            
            # Get week information
            week_info = get_payout_week_for_datetime(reference_date)
            
            # Set fields
            self.week_number = week_info['week_number']
            self.period = week_info['period']
            self.week_start_date = week_info['week_start_date']
            self.week_end_date = week_info['week_end_date']
            
            frappe.logger().info(f"Auto-calculated week info for payout: {week_info}")
        except Exception as e:
            frappe.log_error(f"Error auto-calculating week info: {str(e)}", "Payout Week Calculation Error")


@frappe.whitelist()
def get_week_deliveries(rider_id, week_number, year):
    """
    API endpoint to get deliveries for a specific week
    
    Args:
        rider_id: Rider ID
        week_number: Week number
        year: Year
    
    Returns:
        dict: Deliveries and summary
    """
    return get_deliveries_for_payout_week(rider_id, week_number, year)


@frappe.whitelist()
def auto_populate_payout_from_week(rider_id, week_number, year):
    """
    Auto-populate payout form with data from a specific week
    
    Args:
        rider_id: Rider ID
        week_number: Week number
        year: Year
    
    Returns:
        dict: Pre-filled payout data
    """
    try:
        # Get week deliveries and summary
        week_data = get_deliveries_for_payout_week(rider_id, week_number, year)
        
        if not week_data.get('success'):
            return {'success': False, 'message': 'Failed to fetch week data'}
        
        # Get rider details
        rider = frappe.get_doc("Rider", rider_id)
        
        # Prepare payout data
        payout_data = {
            'rider_id': rider_id,
            'rider_name': rider.full_name,
            'city': rider.city,
            'week_number': week_number,
            'period': week_data['week_info']['period'],
            'week_start_date': week_data['week_info']['week_start_date'],
            'week_end_date': week_data['week_info']['week_end_date'],
            'total_orders': week_data['summary']['total_deliveries'],
            'total_distance_km': week_data['summary']['total_distance_km'],
            'distance_km': week_data['summary']['total_distance_km'],
            'distance_earning': week_data['summary']['total_km_earning'],
            'fixed_amount': week_data['summary']['fixed_weekly_pay'],
            'rate_per_km': week_data['summary']['base_pay_per_km'],
            'base_pay': week_data['summary']['fixed_weekly_pay'] + week_data['summary']['total_km_earning'],
            'ontime_deliveries': week_data['summary']['ontime_deliveries']
        }
        
        return {
            'success': True,
            'payout_data': payout_data,
            'deliveries': week_data['deliveries']
        }
    except Exception as e:
        frappe.log_error(f"Error auto-populating payout: {str(e)}", "Payout Auto-Populate Error")
        return {
            'success': False,
            'message': str(e)
        }


@frappe.whitelist()
def get_rider_week_earnings(rider_id, period, month):
    """
    Get rider's earnings for a specific week and month
    Fetches data from Rider Earnings table and Delivery History
    
    Args:
        rider_id: Rider ID (e.g., "RIDER-260415-0001")
        period: Week period (e.g., "Week 4")
        month: Month and year (e.g., "Apr 2026")
    
    Returns:
        dict: Earnings breakdown including distance, bonuses, and incentives
    """
    try:
        from sindhiapp.sindhiapp.utils.payout_week_calculator import get_week_boundaries
        from sindhiapp.sindhiapp.doctype.payout_schedule_settings.payout_schedule_settings import get_payout_schedule_settings
        
        frappe.logger().info(f"get_rider_week_earnings called with: rider_id={rider_id}, period={period}, month={month}")
        
        # Parse period to get week number
        if not period or 'Week' not in period:
            error_msg = f'Invalid period format. Expected "Week X", got: {period}'
            frappe.logger().error(error_msg)
            return {'success': False, 'message': error_msg}
        
        week_number = int(period.split('Week')[1].strip().split()[0])
        frappe.logger().info(f"Parsed week_number: {week_number}")
        
        # Parse month to get year
        if not month:
            error_msg = 'Month is required'
            frappe.logger().error(error_msg)
            return {'success': False, 'message': error_msg}
        
        # Extract year from month string (e.g., "Apr 2026" -> 2026)
        try:
            year = int(month.split()[-1])
            frappe.logger().info(f"Parsed year: {year}")
        except:
            year = datetime.now().year
            frappe.logger().info(f"Failed to parse year from '{month}', using current year: {year}")
        
        # Get payout schedule settings
        schedule_response = get_payout_schedule_settings()
        schedule_settings = schedule_response.get('data') if schedule_response.get('success') else None
        frappe.logger().info(f"Schedule settings: {schedule_settings}")
        
        # Get week boundaries
        week_boundaries = get_week_boundaries(week_number, year, schedule_settings)
        week_start = week_boundaries['week_start_date']
        week_end = week_boundaries['week_end_date']
        frappe.logger().info(f"Week boundaries: {week_start} to {week_end}")
        
        # Get pay settings
        pay_settings = frappe.db.get_value(
            "Rider Pay Settings",
            {"is_active": 1},
            ["fixed_weekly_pay", "base_pay_per_km", "return_pay_per_km"],
            as_dict=True
        )
        
        fixed_amount = pay_settings.get('fixed_weekly_pay', 2500) if pay_settings else 2500
        base_pay_per_km = pay_settings.get('base_pay_per_km', 5) if pay_settings else 5
        return_pay_per_km = pay_settings.get('return_pay_per_km', 2) if pay_settings else 2
        
        # Query deliveries using actual GPS-tracked forward + backward distance
        total_deliveries, total_distance_km, distance_earning = _get_week_distance_and_earning(
            rider_id, week_start, week_end, base_pay_per_km, return_pay_per_km
        )
        
        # Calculate on-time bonus dynamically for this week
        ontime_bonus = _get_week_ontime_bonus(rider_id, week_start, week_end)
        
        # Get other bonuses from Rider Earnings (shift, rating, referral, weekly incentive not in delivery history)
        earnings_data = frappe.db.sql("""
            SELECT 
                shift_bonus,
                rating_bonus,
                refer_earn as referral_incentive,
                incentives as weekly_incentive
            FROM `tabRider Earnings`
            WHERE rider_id = %(rider_id)s
            LIMIT 1
        """, {'rider_id': rider_id}, as_dict=True)
        
        if earnings_data:
            shift_bonus = earnings_data[0].get('shift_bonus', 0) or 0
            rating_bonus = earnings_data[0].get('rating_bonus', 0) or 0
            referral_incentive = earnings_data[0].get('referral_incentive', 0) or 0
            weekly_incentive = earnings_data[0].get('weekly_incentive', 0) or 0
        else:
            shift_bonus = 0
            rating_bonus = 0
            referral_incentive = 0
            weekly_incentive = 0
        
        frappe.logger().info(f"Deliveries found: {total_deliveries}, Distance: {total_distance_km} km, Distance earning: {distance_earning}")
        frappe.logger().info(f"Bonuses - Ontime: {ontime_bonus}, Shift: {shift_bonus}, Rating: {rating_bonus}, Referral: {referral_incentive}, Weekly: {weekly_incentive}")
        
        result = {
            'success': True,
            'data': {
                'distance_earning': distance_earning,
                'ontime_bonus': ontime_bonus,
                'shift_bonus': shift_bonus,
                'rating_bonus': rating_bonus,
                'weekly_incentive': weekly_incentive,
                'referral_incentive': referral_incentive,
                'total_deliveries': total_deliveries,
                'total_distance_km': total_distance_km,
                'fixed_amount': fixed_amount,
                'week_info': {
                    'week_number': week_number,
                    'week_start_date': week_start,
                    'week_end_date': week_end,
                    'period': period
                }
            }
        }
        
        frappe.logger().info(f"Returning result: {result}")
        return result
        
    except Exception as e:
        frappe.log_error(str(e), "Get Rider Week Earnings Error")
        frappe.logger().error(f"Exception in get_rider_week_earnings: {str(e)}")
        return {
            'success': False,
            'message': f"Error fetching week earnings: {str(e)}"
        }


@frappe.whitelist()
def get_rider_earnings_by_month_week(rider_id, week_of_month, month, year):
    """
    Get rider's earnings by specifying week number within a month (e.g., Week 4 of Apr 2026)
    This calculates the actual ISO week number and fetches data
    
    Args:
        rider_id: Rider ID
        week_of_month: Week number within month (1-5, e.g., "4" for Week 4)
        month: Month name (e.g., "Apr" or "April")
        year: Year (e.g., "2026")
    
    Returns:
        dict: Complete earnings data with week info
    """
    try:
        from sindhiapp.sindhiapp.utils.payout_week_calculator import get_payout_week_for_datetime, get_week_boundaries
        from sindhiapp.sindhiapp.doctype.payout_schedule_settings.payout_schedule_settings import get_payout_schedule_settings
        from datetime import datetime
        import calendar
        
        frappe.logger().info(f"get_rider_earnings_by_month_week: rider={rider_id}, week_of_month={week_of_month}, month={month}, year={year}")
        
        # Parse year
        year_int = int(year)
        week_of_month_int = int(week_of_month)
        
        # Parse month name to month number
        month_abbr = month[:3]  # Get first 3 letters (e.g., "Apr")
        month_number = datetime.strptime(month_abbr, "%b").month
        
        frappe.logger().info(f"Parsed: year={year_int}, month_number={month_number}, week_of_month={week_of_month_int}")
        
        # Get payout schedule settings
        schedule_response = get_payout_schedule_settings()
        schedule_settings = schedule_response.get('data') if schedule_response.get('success') else None
        
        # Calculate the target date: find the week-start-day that falls inside the
        # week-of-month range, using the configured week_start_day (not hardcoded Monday).
        # Week N of month = day range [(N-1)*7+1 .. N*7].
        WEEKDAY_MAP = {
            'Monday': 0, 'Tuesday': 1, 'Wednesday': 2, 'Thursday': 3,
            'Friday': 4, 'Saturday': 5, 'Sunday': 6
        }
        week_start_weekday = WEEKDAY_MAP.get(
            (schedule_settings or {}).get('week_start_day', 'Monday'), 0
        )
        range_start_day = (week_of_month_int - 1) * 7 + 1  # e.g. 15 for Week 3
        month_last_day = calendar.monthrange(year_int, month_number)[1]
        target_date = None
        for d in range(range_start_day, range_start_day + 7):
            day = min(d, month_last_day)
            candidate = datetime(year_int, month_number, day)
            if candidate.weekday() == week_start_weekday:
                target_date = candidate
                break
        if target_date is None:
            # Fallback: use middle of range
            target_date = datetime(year_int, month_number, min(range_start_day + 3, month_last_day))
        
        frappe.logger().info(f"Target date for Week {week_of_month_int} of month: {target_date.date()}")
        
        # Get the payout week for this date
        week_info = get_payout_week_for_datetime(target_date, schedule_settings)
        actual_week_number = week_info['week_number']
        week_start = week_info['week_start_date']
        week_end = week_info['week_end_date']
        
        frappe.logger().info(f"Calculated actual week number: {actual_week_number}, boundaries: {week_start} to {week_end}")
        
        # Get pay settings
        pay_settings = frappe.db.get_value(
            "Rider Pay Settings",
            {"is_active": 1},
            ["fixed_weekly_pay", "base_pay_per_km", "return_pay_per_km"],
            as_dict=True
        ) or {}
        fixed_amount      = flt(pay_settings.get('fixed_weekly_pay') or 0, 2)
        base_pay_per_km   = flt(pay_settings.get('base_pay_per_km') or 0, 2)
        return_pay_per_km = flt(pay_settings.get('return_pay_per_km') or 0, 2)

        # Per-component active flags (columns added via ALTER TABLE — use raw SQL)
        try:
            _ps_flags = frappe.db.sql(
                "SELECT fixed_pay_active, base_pay_forward_active, base_pay_return_active "
                "FROM `tabRider Pay Settings` WHERE is_active=1 LIMIT 1",
                as_dict=True
            )
            _pf = _ps_flags[0] if _ps_flags else {}
        except Exception:
            _pf = {}
        _fixed_active = int(_pf['fixed_pay_active'])        if _pf.get('fixed_pay_active')        is not None else 1
        _fwd_active   = int(_pf['base_pay_forward_active']) if _pf.get('base_pay_forward_active') is not None else 1
        _ret_active   = int(_pf['base_pay_return_active'])  if _pf.get('base_pay_return_active')  is not None else 1
        if not _fixed_active:
            fixed_amount = 0.0
        if not _fwd_active:
            base_pay_per_km = 0.0
        if not _ret_active:
            return_pay_per_km = 0.0

        # All earnings calculated week-specifically using date_time_delivery
        total_deliveries, total_distance_km, distance_earning = _get_week_distance_and_earning(
            rider_id, week_start, week_end, base_pay_per_km, return_pay_per_km
        )
        ontime_bonus    = _get_week_ontime_bonus(rider_id, week_start, week_end)
        shift_bonus     = _get_week_shift_bonus(rider_id, week_start, week_end)
        weekly_incentive = _get_week_weekly_incentive(rider_id, week_start, week_end)
        cash_settlement = _get_period_cash_settlement(rider_id, week_info['period'])

        # rating_bonus and referral_incentive: fetch from the rider's Rider Earnings doc
        # for this month (these values are not stored per-week in delivery history)
        month_name_full = datetime(year_int, month_number, 1).strftime('%B')  # e.g. "May"
        earnings_doc = frappe.db.sql("""
            SELECT rating_bonus, refer_earn
            FROM `tabRider Earnings`
            WHERE rider_id = %(rider_id)s
              AND (period_month LIKE %(month_pattern)s OR period_month = %(month_num)s)
            ORDER BY modified DESC
            LIMIT 1
        """, {
            'rider_id': rider_id,
            'month_pattern': f"%{month_abbr}%",
            'month_num': str(month_number)
        }, as_dict=True)

        rating_bonus       = flt(earnings_doc[0].get('rating_bonus') or 0, 2) if earnings_doc else 0
        referral_incentive = flt(earnings_doc[0].get('refer_earn') or 0, 2) if earnings_doc else 0
        
        frappe.logger().info(f"Results: deliveries={total_deliveries}, distance={total_distance_km} km, earning={distance_earning}")
        
        return {
            'success': True,
            'data': {
                'distance_earning': distance_earning,
                'ontime_bonus': ontime_bonus,
                'shift_bonus': shift_bonus,
                'rating_bonus': rating_bonus,
                'weekly_incentive': weekly_incentive,
                'referral_incentive': referral_incentive,
                'cash_settlement': cash_settlement,
                'total_deliveries': total_deliveries,
                'total_distance_km': total_distance_km,
                'fixed_amount': fixed_amount,
                'week_info': {
                    'actual_week_number': actual_week_number,
                    'week_start_date': week_start,
                    'week_end_date': week_end,
                    'week_of_month': week_of_month_int,
                    'period': f"Week {week_of_month_int}",
                    'month': f"{month} {year}"
                }
            }
        }
        
    except Exception as e:
        frappe.log_error(str(e), "Get Rider Earnings By Month Week Error")
        frappe.logger().error(f"Exception: {str(e)}")
        return {
            'success': False,
            'message': f"Error: {str(e)}"
        }


@frappe.whitelist()
def auto_generate_draft_payouts():
    """
    Auto-generate Draft payout entries for all riders who have completed deliveries
    Maps deliveries to weeks using payout_week_calculator
    Creates Draft status payouts that can be reviewed and approved
    """
    try:
        from sindhiapp.sindhiapp.utils.payout_week_calculator import get_payout_week_for_datetime
        from sindhiapp.sindhiapp.doctype.payout_schedule_settings.payout_schedule_settings import get_payout_schedule_settings
        from datetime import datetime
        
        frappe.logger().info("Starting auto-generate Draft payouts...")
        
        # Get schedule settings
        schedule_response = get_payout_schedule_settings()
        schedule_settings = schedule_response.get('data') if schedule_response.get('success') else None
        
        # Find all deliveries with status='Delivered' that don't have payouts yet
        deliveries = frappe.db.sql("""
            SELECT 
                dh.rider_id,
                DATE(COALESCE(dh.completed_at, dh.created_at)) as delivery_date
            FROM `tabDelivery_History` dh
            WHERE dh.status = 'Delivered'
                AND dh.rider_id IS NOT NULL
                AND dh.rider_id != ''
            ORDER BY dh.rider_id, delivery_date
        """, as_dict=True)
        
        frappe.logger().info(f"Found {len(deliveries)} deliveries to process")
        
        # Group deliveries by rider and week
        rider_weeks = {}  # {rider_id: {week_key: [dates]}}
        
        for delivery in deliveries:
            rider_id = delivery['rider_id']
            delivery_date = delivery['delivery_date']
            
            # Get week info for this delivery date
            week_info = get_payout_week_for_datetime(delivery_date, schedule_settings)
            week_number = week_info['week_number']  # ISO week number
            year = week_info['year']
            week_start = week_info['week_start_date']
            week_end = week_info['week_end_date']
            
            # Calculate week-of-month (1-4) from week_start date
            week_start_dt = datetime.strptime(str(week_start), '%Y-%m-%d')
            day_of_month = week_start_dt.day
            week_of_month = ((day_of_month - 1) // 7) + 1  # 1-7=Week1, 8-14=Week2, 15-21=Week3, 22+=Week4
            week_of_month = min(week_of_month, 4)  # Cap at Week 4
            
            period = f"Week {week_of_month}"
            month_name = week_start_dt.strftime('%b')
            month = f"{month_name} {year}"
            
            week_key = f"{year}-W{week_number}"
            
            if rider_id not in rider_weeks:
                rider_weeks[rider_id] = {}
            
            if week_key not in rider_weeks[rider_id]:
                rider_weeks[rider_id][week_key] = {
                    'week_number': week_number,  # ISO week number
                    'week_of_month': week_of_month,  # Week of month (1-4)
                    'year': year,
                    'week_start': week_start,
                    'week_end': week_end,
                    'period': period,  # "Week 1", "Week 2", etc.
                    'month': month,  # "Apr 2026", "May 2026", etc.
                    'dates': []
                }
            
            rider_weeks[rider_id][week_key]['dates'].append(delivery_date)
        
        frappe.logger().info(f"Grouped into {len(rider_weeks)} riders across multiple weeks")
        
        # Create Draft payouts for each rider-week combination
        created_count = 0
        skipped_count = 0
        
        for rider_id, weeks in rider_weeks.items():
            # Get rider details — skip if rider record no longer exists
            if not frappe.db.exists('Rider', rider_id):
                frappe.logger().warning(f"Skipping {rider_id} — not found in tabRider")
                skipped_count += 1
                continue

            rider = frappe.get_doc('Rider', rider_id)

            # Skip riders who are not Active (Inactive, Onboarding, etc.)
            if getattr(rider, 'status', '') != 'Active':
                frappe.logger().info(f"Skipping {rider_id} — rider status is '{getattr(rider, 'status', 'unknown')}', not Active")
                skipped_count += 1
                continue
            
            for week_key, week_data in weeks.items():
                week_number = week_data['week_number']
                year = week_data['year']
                week_start = week_data['week_start']
                week_end = week_data['week_end']
                period = week_data['period']  # "Week 1", "Week 2", etc.
                month = week_data['month']  # "Apr 2026", etc.
                week_of_month = week_data['week_of_month']  # 1-4
                
                # Check if payout already exists — first exact match (rider + period + month)
                existing = frappe.db.get_value(
                    'Rider Payout',
                    {'rider_id': rider_id, 'period': period, 'month': month},
                    ['name', 'status'],
                    as_dict=True
                )
                # Fallback: also catch older records stored without a month value
                if not existing:
                    _fb = frappe.db.sql("""
                        SELECT name, status FROM `tabRider Payout`
                        WHERE rider_id = %s AND period = %s
                          AND (month IS NULL OR month = '' OR month = %s)
                        ORDER BY creation DESC LIMIT 1
                    """, (rider_id, period, month), as_dict=True)
                    if _fb:
                        existing = {'name': _fb[0]['name'], 'status': _fb[0].get('status', 'Draft')}

                if existing and existing.get('status') not in ('Draft',):
                    # Non-Draft payouts (Pending, Completed, etc.) must not be overwritten
                    frappe.logger().info(f"Skipping {rider_id} - {period} {month} (status: {existing.get('status')})")
                    skipped_count += 1
                    continue
                
                # Get pay settings
                pay_settings = frappe.db.get_value(
                    "Rider Pay Settings",
                    {"is_active": 1},
                    ["fixed_weekly_pay", "base_pay_per_km", "return_pay_per_km"],
                    as_dict=True
                )
                
                fixed_amount = pay_settings.get('fixed_weekly_pay', 2500) if pay_settings else 2500
                base_pay_per_km = pay_settings.get('base_pay_per_km', 5) if pay_settings else 5
                return_pay_per_km = pay_settings.get('return_pay_per_km', 2) if pay_settings else 2
                
                # Query deliveries using actual GPS-tracked forward + backward distance
                total_deliveries, total_distance_km, distance_earning = _get_week_distance_and_earning(
                    rider_id, week_start, week_end, base_pay_per_km, return_pay_per_km
                )
                
                # Calculate all bonuses and incentives using week-specific helper functions
                ontime_bonus     = _get_week_ontime_bonus(rider_id, week_start, week_end)
                shift_bonus      = _get_week_shift_bonus(rider_id, week_start, week_end)
                weekly_incentive = _get_week_weekly_incentive(rider_id, week_start, week_end)
                cash_settlement  = _get_period_cash_settlement(rider_id, week_data['period'])

                # rating_bonus and referral_incentive: stored in Rider Earnings per week_no
                _re_bonuses = frappe.db.sql("""
                    SELECT rating_bonus, refer_earn as referral_incentive
                    FROM `tabRider Earnings`
                    WHERE rider_id = %(rider_id)s AND week_no = %(week_no)s
                    ORDER BY modified DESC LIMIT 1
                """, {'rider_id': rider_id, 'week_no': week_number}, as_dict=True)
                rating_bonus       = flt(_re_bonuses[0].get('rating_bonus', 0) if _re_bonuses else 0, 2)
                referral_incentive = flt(_re_bonuses[0].get('referral_incentive', 0) if _re_bonuses else 0, 2)

                # Pending cash from rider's wallet becomes cash_mismatch_deduction
                _pending_cash = abs(flt(frappe.db.get_value(
                    'Rider Cash Wallet', {'rider_id': rider_id}, 'pending'
                ) or 0, 2))
                cash_mismatch_deduction = _pending_cash

                # Calculate totals
                base_pay = fixed_amount
                incentives_total = weekly_incentive + referral_incentive
                bonuses_total = ontime_bonus + shift_bonus + rating_bonus
                total_deductions = cash_mismatch_deduction
                net_payout = base_pay + distance_earning + incentives_total + bonuses_total - total_deductions
                
                # Create Draft payout
                _fn = getattr(rider, 'first_name', '') or ''
                _ln = getattr(rider, 'last_name', '') or ''
                _rider_name = (_fn + ' ' + _ln).strip() or getattr(rider, 'full_name', '') or rider_id
                payout_fields = {
                    'rider_id': rider_id,
                    'rider_name': _rider_name,
                    'city': rider.city,
                    'period': period,
                    'month': month,
                    'week_number': week_of_month,
                    'week_start_date': week_start,
                    'week_end_date': week_end,
                    'fixed_amount': fixed_amount,
                    'distance_km': total_distance_km,
                    'distance_earning': distance_earning,
                    'ontime_bonus': ontime_bonus,
                    'shift_bonus': shift_bonus,
                    'rating_bonus': rating_bonus,
                    'weekly_incentive': weekly_incentive,
                    'referral_incentive': referral_incentive,
                    'cash_settlement': cash_settlement,
                    'cash_mismatch_deduction': cash_mismatch_deduction,
                    'total_orders': total_deliveries,
                    'total_distance_km': total_distance_km,
                    'base_pay': base_pay,
                    'incentives': incentives_total,
                    'bonuses': bonuses_total,
                    'deductions': total_deductions,
                    'net_payout': net_payout,
                    'status': 'Draft',
                    'scheduled_date': week_end
                }

                if existing:
                    # UPDATE existing Draft payout with fresh earnings
                    payout = frappe.get_doc('Rider Payout', existing['name'])
                    for k, v in payout_fields.items():
                        setattr(payout, k, v)
                    payout.save(ignore_permissions=True)
                    frappe.logger().info(f"Updated Draft payout for {rider_id} - {period} {month}: ₹{net_payout}")
                else:
                    payout = frappe.get_doc({'doctype': 'Rider Payout', **payout_fields})
                    payout.insert(ignore_permissions=True)
                    frappe.logger().info(f"Created Draft payout for {rider_id} - {period} {month}: ₹{net_payout}")
                created_count += 1

        # --- Active Riders: ensure every Active rider has a current-week Draft payout ---
        # Riders with status='Active' are entitled to fixed pay regardless of deliveries.
        # Skip any rider already covered by the delivery loop above or pre-existing in DB.
        active_riders_scanned = 0  # Active riders that passed the filter (processed)
        active_created = 0         # New payouts inserted this run
        active_updated = 0         # Existing Draft payouts updated this run
        try:
            from datetime import datetime as _active_dt
            _active_today     = _active_dt.now()
            _active_week_info = get_payout_week_for_datetime(_active_today, schedule_settings)
            _active_week_start = _active_week_info['week_start_date']
            _active_week_end   = _active_week_info['week_end_date']
            _active_year       = _active_week_info['year']

            _aws_dt        = datetime.strptime(str(_active_week_start), '%Y-%m-%d')
            _active_dom    = _aws_dt.day
            _active_wom    = min(((_active_dom - 1) // 7) + 1, 4)
            _active_period = f"Week {_active_wom}"
            _active_month  = f"{_aws_dt.strftime('%b')} {_active_year}"

            # All Active riders
            active_riders = frappe.db.sql("""
                SELECT name, first_name, last_name, full_name, city
                FROM `tabRider`
                WHERE status = 'Active'
            """, as_dict=True)

            frappe.logger().info(f"Found {len(active_riders)} Active riders for current-week payouts")

            for ar in active_riders:
                ar_id = ar['name']
                # Check if a payout already exists for this period/month — exact match first
                _ar_existing = frappe.db.get_value(
                    'Rider Payout',
                    {'rider_id': ar_id, 'period': _active_period, 'month': _active_month},
                    ['name', 'status'],
                    as_dict=True
                )
                # Fallback: catch older records without a month value
                if not _ar_existing:
                    _ar_fb = frappe.db.sql("""
                        SELECT name, status FROM `tabRider Payout`
                        WHERE rider_id = %s AND period = %s
                          AND (month IS NULL OR month = '' OR month = %s)
                        ORDER BY creation DESC LIMIT 1
                    """, (ar_id, _active_period, _active_month), as_dict=True)
                    if _ar_fb:
                        _ar_existing = {'name': _ar_fb[0]['name'], 'status': _ar_fb[0].get('status', 'Draft')}

                if _ar_existing and _ar_existing.get('status') not in ('Draft',):
                    # Non-Draft: skip
                    skipped_count += 1
                    continue

                active_riders_scanned += 1  # Passed all filters — counts as scanned

                _fn   = ar.get('first_name') or ''
                _ln   = ar.get('last_name')  or ''
                _ar_name = (_fn + ' ' + _ln).strip() or ar.get('full_name') or ar_id

                # Fetch actual earnings for the current week (rider may have deliveries
                # that weren't processed in the delivery loop due to ordering or timing)
                _ar_pay = frappe.db.get_value(
                    "Rider Pay Settings",
                    {"is_active": 1},
                    ["fixed_weekly_pay", "base_pay_per_km", "return_pay_per_km"],
                    as_dict=True
                )
                _ar_fixed    = _ar_pay.get('fixed_weekly_pay', 2500) if _ar_pay else 2500
                _ar_bpk      = _ar_pay.get('base_pay_per_km', 5) if _ar_pay else 5
                _ar_ret_bpk  = _ar_pay.get('return_pay_per_km', 2) if _ar_pay else 2

                _ar_deliveries, _ar_dist, _ar_dist_earn = _get_week_distance_and_earning(
                    ar_id, _active_week_start, _active_week_end, _ar_bpk, _ar_ret_bpk
                )
                _ar_ontime    = _get_week_ontime_bonus(ar_id, _active_week_start, _active_week_end)
                _ar_shift     = _get_week_shift_bonus(ar_id, _active_week_start, _active_week_end)
                _ar_incentive = _get_week_weekly_incentive(ar_id, _active_week_start, _active_week_end)
                _ar_cash_set  = _get_period_cash_settlement(ar_id, _active_period)

                _ar_re = frappe.db.sql("""
                    SELECT rating_bonus, refer_earn as referral_incentive
                    FROM `tabRider Earnings`
                    WHERE rider_id = %(rider_id)s AND week_no = %(week_no)s
                    ORDER BY modified DESC LIMIT 1
                """, {'rider_id': ar_id, 'week_no': _active_week_info['week_number']}, as_dict=True)
                _ar_rating   = flt(_ar_re[0].get('rating_bonus', 0) if _ar_re else 0, 2)
                _ar_referral = flt(_ar_re[0].get('referral_incentive', 0) if _ar_re else 0, 2)

                _ar_pending = abs(flt(frappe.db.get_value(
                    'Rider Cash Wallet', {'rider_id': ar_id}, 'pending'
                ) or 0, 2))

                _ar_base_pay    = _ar_fixed
                _ar_incentives  = _ar_incentive + _ar_referral
                _ar_bonuses     = _ar_ontime + _ar_shift + _ar_rating
                _ar_deductions  = _ar_pending
                _ar_net_payout  = _ar_base_pay + _ar_dist_earn + _ar_incentives + _ar_bonuses - _ar_deductions

                _ar_fields = {
                    'rider_id': ar_id,
                    'rider_name': _ar_name,
                    'city': ar.get('city'),
                    'period': _active_period,
                    'month':  _active_month,
                    'week_number': _active_wom,
                    'week_start_date': _active_week_start,
                    'week_end_date':   _active_week_end,
                    'fixed_amount': _ar_fixed,
                    'distance_km': _ar_dist,
                    'distance_earning': _ar_dist_earn,
                    'ontime_bonus': _ar_ontime,
                    'shift_bonus': _ar_shift,
                    'rating_bonus': _ar_rating,
                    'weekly_incentive': _ar_incentive,
                    'referral_incentive': _ar_referral,
                    'cash_settlement': _ar_cash_set,
                    'cash_mismatch_deduction': _ar_pending,
                    'total_orders': _ar_deliveries,
                    'total_distance_km': _ar_dist,
                    'base_pay': _ar_base_pay,
                    'incentives': _ar_incentives,
                    'bonuses': _ar_bonuses,
                    'deductions': _ar_deductions,
                    'net_payout': _ar_net_payout,
                    'status': 'Draft',
                    'scheduled_date': _active_week_end
                }

                if _ar_existing:
                    # UPDATE existing Draft payout with fresh data
                    ar_payout = frappe.get_doc('Rider Payout', _ar_existing['name'])
                    for k, v in _ar_fields.items():
                        setattr(ar_payout, k, v)
                    ar_payout.save(ignore_permissions=True)
                    frappe.logger().info(f"Updated Active rider payout for {ar_id} - {_active_period} {_active_month}: ₹{_ar_net_payout}")
                    active_updated += 1
                else:
                    ar_payout = frappe.get_doc({'doctype': 'Rider Payout', **_ar_fields})
                    ar_payout.insert(ignore_permissions=True)
                    frappe.logger().info(f"Created Active rider payout for {ar_id} - {_active_period} {_active_month}: \u20b9{_ar_net_payout}")
                    active_created += 1
                created_count += 1

        except Exception as _ae:
            frappe.log_error(str(_ae), "Auto Generate Active Rider Payouts Error")
            frappe.logger().error(f"Active rider payout generation failed: {str(_ae)}")
        # --- End Active Riders ---

        frappe.db.commit()

        # Compute current period + month so the frontend can auto-apply filters
        try:
            from datetime import datetime as _now_dt
            _today = _now_dt.now()
            _curr_week_info = get_payout_week_for_datetime(_today, schedule_settings)
            _curr_ws = datetime.strptime(str(_curr_week_info['week_start_date']), '%Y-%m-%d')
            _curr_dom = _curr_ws.day
            _curr_wom = min(((_curr_dom - 1) // 7) + 1, 4)
            _curr_period = f"Week {_curr_wom}"
            _curr_month  = f"{_curr_ws.strftime('%b')} {_curr_week_info['year']}"
        except Exception:
            _curr_period = ''
            _curr_month  = ''

        # Count total Draft payouts for the current week (after all inserts/updates)
        try:
            _draft_count = frappe.db.count('Rider Payout', {
                'status': 'Draft',
                'period': _curr_period,
                'month':  _curr_month
            }) if _curr_period and _curr_month else 0
        except Exception:
            _draft_count = 0

        return {
            'success': True,
            'message': f"Scanned {active_riders_scanned} riders, created {active_created}, updated {active_updated}",
            'data': {
                'created': created_count,              # legacy
                'skipped': skipped_count,              # legacy
                'riders_scanned': active_riders_scanned,
                'payouts_created': active_created,
                'records_updated': active_updated,
                'draft_count': _draft_count,
                'current_period': _curr_period,
                'current_month':  _curr_month
            }
        }
        
    except Exception as e:
        frappe.log_error(str(e), "Auto Generate Draft Payouts Error")
        frappe.logger().error(f"Exception in auto_generate_draft_payouts: {str(e)}")
        return {
            'success': False,
            'message': f"Error: {str(e)}"
        }

