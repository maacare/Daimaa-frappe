"""
Rider Earnings Management APIs
Handles rider earnings display, filtering, and export for admin dashboard

APIs:
1. Get all rider earnings with filters
2. Get rider earnings details
3. Export earnings to CSV
4. Get earnings summary/stats
"""

import frappe
import json
from datetime import datetime, timedelta, date
from frappe.utils import flt, cstr


def _fetch_active_shifts():
    """
    Fetch rows from tabRider Shift Bonus.
    Gracefully falls back to all shifts when the `is_active` column does not
    exist on the current environment (e.g. UAT without the migration applied).
    """
    try:
        return frappe.db.sql(
            "SELECT shift_name, start_time, end_time, bonus_per_hour "
            "FROM `tabRider Shift Bonus` WHERE is_active = 1 ORDER BY start_time ASC",
            as_dict=True
        )
    except Exception:
        return frappe.db.sql(
            "SELECT shift_name, start_time, end_time, bonus_per_hour "
            "FROM `tabRider Shift Bonus` ORDER BY start_time ASC",
            as_dict=True
        )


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


@frappe.whitelist(allow_guest=True)
def get_rider_earnings(
    page=1, 
    page_size=20, 
    search=None, 
    city=None, 
    period=None,
    sort_field="creation",
    sort_order="desc"
):
    """
    Get all rider earnings with pagination and filters
    
    API Path: GET /api/method/sindhiapp.rider.rider_earnings_api.get_rider_earnings
    
    Parameters:
    - page: Page number (default 1)
    - page_size: Records per page (default 20)
    - search: Search by rider name or ID
    - city: Filter by city
    - period: Filter by period
    - sort_field: Field to sort by
    - sort_order: asc or desc
    
    Response:
    {
        "type": "success",
        "data": {
            "earnings": [...],
            "pagination": {...},
            "filters": {...}
        }
    }
    """
    try:
        # Check if table exists
        table_exists = frappe.db.sql("SHOW TABLES LIKE 'tabRider Payout'", as_list=True)
        if not table_exists:
            return json.dumps({
                "type": "success",
                "data": {
                    "earnings": [],
                    "pagination": {
                        "page": 1,
                        "page_size": 20,
                        "total": 0,
                        "total_pages": 0
                    },
                    "filters": {
                        "cities": [],
                        "periods": []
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
                (p.rider_id LIKE %s OR p.rider_name LIKE %s)
            """)
            search_term = f"%{search}%"
            filter_values.extend([search_term, search_term])
        
        if city:
            filters.append("p.city = %s")
            filter_values.append(city)
        
        if period:
            filters.append("p.period = %s")
            filter_values.append(period)
        
        where_clause = " AND ".join(filters) if filters else "1=1"
        
        # Validate sort field
        allowed_sort_fields = [
            "rider_id", "rider_name", "city", "period", "fixed_amount",
            "weekly_incentive", "ontime_bonus", "shift_bonus", "rating_bonus",
            "referral_incentive", "total_deductions", "deliveries_completed",
            "net_payout", "creation"
        ]
        if sort_field not in allowed_sort_fields:
            sort_field = "creation"
        
        sort_order = "DESC" if sort_order.lower() == "desc" else "ASC"
        
        # Get total count
        count_query = f"""
            SELECT COUNT(*) as total
            FROM `tabRider Payout` p
            WHERE {where_clause}
        """
        total = frappe.db.sql(count_query, filter_values, as_dict=True)[0].get('total', 0)
        
        # Get paginated data with all earnings breakdown
        data_query = f"""
            SELECT 
                p.name as payout_id,
                p.rider_id,
                p.rider_name,
                p.city,
                p.period,
                p.week_start_date,
                p.week_end_date,
                p.fixed_amount,
                p.distance_earning,
                p.weekly_incentive as incentives,
                p.ontime_bonus,
                p.shift_bonus,
                p.rating_bonus,
                p.referral_incentive,
                p.cash_settlement,
                p.leave_deduction,
                p.cash_mismatch_deduction,
                p.other_deduction,
                p.store_manager_deduction,
                p.total_deductions as deductions,
                p.deliveries_completed as deliveries,
                p.ontime_deliveries,
                p.average_rating,
                p.net_payout,
                p.base_pay,
                p.bonuses,
                p.total_orders,
                p.total_distance_km,
                p.processed_date as last_payout,
                p.status,
                p.creation
            FROM `tabRider Payout` p
            WHERE {where_clause}
            ORDER BY p.{sort_field} {sort_order}
            LIMIT %s OFFSET %s
        """
        
        earnings = frappe.db.sql(data_query, filter_values + [page_size, offset], as_dict=True)
        
        # Get today's and this week's earnings for each rider
        for earning in earnings:
            # Get today's earnings
            today_earnings = get_rider_today_earnings(earning.rider_id)
            earning['today_earnings'] = today_earnings
            
            # Get this week's earnings
            week_earnings = get_rider_week_earnings(earning.rider_id)
            earning['week_earnings'] = week_earnings
            
            # Calculate average order value
            if earning.total_orders and earning.total_orders > 0:
                earning['avg_order'] = flt(earning.net_payout / earning.total_orders, 2)
            else:
                earning['avg_order'] = 0
        
        # Convert date objects to strings for JSON serialization
        earnings = serialize_dates(earnings)
        
        # Get unique values for filters
        cities = frappe.db.sql_list("SELECT DISTINCT city FROM `tabRider Payout` WHERE city IS NOT NULL AND city != ''")
        periods = frappe.db.sql_list("SELECT DISTINCT period FROM `tabRider Payout` WHERE period IS NOT NULL ORDER BY period DESC")
        
        return json.dumps({
            "type": "success",
            "data": {
                "earnings": earnings,
                "pagination": {
                    "page": page,
                    "page_size": page_size,
                    "total": total,
                    "total_pages": (total + page_size - 1) // page_size
                },
                "filters": {
                    "cities": cities,
                    "periods": periods
                }
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider Earnings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching rider earnings: {str(e)}"
        })


def get_rider_today_earnings(rider_id):
    """
    Calculate rider's earnings for today
    """
    try:
        today = date.today()
        result = frappe.db.sql("""
            SELECT 
                SUM(COALESCE(p.net_payout, 0)) as total
            FROM `tabRider Payout` p
            WHERE p.rider_id = %s 
            AND DATE(p.creation) = %s
        """, (rider_id, today), as_dict=True)
        
        return flt(result[0].get('total', 0), 2) if result else 0
    except:
        return 0


def get_rider_week_earnings(rider_id):
    """
    Calculate rider's earnings for current week — uses payout schedule settings dynamically.
    """
    try:
        from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week
        current_week = get_current_payout_week()
        week_start = current_week['week_start_date']
        week_end   = current_week['week_end_date']
        
        result = frappe.db.sql("""
            SELECT 
                SUM(COALESCE(p.net_payout, 0)) as total
            FROM `tabRider Payout` p
            WHERE p.rider_id = %s 
            AND p.week_start_date >= %s
            AND p.week_end_date <= %s
        """, (rider_id, week_start, week_end), as_dict=True)
        
        return flt(result[0].get('total', 0), 2) if result else 0
    except:
        return 0


@frappe.whitelist(allow_guest=True)
def get_rider_earnings_details(rider_id, period=None):
    """
    Get detailed earnings breakdown for a specific rider
    
    API Path: GET /api/method/sindhiapp.rider.rider_earnings_api.get_rider_earnings_details
    
    Parameters:
    - rider_id: Rider ID
    - period: Optional period filter
    """
    try:
        filters = {"rider_id": rider_id}
        if period:
            filters["period"] = period
        
        earnings = frappe.db.sql("""
            SELECT 
                p.*,
                r.mobile_number,
                r.email,
                r.city as rider_city
            FROM `tabRider Payout` p
            LEFT JOIN `tabRider` r ON p.rider_id = r.name
            WHERE p.rider_id = %s
            """ + (" AND p.period = %s" if period else "") + """
            ORDER BY p.creation DESC
        """, [rider_id] + ([period] if period else []), as_dict=True)
        
        if not earnings:
            return json.dumps({
                "type": "error",
                "message": "No earnings found for this rider"
            })
        
        # Convert date objects to strings
        earnings = serialize_dates(earnings)
        
        return json.dumps({
            "type": "success",
            "data": earnings
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider Earnings Details Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching rider earnings details: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def get_earnings_summary():
    """
    Get summary statistics for rider earnings
    
    API Path: GET /api/method/sindhiapp.rider.rider_earnings_api.get_earnings_summary
    
    Response:
    {
        "type": "success",
        "data": {
            "total_riders": 150,
            "total_earnings_this_week": 125000,
            "total_earnings_this_month": 450000,
            "avg_earnings_per_rider": 3000,
            "total_deliveries": 5000
        }
    }
    """
    try:
        table_exists = frappe.db.sql("SHOW TABLES LIKE 'tabRider Payout'", as_list=True)
        if not table_exists:
            return json.dumps({
                "type": "success",
                "data": {
                    "total_riders": 0,
                    "total_earnings_this_week": 0,
                    "total_earnings_this_month": 0,
                    "avg_earnings_per_rider": 0,
                    "total_deliveries": 0
                }
            })
        
        # Get current week boundaries dynamically from Payout Schedule Settings
        from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week
        _cw = get_current_payout_week()
        week_start = _cw['week_start_date']
        month_start = date.today().replace(day=1)
        
        # Get statistics
        stats = frappe.db.sql("""
            SELECT 
                COUNT(DISTINCT rider_id) as total_riders,
                SUM(CASE WHEN week_start_date >= %s THEN net_payout ELSE 0 END) as week_earnings,
                SUM(CASE WHEN week_start_date >= %s THEN net_payout ELSE 0 END) as month_earnings,
                AVG(net_payout) as avg_earnings,
                SUM(deliveries_completed) as total_deliveries
            FROM `tabRider Payout`
        """, (week_start, month_start), as_dict=True)
        
        summary = stats[0] if stats else {}
        
        return json.dumps({
            "type": "success",
            "data": {
                "total_riders": int(summary.get('total_riders', 0)),
                "total_earnings_this_week": flt(summary.get('week_earnings', 0), 2),
                "total_earnings_this_month": flt(summary.get('month_earnings', 0), 2),
                "avg_earnings_per_rider": flt(summary.get('avg_earnings', 0), 2),
                "total_deliveries": int(summary.get('total_deliveries', 0))
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Earnings Summary Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching earnings summary: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def export_earnings_csv(search=None, city=None, period=None):
    """
    Export rider earnings to CSV
    
    API Path: GET /api/method/sindhiapp.rider.rider_earnings_api.export_earnings_csv
    """
    try:
        import csv
        from io import StringIO
        
        # Build filters
        filters = []
        filter_values = []
        
        if search:
            filters.append("(rider_id LIKE %s OR rider_name LIKE %s)")
            search_term = f"%{search}%"
            filter_values.extend([search_term, search_term])
        
        if city:
            filters.append("city = %s")
            filter_values.append(city)
        
        if period:
            filters.append("period = %s")
            filter_values.append(period)
        
        where_clause = " AND ".join(filters) if filters else "1=1"
        
        # Get all matching earnings
        earnings = frappe.db.sql(f"""
            SELECT 
                rider_id as 'Rider ID',
                rider_name as 'Name',
                period as 'Time Period',
                fixed_amount as 'Fixed Amount',
                weekly_incentive as 'Incentives',
                ontime_bonus as 'On-Time',
                shift_bonus as 'Shift Bonus',
                rating_bonus as 'Bulk/Promise',
                referral_incentive as 'Refer & Earn',
                total_deductions as 'Deductions',
                deliveries_completed as 'Deliveries',
                net_payout as 'Net Payout',
                processed_date as 'Last Payout'
            FROM `tabRider Payout`
            WHERE {where_clause}
            ORDER BY creation DESC
        """, filter_values, as_dict=True)
        
        if not earnings:
            return json.dumps({
                "type": "error",
                "message": "No data to export"
            })
        
        # Create CSV
        output = StringIO()
        if earnings:
            writer = csv.DictWriter(output, fieldnames=earnings[0].keys())
            writer.writeheader()
            writer.writerows(earnings)
        
        # Return CSV content
        frappe.response['filename'] = f'rider_earnings_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
        frappe.response['filecontent'] = output.getvalue()
        frappe.response['type'] = 'csv'
        
        return output.getvalue()
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Export Earnings CSV Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error exporting earnings: {str(e)}"
        })


@frappe.whitelist()
def sync_active_riders_to_earnings():
    """
    Sync all active riders from tabRider to Rider Earnings table
    Creates earnings records for any active riders that don't have one yet
    
    API Path: POST /api/method/sindhiapp.rider.rider_earnings_api.sync_active_riders_to_earnings
    
    Response:
    {
        "type": "success",
        "message": "Synced X riders",
        "data": {
            "total_active_riders": X,
            "created": Y,
            "already_exists": Z
        }
    }
    """
    try:
        # Query all active riders from tabRider table
        riders_query = """
            SELECT name, full_name, status, joining_date, city
            FROM `tabRider` 
            WHERE status = 'Active'
            ORDER BY name
        """
        
        active_riders = frappe.db.sql(riders_query, as_dict=True)
        
        if not active_riders:
            return {
                "type": "info",
                "message": "No active riders found in tabRider table",
                "data": {
                    "total_active_riders": 0,
                    "created": 0,
                    "already_exists": 0
                }
            }
        
        created_count = 0
        existing_count = 0
        errors = []

        # Get current payout week so we create/check week-specific records
        try:
            from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week
            current_week = get_current_payout_week()
            current_week_no = current_week['week_number']
            current_year = current_week['year']
        except Exception as _we:
            frappe.log_error(str(_we), "sync_active_riders_to_earnings - week calc")
            current_week_no = 0
            current_year = datetime.now().year

        for rider in active_riders:
            try:
                # Check if earnings record already exists for THIS payout week
                existing = frappe.db.get_value(
                    "Rider Earnings",
                    {"rider_id": rider.name, "week_no": current_week_no},
                    "name"
                ) if current_week_no else None

                if existing:
                    existing_count += 1
                    continue

                # Create new Rider Earnings record for the current week
                earnings_doc = frappe.get_doc({
                    "doctype": "Rider Earnings",
                    "rider_id": rider.name,
                    "name_field": rider.full_name,
                    "week_no": current_week_no,
                    "period_month": str(datetime.now().month).zfill(2),
                    "period_year": str(current_year),
                    "total_earnings": 0,
                    "fixed_amount": 0,
                    "incentives": 0,
                    "ontime_bonus": 0,
                    "shift_bonus": 0,
                    "rating_bonus": 0,
                    "refer_earn": 0,
                    "deductions": 0,
                    "total_deliveries": 0,
                    "today_deliveries": 0,
                    "this_week_deliveries": 0,
                    "net_payable": 0
                })

                earnings_doc.insert(ignore_permissions=True)
                # Save to trigger calculations in before_save
                earnings_doc.save(ignore_permissions=True)
                frappe.db.commit()
                created_count += 1
                
            except Exception as e:
                error_msg = f"Error creating earnings for {rider.name}: {str(e)}"
                errors.append(error_msg)
                frappe.log_error(error_msg, "Rider Earnings Sync Error")
        
        # Refresh existing earnings as well
        refresh_message = ""
        try:
            refresh_all_rider_earnings()
            refresh_message = " All earnings refreshed with latest data."
        except:
            pass
        
        return {
            "type": "success",
            "message": f"Successfully synced active riders. Created: {created_count}, Already exists: {existing_count}.{refresh_message}",
            "data": {
                "total_active_riders": len(active_riders),
                "created": created_count,
                "already_exists": existing_count,
                "errors": errors if errors else []
            }
        }
        
    except Exception as e:
        frappe.log_error(str(e), "Sync Active Riders Error")
        return {
            "type": "error",
            "message": f"Error syncing active riders: {str(e)}"
        }


@frappe.whitelist()
def refresh_all_rider_earnings():
    """
    Refresh ALL Rider Earnings records with latest data from:
    - tabRider Pay Settings (fixed_weekly_pay, base_pay_per_km)
    - tabDelivery History (deliveries count, distance calculations)
    
    API Path: POST /api/method/sindhiapp.rider.rider_earnings_api.refresh_all_rider_earnings
    
    Response:
    {
        "type": "success",
        "message": "Refreshed X earnings records",
        "data": {
            "total_refreshed": X
        }
    }
    """
    try:
        # Get all Rider Earnings records
        all_earnings = frappe.get_all("Rider Earnings", fields=["name"])
        
        refreshed_count = 0
        errors = []
        
        for earning in all_earnings:
            try:
                # Get the document
                doc = frappe.get_doc("Rider Earnings", earning.name)
                # Save to trigger before_save calculations
                doc.save(ignore_permissions=True)
                refreshed_count += 1
            except Exception as e:
                error_msg = f"Error refreshing {earning.name}: {str(e)}"
                errors.append(error_msg)
                frappe.log_error(error_msg, "Rider Earnings Refresh Error")
        
        frappe.db.commit()
        
        return {
            "type": "success",
            "message": f"Successfully refreshed {refreshed_count} earnings records",
            "data": {
                "total_refreshed": refreshed_count,
                "errors": errors if errors else []
            }
        }
        
    except Exception as e:
        frappe.log_error(str(e), "Refresh All Rider Earnings Error")
        return {
            "type": "error",
            "message": f"Error refreshing earnings: {str(e)}"
        }


@frappe.whitelist()
def refresh_rider_earnings(rider_id):
    """
    Refresh earnings for a specific rider
    Recalculates all earnings components and delivery counts
    
    API Path: POST /api/method/sindhiapp.rider.rider_earnings_api.refresh_rider_earnings
    
    Parameters:
    - rider_id: Rider ID to refresh
    
    Response:
    {
        "type": "success",
        "message": "Earnings refreshed",
        "data": {...}
    }
    """
    try:
        # Get or create earnings record
        earnings = frappe.db.get_value("Rider Earnings", {"rider_id": rider_id}, "name")
        
        if not earnings:
            # Create new earnings record if doesn't exist
            rider_data = frappe.db.get_value("Rider", rider_id, ["full_name", "status"], as_dict=True)
            
            if not rider_data:
                return {
                    "type": "error",
                    "message": f"Rider {rider_id} not found"
                }
            
            earnings_doc = frappe.get_doc({
                "doctype": "Rider Earnings",
                "rider_id": rider_id,
                "name_field": rider_data.full_name,
                "period_month": frappe.utils.nowdate(),
                "period_year": frappe.utils.nowdate()
            })
            earnings_doc.insert(ignore_permissions=True)
            earnings = earnings_doc.name
        
        # Get the earnings document
        earnings_doc = frappe.get_doc("Rider Earnings", earnings)
        
        # Update delivery counts
        earnings_doc.update_delivery_counts()
        
        # Save and recalculate
        earnings_doc.save(ignore_permissions=True)
        frappe.db.commit()
        
        return {
            "type": "success",
            "message": "Earnings refreshed successfully",
            "data": earnings_doc.as_dict()
        }
        
    except Exception as e:
        frappe.log_error(str(e), "Refresh Rider Earnings Error")
        return {
            "type": "error",
            "message": f"Error refreshing earnings: {str(e)}"
        }


@frappe.whitelist()
def get_rider_earnings_detail(rider_id):
    """
    Get detailed earnings breakdown for a specific rider
    Used for hover form / detailed view
    
    API Path: GET /api/method/sindhiapp.rider.rider_earnings_api.get_rider_earnings_detail
    
    Parameters:
    - rider_id: Rider ID
    
    Response:
    {
        "type": "success",
        "data": {
            "rider_info": {...},
            "pay_settings": {...},
            "deliveries": {...},
            "earnings_breakdown": {...},
            "calculations": {...}
        }
    }
    """
    try:
        # Get rider information
        rider_info = frappe.db.get_value(
            "Rider",
            rider_id,
            ["name", "full_name", "status", "city", "mobile_no"],
            as_dict=True
        )
        
        if not rider_info:
            return {
                "type": "error",
                "message": f"Rider {rider_id} not found"
            }
        
        # Get active pay settings
        pay_settings = frappe.db.get_value(
            "Rider Pay Settings",
            {"is_active": 1},
            ["fixed_weekly_pay", "base_pay_per_km", "settings_name"],
            as_dict=True
        )
        
        if not pay_settings:
            pay_settings = {
                "fixed_weekly_pay": 2250,
                "base_pay_per_km": 5,
                "settings_name": "Default Settings"
            }
        
        # Get delivery statistics
        from datetime import date, timedelta
        from frappe.utils import getdate, get_first_day_of_week, get_last_day_of_week
        
        today = getdate()
        week_start = get_first_day_of_week(today)
        week_end = get_last_day_of_week(today)
        
        # Total deliveries and distance
        total_data = frappe.db.sql("""
            SELECT 
                COUNT(*) as total_deliveries,
                COALESCE(SUM(distance_km), 0) as total_distance
            FROM `tabDelivery`
            WHERE rider_id = %s 
            AND status = 'Delivered'
        """, (rider_id,), as_dict=True)
        
        # Today's deliveries and distance
        today_data = frappe.db.sql("""
            SELECT 
                COUNT(*) as count,
                COALESCE(SUM(distance_km), 0) as distance
            FROM `tabDelivery`
            WHERE rider_id = %s 
            AND status = 'Delivered'
            AND DATE(completed_at) = %s
        """, (rider_id, today), as_dict=True)
        
        # This week's deliveries and distance
        week_data = frappe.db.sql("""
            SELECT 
                COUNT(*) as count,
                COALESCE(SUM(distance_km), 0) as distance
            FROM `tabDelivery`
            WHERE rider_id = %s 
            AND status = 'Delivered'
            AND DATE(completed_at) BETWEEN %s AND %s
        """, (rider_id, week_start, week_end), as_dict=True)
        
        # Calculations
        total_deliveries = total_data[0].total_deliveries if total_data else 0
        total_distance = flt(total_data[0].total_distance if total_data else 0, 2)
        
        today_count = today_data[0].count if today_data else 0
        today_distance = flt(today_data[0].distance if today_data else 0, 2)
        
        week_count = week_data[0].count if week_data else 0
        week_distance = flt(week_data[0].distance if week_data else 0, 2)
        
        base_pay_per_km = flt(pay_settings['base_pay_per_km'], 2)
        
        # Calculate earnings
        total_distance_earnings = flt(total_distance * base_pay_per_km, 2)
        today_earnings = flt(today_distance * base_pay_per_km, 2)
        week_earnings = flt(week_distance * base_pay_per_km, 2)
        
        # Get earnings record if exists
        earnings_record = frappe.db.get_value(
            "Rider Earnings",
            {"rider_id": rider_id},
            ["name", "total_earnings", "fixed_amount", "incentives", "ontime_bonus", 
             "shift_bonus", "rating_bonus", "refer_earn", "deductions", "net_payable",
             "last_payout_date", "last_payout_amount"],
            as_dict=True
        )
        
        if not earnings_record:
            earnings_record = {
                "total_earnings": 0,
                "fixed_amount": pay_settings['fixed_weekly_pay'],
                "incentives": 0,
                "ontime_bonus": 0,
                "shift_bonus": 0,
                "rating_bonus": 0,
                "refer_earn": 0,
                "deductions": 0,
                "net_payable": 0,
                "last_payout_date": None,
                "last_payout_amount": 0
            }
        
        return {
            "type": "success",
            "data": {
                "rider_info": rider_info,
                "pay_settings": {
                    "settings_name": pay_settings['settings_name'],
                    "fixed_weekly_pay": flt(pay_settings['fixed_weekly_pay'], 2),
                    "base_pay_per_km": base_pay_per_km
                },
                "deliveries": {
                    "total": {
                        "count": total_deliveries,
                        "distance_km": total_distance,
                        "earnings": total_distance_earnings
                    },
                    "today": {
                        "count": today_count,
                        "distance_km": today_distance,
                        "earnings": today_earnings
                    },
                    "this_week": {
                        "count": week_count,
                        "distance_km": week_distance,
                        "earnings": week_earnings
                    }
                },
                "earnings_breakdown": {
                    "fixed_amount": flt(earnings_record['fixed_amount'], 2),
                    "distance_earnings": total_distance_earnings,
                    "incentives": flt(earnings_record['incentives'], 2),
                    "ontime_bonus": flt(earnings_record['ontime_bonus'], 2),
                    "shift_bonus": flt(earnings_record['shift_bonus'], 2),
                    "rating_bonus": flt(earnings_record['rating_bonus'], 2),
                    "refer_earn": flt(earnings_record['refer_earn'], 2),
                    "deductions": flt(earnings_record['deductions'], 2),
                    "total_earnings": flt(earnings_record['total_earnings'], 2),
                    "net_payable": flt(earnings_record['net_payable'], 2)
                },
                "calculations": {
                    "formula": f"{total_distance} km × ₹{base_pay_per_km} per km = ₹{total_distance_earnings}",
                    "today_formula": f"{today_distance} km × ₹{base_pay_per_km} per km = ₹{today_earnings}",
                    "week_formula": f"{week_distance} km × ₹{base_pay_per_km} per km = ₹{week_earnings}"
                },
                "payout_info": {
                    "last_payout_date": earnings_record.get('last_payout_date'),
                    "last_payout_amount": flt(earnings_record.get('last_payout_amount', 0), 2)
                }
            }
        }
        
    except Exception as e:
        frappe.log_error(str(e), "Get Rider Earnings Detail Error")
        return {
            "type": "error",
            "message": f"Error fetching rider earnings detail: {str(e)}"
        }


# ==========================================
# AUTO-CREATION HOOKS FOR RIDER EARNINGS
# ==========================================

def create_rider_earnings_on_insert(doc, method):
    """
    Hook: Called after a new Rider is inserted
    Auto-creates Rider Earnings record for Active riders
    """
    try:
        # Only create earnings for Active riders
        if doc.status != "Active":
            return

        # Get current payout week
        try:
            from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week
            current_week = get_current_payout_week()
            current_week_no = current_week['week_number']
            current_year = current_week['year']
        except Exception as _we:
            frappe.log_error(str(_we), "create_rider_earnings_on_insert - week calc")
            current_week_no = 0
            current_year = datetime.now().year

        # Check if earnings record already exists for this week
        existing = frappe.db.get_value(
            "Rider Earnings",
            {"rider_id": doc.name, "week_no": current_week_no},
            "name"
        ) if current_week_no else frappe.db.exists("Rider Earnings", {"rider_id": doc.name})

        if existing:
            frappe.logger().info(f"Rider Earnings already exists for {doc.name} week {current_week_no}")
            return

        # Create new Rider Earnings record
        earnings_doc = frappe.get_doc({
            "doctype": "Rider Earnings",
            "rider_id": doc.name,
            "name_field": doc.full_name if hasattr(doc, 'full_name') else doc.name,
            "week_no": current_week_no,
            "period_month": str(datetime.now().month).zfill(2),
            "period_year": str(current_year),
            "total_earnings": 0,
            "fixed_amount": 0,
            "incentives": 0,
            "distance_earnings": 0,
            "ontime_bonus": 0,
            "shift_bonus": 0,
            "rating_bonus": 0,
            "refer_earn": 0,
            "deductions": 0,
            "total_deliveries": 0,
            "today_deliveries": 0,
            "this_week_deliveries": 0,
            "net_payable": 0
        })

        earnings_doc.insert(ignore_permissions=True)
        frappe.db.commit()

        frappe.logger().info(f"✓ Auto-created Rider Earnings for {doc.name} week {current_week_no}")

    except Exception as e:
        frappe.log_error(
            message=f"Error auto-creating earnings for Rider {doc.name}: {str(e)}",
            title="Rider Earnings Auto-Creation Failed"
        )


def sync_rider_earnings_on_status_change(doc, method):
    """
    Hook: Called when a Rider is updated
    Creates earnings record if rider status changes to Active and no earnings exist for the current week
    """
    try:
        # Check if status changed to Active
        if doc.status == "Active":
            # Get current payout week
            try:
                from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week
                current_week = get_current_payout_week()
                current_week_no = current_week['week_number']
                current_year = current_week['year']
            except Exception as _we:
                frappe.log_error(str(_we), "sync_rider_earnings_on_status_change - week calc")
                current_week_no = 0
                current_year = datetime.now().year

            # Check if earnings record exists for this week
            existing = frappe.db.get_value(
                "Rider Earnings",
                {"rider_id": doc.name, "week_no": current_week_no},
                "name"
            ) if current_week_no else frappe.db.exists("Rider Earnings", {"rider_id": doc.name})

            if not existing:
                # Create new earnings record
                earnings_doc = frappe.get_doc({
                    "doctype": "Rider Earnings",
                    "rider_id": doc.name,
                    "name_field": doc.full_name if hasattr(doc, 'full_name') else doc.name,
                    "week_no": current_week_no,
                    "period_month": str(datetime.now().month).zfill(2),
                    "period_year": str(current_year),
                    "total_earnings": 0,
                    "fixed_amount": 0,
                    "incentives": 0,
                    "distance_earnings": 0,
                    "ontime_bonus": 0,
                    "shift_bonus": 0,
                    "rating_bonus": 0,
                    "refer_earn": 0,
                    "deductions": 0,
                    "total_deliveries": 0,
                    "today_deliveries": 0,
                    "this_week_deliveries": 0,
                    "net_payable": 0
                })

                earnings_doc.insert(ignore_permissions=True)
                frappe.db.commit()

                frappe.logger().info(f"✓ Created Rider Earnings for {doc.name} week {current_week_no} on status change to Active")

    except Exception as e:
        frappe.log_error(
            message=f"Error creating earnings on status change for Rider {doc.name}: {str(e)}",
            title="Rider Earnings Status Change Sync Failed"
        )


# ==========================================
# RIDER APP - WEEK-WISE EARNING HISTORY APIs
# ==========================================

@frappe.whitelist(allow_guest=True)
def get_rider_week_wise_earnings(rider_id, num_weeks=4):
    """
    Get week-wise earning history for rider app
    Returns summary for last N weeks with breakdown
    
    NOTE: Week calculation uses Payout Schedule Settings configured in Payout Management:
    - Week Start/End Days (Monday-Sunday)
    - Payout Processing Time
    
    API Path: GET /api/method/sindhiapp.rider.rider_earnings_api.get_rider_week_wise_earnings
    
    Parameters:
    - rider_id: Rider ID
    - num_weeks: Number of past weeks to fetch (default 4)
    
    Response (Image 2):
    {
        "type": "success",
        "data": {
            "payout_schedule": {
                "week_start_day": "Monday",
                "week_end_day": "Sunday"
            },
            "current_week": {
                "week_number": 12,
                "week_label": "Week 12 (13 - 19 Apr)",
                "week_start_date": "2026-04-13",
                "week_end_date": "2026-04-19",
                "total_earned": 3450,
                "fixed_amount": 100,
                "incentives": 442,
                "per_km_earning": 1000,
                "spr_bonus": 100,
                "rating_bonus": 100,
                "refer_earn": 1000,
                "deductions": 0
            },
            "weeks": [
                {...},  // Week 12
                {...},  // Week 11
                {...}   // Week 10
            ]
        }
    }
    """
    try:
        from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week, get_payout_week_for_datetime, _load_schedule_settings
        from datetime import timedelta
        
        # Load schedule settings directly from tabPayout Schedule Settings
        schedule_settings = _load_schedule_settings()
        
        # Get current week info
        current_week_info = get_current_payout_week()
        
        # Calculate week boundaries for the past N weeks
        weeks_data = []
        
        # Start from current week
        current_date = datetime.now()
        
        for i in range(int(num_weeks)):
            # Calculate week for this date
            target_date = current_date - timedelta(weeks=i)
            week_info = get_payout_week_for_datetime(target_date)
            
            week_start = week_info['week_start_date']
            week_end = week_info['week_end_date']
            week_number = week_info['week_number']
            
            # Get deliveries for this week
            deliveries = frappe.db.sql("""
                SELECT 
                    COUNT(*) as total_deliveries,
                    COALESCE(SUM(actual_forward_distance), 0) as total_distance_km
                FROM `tabDelivery_History`
                WHERE rider_id = %(rider_id)s
                    AND status = 'Delivered'
                    AND DATE(COALESCE(completed_at, created_at)) BETWEEN %(week_start)s AND %(week_end)s
            """, {
                'rider_id': rider_id,
                'week_start': week_start,
                'week_end': week_end
            }, as_dict=True)
            
            # Get pay settings
            pay_settings = frappe.db.get_value(
                "Rider Pay Settings",
                {"is_active": 1},
                ["fixed_weekly_pay", "base_pay_per_km"],
                as_dict=True
            )
            
            fixed_amount = pay_settings.get('fixed_weekly_pay', 100) if pay_settings else 100
            base_pay_per_km = pay_settings.get('base_pay_per_km', 4) if pay_settings else 4
            
            # Calculate earnings
            total_deliveries = deliveries[0]['total_deliveries'] if deliveries else 0
            total_distance_km = deliveries[0]['total_distance_km'] if deliveries else 0
            
            per_km_earning = round(total_distance_km * base_pay_per_km, 2)
            
            # Get incentives/rating/referral/deductions from Rider Earnings (these are not time-sensitive)
            earnings_record = frappe.db.sql("""
                SELECT 
                    incentives,
                    rating_bonus,
                    refer_earn,
                    deductions
                FROM `tabRider Earnings`
                WHERE rider_id = %(rider_id)s
                LIMIT 1
            """, {'rider_id': rider_id}, as_dict=True)
            
            if earnings_record:
                incentives = earnings_record[0].get('incentives', 0)
                rating_bonus = earnings_record[0].get('rating_bonus', 0)
                refer_earn = earnings_record[0].get('refer_earn', 0)
                deductions = earnings_record[0].get('deductions', 0)
            else:
                incentives = 0
                rating_bonus = 0
                refer_earn = 0
                deductions = 0

            # Calculate shift bonus LIVE from tabDelivery_History to avoid stale data
            spr_bonus = 0.0
            try:
                _active_shifts = _fetch_active_shifts()
                for _sh in _active_shifts:
                    def _fmt_t(t):
                        if hasattr(t, 'total_seconds'):
                            s = int(t.total_seconds())
                            return f"{s // 3600:02d}:{(s % 3600) // 60:02d}"
                        return str(t)[:5]
                    _st = _fmt_t(_sh['start_time'])
                    _et = _fmt_t(_sh['end_time'])
                    _bph = float(_sh.get('bonus_per_hour') or 0)
                    _sh_res = frappe.db.sql("""
                        SELECT COALESCE(SUM(actual_forward_time), 0) AS mins
                        FROM `tabDelivery_History`
                        WHERE rider_id = %(rid)s
                          AND status = 'Delivered'
                          AND DATE(COALESCE(completed_at, created_at)) BETWEEN %(ws)s AND %(we)s
                          AND actual_forward_time > 0
                          AND TIME(COALESCE(completed_at, created_at)) BETWEEN %(st)s AND %(et)s
                    """, {'rid': rider_id, 'ws': week_start, 'we': week_end,
                          'st': _st + ':00', 'et': _et + ':00'}, as_dict=True)
                    _sh_mins = float(_sh_res[0]['mins'] if _sh_res else 0)
                    spr_bonus += round((_sh_mins / 60) * _bph, 2)
                spr_bonus = round(spr_bonus, 2)
            except Exception:
                spr_bonus = 0.0
            
            # Calculate total earned
            total_earned = fixed_amount + incentives + per_km_earning + spr_bonus + rating_bonus + refer_earn - deductions
            
            # Format week label
            week_label = f"Week {week_number} ({datetime.strptime(week_start, '%Y-%m-%d').strftime('%-d')} - {datetime.strptime(week_end, '%Y-%m-%d').strftime('%-d %b')})"
            
            week_data = {
                "week_number": week_number,
                "week_label": week_label,
                "week_start_date": week_start,
                "week_end_date": week_end,
                "total_earned": round(total_earned, 2),
                "fixed_amount": round(fixed_amount, 2),
                "incentives": round(incentives, 2),
                "per_km_earning": round(per_km_earning, 2),
                "spr_bonus": round(spr_bonus, 2),
                "rating_bonus": round(rating_bonus, 2),
                "refer_earn": round(refer_earn, 2),
                "deductions": round(deductions, 2),
                "total_deliveries": total_deliveries,
                "total_distance_km": round(total_distance_km, 2),
                "is_current_week": (i == 0)
            }
            
            weeks_data.append(week_data)
        
        return {
            "type": "success",
            "data": {
                "payout_schedule": {
                    "week_start_day": schedule_settings.get('week_start_day'),
                    "week_end_day": schedule_settings.get('week_end_day'),
                    "payout_start_time": schedule_settings.get('payout_start_time'),
                    "payout_end_time": schedule_settings.get('payout_end_time')
                },
                "current_week": weeks_data[0] if weeks_data else None,
                "weeks": weeks_data,
                "rider_id": rider_id
            }
        }
        
    except Exception as e:
        frappe.log_error(str(e), "Get Rider Week-Wise Earnings Error")
        return {
            "type": "error",
            "message": f"Error fetching week-wise earnings: {str(e)}"
        }


@frappe.whitelist(allow_guest=True)
def get_rider_day_wise_earnings(rider_id, week_number=None, year=None):
    """
    Get day-wise earning breakdown for a specific week
    Used for detailed view showing each day's earnings
    
    NOTE: Week boundaries calculated using Payout Schedule Settings from Payout Management
    
    API Path: GET /api/method/sindhiapp.rider.rider_earnings_api.get_rider_day_wise_earnings
    
    Parameters:
    - rider_id: Rider ID
    - week_number: Week number (default: current week)
    - year: Year (default: current year)
    
    Response (Image 3):
    {
        "type": "success",
        "data": {
            "week_info": {
                "week_number": 12,
                "week_start_date": "2026-04-13",
                "week_end_date": "2026-04-19",
                "total_deliveries": 72,
                "total_km": "127 KM",
                "total_time": "14h 15 min"
            },
            "daily_earnings": [
                {
                    "date": "9 Mar 2026",
                    "day": "Sunday",
                    "deliveries": 14,
                    "distance_km": "42 KM",
                    "amount": 420
                },
                {
                    "date": "8 Mar 2026",
                    "day": "Saturday",
                    "deliveries": 14,
                    "distance_km": "42 KM",
                    "amount": 620
                },
                ...
            ]
        }
    }
    """
    try:
        from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week, get_week_boundaries
        
        # Get week info — reads Payout Schedule Settings dynamically, no fallbacks
        if not week_number or not year:
            current_week = get_current_payout_week()
            week_number = current_week['week_number']
            year = current_week['year']
        
        # Calculate week boundaries — _load_schedule_settings() inside reads tabPayout Schedule Settings
        week_boundaries = get_week_boundaries(int(week_number), int(year))
        week_start = week_boundaries['week_start_date']
        week_end = week_boundaries['week_end_date']
        
        # Get pay settings
        pay_settings = frappe.db.get_value(
            "Rider Pay Settings",
            {"is_active": 1},
            ["base_pay_per_km"],
            as_dict=True
        )
        base_pay_per_km = pay_settings.get('base_pay_per_km', 4) if pay_settings else 4
        
        # Get daily breakdown
        daily_data = frappe.db.sql("""
            SELECT 
                DATE(COALESCE(completed_at, created_at)) as delivery_date,
                COUNT(*) as deliveries,
                COALESCE(SUM(actual_forward_distance), 0) as distance_km
            FROM `tabDelivery_History`
            WHERE rider_id = %(rider_id)s
                AND status = 'Delivered'
                AND DATE(COALESCE(completed_at, created_at)) BETWEEN %(week_start)s AND %(week_end)s
            GROUP BY DATE(COALESCE(completed_at, created_at))
            ORDER BY delivery_date DESC
        """, {
            'rider_id': rider_id,
            'week_start': week_start,
            'week_end': week_end
        }, as_dict=True)
        
        # Format daily earnings
        daily_earnings = []
        total_deliveries = 0
        total_km = 0
        
        for day in daily_data:
            date_obj = day['delivery_date']
            deliveries = day['deliveries']
            distance_km = day['distance_km']
            
            # Calculate earnings (simplified - just km-based for now)
            amount = round(distance_km * base_pay_per_km, 2)
            
            total_deliveries += deliveries
            total_km += distance_km
            
            daily_earnings.append({
                "date": date_obj.strftime('%d %b %Y'),
                "day": date_obj.strftime('%A'),
                "deliveries": deliveries,
                "distance_km": f"{round(distance_km, 2)} KM",
                "amount": round(amount, 0)  # Round to nearest rupee
            })
        
        return {
            "type": "success",
            "data": {
                "week_info": {
                    "week_number": week_number,
                    "week_start_date": week_start,
                    "week_end_date": week_end,
                    "total_deliveries": total_deliveries,
                    "total_km": f"{round(total_km, 2)} KM",
                    "base_pay_per_km": base_pay_per_km
                },
                "daily_earnings": daily_earnings,
                "rider_id": rider_id
            }
        }
        
    except Exception as e:
        frappe.log_error(str(e), "Get Rider Day-Wise Earnings Error")
        return {
            "type": "error",
            "message": f"Error fetching day-wise earnings: {str(e)}"
        }


@frappe.whitelist(allow_guest=True)
def get_rider_earning_history_complete(rider_id, week_number=None, year=None):
    """
    Complete earning history API - returns selected week summary and daily breakdown
    
    API Path: GET /api/method/sindhiapp.rider.rider_earnings_api.get_rider_earning_history_complete
    
    Parameters:
    - rider_id: Rider ID (required)
    - week_number: Selected week number (optional, defaults to current week)
    - year: Year (optional, defaults to current year)
    
    Response:
    {
        "type": "success",
        "data": {
            "payout_schedule": {
                "week_start_day": "Monday",
                "week_end_day": "Sunday"
            },
            "selected_week": {
                "week_number": 17,
                "week_label": "Week 17 (20 - 26 Apr)",
                "week_start_date": "2026-04-20",
                "week_end_date": "2026-04-26",
                "total_earned": 3450,
                "fixed_amount": 2250,
                "incentives": 442,
                "distance_earning": 1000,
                "ontime_bonus": 50,
                "spr_bonus": 100,
                "rating_bonus": 100,
                "refer_earn": 1000,
                "deductions": 0
            },
            "week_summary": {
                "total_deliveries": 72,
                "total_km": "127 KM",
                "ontime_time": "14h 15min"
            },
            "daily_earnings": [
                {
                    "date": "9 Mar 2026",
                    "day": "Sunday",
                    "deliveries": 14,
                    "distance_km": "42 KM",
                    "amount": 420
                }
            ]
        }
    }
    """
    try:
        from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week, get_week_boundaries, _load_schedule_settings
        
        # Load schedule settings directly from tabPayout Schedule Settings
        schedule_settings = _load_schedule_settings()
        
        # Determine selected week - ALWAYS use current week if not specified
        if not week_number or not year:
            current_week = get_current_payout_week()
            week_number = current_week['week_number']
            year = current_week['year']
            
            # Log for debugging
            frappe.logger().info(f"Using current week: Week {week_number}, Year {year}")
            frappe.logger().info(f"Current date: {datetime.now().date()}")
            frappe.logger().info(f"Week boundaries: {current_week['week_start_date']} to {current_week['week_end_date']}")
        
        # Get pay settings
        pay_settings = frappe.db.get_value(
            "Rider Pay Settings",
            {"is_active": 1},
            ["fixed_weekly_pay", "base_pay_per_km", "return_pay_per_km"],
            as_dict=True
        )
        fixed_amount     = flt(pay_settings.get('fixed_weekly_pay', 2500) if pay_settings else 2500, 2)
        base_pay_per_km  = flt(pay_settings.get('base_pay_per_km', 4) if pay_settings else 4, 2)
        return_pay_per_km = flt(pay_settings.get('return_pay_per_km', 2) if pay_settings else 2, 2)

        # Rate card section activation flags (raw SQL — columns added via ALTER TABLE)
        try:
            _ps_flags = frappe.db.sql(
                "SELECT fixed_pay_active, base_pay_forward_active, base_pay_return_active "
                "FROM `tabRider Pay Settings` WHERE `week_number`=%s AND `year`=%s LIMIT 1",
                (int(week_number), int(year)), as_dict=True
            )
            if not _ps_flags:
                _ps_flags = frappe.db.sql(
                    "SELECT fixed_pay_active, base_pay_forward_active, base_pay_return_active "
                    "FROM `tabRider Pay Settings` WHERE is_active=1 LIMIT 1",
                    as_dict=True
                )
            _pf = _ps_flags[0] if _ps_flags else {}
        except Exception:
            _pf = {}
        _fixed_pay_active = int(_pf['fixed_pay_active']) if _pf.get('fixed_pay_active') is not None else 1
        _base_fwd_active  = int(_pf['base_pay_forward_active']) if _pf.get('base_pay_forward_active') is not None else 1
        _base_ret_active  = int(_pf['base_pay_return_active']) if _pf.get('base_pay_return_active') is not None else 1
        if not _fixed_pay_active:
            fixed_amount = 0.0
        if not _base_fwd_active:
            base_pay_per_km = 0.0
        if not _base_ret_active:
            return_pay_per_km = 0.0
        
        # ==========================================
        # PART 1: Selected week summary
        # ==========================================
        week_boundaries = get_week_boundaries(int(week_number), int(year), schedule_settings)
        week_start = week_boundaries['week_start_date']
        week_end = week_boundaries['week_end_date']
        
        # Get deliveries for selected week using date_time_delivery (canonical delivery timestamp)
        week_deliveries = frappe.db.sql("""
            SELECT 
                COUNT(*) as total_deliveries,
                COALESCE(SUM(actual_forward_distance), 0) as total_fwd_km,
                COALESCE(SUM(COALESCE(actual_backward_distance, 0)), 0) as total_bwd_km,
                COALESCE(SUM(CASE WHEN actual_forward_time > 0 THEN actual_forward_time ELSE 0 END), 0) as total_forward_minutes
            FROM `tabDelivery_History`
            WHERE rider_id = %(rider_id)s
                AND status = 'Delivered'
                AND DATE(date_time_delivery) BETWEEN %(week_start)s AND %(week_end)s
        """, {
            'rider_id': rider_id,
            'week_start': week_start,
            'week_end': week_end
        }, as_dict=True)
        
        total_deliveries = int(week_deliveries[0]['total_deliveries']) if week_deliveries else 0
        total_fwd_km = flt(week_deliveries[0]['total_fwd_km'] if week_deliveries else 0, 2)
        total_bwd_km = flt(week_deliveries[0]['total_bwd_km'] if week_deliveries else 0, 2)
        # Only count backward km in total distance when base_pay_return is active
        total_distance_km = round(total_fwd_km + (total_bwd_km if _base_ret_active else 0.0), 2)
        total_forward_minutes = flt(week_deliveries[0]['total_forward_minutes'] if week_deliveries else 0, 2)
        
        # Calculate earnings (forward at base rate, backward at return rate)
        fwd_earning = round(total_fwd_km * base_pay_per_km, 2) if _base_fwd_active else 0.0
        bwd_earning = round(total_bwd_km * return_pay_per_km, 2) if _base_ret_active else 0.0
        per_km_earning = round(fwd_earning + bwd_earning, 2)
        
        # Calculate per-week ontime_bonus dynamically from actual_forward_time
        ontime_bonus = 0
        try:
            ontime_settings = frappe.db.get_value(
                "Rider Ontime Bonus Settings",
                {"is_active": 1, "is_enabled": 1},
                ["bonus_per_delivery", "time_limit_minutes", "max_distance_km"],
                as_dict=True
            )
            if ontime_settings:
                bonus_per_delivery = flt(ontime_settings.get('bonus_per_delivery', 0))
                time_limit = flt(ontime_settings.get('time_limit_minutes', 30))
                max_distance = flt(ontime_settings.get('max_distance_km', 10))
                
                ontime_result = frappe.db.sql("""
                    SELECT COUNT(*) as qualifying
                    FROM `tabDelivery_History`
                    WHERE rider_id = %(rider_id)s
                        AND status = 'Delivered'
                        AND DATE(date_time_delivery) BETWEEN %(week_start)s AND %(week_end)s
                        AND actual_forward_time > 0
                        AND actual_forward_time <= %(time_limit)s
                        AND IFNULL(actual_forward_distance, 0) <= %(max_distance)s
                """, {
                    'rider_id': rider_id,
                    'week_start': week_start,
                    'week_end': week_end,
                    'time_limit': time_limit,
                    'max_distance': max_distance
                }, as_dict=True)
                ontime_bonus = round(flt(ontime_result[0].get('qualifying', 0)) * bonus_per_delivery, 2) if ontime_result else 0
        except Exception:
            ontime_bonus = 0
        
        # Get incentives/rating/referral from Rider Earnings filtered by this specific week
        earnings_record = frappe.db.sql("""
            SELECT 
                incentives,
                rating_bonus,
                refer_earn,
                deductions
            FROM `tabRider Earnings`
            WHERE rider_id = %(rider_id)s AND week_no = %(week_no)s
            ORDER BY modified DESC LIMIT 1
        """, {'rider_id': rider_id, 'week_no': int(week_number)}, as_dict=True)
        
        if earnings_record:
            incentives = earnings_record[0].get('incentives', 0)
            rating_bonus = earnings_record[0].get('rating_bonus', 0)
            refer_earn = earnings_record[0].get('refer_earn', 0)
            deductions = earnings_record[0].get('deductions', 0)
        else:
            incentives = 0
            rating_bonus = 0
            refer_earn = 0
            deductions = 0

        # Calculate shift bonus LIVE from tabDelivery_History to avoid stale data
        spr_bonus = 0.0
        try:
            # Check global shift section toggle from tabSingles
            _sf = frappe.db.sql(
                "SELECT value FROM `tabSingles` WHERE doctype='Rider Incentive Settings' AND field='shift_bonus_is_enabled'"
            )
            _shift_on = int(_sf[0][0]) if (_sf and _sf[0][0] is not None) else 1
            if _shift_on:
                _active_shifts = _fetch_active_shifts()
                for _sh in _active_shifts:
                    def _fmt_t(t):
                        if hasattr(t, 'total_seconds'):
                            s = int(t.total_seconds())
                            return f"{s // 3600:02d}:{(s % 3600) // 60:02d}"
                        return str(t)[:5]
                    _st = _fmt_t(_sh['start_time'])
                    _et = _fmt_t(_sh['end_time'])
                    _bph = float(_sh.get('bonus_per_hour') or 0)
                    _sh_res = frappe.db.sql("""
                        SELECT COALESCE(SUM(actual_forward_time), 0) AS mins
                        FROM `tabDelivery_History`
                        WHERE rider_id = %(rid)s
                          AND status = 'Delivered'
                          AND DATE(date_time_delivery) BETWEEN %(ws)s AND %(we)s
                          AND actual_forward_time > 0
                          AND TIME(date_time_delivery) BETWEEN %(st)s AND %(et)s
                    """, {'rid': rider_id, 'ws': week_start, 'we': week_end,
                          'st': _st + ':00', 'et': _et + ':00'}, as_dict=True)
                    _sh_mins = float(_sh_res[0]['mins'] if _sh_res else 0)
                    spr_bonus += round((_sh_mins / 60) * _bph, 2)
                spr_bonus = round(spr_bonus, 2)
        except Exception:
            spr_bonus = 0.0
        
        # Cash settlement from approved submissions for this week's period
        _ws_obj = datetime.strptime(week_start, '%Y-%m-%d')
        _period_str = f"Week {(_ws_obj.day - 1) // 7 + 1}"
        _cs_row = frappe.db.sql("""
            SELECT COALESCE(SUM(amount_submitted), 0) AS total
            FROM `tabRider Cash Submission`
            WHERE rider_id = %(rid)s AND period = %(period)s AND status = 'Approved'
        """, {'rid': rider_id, 'period': _period_str}, as_dict=True)
        cash_settlement = round(flt(_cs_row[0]['total'] if _cs_row else 0, 2), 2)

        # Cash mismatch deduction from pending wallet balance
        _cw_pending = flt(frappe.db.get_value('Rider Cash Wallet', {'rider_id': rider_id}, 'pending') or 0, 2)
        cash_mismatch_deduction = round(abs(_cw_pending), 2)

        total_earned = round(fixed_amount + per_km_earning + ontime_bonus + spr_bonus + rating_bonus + incentives + refer_earn + cash_settlement, 2)
        net_payout   = round(total_earned - flt(deductions, 2) - cash_mismatch_deduction, 2)

        # Format week label
        week_label = f"Week {week_number} ({datetime.strptime(week_start, '%Y-%m-%d').strftime('%d %b')} - {datetime.strptime(week_end, '%Y-%m-%d').strftime('%d %b')})"
        
        selected_week = {
            "week_number": week_number,
            "week_label": week_label,
            "week_start_date": week_start,
            "week_end_date": week_end,
            "total_earned": total_earned,
            "net_payout": net_payout,
            "fixed_amount": round(fixed_amount, 2),
            "incentives": round(incentives, 2),
            "distance_earning": round(per_km_earning, 2),
            "ontime_bonus": round(ontime_bonus, 2),
            "spr_bonus": round(spr_bonus, 2),
            "rating_bonus": round(rating_bonus, 2),
            "refer_earn": round(refer_earn, 2),
            "cash_settlement": cash_settlement,
            "deductions": round(flt(deductions, 2) + cash_mismatch_deduction, 2)
        }
        
        # ==========================================
        # PART 2: Week summary stats
        # ==========================================
        # Format total actual forward time from GPS-tracked actual_forward_time
        ontime_hours = int(total_forward_minutes // 60)
        ontime_mins = int(total_forward_minutes % 60)
        ontime_time_display = f"{ontime_hours}h {ontime_mins}min" if total_forward_minutes > 0 else "0h 0min"
        
        week_summary = {
            "total_deliveries": total_deliveries,
            "total_km": f"{round(total_distance_km, 2)} KM",
            "ontime_time": ontime_time_display
        }
        
        # ==========================================
        # PART 3: Daily breakdown
        # ==========================================
        daily_data = frappe.db.sql("""
            SELECT 
                DATE(date_time_delivery) as delivery_date,
                COUNT(*) as deliveries,
                COALESCE(SUM(actual_forward_distance), 0) as fwd_km,
                COALESCE(SUM(COALESCE(actual_backward_distance, 0)), 0) as bwd_km
            FROM `tabDelivery_History`
            WHERE rider_id = %(rider_id)s
                AND status = 'Delivered'
                AND DATE(date_time_delivery) BETWEEN %(week_start)s AND %(week_end)s
            GROUP BY DATE(date_time_delivery)
            ORDER BY delivery_date ASC
        """, {
            'rider_id': rider_id,
            'week_start': week_start,
            'week_end': week_end
        }, as_dict=True)

        # Index fetched rows by date string for quick lookup
        daily_map = {}
        for day in daily_data:
            daily_map[str(day['delivery_date'])] = day

        # Build full 7-day list (all days Mon–Sun of the week, zeros for missing days)
        # Only include days up to today — future days are excluded
        from datetime import timedelta as _td
        week_start_dt = datetime.strptime(week_start, '%Y-%m-%d')
        today_str     = datetime.now().strftime('%Y-%m-%d')
        week_end_dt   = min(datetime.strptime(week_end, '%Y-%m-%d'), datetime.strptime(today_str, '%Y-%m-%d'))

        daily_earnings = []
        week_km_total_earning = 0.0
        cursor = week_start_dt
        while cursor <= week_end_dt:
            date_key = cursor.strftime('%Y-%m-%d')
            row = daily_map.get(date_key)

            day_fwd_km  = flt(row['fwd_km'], 3) if row else 0.0
            day_bwd_km  = flt(row['bwd_km'], 3) if row else 0.0
            day_fwd_earn = round(day_fwd_km * base_pay_per_km,   2)
            day_bwd_earn = round(day_bwd_km * return_pay_per_km, 2)  # already 0 when inactive (return_pay_per_km=0)
            # Only count backward km in distance total when base_pay_return is active
            day_total_km = round(day_fwd_km + (day_bwd_km if _base_ret_active else 0.0), 3)
            day_amount   = round(day_fwd_earn + day_bwd_earn, 2)

            week_km_total_earning += day_amount

            daily_earnings.append({
                "date":                  cursor.strftime('%d %b %Y'),
                "day":                   cursor.strftime('%A'),
                "deliveries":            int(row['deliveries']) if row else 0,
                "distance_km":           f"{day_total_km} KM",
                "amount":                day_amount,
                "total_forward_km":      round(day_fwd_km, 3),
                "total_backward_km":     round(day_bwd_km if _base_ret_active else 0.0, 3),
                "total_forward_earning": day_fwd_earn,
                "total_backward_earning": day_bwd_earn
            })
            cursor += _td(days=1)

        week_total_earning = round(week_km_total_earning, 2)

        # ==========================================
        # RATE CARD SECTION CHECKS (per-week active flags)
        # ==========================================
        rate_card_checks = {}
        _wn_int, _yr_int = int(week_number), int(year)

        # Helper: read a flag from tabSingles (Rider Incentive Settings)
        def _singles_flag(key, default=1):
            try:
                _row = frappe.db.sql(
                    "SELECT value FROM `tabSingles` "
                    "WHERE doctype='Rider Incentive Settings' AND field=%s",
                    (key,)
                )
                if _row and _row[0][0] is not None:
                    return int(_row[0][0])
            except Exception:
                pass
            return default

        # 1. Pay field-level flags — try week-specific record first, then is_active=1
        try:
            _pay_flags = frappe.db.sql(
                "SELECT fixed_pay_active, base_pay_forward_active, base_pay_return_active "
                "FROM `tabRider Pay Settings` WHERE `week_number`=%s AND `year`=%s LIMIT 1",
                (_wn_int, _yr_int), as_dict=True
            )
            if not _pay_flags:
                _pay_flags = frappe.db.sql(
                    "SELECT fixed_pay_active, base_pay_forward_active, base_pay_return_active "
                    "FROM `tabRider Pay Settings` WHERE is_active=1 LIMIT 1",
                    as_dict=True
                )
            _pf = _pay_flags[0] if _pay_flags else {}
            rate_card_checks['fixed_pay_active'] = int(_pf['fixed_pay_active']) if _pf.get('fixed_pay_active') is not None else 1
            rate_card_checks['base_pay_forward_active'] = int(_pf['base_pay_forward_active']) if _pf.get('base_pay_forward_active') is not None else 1
            rate_card_checks['base_pay_return_active'] = int(_pf['base_pay_return_active']) if _pf.get('base_pay_return_active') is not None else 1
        except Exception:
            rate_card_checks['fixed_pay_active'] = 1
            rate_card_checks['base_pay_forward_active'] = 1
            rate_card_checks['base_pay_return_active'] = 1

        # 2. Milestones section — any active milestone for this week
        try:
            _ms = frappe.db.sql(
                "SELECT COUNT(*) as cnt FROM `tabRider Weekly Milestone` "
                "WHERE `week_number`=%s AND `year`=%s AND is_active=1",
                (_wn_int, _yr_int), as_dict=True
            )
            if not _ms or int(_ms[0].get('cnt', 0)) == 0:
                _ms = frappe.db.sql(
                    "SELECT COUNT(*) as cnt FROM `tabRider Weekly Milestone` WHERE is_active=1",
                    as_dict=True
                )
            rate_card_checks['milestones_active'] = 1 if (_ms and int(_ms[0].get('cnt', 0)) > 0) else 0
        except Exception:
            rate_card_checks['milestones_active'] = 1

        # 3. On-Time Bonus — week-specific first, then is_active=1 fallback
        try:
            _ot = frappe.db.sql(
                "SELECT is_enabled FROM `tabRider Ontime Bonus Settings` "
                "WHERE `week_number`=%s AND `year`=%s LIMIT 1",
                (_wn_int, _yr_int), as_dict=True
            )
            if not _ot:
                _ot = frappe.db.sql(
                    "SELECT is_enabled FROM `tabRider Ontime Bonus Settings` WHERE is_active=1 LIMIT 1",
                    as_dict=True
                )
            _ot_row = _ot[0] if _ot else {}
            rate_card_checks['ontime_bonus_active'] = (int(_ot_row['is_enabled']) if _ot_row.get('is_enabled') is not None else 1)
        except Exception:
            rate_card_checks['ontime_bonus_active'] = 1

        # 4. Rating Bonus — week-specific first, then is_active=1 fallback
        try:
            _rt = frappe.db.sql(
                "SELECT is_enabled FROM `tabRider Rating Bonus Settings` "
                "WHERE `week_number`=%s AND `year`=%s LIMIT 1",
                (_wn_int, _yr_int), as_dict=True
            )
            if not _rt:
                _rt = frappe.db.sql(
                    "SELECT is_enabled FROM `tabRider Rating Bonus Settings` WHERE is_active=1 LIMIT 1",
                    as_dict=True
                )
            _rt_row = _rt[0] if _rt else {}
            rate_card_checks['rating_bonus_active'] = (int(_rt_row['is_enabled']) if _rt_row.get('is_enabled') is not None else 1)
        except Exception:
            rate_card_checks['rating_bonus_active'] = 1

        # 5–8. Global section toggles (stored in tabSingles, not per-week)
        rate_card_checks['shift_bonus_active'] = _singles_flag('shift_bonus_is_enabled')
        rate_card_checks['referral_bonus_active'] = _singles_flag('referral_bonus_is_enabled')
        rate_card_checks['festival_bonus_active'] = _singles_flag('festival_bonus_is_enabled')
        rate_card_checks['deduction_active'] = _singles_flag('deduction_policy_is_enabled')

        return {
            "type": "success",
            "data": {
                "payout_schedule": {
                    "week_start_day": schedule_settings['week_start_day'],
                    "week_end_day": schedule_settings['week_end_day']
                },
                "selected_week": selected_week,
                "week_summary": week_summary,
                "daily_earnings": daily_earnings,
                "week_total_earning": week_total_earning,
                "rate_card_checks": rate_card_checks,
                "rider_id": rider_id
            },
            "debug": {
                "current_date": str(datetime.now().date()),
                "queried_week_start": week_start,
                "queried_week_end": week_end,
                "queried_week_number": week_number,
                "queried_year": year
            }
        }
        
    except Exception as e:
        frappe.log_error(str(e), "Get Complete Earning History Error")
        return {
            "type": "error",
            "message": f"Error fetching complete earning history: {str(e)}"
        }


@frappe.whitelist(allow_guest=True)
def debug_current_week():
    """Debug helper for current week"""
    from frappe.utils import get_first_day_of_week, get_last_day_of_week, getdate
    today = getdate()
    return {
        "today": str(today),
        "week_start": str(get_first_day_of_week(today)),
        "week_end": str(get_last_day_of_week(today))
    }


@frappe.whitelist(allow_guest=True)
def get_rider_today_progress(rider_id):
    """
    Get rider's today progress - combined earnings for the current day.

    today_earnings = KM earnings (forward + backward)
                   + on-time bonus
                   + shift bonus
                   + weekly milestone earning newly unlocked today

    API Path: GET /api/method/sindhiapp.rider.rider_earnings_api.get_rider_today_progress

    Parameters:
    - rider_id: Rider ID (required)
    """
    try:
        if not rider_id:
            return {"type": "error", "message": "Rider ID is required"}

        if not frappe.db.exists("Rider", rider_id):
            return {"type": "error", "message": f"Rider {rider_id} not found"}

        # Block non-Active riders from accessing the home screen
        rider_status = frappe.db.get_value("Rider", rider_id, "status")
        if rider_status == "Inactive":
            return {
                "type": "error",
                "code": "ACCOUNT_INACTIVE",
                "message": "Your account is inactive. Please contact admin to reactivate."
            }
        if rider_status == "Suspended":
            return {
                "type": "error",
                "code": "ACCOUNT_SUSPENDED",
                "message": "Your account has been suspended. Please contact admin."
            }
        if rider_status == "Onboarding Pending":
            return {
                "type": "error",
                "code": "ONBOARDING_PENDING",
                "message": "Your account is pending admin approval. Please wait for verification."
            }

        from frappe.utils import getdate
        from datetime import datetime, time, timedelta

        today = getdate()
        yesterday = today - timedelta(days=1)

        # ── Time window (QR Settings or default 08:00–20:00) ──────────────────
        qr_settings = frappe.db.get_value(
            "QR Settings",
            {"is_qr_active_today": 1},
            ["qr_start_time", "qr_end_time"],
            as_dict=True
        )
        if qr_settings and qr_settings.get("qr_start_time") and qr_settings.get("qr_end_time"):
            st = qr_settings["qr_start_time"]
            et = qr_settings["qr_end_time"]
            start_datetime = datetime.combine(today, st if isinstance(st, time) else time(8, 0))
            end_datetime   = datetime.combine(today, et if isinstance(et, time) else time(20, 0))
        else:
            start_datetime = datetime.combine(today, time(8, 0))
            end_datetime   = datetime.combine(today, time(20, 0))

        # ── Pay settings ───────────────────────────────────────────────────────
        try:
            pay_settings = frappe.db.get_value(
                "Rider Pay Settings",
                {"is_active": 1},
                ["base_pay_per_km", "return_pay_per_km"],
                as_dict=True
            ) or {}
        except Exception:
            # is_active column may not exist on all environments — fetch any record
            try:
                pay_settings = frappe.db.get_value(
                    "Rider Pay Settings", {},
                    ["base_pay_per_km", "return_pay_per_km"],
                    as_dict=True
                ) or {}
            except Exception:
                pay_settings = {}
        base_pay_per_km   = flt(pay_settings.get("base_pay_per_km", 4), 2)
        return_pay_per_km = flt(pay_settings.get("return_pay_per_km", 2), 2)

        # Per-component active flags (added via ALTER TABLE — must use raw SQL)
        try:
            _ps_f = frappe.db.sql(
                "SELECT base_pay_forward_active, base_pay_return_active "
                "FROM `tabRider Pay Settings` WHERE is_active=1 LIMIT 1",
                as_dict=True
            )
            _pf = _ps_f[0] if _ps_f else {}
        except Exception:
            _pf = {}
        _fwd_active = int(_pf['base_pay_forward_active']) if _pf.get('base_pay_forward_active') is not None else 1
        _ret_active = int(_pf['base_pay_return_active'])  if _pf.get('base_pay_return_active')  is not None else 1
        if not _fwd_active:
            base_pay_per_km = 0.0
        if not _ret_active:
            return_pay_per_km = 0.0

        # ── 1. Today's KM earnings (forward + backward) ───────────────────────
        km_row = frappe.db.sql("""
            SELECT
                COUNT(*) AS order_count,
                COALESCE(SUM(actual_forward_distance), 0)  AS fwd_km,
                COALESCE(SUM(actual_backward_distance), 0) AS bwd_km
            FROM `tabDelivery_History`
            WHERE rider_id = %s
              AND status = 'Delivered'
              AND date_time_delivery >= %s
              AND date_time_delivery <= %s
        """, (rider_id, start_datetime, end_datetime), as_dict=True)

        order_count = int(km_row[0]["order_count"] if km_row else 0)
        fwd_km      = flt(km_row[0]["fwd_km"] if km_row else 0, 2)
        bwd_km      = flt(km_row[0]["bwd_km"] if km_row else 0, 2)
        km_earning  = round(fwd_km * base_pay_per_km + bwd_km * return_pay_per_km, 2)

        # ── 2. Today's on-time bonus ───────────────────────────────────────────
        try:
            ontime_settings = frappe.db.get_value(
                "Rider Ontime Bonus Settings",
                {"is_active": 1, "is_enabled": 1},
                ["bonus_per_delivery", "time_limit_minutes", "max_distance_km"],
                as_dict=True
            ) or {}
        except Exception:
            # is_active column may not exist on all environments
            try:
                ontime_settings = frappe.db.get_value(
                    "Rider Ontime Bonus Settings",
                    {"is_enabled": 1},
                    ["bonus_per_delivery", "time_limit_minutes", "max_distance_km"],
                    as_dict=True
                ) or {}
            except Exception:
                ontime_settings = {}
        bonus_per_del   = flt(ontime_settings.get("bonus_per_delivery", 0), 2)
        time_limit      = flt(ontime_settings.get("time_limit_minutes", 30), 2)
        max_dist        = flt(ontime_settings.get("max_distance_km", 10), 2)

        ontime_bonus = 0.0
        if bonus_per_del > 0:
            ot_row = frappe.db.sql("""
                SELECT COUNT(*) AS qualifying
                FROM `tabDelivery_History`
                WHERE rider_id = %s
                  AND status = 'Delivered'
                  AND date_time_delivery >= %s
                  AND date_time_delivery <= %s
                  AND actual_forward_time > 0
                  AND actual_forward_time <= %s
                  AND IFNULL(actual_forward_distance, 0) <= %s
            """, (rider_id, start_datetime, end_datetime, time_limit, max_dist), as_dict=True)
            qualifying_today = int(ot_row[0]["qualifying"] if ot_row else 0)
            ontime_bonus = round(qualifying_today * bonus_per_del, 2)
        else:
            qualifying_today = 0

        # ── 3. Today's shift bonus ─────────────────────────────────────────────
        active_shifts = _fetch_active_shifts()

        def _fmt_t(t):
            if hasattr(t, "total_seconds"):
                s = int(t.total_seconds())
                return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:00"
            return str(t)[:8]

        shift_bonus = 0.0
        shift_details = []
        for sh in active_shifts:
            st_str = _fmt_t(sh["start_time"])
            et_str = _fmt_t(sh["end_time"])
            bph    = flt(sh["bonus_per_hour"], 2)
            mins_row = frappe.db.sql("""
                SELECT COALESCE(SUM(actual_forward_time), 0) AS total_mins
                FROM `tabDelivery_History`
                WHERE rider_id = %s
                  AND status = 'Delivered'
                  AND date_time_delivery >= %s
                  AND date_time_delivery <= %s
                  AND actual_forward_time > 0
                  AND TIME(date_time_delivery) BETWEEN %s AND %s
            """, (rider_id, start_datetime, end_datetime, st_str, et_str), as_dict=True)
            total_mins = flt(mins_row[0]["total_mins"] if mins_row else 0, 3)
            sh_earn    = round((total_mins / 60) * bph, 2)
            shift_bonus += sh_earn
            shift_details.append({
                "shift_name": sh["shift_name"],
                "minutes_in_shift": round(total_mins, 2),
                "earning": sh_earn
            })
        shift_bonus = round(shift_bonus, 2)

        # ── 4. Weekly milestone earning newly unlocked today ───────────────────
        # milestone_today = total_incentive(week including today)
        #                 - total_incentive(week excluding today)
        # This makes the milestone earning appear on the day the threshold is crossed.

        # Get current week bounds (Mon–Sun containing today)
        week_day = today.weekday()  # Mon=0, Sun=6
        week_start = today - timedelta(days=week_day)
        week_end   = today

        # Resolve payout week_number / year for milestone filtering
        try:
            from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week
            _pw = get_current_payout_week()
            _wn = int(_pw.get("week_number") or 0)
            _yr = int(_pw.get("year") or 0)
        except Exception:
            _wn = 0
            _yr = 0

        def _milestone_incentive(delivery_count):
            # Use week-specific milestones first, fallback to is_active=1
            _ms_rows = []
            if _wn > 0 and _yr > 0:
                _ms_rows = frappe.db.sql("""
                    SELECT delivery_count, incentive_amount
                    FROM `tabRider Weekly Milestone`
                    WHERE week_number=%s AND year=%s AND IFNULL(delivery_count, 0) > 0
                    ORDER BY delivery_count ASC
                """, (_wn, _yr), as_dict=True)
            if not _ms_rows:
                try:
                    _ms_rows = frappe.db.sql("""
                        SELECT delivery_count, incentive_amount
                        FROM `tabRider Weekly Milestone`
                        WHERE is_active=1 AND IFNULL(delivery_count, 0) > 0
                        ORDER BY delivery_count ASC
                    """, as_dict=True)
                except Exception:
                    # is_active column not present on this environment — fetch all milestones
                    _ms_rows = frappe.db.sql("""
                        SELECT delivery_count, incentive_amount
                        FROM `tabRider Weekly Milestone`
                        WHERE IFNULL(delivery_count, 0) > 0
                        ORDER BY delivery_count ASC
                    """, as_dict=True)
            milestone_rows = _ms_rows
            total = 0.0
            for m in milestone_rows:
                if delivery_count >= int(m.get("delivery_count") or 0):
                    total += flt(m.get("incentive_amount"), 2)
            return round(total, 2)

        week_total_row = frappe.db.sql("""
            SELECT COUNT(*) AS cnt
            FROM `tabDelivery_History`
            WHERE rider_id = %s
              AND status = 'Delivered'
              AND DATE(date_time_delivery) BETWEEN %s AND %s
        """, (rider_id, week_start, week_end), as_dict=True)
        week_deliveries = int(week_total_row[0]["cnt"] if week_total_row else 0)

        prev_week_row = frappe.db.sql("""
            SELECT COUNT(*) AS cnt
            FROM `tabDelivery_History`
            WHERE rider_id = %s
              AND status = 'Delivered'
              AND DATE(date_time_delivery) BETWEEN %s AND %s
        """, (rider_id, week_start, yesterday), as_dict=True)
        prev_deliveries = int(prev_week_row[0]["cnt"] if prev_week_row else 0)

        milestone_today = round(
            _milestone_incentive(week_deliveries) - _milestone_incentive(prev_deliveries), 2
        )

        # ── Combined today_earnings ────────────────────────────────────────────
        today_earnings = round(km_earning + ontime_bonus + shift_bonus + milestone_today, 2)

        return {
            "type": "success",
            "data": {
                "today_earnings": today_earnings,
                "today_orders": order_count,
                "today_distance_km": round(fwd_km, 2),
                "today_backward_distance_km": round(bwd_km if _ret_active else 0.0, 2),
                "breakdown": {
                    "km_earning": km_earning,
                    "ontime_bonus": ontime_bonus,
                    "shift_bonus": shift_bonus,
                    "milestone_earning_today": milestone_today
                },
                "base_pay_per_km": base_pay_per_km,
                "return_pay_per_km": return_pay_per_km,
                "ontime_qualified_today": qualifying_today,
                "shift_details": shift_details,
                "date": str(today),
                "time_window": {
                    "start": start_datetime.strftime("%Y-%m-%d %H:%M:%S"),
                    "end": end_datetime.strftime("%Y-%m-%d %H:%M:%S")
                }
            }
        }

    except Exception as e:
        frappe.log_error(str(e), "Get Rider Today Progress Error")
        return {
            "type": "error",
            "message": f"Error fetching today's progress: {str(e)}"
        }
    """
    Debug endpoint to check current week calculation
    Shows what week today's date falls into
    """
    try:
        from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week, get_payout_week_for_datetime
        from sindhiapp.sindhiapp.doctype.payout_schedule_settings.payout_schedule_settings import get_payout_schedule_settings
        
        # Get schedule settings
        schedule_response = get_payout_schedule_settings()
        schedule_settings = schedule_response.get('data') if schedule_response.get('success') else None
        
        # Get current week
        current_week = get_current_payout_week()
        
        # Also calculate for April 23, 2026 explicitly
        april_23 = datetime(2026, 4, 23)
        april_23_week = get_payout_week_for_datetime(april_23, schedule_settings)
        
        return {
            "type": "success",
            "data": {
                "today": str(datetime.now().date()),
                "today_datetime": str(datetime.now()),
                "current_week_calculated": current_week,
                "april_23_2026_week": april_23_week,
                "schedule_settings": schedule_settings,
                "explanation": {
                    "message": "This shows what week today's date falls into based on your Payout Schedule Settings",
                    "note": "If week_start_day is Monday, then April 23 (Thursday) should be in the week Monday Apr 20 - Sunday Apr 26"
                }
            }
        }
    except Exception as e:
        return {
            "type": "error",
            "message": str(e)
        }
