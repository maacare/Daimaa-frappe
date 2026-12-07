"""
Rider Incentive & Variable Management APIs
Handles Fixed Weekly Pay, Base Pay per KM, and Weekly Delivery Milestones

APIs:
1. GET/UPDATE Pay Settings (Fixed Weekly Pay, Base Pay per KM, Distance Source)
2. CRUD for Weekly Delivery Milestones
3. Get Rider Earnings Calculation
"""

import frappe
import json
from datetime import datetime, timedelta


# ---------------------------------------------------------------------------
# Week-stamping helper
# ---------------------------------------------------------------------------

def _gap_aware_week_info():
    """Return the payout week info dict for the current *activation* week.

    Normally identical to get_current_payout_week().  During the 'gap' period
    — today is past the week_end_date but the next week_start_day has not yet
    arrived (e.g. Mon–Wed schedule: Thursday–Sunday are gap days) — the raw
    calculator still returns the week that just ended.  This helper detects
    that condition and advances to the next configured week, so the UI and
    record-stamping always reflect the rate card that is actually live.
    """
    from sindhiapp.sindhiapp.utils.payout_week_calculator import (
        get_current_payout_week, get_payout_week_for_datetime,
        WEEKDAY_MAP, _load_schedule_settings,
    )
    from datetime import date, datetime, timedelta
    from frappe.utils import getdate

    wi = get_current_payout_week()
    today = date.today()
    week_end_date = getdate(str(wi.get("week_end_date") or ""))

    if today > week_end_date:
        # Gap period: compute next occurrence of week_start_day
        settings = _load_schedule_settings()
        wsd = WEEKDAY_MAP[settings["week_start_day"]]
        d2n = (wsd - today.weekday()) % 7
        ns = today + timedelta(days=d2n)
        wi = get_payout_week_for_datetime(datetime.combine(ns, datetime.min.time()))

    return wi


def _get_current_week_info():
    """Return (week_number, year, week_start_date) for the rate-card activation week.
    Returns (0, 0, None) if the week calculator is unavailable."""
    try:
        wi = _gap_aware_week_info()
        return wi.get("week_number", 0), wi.get("year", 0), wi.get("week_start_date")
    except Exception:
        return 0, 0, None


def _stamp_week_fields(doc):
    """Set week_number / year / week_start_date on a Frappe doc (in-place)."""
    wn, yr, ws = _get_current_week_info()
    doc.week_number = wn
    doc.year = yr
    doc.week_start_date = str(ws) if ws else None


def _log_rc(content):
    """Insert an activity-log comment visible on the Rate Card page."""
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
            VALUES (%s, 'Info', 'Rate Card', 'rate-card', %s, %s, NOW(), NOW(), 'Administrator', 0)
        """, (frappe.generate_hash(length=10), content, actor))
    except Exception:
        pass


def _get_next_week_info():
    """Return (week_number, year, week_start_date) for the NEXT payout week.
    Uses the payout week counter (wn+1), NOT ISO calendar week numbers."""
    from datetime import date, timedelta
    wn, yr, ws = _get_current_week_info()
    if wn == 0:
        return 0, 0, None
    # Payout week number is simply current + 1
    next_wn = wn + 1
    next_yr = yr
    next_ws = None
    # Calculate next week's start date for display purposes only
    if ws:
        try:
            ws_date = date.fromisoformat(str(ws)) if not hasattr(ws, 'year') else ws
            next_ws = ws_date + timedelta(days=7)
            # Year rollover: detect via the actual date, not ISO week
            if next_ws.year > yr:
                next_yr = next_ws.year
        except Exception:
            pass
    # Handle payout week counter rollover (weeks 1-52)
    if next_wn > 52 and next_yr == yr:
        next_wn = 1
        next_yr = yr + 1
    return next_wn, next_yr, next_ws


def _upsert_week_single_record(doctype, week_number, year, week_start_date, fields_dict):
    """Create or update a doctype record for a specific future week (draft, is_active=0).
    Uses raw SQL to bypass Frappe ORM meta-cache issues (week fields not in JSON meta)."""
    table = f"tab{doctype}"
    user = frappe.session.user or 'Administrator'
    now = frappe.utils.now()
    wsd = str(week_start_date) if week_start_date else None

    existing = frappe.db.sql(
        f"SELECT `name` FROM `{table}` WHERE week_number=%s AND year=%s LIMIT 1",
        (week_number, year), as_list=True
    )

    # Fallback: by settings_name unique key — ONLY for records that have no week_number yet
    # (created before the week columns were added via ALTER TABLE, so week_number IS NULL/0).
    # Do NOT fall back to records that already carry a different week_number — that would
    # silently overwrite the current-week active record without stamping the correct week,
    # causing get_rate_card_for_week to miss the draft and fall back to is_active=1.
    if not existing and fields_dict.get('settings_name'):
        existing = frappe.db.sql(
            f"SELECT `name` FROM `{table}` WHERE settings_name=%s "
            f"AND (week_number IS NULL OR week_number=0) LIMIT 1",
            (fields_dict['settings_name'],), as_list=True
        )

    if existing:
        rec_name = existing[0][0]
        # Always stamp week_number and year so get_rate_card_for_week can locate this record.
        set_parts = ["`week_number`=%s", "`year`=%s",
                     "`week_start_date`=%s", "`modified`=%s", "`modified_by`=%s"]
        vals = [week_number, year, wsd, now, user]
        for k, v in fields_dict.items():
            set_parts.append(f"`{k}`=%s")
            vals.append(v)
        vals.append(rec_name)
        frappe.db.sql(
            f"UPDATE `{table}` SET {', '.join(set_parts)} WHERE `name`=%s",
            vals
        )
    else:
        rec_name = frappe.generate_hash(length=10)
        cols = ['`name`', '`owner`', '`creation`', '`modified`', '`modified_by`',
                '`docstatus`', '`idx`', '`is_active`', '`week_number`', '`year`', '`week_start_date`']
        vals = [rec_name, user, now, now, user, 0, 0, 0, week_number, year, wsd]
        for k, v in fields_dict.items():
            cols.append(f'`{k}`')
            vals.append(v)
        frappe.db.sql(
            f"INSERT INTO `{table}` ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(vals))})",
            vals
        )


# ==========================================
# PAY SETTINGS APIs (Regular Table)
# ==========================================

@frappe.whitelist(allow_guest=True)
def get_pay_settings():
    """
    Get active pay settings for riders
    
    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_pay_settings
    
    Response (Success):
    {
        "type": "success",
        "data": {
            "name": "PAY-SETTINGS-00001",
            "settings_name": "Default Settings",
            "fixed_weekly_pay": 2250,
            "base_pay_per_km": 4,
            "distance_source": "Google Maps API",
            "is_active": 1
        }
    }
    """
    try:
        # Use raw SQL — week-specific first, then is_active=1 fallback.
        # frappe.db.get_value with dict filters silently fails for ALTER TABLE columns.
        _wn, _yr, _ = _get_current_week_info()
        try:
            _ps_rows = None
            if _wn > 0 and _yr > 0:
                _ps_rows = frappe.db.sql(
                    "SELECT name, settings_name, fixed_weekly_pay, base_pay_per_km, "
                    "return_pay_per_km, distance_source, is_active, "
                    "fixed_pay_active, base_pay_forward_active, base_pay_return_active "
                    "FROM `tabRider Pay Settings` WHERE week_number=%s AND year=%s LIMIT 1",
                    (_wn, _yr), as_dict=True
                )
            if not _ps_rows:
                _ps_rows = frappe.db.sql(
                    "SELECT name, settings_name, fixed_weekly_pay, base_pay_per_km, "
                    "return_pay_per_km, distance_source, is_active, "
                    "fixed_pay_active, base_pay_forward_active, base_pay_return_active "
                    "FROM `tabRider Pay Settings` WHERE is_active=1 LIMIT 1",
                    as_dict=True
                )
            active_settings = _ps_rows[0] if _ps_rows else None
        except Exception:
            # Flag columns not yet migrated — fetch without them and default flags to 1
            try:
                _ps_rows = frappe.db.sql(
                    "SELECT name, settings_name, fixed_weekly_pay, base_pay_per_km, "
                    "return_pay_per_km, distance_source, is_active "
                    "FROM `tabRider Pay Settings` WHERE is_active=1 LIMIT 1",
                    as_dict=True
                )
                active_settings = _ps_rows[0] if _ps_rows else None
            except Exception:
                active_settings = None
            if active_settings:
                active_settings["fixed_pay_active"] = 1
                active_settings["base_pay_forward_active"] = 1
                active_settings["base_pay_return_active"] = 1
        
        if not active_settings:
            # Create default settings if none exists
            settings = frappe.new_doc("Rider Pay Settings")
            settings.settings_name = "Default Settings"
            settings.fixed_weekly_pay = 2250
            settings.base_pay_per_km = 4
            settings.return_pay_per_km = 2
            settings.distance_source = "Google Maps API"
            settings.is_active = 1
            settings.insert(ignore_permissions=True)
            frappe.db.commit()
            
            active_settings = {
                "name": settings.name,
                "settings_name": settings.settings_name,
                "fixed_weekly_pay": settings.fixed_weekly_pay,
                "base_pay_per_km": settings.base_pay_per_km,
                "return_pay_per_km": settings.return_pay_per_km,
                "distance_source": settings.distance_source,
                "is_active": settings.is_active
            }
        
        return json.dumps({
            "type": "success",
            "data": active_settings
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Pay Settings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching pay settings: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def get_all_pay_settings():
    """
    Get all pay settings records
    
    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_all_pay_settings
    
    Response (Success):
    {
        "type": "success",
        "data": [
            {
                "name": "PAY-SETTINGS-00001",
                "settings_name": "Default Settings",
                "fixed_weekly_pay": 2250,
                "base_pay_per_km": 4,
                "distance_source": "Google Maps API",
                "is_active": 1
            }
        ]
    }
    """
    try:
        settings_list = frappe.get_all(
            "Rider Pay Settings",
            fields=["name", "settings_name", "fixed_weekly_pay", "base_pay_per_km", "distance_source", "is_active"],
            order_by="is_active desc, creation desc"
        )
        
        return json.dumps({
            "type": "success",
            "data": settings_list
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get All Pay Settings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching pay settings: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def create_pay_settings(settings_name, fixed_weekly_pay, base_pay_per_km, distance_source="Google Maps API", is_active=0):
    """
    Create new pay settings
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.create_pay_settings
    
    Parameters (JSON body):
    {
        "settings_name": "Premium Settings",
        "fixed_weekly_pay": 3000,
        "base_pay_per_km": 5,
        "distance_source": "Google Maps API",
        "is_active": 1
    }
    """
    try:
        # If this is set as active, deactivate others
        if int(is_active) == 1:
            frappe.db.sql("UPDATE `tabRider Pay Settings` SET is_active = 0")
        
        settings = frappe.new_doc("Rider Pay Settings")
        settings.settings_name = settings_name
        settings.fixed_weekly_pay = float(fixed_weekly_pay)
        settings.base_pay_per_km = float(base_pay_per_km)
        settings.distance_source = distance_source
        settings.is_active = int(is_active)
        _stamp_week_fields(settings)
        settings.insert(ignore_permissions=True)
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Pay settings created successfully",
            "data": {
                "name": settings.name,
                "settings_name": settings.settings_name,
                "fixed_weekly_pay": settings.fixed_weekly_pay,
                "base_pay_per_km": settings.base_pay_per_km,
                "distance_source": settings.distance_source,
                "is_active": settings.is_active
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Create Pay Settings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error creating pay settings: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def update_pay_settings(settings_id, settings_name=None, fixed_weekly_pay=None, base_pay_per_km=None, return_pay_per_km=None, distance_source=None, is_active=None):
    """
    Update pay settings for riders
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.update_pay_settings
    
    Parameters (JSON body):
    {
        "settings_id": "PAY-SETTINGS-00001",
        "settings_name": "Updated Settings",
        "fixed_weekly_pay": 2500,
        "base_pay_per_km": 5,
        "distance_source": "Google Maps API",
        "is_active": 1
    }
    """
    try:
        if not frappe.db.exists("Rider Pay Settings", settings_id):
            return json.dumps({
                "type": "error",
                "message": "Pay settings not found"
            })
        
        settings = frappe.get_doc("Rider Pay Settings", settings_id)
        
        # Update only provided fields
        if settings_name is not None:
            settings.settings_name = settings_name
        if fixed_weekly_pay is not None:
            settings.fixed_weekly_pay = float(fixed_weekly_pay)
        if base_pay_per_km is not None:
            settings.base_pay_per_km = float(base_pay_per_km)
        if return_pay_per_km is not None:
            settings.return_pay_per_km = float(return_pay_per_km)
        if distance_source is not None:
            settings.distance_source = distance_source
        if is_active is not None:
            # If setting as active, deactivate others first
            if int(is_active) == 1:
                frappe.db.sql("UPDATE `tabRider Pay Settings` SET is_active = 0 WHERE name != %s", settings_id)
            settings.is_active = int(is_active)

        _stamp_week_fields(settings)
        settings.save(ignore_permissions=True)
        _log_rc(f'Pay settings updated — fixed ₹{settings.fixed_weekly_pay}, base ₹{settings.base_pay_per_km}/km')
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Pay settings updated successfully",
            "data": {
                "name": settings.name,
                "settings_name": settings.settings_name,
                "fixed_weekly_pay": settings.fixed_weekly_pay,
                "base_pay_per_km": settings.base_pay_per_km,
                "return_pay_per_km": settings.return_pay_per_km,
                "distance_source": settings.distance_source,
                "is_active": settings.is_active
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Update Pay Settings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error updating pay settings: {str(e)}"
        })


def _ensure_pay_settings_flag_columns():
    """
    Add the three field-active flag columns to tabRider Pay Settings if they don't
    exist yet (i.e. bench migrate hasn't been run since the patch was added).
    Safe to call multiple times — skips columns that already exist.
    """
    flag_columns = [
        "fixed_pay_active",
        "base_pay_forward_active",
        "base_pay_return_active",
    ]
    for col in flag_columns:
        exists = frappe.db.sql(
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_schema = DATABASE() "
            "AND table_name = 'tabRider Pay Settings' "
            "AND column_name = %s",
            (col,)
        )[0][0]
        if not exists:
            frappe.db.sql(
                f"ALTER TABLE `tabRider Pay Settings` "
                f"ADD COLUMN `{col}` TINYINT(1) NOT NULL DEFAULT 1"
            )
            frappe.db.commit()


@frappe.whitelist(allow_guest=True)
def toggle_pay_settings_field(name, field_name, is_active):
    """
    Toggle a single field's active flag on a Rider Pay Settings record.

    API Path: POST /api/method/sindhiapp.rider.incentive_api.toggle_pay_settings_field

    Parameters:
    - name       : document name (e.g. "PAY-SETTINGS-00001")
    - field_name : one of fixed_pay_active | base_pay_forward_active | base_pay_return_active
    - is_active  : 0 or 1
    """
    ALLOWED_FLAGS = {"fixed_pay_active", "base_pay_forward_active", "base_pay_return_active"}
    try:
        if field_name not in ALLOWED_FLAGS:
            return json.dumps({"type": "error", "message": f"Invalid field: {field_name}"})

        if not frappe.db.exists("Rider Pay Settings", name):
            return json.dumps({"type": "error", "message": "Pay settings record not found"})

        # Ensure all three flag columns exist (auto-migrate if bench migrate hasn't run yet)
        _ensure_pay_settings_flag_columns()

        frappe.db.set_value("Rider Pay Settings", name, field_name, int(is_active))
        frappe.db.commit()

        return json.dumps({"type": "success", "message": "Field flag updated", "field": field_name, "is_active": int(is_active)})
    except Exception as e:
        frappe.log_error(message=str(e), title="Toggle Pay Settings Field Failed")
        return json.dumps({"type": "error", "message": str(e)})


@frappe.whitelist(allow_guest=True)
def delete_pay_settings(settings_id):
    """
    Delete pay settings

    API Path: POST /api/method/sindhiapp.rider.incentive_api.delete_pay_settings

    Parameters (JSON body):
    {
        "settings_id": "PAY-SETTINGS-00001"
    }
    """
    try:
        if not frappe.db.exists("Rider Pay Settings", settings_id):
            return json.dumps({
                "type": "error",
                "message": "Pay settings not found"
            })
        
        # Check if it's the active setting
        is_active = frappe.db.get_value("Rider Pay Settings", settings_id, "is_active")
        if is_active:
            return json.dumps({
                "type": "error",
                "message": "Cannot delete active pay settings. Please set another as active first."
            })
        
        frappe.delete_doc("Rider Pay Settings", settings_id, ignore_permissions=True)
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Pay settings deleted successfully"
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Delete Pay Settings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error deleting pay settings: {str(e)}"
        })


# ==========================================
# WEEKLY DELIVERY MILESTONES APIs
# ==========================================

@frappe.whitelist(allow_guest=True)
def get_milestones():
    """
    Get all weekly delivery milestones
    
    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_milestones
    
    Response (Success):
    {
        "type": "success",
        "data": [
            {
                "name": "MILESTONE-0001",
                "delivery_count": 90,
                "incentive_amount": 720
            },
            {
                "name": "MILESTONE-0002",
                "delivery_count": 100,
                "incentive_amount": 1000
            }
        ]
    }
    """
    try:
        wn, yr, _ = _get_current_week_info()
        try:
            # Primary: only current week's active milestones — excludes pre-saved
            # next-week records (same table, week_number=nwn, is_active=0)
            if wn > 0 and yr > 0:
                milestones = frappe.get_all(
                    "Rider Weekly Milestone",
                    filters={"week_number": wn, "year": yr, "is_active": 1},
                    fields=["name", "delivery_count", "incentive_amount", "is_active"],
                    order_by="delivery_count asc"
                )
            else:
                milestones = []
            # Fallback: pre-migration records without week_number stamped
            if not milestones:
                milestones = frappe.get_all(
                    "Rider Weekly Milestone",
                    filters={"is_active": 1},
                    fields=["name", "delivery_count", "incentive_amount", "is_active"],
                    order_by="delivery_count asc"
                )
        except Exception:
            # is_active column not yet migrated — fetch without it, default all to active
            milestones = frappe.get_all(
                "Rider Weekly Milestone",
                fields=["name", "delivery_count", "incentive_amount"],
                order_by="delivery_count asc"
            )
            for m in milestones:
                m["is_active"] = 1

        return json.dumps({
            "type": "success",
            "data": milestones,
            "milestones_active": 1 if milestones else 0
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Milestones Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching milestones: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def add_milestone(delivery_count, incentive_amount):
    """
    Add a new weekly delivery milestone
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.add_milestone
    
    Parameters (JSON body):
    {
        "delivery_count": 90,
        "incentive_amount": 720
    }
    
    Response (Success):
    {
        "type": "success",
        "message": "Milestone added successfully",
        "data": {
            "name": "MILESTONE-0001",
            "delivery_count": 90,
            "incentive_amount": 720
        }
    }
    """
    try:
        # Validate inputs
        delivery_count = int(delivery_count)
        incentive_amount = float(incentive_amount)
        
        if delivery_count <= 0:
            return json.dumps({
                "type": "error",
                "message": "Delivery count must be greater than 0"
            })
            
        if incentive_amount <= 0:
            return json.dumps({
                "type": "error",
                "message": "Incentive amount must be greater than 0"
            })
        
        # Check if milestone with same delivery count exists
        existing = frappe.db.sql(
            "SELECT name FROM `tabRider Weekly Milestone` WHERE delivery_count = %s",
            (delivery_count,)
        )
        if existing:
            return json.dumps({
                "type": "error",
                "message": f"Milestone for {delivery_count} deliveries already exists"
            })
        
        # Generate name using autoname pattern MILESTONE-.####
        last_name = frappe.db.sql(
            "SELECT name FROM `tabRider Weekly Milestone` ORDER BY name DESC LIMIT 1"
        )
        if last_name:
            # Extract number from last name like MILESTONE-0001
            last_num = int(last_name[0][0].split('-')[-1])
            new_num = last_num + 1
        else:
            new_num = 1
        
        milestone_name = f"MILESTONE-{new_num:04d}"
        
        # Use raw SQL to bypass Frappe ORM cache issue
        _wn, _yr, _ws = _get_current_week_info()
        _ensure_milestone_is_active_column()
        frappe.db.sql("""
            INSERT INTO `tabRider Weekly Milestone` 
            (name, creation, modified, modified_by, owner, docstatus, idx,
             delivery_count, incentive_amount, week_number, year, week_start_date, is_active)
            VALUES (%s, NOW(), NOW(), %s, %s, 0, 0, %s, %s, %s, %s, %s, 1)
        """, (milestone_name, frappe.session.user, frappe.session.user,
              delivery_count, incentive_amount, _wn, _yr,
              str(_ws) if _ws else None))
        _log_rc(f'Milestone added — {delivery_count} orders → ₹{incentive_amount}')
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Milestone added successfully",
            "data": {
                "name": milestone_name,
                "delivery_count": delivery_count,
                "incentive_amount": incentive_amount
            }
        })
        
    except ValueError:
        return json.dumps({
            "type": "error",
            "message": "Invalid delivery count or incentive amount"
        })
    except Exception as e:
        frappe.log_error(message=str(e), title="Add Milestone Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error adding milestone: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def update_milestone(milestone_id, delivery_count=None, incentive_amount=None):
    """
    Update an existing weekly delivery milestone
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.update_milestone
    
    Parameters (JSON body):
    {
        "milestone_id": "MILESTONE-0001",
        "delivery_count": 95,
        "incentive_amount": 800
    }
    
    Response (Success):
    {
        "type": "success",
        "message": "Milestone updated successfully",
        "data": {
            "name": "MILESTONE-0001",
            "delivery_count": 95,
            "incentive_amount": 800
        }
    }
    """
    try:
        # Check if milestone exists using raw SQL
        existing = frappe.db.sql(
            "SELECT name, delivery_count, incentive_amount FROM `tabRider Weekly Milestone` WHERE name = %s",
            (milestone_id,), as_dict=True
        )
        if not existing:
            return json.dumps({
                "type": "error",
                "message": "Milestone not found"
            })
        
        current = existing[0]
        new_delivery_count = current['delivery_count']
        new_incentive_amount = current['incentive_amount']
        
        # Update only provided fields
        if delivery_count is not None:
            delivery_count = int(delivery_count)
            if delivery_count <= 0:
                return json.dumps({
                    "type": "error",
                    "message": "Delivery count must be greater than 0"
                })
            # Check if another milestone with same delivery count exists
            duplicate = frappe.db.sql(
                "SELECT name FROM `tabRider Weekly Milestone` WHERE delivery_count = %s AND name != %s",
                (delivery_count, milestone_id)
            )
            if duplicate:
                return json.dumps({
                    "type": "error",
                    "message": f"Another milestone for {delivery_count} deliveries already exists"
                })
            new_delivery_count = delivery_count
            
        if incentive_amount is not None:
            incentive_amount = float(incentive_amount)
            if incentive_amount <= 0:
                return json.dumps({
                    "type": "error",
                    "message": "Incentive amount must be greater than 0"
                })
            new_incentive_amount = incentive_amount
        
        # Use raw SQL to update
        frappe.db.sql("""
            UPDATE `tabRider Weekly Milestone` 
            SET delivery_count = %s, incentive_amount = %s, modified = NOW(), modified_by = %s
            WHERE name = %s
        """, (new_delivery_count, new_incentive_amount, frappe.session.user, milestone_id))
        _log_rc(f'Milestone updated — {new_delivery_count} orders → ₹{new_incentive_amount}')
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Milestone updated successfully",
            "data": {
                "name": milestone_id,
                "delivery_count": new_delivery_count,
                "incentive_amount": new_incentive_amount
            }
        })
        
    except ValueError:
        return json.dumps({
            "type": "error",
            "message": "Invalid delivery count or incentive amount"
        })
    except Exception as e:
        frappe.log_error(message=str(e), title="Update Milestone Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error updating milestone: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def delete_milestone(milestone_id):
    """
    Delete a weekly delivery milestone
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.delete_milestone
    
    Parameters (JSON body):
    {
        "milestone_id": "MILESTONE-0001"
    }
    
    Response (Success):
    {
        "type": "success",
        "message": "Milestone deleted successfully"
    }
    """
    try:
        # Check if exists using raw SQL
        existing = frappe.db.sql(
            "SELECT name FROM `tabRider Weekly Milestone` WHERE name = %s",
            (milestone_id,)
        )
        if not existing:
            return json.dumps({
                "type": "error",
                "message": "Milestone not found"
            })
        
        # Use raw SQL to delete
        frappe.db.sql("DELETE FROM `tabRider Weekly Milestone` WHERE name = %s", (milestone_id,))
        _log_rc(f'Milestone deleted — {milestone_id}')
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Milestone deleted successfully"
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Delete Milestone Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error deleting milestone: {str(e)}"
        })


def _ensure_milestone_is_active_column():
    """
    Add is_active column to tabRider Weekly Milestone if it doesn't exist yet.
    Safe to call multiple times.
    """
    exists = frappe.db.sql(
        "SELECT COUNT(*) FROM information_schema.columns "
        "WHERE table_schema = DATABASE() "
        "AND table_name = 'tabRider Weekly Milestone' "
        "AND column_name = 'is_active'"
    )[0][0]
    if not exists:
        frappe.db.sql(
            "ALTER TABLE `tabRider Weekly Milestone` "
            "ADD COLUMN `is_active` TINYINT(1) NOT NULL DEFAULT 1"
        )
        frappe.db.commit()


@frappe.whitelist(allow_guest=True)
def toggle_milestone(milestone_id, is_active):
    """
    Toggle the active flag on a Weekly Delivery Milestone.

    API Path: POST /api/method/sindhiapp.rider.incentive_api.toggle_milestone

    Parameters:
    - milestone_id : document name (e.g. "MILESTONE-0001")
    - is_active    : 0 or 1
    """
    try:
        existing = frappe.db.sql(
            "SELECT name FROM `tabRider Weekly Milestone` WHERE name = %s",
            (milestone_id,)
        )
        if not existing:
            return json.dumps({"type": "error", "message": "Milestone not found"})

        _ensure_milestone_is_active_column()
        frappe.db.sql(
            "UPDATE `tabRider Weekly Milestone` SET is_active = %s WHERE name = %s",
            (int(is_active), milestone_id)
        )
        frappe.db.commit()

        return json.dumps({"type": "success", "message": "Milestone updated", "is_active": int(is_active)})
    except Exception as e:
        frappe.log_error(message=str(e), title="Toggle Milestone Failed")
        return json.dumps({"type": "error", "message": str(e)})


@frappe.whitelist(allow_guest=True)
def toggle_all_milestones(is_active, week_number=None, year=None):
    """
    Bulk-toggle all Weekly Delivery Milestones for a given week.

    API Path: POST /api/method/sindhiapp.rider.incentive_api.toggle_all_milestones

    Parameters:
    - is_active    : 0 or 1
    - week_number  : int  (omit or null = current week)
    - year         : int  (omit or null = current year)
    """
    try:
        _ensure_milestone_is_active_column()

        if week_number is None or year is None:
            _wn, _yr, _ = _get_current_week_info()
            week_number = _wn
            year = _yr

        frappe.db.sql(
            "UPDATE `tabRider Weekly Milestone` SET is_active = %s "
            "WHERE week_number = %s AND year = %s",
            (int(is_active), int(week_number), int(year))
        )
        frappe.db.commit()

        return json.dumps({
            "type": "success",
            "message": "All milestones updated",
            "is_active": int(is_active)
        })
    except Exception as e:
        frappe.log_error(message=str(e), title="Toggle All Milestones Failed")
        return json.dumps({"type": "error", "message": str(e)})


# ==========================================
# CARD-LEVEL FEATURE FLAG HELPERS
# ==========================================
# We store card-level enable/disable flags directly in tabSingles under
# doctype='Rider Incentive Settings'.  This bypasses doctype-field metadata so
# no ALTER TABLE or bench migrate is needed.

def _get_feature_flag(key, default=1):
    """Read a card feature-enabled flag from tabSingles. Returns 1 if not set."""
    try:
        row = frappe.db.sql(
            "SELECT value FROM `tabSingles` "
            "WHERE doctype = 'Rider Incentive Settings' AND field = %s",
            (key,)
        )
        if row and row[0][0] is not None:
            return int(row[0][0])
    except Exception:
        pass
    return default


def _set_feature_flag(key, val):
    """Upsert a card feature-enabled flag into tabSingles."""
    frappe.db.sql(
        "INSERT INTO `tabSingles` (doctype, field, value) "
        "VALUES ('Rider Incentive Settings', %s, %s) "
        "ON DUPLICATE KEY UPDATE value = %s",
        (key, str(int(val)), str(int(val)))
    )
    frappe.db.commit()


# ---------------------------------------------------------------------------
# Per-week card flag helpers
# Shift Bonus / Festival Bonus / Deduction Policy can be toggled ON/OFF
# independently for each payout week using the same nw_*_{wn}_{yr} key scheme
# already used by the "next week" draft modal.
# ---------------------------------------------------------------------------

_CARD_FLAG_NW_PREFIX = {
    'shift_bonus_is_enabled':      'nw_shift_en',
    'festival_bonus_is_enabled':   'nw_festival_en',
    'deduction_policy_is_enabled': 'nw_deduction_en',
}


def _get_week_card_flag(global_key, week_number, year, default=1):
    """Read a card-level enable flag for a specific payout week.

    Checks the per-week key (nw_{section}_en_{wn}_{yr}) first so the admin
    can enable/disable Shift/Festival/Deduction independently per week.
    Falls back to the global flag for backward compatibility with records
    written before per-week scoping was introduced.
    """
    prefix = _CARD_FLAG_NW_PREFIX.get(global_key)
    if prefix and week_number and year:
        nw_key = f'{prefix}_{int(week_number)}_{int(year)}'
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
    return _get_feature_flag(global_key, default)


def _set_week_card_flag(global_key, week_number, year, val):
    """Write a card-level enable flag for a specific payout week.

    Stores the value in two places:
      1. Per-week key (nw_{section}_en_{wn}_{yr}) — scoped to this week so
         a different toggle value for Week N+1 does not overwrite Week N.
      2. Global key — so any code paths that still read the global flag
         (payout engine, backward-compat reads) see the current week's state.

    Uses DELETE + INSERT rather than ON DUPLICATE KEY UPDATE because tabSingles
    may lack a UNIQUE constraint on (doctype, field), causing duplicate rows.
    Multiple rows for the same key would make the LIMIT 1 read return a stale
    (old) value on the next request.
    """
    prefix = _CARD_FLAG_NW_PREFIX.get(global_key)
    if prefix and week_number and year:
        nw_key = f'{prefix}_{int(week_number)}_{int(year)}'
        frappe.db.sql(
            "DELETE FROM `tabSingles` WHERE doctype='Rider Incentive Settings' AND field=%s",
            (nw_key,)
        )
        frappe.db.sql(
            "INSERT INTO `tabSingles` (doctype, field, value) "
            "VALUES ('Rider Incentive Settings', %s, %s)",
            (nw_key, str(int(val)))
        )
    # Mirror to global so existing reads that use _get_feature_flag stay accurate
    _set_feature_flag(global_key, val)


@frappe.whitelist(allow_guest=True)
def toggle_shift_bonus_card(is_enabled, week_number=None, year=None):
    """Enable / disable the Shift Bonus card for the specified (or current) payout week."""
    try:
        if week_number is None or year is None:
            _wn, _yr, _ = _get_current_week_info()
            week_number, year = _wn, _yr
        _set_week_card_flag('shift_bonus_is_enabled', int(week_number), int(year), int(is_enabled))
        return json.dumps({"type": "success", "is_enabled": int(is_enabled)})
    except Exception as e:
        frappe.log_error(message=str(e), title="Toggle Shift Bonus Card Failed")
        return json.dumps({"type": "error", "message": str(e)})


@frappe.whitelist(allow_guest=True)
def toggle_referral_bonus_card(is_enabled):
    """Enable / disable the Referral Bonus card globally."""
    try:
        _set_feature_flag('referral_bonus_is_enabled', int(is_enabled))
        return json.dumps({"type": "success", "is_enabled": int(is_enabled)})
    except Exception as e:
        frappe.log_error(message=str(e), title="Toggle Referral Bonus Card Failed")
        return json.dumps({"type": "error", "message": str(e)})


@frappe.whitelist(allow_guest=True)
def toggle_festival_bonus_card(is_enabled, week_number=None, year=None):
    """Enable / disable the Festival Bonus card for the specified (or current) payout week."""
    try:
        if week_number is None or year is None:
            _wn, _yr, _ = _get_current_week_info()
            week_number, year = _wn, _yr
        _set_week_card_flag('festival_bonus_is_enabled', int(week_number), int(year), int(is_enabled))
        return json.dumps({"type": "success", "is_enabled": int(is_enabled)})
    except Exception as e:
        frappe.log_error(message=str(e), title="Toggle Festival Bonus Card Failed")
        return json.dumps({"type": "error", "message": str(e)})


@frappe.whitelist(allow_guest=True)
def toggle_deduction_policy_card(is_enabled, week_number=None, year=None):
    """Enable / disable the Deduction Policy card for the specified (or current) payout week."""
    try:
        if week_number is None or year is None:
            _wn, _yr, _ = _get_current_week_info()
            week_number, year = _wn, _yr
        _set_week_card_flag('deduction_policy_is_enabled', int(week_number), int(year), int(is_enabled))
        return json.dumps({"type": "success", "is_enabled": int(is_enabled)})
    except Exception as e:
        frappe.log_error(message=str(e), title="Toggle Deduction Policy Card Failed")
        return json.dumps({"type": "error", "message": str(e)})


# ==========================================
# RIDER EARNINGS CALCULATION APIs
# ==========================================

@frappe.whitelist(allow_guest=True)
def get_rider_weekly_earnings(rider_id, week_start_date=None):
    """
    Calculate rider's weekly earnings including base pay, distance pay, and milestone incentives
    
    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_rider_weekly_earnings
    
    Parameters:
    {
        "rider_id": "RIDER-26-04-08-0001",
        "week_start_date": "2026-04-07"  // Optional, defaults to current week
    }
    
    Response (Success):
    {
        "type": "success",
        "data": {
            "rider_id": "RIDER-26-04-08-0001",
            "week_start_date": "2026-04-07",
            "week_end_date": "2026-04-13",
            "total_deliveries": 95,
            "total_distance_km": 150.5,
            "fixed_weekly_pay": 2250,
            "distance_pay": 602,
            "milestone_incentive": 720,
            "milestone_achieved": "90 Deliveries",
            "total_earnings": 3572,
            "next_milestone": {
                "delivery_count": 100,
                "incentive_amount": 1000,
                "deliveries_remaining": 5
            }
        }
    }
    """
    try:
        if not frappe.db.exists("Rider", rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found"
            })
        
        # Calculate week dates dynamically from Payout Schedule Settings
        from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week, get_payout_week_for_datetime
        if week_start_date:
            week_start = datetime.strptime(week_start_date, "%Y-%m-%d").date()
            _wi = get_payout_week_for_datetime(datetime.combine(week_start, datetime.min.time()))
            week_end = datetime.strptime(_wi['week_end_date'], "%Y-%m-%d").date()
        else:
            _cw = get_current_payout_week()
            week_start = datetime.strptime(_cw['week_start_date'], "%Y-%m-%d").date()
            week_end   = datetime.strptime(_cw['week_end_date'],   "%Y-%m-%d").date()
        
        # Get active pay settings
        active_settings = frappe.db.get_value(
            "Rider Pay Settings", 
            {"is_active": 1}, 
            ["fixed_weekly_pay", "base_pay_per_km"],
            as_dict=True
        )
        if active_settings:
            fixed_weekly_pay = active_settings.fixed_weekly_pay or 0
            base_pay_per_km = active_settings.base_pay_per_km or 0
        else:
            fixed_weekly_pay = 2250
            base_pay_per_km = 4
        
        # Get delivery count and total distance for the week
        # Assuming there's a Delivery Trip or Order doctype with rider assignment
        delivery_data = frappe.db.sql("""
            SELECT 
                COUNT(*) as total_deliveries,
                COALESCE(SUM(distance_km), 0) as total_distance
            FROM `tabDelivery Trip`
            WHERE rider_id = %s 
            AND delivery_date BETWEEN %s AND %s
            AND status = 'Completed'
        """, (rider_id, week_start, week_end), as_dict=True)
        
        total_deliveries = delivery_data[0].get('total_deliveries', 0) if delivery_data else 0
        total_distance_km = float(delivery_data[0].get('total_distance', 0)) if delivery_data else 0
        
        # Calculate distance pay
        distance_pay = round(total_distance_km * base_pay_per_km, 2)
        
        # Get milestones and calculate earned incentive
        milestones = frappe.get_all(
            "Rider Weekly Milestone",
            fields=["delivery_count", "incentive_amount"],
            order_by="delivery_count desc"
        )
        
        milestone_incentive = 0
        milestone_achieved = None
        next_milestone = None
        
        for milestone in milestones:
            if total_deliveries >= milestone['delivery_count']:
                milestone_incentive = milestone['incentive_amount']
                milestone_achieved = f"{milestone['delivery_count']} Deliveries"
                break
        
        # Find next milestone
        milestones_asc = sorted(milestones, key=lambda x: x['delivery_count'])
        for milestone in milestones_asc:
            if total_deliveries < milestone['delivery_count']:
                next_milestone = {
                    "delivery_count": milestone['delivery_count'],
                    "incentive_amount": milestone['incentive_amount'],
                    "deliveries_remaining": milestone['delivery_count'] - total_deliveries
                }
                break
        
        # Calculate total earnings
        total_earnings = fixed_weekly_pay + distance_pay + milestone_incentive
        
        return json.dumps({
            "type": "success",
            "data": {
                "rider_id": rider_id,
                "week_start_date": str(week_start),
                "week_end_date": str(week_end),
                "total_deliveries": total_deliveries,
                "total_distance_km": total_distance_km,
                "fixed_weekly_pay": fixed_weekly_pay,
                "distance_pay": distance_pay,
                "milestone_incentive": milestone_incentive,
                "milestone_achieved": milestone_achieved,
                "total_earnings": total_earnings,
                "next_milestone": next_milestone
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider Weekly Earnings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error calculating earnings: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def get_all_incentive_settings():
    """
    Get complete incentive settings including pay settings and all milestones
    
    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_all_incentive_settings
    
    Response (Success):
    {
        "type": "success",
        "data": {
            "pay_settings": {
                "fixed_weekly_pay": 2250,
                "base_pay_per_km": 4,
                "distance_source": "Google Maps API"
            },
            "milestones": [
                {
                    "name": "MILESTONE-0001",
                    "delivery_count": 90,
                    "incentive_amount": 720
                }
            ]
        }
    }
    """
    try:
        # Get active pay settings
        active_settings = frappe.db.get_value(
            "Rider Pay Settings", 
            {"is_active": 1}, 
            ["fixed_weekly_pay", "base_pay_per_km", "distance_source"],
            as_dict=True
        )
        if active_settings:
            pay_settings = {
                "fixed_weekly_pay": active_settings.fixed_weekly_pay or 0,
                "base_pay_per_km": active_settings.base_pay_per_km or 0,
                "distance_source": active_settings.distance_source or "Google Maps API"
            }
        else:
            pay_settings = {
                "fixed_weekly_pay": 2250,
                "base_pay_per_km": 4,
                "distance_source": "Google Maps API"
            }
        
        # Get milestones
        milestones = frappe.get_all(
            "Rider Weekly Milestone",
            fields=["name", "delivery_count", "incentive_amount"],
            order_by="delivery_count asc"
        )
        
        return json.dumps({
            "type": "success",
            "data": {
                "pay_settings": pay_settings,
                "milestones": milestones
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get All Incentive Settings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching incentive settings: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def get_rider_delivery_history(rider_id, start_date=None, end_date=None, page=1, page_size=20):
    """
    Get rider's delivery history with earnings breakdown
    
    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_rider_delivery_history
    
    Parameters:
    {
        "rider_id": "RIDER-26-04-08-0001",
        "start_date": "2026-04-01",  // Optional
        "end_date": "2026-04-13",    // Optional
        "page": 1,
        "page_size": 20
    }
    
    Response (Success):
    {
        "type": "success",
        "data": {
            "rider_id": "RIDER-26-04-08-0001",
            "total_records": 50,
            "page": 1,
            "page_size": 20,
            "deliveries": [
                {
                    "delivery_id": "DT-0001",
                    "delivery_date": "2026-04-13",
                    "order_id": "ORD-0001",
                    "distance_km": 5.5,
                    "distance_pay": 22,
                    "status": "Completed"
                }
            ],
            "summary": {
                "total_deliveries": 50,
                "total_distance_km": 275.5,
                "total_distance_pay": 1102
            }
        }
    }
    """
    try:
        if not frappe.db.exists("Rider", rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found"
            })
        
        page = int(page)
        page_size = int(page_size)
        offset = (page - 1) * page_size
        
        # Build filters
        filters = {"rider_id": rider_id}
        if start_date:
            filters["delivery_date"] = [">=", start_date]
        if end_date:
            if "delivery_date" in filters:
                filters["delivery_date"] = ["between", [start_date, end_date]]
            else:
                filters["delivery_date"] = ["<=", end_date]
        
        # Get active pay settings for distance calculation
        active_settings = frappe.db.get_value(
            "Rider Pay Settings", 
            {"is_active": 1}, 
            "base_pay_per_km"
        )
        base_pay_per_km = active_settings or 4
        
        # Get total count
        total_records = frappe.db.count("Delivery Trip", filters)
        
        # Get deliveries with pagination
        deliveries = frappe.get_all(
            "Delivery Trip",
            filters=filters,
            fields=["name", "delivery_date", "order_id", "distance_km", "status"],
            order_by="delivery_date desc",
            start=offset,
            page_length=page_size
        )
        
        # Add distance pay calculation
        for delivery in deliveries:
            delivery['delivery_id'] = delivery.pop('name')
            distance_km = float(delivery.get('distance_km') or 0)
            delivery['distance_pay'] = round(distance_km * base_pay_per_km, 2)
        
        # Get summary
        summary_data = frappe.db.sql("""
            SELECT 
                COUNT(*) as total_deliveries,
                COALESCE(SUM(distance_km), 0) as total_distance
            FROM `tabDelivery Trip`
            WHERE rider_id = %s
            AND status = 'Completed'
        """, (rider_id,), as_dict=True)
        
        total_deliveries = summary_data[0].get('total_deliveries', 0) if summary_data else 0
        total_distance = float(summary_data[0].get('total_distance', 0)) if summary_data else 0
        
        return json.dumps({
            "type": "success",
            "data": {
                "rider_id": rider_id,
                "total_records": total_records,
                "page": page,
                "page_size": page_size,
                "deliveries": deliveries,
                "summary": {
                    "total_deliveries": total_deliveries,
                    "total_distance_km": total_distance,
                    "total_distance_pay": round(total_distance * base_pay_per_km, 2)
                }
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider Delivery History Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching delivery history: {str(e)}"
        })


# ==========================================
# ON-TIME DELIVERY BONUS APIs
# ==========================================

@frappe.whitelist(allow_guest=True)
def get_ontime_bonus_settings():
    """
    Get On-Time Delivery Bonus settings

    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_ontime_bonus_settings

    Response (Success):
    {
        "type": "success",
        "data": {
            "name": "ONTIME-BONUS-00001",
            "week_number": 24,
            "year": 2026,
            "week_label": "Wk 24 - 2026",
            "bonus_per_delivery": 10,
            "time_limit_minutes": 1,
            "max_distance_km": 50,
            "is_enabled": 1
        }
    }
    """
    try:
        # Week-specific first, then is_active=1 fallback — same logic as _get_rate_card_checks
        _wn, _yr, _ = _get_current_week_info()
        _ot_rows = None
        if _wn > 0 and _yr > 0:
            _ot_rows = frappe.db.sql(
                "SELECT name, week_number, year, bonus_per_delivery, time_limit_minutes, max_distance_km, is_enabled "
                "FROM `tabRider Ontime Bonus Settings` WHERE week_number=%s AND year=%s LIMIT 1",
                (_wn, _yr), as_dict=True
            )
        if not _ot_rows:
            _ot_rows = frappe.db.sql(
                "SELECT name, week_number, year, bonus_per_delivery, time_limit_minutes, max_distance_km, is_enabled "
                "FROM `tabRider Ontime Bonus Settings` WHERE is_active=1 LIMIT 1",
                as_dict=True
            )
        active_settings = _ot_rows[0] if _ot_rows else None

        if not active_settings:
            active_settings = {
                "name": None,
                "week_number": _wn or None,
                "year": _yr or None,
                "bonus_per_delivery": 0,
                "time_limit_minutes": 0,
                "max_distance_km": 0,
                "is_enabled": 0
            }

        # Build "Wk 24 - 2026" label from whichever source has the week info
        wn_val = active_settings.get("week_number") or _wn or None
        yr_val = active_settings.get("year") or _yr or None
        active_settings["week_label"] = f"Wk {wn_val} - {yr_val}" if wn_val and yr_val else None

        return json.dumps({
            "type": "success",
            "data": active_settings
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Ontime Bonus Settings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching ontime bonus settings: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def update_ontime_bonus_settings(bonus_per_delivery, time_limit_minutes, max_distance_km, is_enabled=1):
    """
    Update On-Time Delivery Bonus settings
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.update_ontime_bonus_settings
    
    Parameters (JSON body):
    {
        "bonus_per_delivery": 5,
        "time_limit_minutes": 30,
        "max_distance_km": 10,
        "is_enabled": 1
    }
    """
    try:
        # Check if doctype exists, if not use custom fields on Rider Pay Settings
        if frappe.db.exists("DocType", "Rider Ontime Bonus Settings"):
            # Get existing active settings or create new
            existing = frappe.db.get_value("Rider Ontime Bonus Settings", {"is_active": 1}, "name")
            
            if existing:
                settings = frappe.get_doc("Rider Ontime Bonus Settings", existing)
            else:
                settings = frappe.new_doc("Rider Ontime Bonus Settings")
                settings.is_active = 1
            
            settings.bonus_per_delivery = float(bonus_per_delivery)
            settings.time_limit_minutes = int(time_limit_minutes)
            settings.max_distance_km = float(max_distance_km)
            settings.is_enabled = int(is_enabled)
            _stamp_week_fields(settings)
            settings.save(ignore_permissions=True)
            _log_rc(f'On-time bonus updated — ₹{float(bonus_per_delivery)}/delivery, {int(time_limit_minutes)} mins, {float(max_distance_km)} km')
            frappe.db.commit()
            
            return json.dumps({
                "type": "success",
                "message": "On-Time bonus settings updated successfully",
                "data": {
                    "name": settings.name,
                    "bonus_per_delivery": settings.bonus_per_delivery,
                    "time_limit_minutes": settings.time_limit_minutes,
                    "max_distance_km": settings.max_distance_km,
                    "is_enabled": settings.is_enabled
                }
            })
        else:
            # Store in singles or custom table
            frappe.db.set_single_value("Rider Incentive Settings", "ontime_bonus_per_delivery", float(bonus_per_delivery))
            frappe.db.set_single_value("Rider Incentive Settings", "ontime_time_limit_minutes", int(time_limit_minutes))
            frappe.db.set_single_value("Rider Incentive Settings", "ontime_max_distance_km", float(max_distance_km))
            frappe.db.set_single_value("Rider Incentive Settings", "ontime_is_enabled", int(is_enabled))
            _log_rc(f'On-time bonus updated — ₹{float(bonus_per_delivery)}/delivery, {int(time_limit_minutes)} mins, {float(max_distance_km)} km')
            frappe.db.commit()
            
            return json.dumps({
                "type": "success",
                "message": "On-Time bonus settings updated successfully",
                "data": {
                    "bonus_per_delivery": float(bonus_per_delivery),
                    "time_limit_minutes": int(time_limit_minutes),
                    "max_distance_km": float(max_distance_km),
                    "is_enabled": int(is_enabled)
                }
            })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Update Ontime Bonus Settings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error updating ontime bonus settings: {str(e)}"
        })


# ==========================================
# CUSTOMER RATING BONUS APIs
# ==========================================


@frappe.whitelist(allow_guest=True)
def toggle_ontime_bonus(is_enabled):
    """
    Toggle the enabled flag for On-Time Delivery Bonus.

    API Path: POST /api/method/sindhiapp.rider.incentive_api.toggle_ontime_bonus
    Parameters: is_enabled (0 or 1)
    """
    try:
        is_enabled = int(is_enabled)
        if frappe.db.exists("DocType", "Rider Ontime Bonus Settings"):
            existing = frappe.db.get_value("Rider Ontime Bonus Settings", {"is_active": 1}, "name")
            if existing:
                frappe.db.set_value("Rider Ontime Bonus Settings", existing, "is_enabled", is_enabled)
                frappe.db.commit()
        else:
            frappe.db.set_single_value("Rider Incentive Settings", "ontime_is_enabled", is_enabled)
            frappe.db.commit()
        return json.dumps({"type": "success", "is_enabled": is_enabled})
    except Exception as e:
        frappe.log_error(message=str(e), title="Toggle Ontime Bonus Failed")
        return json.dumps({"type": "error", "message": str(e)})

@frappe.whitelist(allow_guest=True)
def get_rating_bonus_settings():
    """
    Get Customer Rating Bonus settings
    
    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_rating_bonus_settings
    
    Response (Success):
    {
        "type": "success",
        "data": {
            "name": "RATING-BONUS-00001",
            "minimum_rating": 4,
            "bonus_formula": "Overall Rating × Number of Reviews",
            "bonus_multiplier": 10
        }
    }
    """
    try:
        # Week-specific first, then is_active=1 fallback — same logic as _get_rate_card_checks
        _wn, _yr, _ = _get_current_week_info()
        _rt_rows = None
        if _wn > 0 and _yr > 0:
            _rt_rows = frappe.db.sql(
                "SELECT name, minimum_rating, bonus_formula, bonus_multiplier, is_enabled "
                "FROM `tabRider Rating Bonus Settings` WHERE week_number=%s AND year=%s LIMIT 1",
                (_wn, _yr), as_dict=True
            )
        if not _rt_rows:
            _rt_rows = frappe.db.sql(
                "SELECT name, minimum_rating, bonus_formula, bonus_multiplier, is_enabled "
                "FROM `tabRider Rating Bonus Settings` WHERE is_active=1 LIMIT 1",
                as_dict=True
            )
        active_settings = _rt_rows[0] if _rt_rows else None

        if not active_settings:
            # Return default values if no record exists
            active_settings = {
                "name": None,
                "minimum_rating": 4,
                "bonus_formula": "Overall Rating × Number of Reviews",
                "bonus_multiplier": 10,
                "is_enabled": 1
            }

        return json.dumps({
            "type": "success",
            "data": active_settings
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rating Bonus Settings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching rating bonus settings: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def update_rating_bonus_settings(minimum_rating, bonus_formula, bonus_multiplier=10):
    """
    Update Customer Rating Bonus settings
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.update_rating_bonus_settings
    
    Parameters (JSON body):
    {
        "minimum_rating": 4,
        "bonus_formula": "Overall Rating × Number of Reviews",
        "bonus_multiplier": 10
    }
    """
    try:
        # Check if doctype exists
        if frappe.db.exists("DocType", "Rider Rating Bonus Settings"):
            # Get existing active settings or create new
            existing = frappe.db.get_value("Rider Rating Bonus Settings", {"is_active": 1}, "name")
            
            if existing:
                settings = frappe.get_doc("Rider Rating Bonus Settings", existing)
            else:
                settings = frappe.new_doc("Rider Rating Bonus Settings")
                settings.is_active = 1
            
            settings.minimum_rating = float(minimum_rating)
            settings.bonus_formula = bonus_formula
            settings.bonus_multiplier = float(bonus_multiplier)
            _stamp_week_fields(settings)
            settings.save(ignore_permissions=True)
            frappe.db.commit()
            
            return json.dumps({
                "type": "success",
                "message": "Rating bonus settings updated successfully",
                "data": {
                    "name": settings.name,
                    "minimum_rating": settings.minimum_rating,
                    "bonus_formula": settings.bonus_formula,
                    "bonus_multiplier": settings.bonus_multiplier
                }
            })
        else:
            # Store in singles or custom table
            frappe.db.set_single_value("Rider Incentive Settings", "rating_minimum_rating", float(minimum_rating))
            frappe.db.set_single_value("Rider Incentive Settings", "rating_bonus_formula", bonus_formula)
            frappe.db.set_single_value("Rider Incentive Settings", "rating_bonus_multiplier", float(bonus_multiplier))
            frappe.db.commit()
            
            return json.dumps({
                "type": "success",
                "message": "Rating bonus settings updated successfully",
                "data": {
                    "minimum_rating": float(minimum_rating),
                    "bonus_formula": bonus_formula,
                    "bonus_multiplier": float(bonus_multiplier)
                }
            })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Update Rating Bonus Settings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error updating rating bonus settings: {str(e)}"
        })


# ==========================================
# SHIFT BONUS APIs
# ==========================================


def _ensure_rating_bonus_is_enabled_column():
    """
    Add is_enabled column to tabRider Rating Bonus Settings if it doesn't exist yet.
    """
    exists = frappe.db.sql(
        "SELECT COUNT(*) FROM information_schema.columns "
        "WHERE table_schema = DATABASE() "
        "AND table_name = 'tabRider Rating Bonus Settings' "
        "AND column_name = 'is_enabled'"
    )[0][0]
    if not exists:
        frappe.db.sql(
            "ALTER TABLE `tabRider Rating Bonus Settings` "
            "ADD COLUMN `is_enabled` TINYINT(1) NOT NULL DEFAULT 1"
        )
        frappe.db.commit()


@frappe.whitelist(allow_guest=True)
def toggle_rating_bonus(is_enabled):
    """
    Toggle the enabled flag for Customer Rating Bonus.

    API Path: POST /api/method/sindhiapp.rider.incentive_api.toggle_rating_bonus
    Parameters: is_enabled (0 or 1)
    """
    try:
        is_enabled = int(is_enabled)
        if frappe.db.exists("DocType", "Rider Rating Bonus Settings"):
            existing = frappe.db.get_value("Rider Rating Bonus Settings", {"is_active": 1}, "name")
            if existing:
                _ensure_rating_bonus_is_enabled_column()
                frappe.db.sql(
                    "UPDATE `tabRider Rating Bonus Settings` SET is_enabled = %s WHERE name = %s",
                    (is_enabled, existing)
                )
                frappe.db.commit()
        else:
            frappe.db.set_single_value("Rider Incentive Settings", "rating_is_enabled", is_enabled)
            frappe.db.commit()
        return json.dumps({"type": "success", "is_enabled": is_enabled})
    except Exception as e:
        frappe.log_error(message=str(e), title="Toggle Rating Bonus Failed")
        return json.dumps({"type": "error", "message": str(e)})

def format_time_hhmm(time_val):
    """Format time value to HH:MM format"""
    if not time_val:
        return ""
    time_str = str(time_val)
    # Handle timedelta objects from database
    if hasattr(time_val, 'total_seconds'):
        total_seconds = int(time_val.total_seconds())
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        return f"{hours:02d}:{minutes:02d}"
    # Handle string formats like "HH:MM:SS" or "H:MM:SS"
    parts = time_str.split(':')
    if len(parts) >= 2:
        hour = parts[0].zfill(2)  # Pad with leading zero if needed
        minute = parts[1].zfill(2)
        return f"{hour}:{minute}"
    return time_str[:5]


@frappe.whitelist(allow_guest=True)
def get_shift_bonuses(rider_id=None):
    """
    Get all shift bonuses, and optionally the per-delivery shift bonus history for a rider.

    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_shift_bonuses

    Parameters:
    - rider_id : (optional) When provided, also returns the current payout week's
                 per-delivery shift bonus history for that rider.
                 Week is always determined automatically from Payout Schedule Settings.

    Response without rider_id (backward-compatible):
        { "type": "success", "data": [ <shift_config>, ... ] }

    Response with rider_id:
        {
            "type": "success",
            "data": {
                "shifts": [ <shift_config>, ... ],
                "rider_data": {
                    "rider_id": ...,
                    "week_number": ...,
                    "week_start_date": ...,
                    "week_end_date": ...,
                    "deliveries": [
                        {
                            "delivery_id": "#DEL...",
                            "order_id": "Order-...",
                            "week_no": "Wk 20",
                            "date_time": "2026-05-19 05:36 PM",
                            "shift_name": "Morning Shift",
                            "forward_time_min": <float or null>,
                            "shift_earning": <float>
                        }, ...
                    ],
                    "summary": {
                        "shift_qualified_deliveries": <int>,
                        "total_shift_earnings": <float>
                    }
                }
            }
        }
    """
    try:
        # ---- Fetch active shift configurations (existing logic) ----
        shifts = frappe.get_all(
            "Rider Shift Bonus",
            filters={"is_active": 1},
            fields=["name", "shift_name", "start_time", "end_time", "bonus_per_hour"],
            order_by="start_time asc"
        )

        for shift in shifts:
            if shift.get('start_time'):
                shift['start_time'] = format_time_hhmm(shift['start_time'])
            if shift.get('end_time'):
                shift['end_time'] = format_time_hhmm(shift['end_time'])

        # ---- Backward-compatible: no rider_id → return plain list ----
        if not rider_id:
            _s_wn, _s_yr, _ = _get_current_week_info()
            return json.dumps({
                "type": "success",
                "data": shifts,
                "is_enabled": _get_week_card_flag('shift_bonus_is_enabled', _s_wn, _s_yr)
            })

        # ---- Per-delivery shift bonus history for current payout week ----
        from sindhiapp.sindhiapp.utils.payout_week_calculator import (
            get_current_payout_week, get_week_boundaries, _load_schedule_settings
        )

        schedule_settings = _load_schedule_settings()
        current = get_current_payout_week()
        wk_num = current.get('week_number')
        wk_year = current.get('year') or datetime.now().year

        week_info = get_week_boundaries(wk_num, wk_year, schedule_settings)
        week_start = week_info['week_start_date']
        week_end = week_info['week_end_date']

        # Raw shift configs with original time values for time comparison
        active_shifts_raw = frappe.db.sql("""
            SELECT shift_name, start_time, end_time, bonus_per_hour
            FROM `tabRider Shift Bonus`
            WHERE is_active = 1
            ORDER BY start_time ASC
        """, as_dict=True)

        def _fmt_t(t):
            if hasattr(t, 'total_seconds'):
                s = int(t.total_seconds())
                return f"{s // 3600:02d}:{(s % 3600) // 60:02d}"
            return str(t)[:5]

        shift_ranges = [
            {
                "shift_name": sh['shift_name'],
                "start_time": _fmt_t(sh['start_time']),
                "end_time": _fmt_t(sh['end_time']),
                "bonus_per_hour": float(sh.get('bonus_per_hour') or 0)
            }
            for sh in active_shifts_raw
        ]

        def _match_shift(delivery_dt):
            """Return the matching shift dict for a delivery datetime, or None."""
            if not delivery_dt:
                return None
            t_str = (
                delivery_dt.strftime("%H:%M")
                if hasattr(delivery_dt, 'strftime')
                else str(delivery_dt)[11:16]
            )
            for sh in shift_ranges:
                st, et = sh['start_time'], sh['end_time']
                # Overnight shift (e.g. 22:00 – 08:00): wraps midnight
                if st > et:
                    if t_str >= st or t_str <= et:
                        return sh
                else:
                    if st <= t_str <= et:
                        return sh
            return None

        # Fetch all delivered orders for the rider in the week
        deliveries_raw = frappe.db.sql("""
            SELECT
                name,
                order_id,
                date_time_delivery,
                actual_forward_time
            FROM `tabDelivery_History`
            WHERE rider_id = %(rider_id)s
              AND status = 'Delivered'
              AND DATE(date_time_delivery) BETWEEN %(week_start)s AND %(week_end)s
            ORDER BY date_time_delivery DESC
        """, {'rider_id': rider_id, 'week_start': week_start, 'week_end': week_end}, as_dict=True)

        delivery_list = []
        total_shift_earnings = 0.0
        shift_qualified_deliveries = 0

        for d in deliveries_raw:
            dt = d.get('date_time_delivery')
            fwd_min = float(d.get('actual_forward_time') or 0)
            matched = _match_shift(dt)

            if matched and fwd_min > 0:
                earning = round((fwd_min / 60) * matched['bonus_per_hour'], 2)
                shift_qualified_deliveries += 1
                total_shift_earnings += earning
            else:
                earning = 0.0

            delivery_list.append({
                "delivery_id": d.get('name'),
                "order_id": d.get('order_id'),
                "week_no": f"Wk {wk_num}",
                "date_time": (
                    dt.strftime("%Y-%m-%d %I:%M %p")
                    if dt and hasattr(dt, 'strftime')
                    else str(dt or "")
                ),
                "shift_name": matched['shift_name'] if matched else None,
                "forward_time_min": fwd_min if fwd_min > 0 else None,
                "shift_earning": earning
            })

        return json.dumps({
            "type": "success",
            "data": {
                "shifts": shifts,
                "rider_data": {
                    "rider_id": rider_id,
                    "week_number": wk_num,
                    "week_start_date": week_start,
                    "week_end_date": week_end,
                    "deliveries": delivery_list,
                    "summary": {
                        "shift_qualified_deliveries": shift_qualified_deliveries,
                        "total_shift_earnings": round(total_shift_earnings, 2)
                    }
                }
            }
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Shift Bonuses Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching shift bonuses: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def add_shift_bonus(shift_name, start_time, end_time, bonus_per_hour):
    """
    Add a new shift bonus
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.add_shift_bonus
    """
    try:
        shift = frappe.new_doc("Rider Shift Bonus")
        shift.shift_name = shift_name
        shift.start_time = start_time
        shift.end_time = end_time
        shift.bonus_per_hour = float(bonus_per_hour)
        shift.is_active = 1
        _stamp_week_fields(shift)
        shift.insert(ignore_permissions=True)
        _log_rc(f'Shift bonus added — {shift_name} (₹{float(bonus_per_hour)}/hr)')
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Shift bonus added successfully",
            "data": {
                "name": shift.name,
                "shift_name": shift.shift_name,
                "start_time": format_time_hhmm(shift.start_time),
                "end_time": format_time_hhmm(shift.end_time),
                "bonus_per_hour": shift.bonus_per_hour
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Add Shift Bonus Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error adding shift bonus: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def update_shift_bonus(shift_id, shift_name=None, start_time=None, end_time=None, bonus_per_hour=None):
    """
    Update an existing shift bonus
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.update_shift_bonus
    
    Parameters:
    - shift_id: The document name (e.g., "SHIFT-BONUS-00001")
    """
    try:
        if not frappe.db.exists("Rider Shift Bonus", shift_id):
            # Provide helpful error with expected format
            return json.dumps({
                "type": "error",
                "message": f"Shift bonus not found. Document ID '{shift_id}' does not exist. Expected format: SHIFT-BONUS-XXXXX"
            })
        
        shift = frappe.get_doc("Rider Shift Bonus", shift_id)
        
        if shift_name is not None:
            shift.shift_name = shift_name
        if start_time is not None:
            shift.start_time = start_time
        if end_time is not None:
            shift.end_time = end_time
        if bonus_per_hour is not None:
            shift.bonus_per_hour = float(bonus_per_hour)

        _stamp_week_fields(shift)
        shift.save(ignore_permissions=True)
        _log_rc(f'Shift bonus updated — {shift.shift_name} (₹{shift.bonus_per_hour}/hr)')
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Shift bonus updated successfully",
            "data": {
                "name": shift.name,
                "shift_name": shift.shift_name,
                "start_time": format_time_hhmm(shift.start_time),
                "end_time": format_time_hhmm(shift.end_time),
                "bonus_per_hour": shift.bonus_per_hour
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Update Shift Bonus Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error updating shift bonus: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def delete_shift_bonus(shift_id):
    """
    Delete a shift bonus
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.delete_shift_bonus
    """
    try:
        if not frappe.db.exists("Rider Shift Bonus", shift_id):
            return json.dumps({
                "type": "error",
                "message": "Shift bonus not found"
            })
        
        frappe.delete_doc("Rider Shift Bonus", shift_id, ignore_permissions=True)
        _log_rc(f'Shift bonus deleted — {shift_id}')
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Shift bonus deleted successfully"
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Delete Shift Bonus Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error deleting shift bonus: {str(e)}"
        })


# ==========================================
# REFERRAL BONUS APIs
# ==========================================

@frappe.whitelist(allow_guest=True)
def get_referral_bonus_settings():
    """
    Get Referral Bonus settings
    
    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_referral_bonus_settings
    """
    try:
        active_settings = frappe.db.get_value(
            "Rider Referral Bonus Settings", 
            {"is_active": 1}, 
            ["name", "bonus_amount", "condition", "min_active_days"],
            as_dict=True
        )
        
        if not active_settings:
            active_settings = {
                "name": None,
                "bonus_amount": 1000,
                "condition": "After 2 months active",
                "min_active_days": 60
            }
        
        active_settings['is_enabled'] = _get_feature_flag('referral_bonus_is_enabled')
        return json.dumps({
            "type": "success",
            "data": active_settings
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Referral Bonus Settings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching referral bonus settings: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def update_referral_bonus_settings(bonus_amount, condition, min_active_days=60):
    """
    Update Referral Bonus settings
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.update_referral_bonus_settings
    """
    try:
        existing = frappe.db.get_value("Rider Referral Bonus Settings", {"is_active": 1}, "name")
        
        if existing:
            settings = frappe.get_doc("Rider Referral Bonus Settings", existing)
        else:
            settings = frappe.new_doc("Rider Referral Bonus Settings")
            settings.is_active = 1
        
        settings.bonus_amount = float(bonus_amount)
        settings.condition = condition
        settings.min_active_days = int(min_active_days)
        _stamp_week_fields(settings)
        settings.save(ignore_permissions=True)
        _log_rc(f'Referral bonus updated — ₹{float(bonus_amount)}')
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Referral bonus settings updated successfully",
            "data": {
                "name": settings.name,
                "bonus_amount": settings.bonus_amount,
                "condition": settings.condition,
                "min_active_days": settings.min_active_days
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Update Referral Bonus Settings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error updating referral bonus settings: {str(e)}"
        })


# ==========================================
# FESTIVAL BONUS APIs
# ==========================================

@frappe.whitelist(allow_guest=True)
def get_festival_bonus_settings():
    """
    Get Festival Bonus settings
    
    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_festival_bonus_settings
    """
    try:
        active_settings = frappe.db.get_value(
            "Rider Festival Bonus Settings", 
            {"is_active": 1}, 
            ["name", "selected_festivals", "festivals_list", "festivals_data", "double_incentives"],
            as_dict=True
        )
        
        if not active_settings:
            active_settings = {
                "name": None,
                "selected_festivals": ["Diwali", "Holi", "Rainy Day", "New Year", "Christmas"],
                "festivals": ["Diwali", "Holi", "Rainy Day", "New Year", "Christmas"],
                "festivals_data": [],
                "double_incentives": 1
            }
        else:
            # Parse JSON fields
            try:
                active_settings['selected_festivals'] = json.loads(active_settings.get('selected_festivals') or '[]')
            except:
                active_settings['selected_festivals'] = []
            try:
                active_settings['festivals'] = json.loads(active_settings.get('festivals_list') or '[]')
            except:
                active_settings['festivals'] = ["Diwali", "Holi", "Rainy Day", "New Year", "Christmas"]
            try:
                active_settings['festivals_data'] = json.loads(active_settings.get('festivals_data') or '[]')
            except:
                active_settings['festivals_data'] = []
        
        _f_wn, _f_yr, _ = _get_current_week_info()
        active_settings['is_enabled'] = _get_week_card_flag('festival_bonus_is_enabled', _f_wn, _f_yr)
        return json.dumps({
            "type": "success",
            "data": active_settings
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Festival Bonus Settings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching festival bonus settings: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def update_festival_bonus_settings(selected_festivals, double_incentives=1):
    """
    Update Festival Bonus settings
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.update_festival_bonus_settings
    """
    try:
        existing = frappe.db.get_value("Rider Festival Bonus Settings", {"is_active": 1}, "name")
        
        if existing:
            settings = frappe.get_doc("Rider Festival Bonus Settings", existing)
        else:
            settings = frappe.new_doc("Rider Festival Bonus Settings")
            settings.is_active = 1
            settings.festivals_list = json.dumps(["Diwali", "Holi", "Rainy Day", "New Year", "Christmas"])
        
        # Handle selected_festivals - could be string or list
        if isinstance(selected_festivals, str):
            settings.selected_festivals = selected_festivals
        else:
            settings.selected_festivals = json.dumps(selected_festivals)
            
        settings.double_incentives = int(double_incentives)
        _stamp_week_fields(settings)
        settings.save(ignore_permissions=True)
        _log_rc('Festival bonus settings updated')
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Festival bonus settings updated successfully",
            "data": {
                "name": settings.name,
                "selected_festivals": json.loads(settings.selected_festivals) if settings.selected_festivals else [],
                "double_incentives": settings.double_incentives
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Update Festival Bonus Settings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error updating festival bonus settings: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def toggle_festival_day(festival_name, is_active):
    """
    Toggle a festival day on/off in selected_festivals list.
    API Path: POST /api/method/sindhiapp.rider.incentive_api.toggle_festival_day
    """
    try:
        existing = frappe.db.get_value("Rider Festival Bonus Settings", {"is_active": 1}, "name")
        if not existing:
            return json.dumps({"type": "error", "message": "No active festival settings found"})

        settings = frappe.get_doc("Rider Festival Bonus Settings", existing)

        try:
            selected = json.loads(settings.selected_festivals or '[]')
        except:
            selected = []

        is_active_bool = int(is_active)

        if is_active_bool:
            if festival_name not in selected:
                selected.append(festival_name)
        else:
            selected = [s for s in selected if s != festival_name]

        settings.selected_festivals = json.dumps(selected)
        settings.save(ignore_permissions=True)
        frappe.db.commit()

        return json.dumps({"type": "success", "message": "Festival toggled"})

    except Exception as e:
        frappe.log_error(message=str(e), title="Toggle Festival Day Failed")
        return json.dumps({"type": "error", "message": str(e)})


def get_festival_date_rates_map():
    """
    Returns a dict mapping festival date strings (YYYY-MM-DD) to their custom
    base pay rates: {date_str: {'base_pay_forward': float, 'base_pay_return': float}}.
    Only dates that have at least one non-zero rate set are included.
    Returns empty dict if no festival settings exist.
    """
    try:
        festivals_data_raw = frappe.db.get_value(
            "Rider Festival Bonus Settings",
            {"is_active": 1},
            "festivals_data"
        )
        if not festivals_data_raw:
            return {}
        festivals_list = json.loads(festivals_data_raw or '[]')
        rate_map = {}
        for f in festivals_list:
            date_str = f.get('date')
            fwd = float(f.get('base_pay_forward') or 0)
            ret = float(f.get('base_pay_return') or 0)
            if date_str and (fwd > 0 or ret > 0):
                rate_map[date_str] = {
                    'base_pay_forward': fwd,
                    'base_pay_return': ret
                }
        return rate_map
    except Exception:
        return {}


@frappe.whitelist(allow_guest=True)
def add_festival_day(festival_name, festival_date, bonus_multiplier=2, base_pay_forward=0, base_pay_return=0):
    """
    Add a new festival day to the selected festivals list
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.add_festival_day
    """
    try:
        existing = frappe.db.get_value("Rider Festival Bonus Settings", {"is_active": 1}, "name")
        
        if existing:
            settings = frappe.get_doc("Rider Festival Bonus Settings", existing)
        else:
            settings = frappe.new_doc("Rider Festival Bonus Settings")
            settings.is_active = 1
            settings.double_incentives = 1
        
        # Get current festivals list
        try:
            festivals_list = json.loads(settings.festivals_list or '[]')
        except:
            festivals_list = ["Diwali", "Holi", "Rainy Day", "New Year", "Christmas"]
        
        # Add new festival if not exists
        if festival_name not in festivals_list:
            festivals_list.append(festival_name)
            settings.festivals_list = json.dumps(festivals_list)
        
        # Also add to selected festivals
        try:
            selected = json.loads(settings.selected_festivals or '[]')
        except:
            selected = []
        
        if festival_name not in selected:
            selected.append(festival_name)
            settings.selected_festivals = json.dumps(selected)
        
        # Save full festival detail in festivals_data (per-festival details)
        try:
            festivals_data = json.loads(settings.festivals_data or '[]')
        except:
            festivals_data = []
        
        # Update existing entry if same name+date, else append
        existing_entry = next((f for f in festivals_data if f.get('name') == festival_name and f.get('date') == str(festival_date)), None)
        if existing_entry:
            existing_entry['multiplier'] = float(bonus_multiplier)
            existing_entry['base_pay_forward'] = float(base_pay_forward)
            existing_entry['base_pay_return'] = float(base_pay_return)
        else:
            festivals_data.append({
                "name": festival_name,
                "date": str(festival_date),
                "multiplier": float(bonus_multiplier),
                "base_pay_forward": float(base_pay_forward),
                "base_pay_return": float(base_pay_return)
            })
        settings.festivals_data = json.dumps(festivals_data)
        
        settings.save(ignore_permissions=True)
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": f"Festival '{festival_name}' added successfully",
            "data": {
                "festival_name": festival_name,
                "festival_date": str(festival_date),
                "bonus_multiplier": float(bonus_multiplier),
                "base_pay_forward": float(base_pay_forward),
                "base_pay_return": float(base_pay_return)
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Add Festival Day Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error adding festival day: {str(e)}"
        })


# ==========================================
# DEDUCTION POLICY APIs
# ==========================================

@frappe.whitelist(allow_guest=True)
def get_deduction_rules():
    """
    Get all deduction rules
    
    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_deduction_rules
    """
    try:
        rules = frappe.get_all(
            "Rider Deduction Rule",
            filters={"is_active": 1},
            fields=["name", "leaves_count", "deduction_percentage"],
            order_by="leaves_count asc"
        )

        cs = frappe.db.get_value(
            "Rider Deduction Settings",
            {"is_active": 1},
            ["cash_leakage_rule", "cash_leakage_percentage"],
            as_dict=True
        ) or {"cash_leakage_rule": "Recovery handled by the store manager.", "cash_leakage_percentage": 100}

        _dr_wn, _dr_yr, _ = _get_current_week_info()
        return json.dumps({
            "type": "success",
            "data": rules,
            "is_enabled": _get_week_card_flag('deduction_policy_is_enabled', _dr_wn, _dr_yr),
            "cash_leakage": {
                "rule":       cs.get("cash_leakage_rule") or "",
                "percentage": float(cs.get("cash_leakage_percentage") or 100)
            }
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Deduction Rules Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching deduction rules: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def _get_active_week_tag():
    """Return (week_number, year) of the currently active payout week, or (None, None)."""
    try:
        from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week
        wi = get_current_payout_week()
        return wi.get('week_number'), wi.get('year')
    except Exception:
        return None, None


@frappe.whitelist(allow_guest=True)
def add_deduction_rule(leaves_count, deduction_percentage):
    """
    Add a new deduction rule
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.add_deduction_rule
    """
    try:
        # Check if rule for this leaves count already exists
        existing = frappe.db.exists("Rider Deduction Rule", {"leaves_count": float(leaves_count), "is_active": 1})
        if existing:
            return json.dumps({
                "type": "error",
                "message": f"Rule for {leaves_count} leaves already exists"
            })

        wn, yr = _get_active_week_tag()

        rule = frappe.new_doc("Rider Deduction Rule")
        rule.leaves_count = float(leaves_count)
        rule.deduction_percentage = float(deduction_percentage)
        rule.is_active = 1
        if wn:
            rule.week_number = wn
            rule.year = yr
        rule.insert(ignore_permissions=True)
        _log_rc(f'Deduction rule added — {float(leaves_count)} leaves → {float(deduction_percentage)}%')
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Deduction rule added successfully",
            "data": {
                "name": rule.name,
                "leaves_count": rule.leaves_count,
                "deduction_percentage": rule.deduction_percentage
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Add Deduction Rule Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error adding deduction rule: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def update_deduction_rule(rule_id, leaves_count=None, deduction_percentage=None):
    """
    Update an existing deduction rule
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.update_deduction_rule
    """
    try:
        if not frappe.db.exists("Rider Deduction Rule", rule_id):
            return json.dumps({
                "type": "error",
                "message": "Deduction rule not found"
            })
        
        rule = frappe.get_doc("Rider Deduction Rule", rule_id)

        if leaves_count is not None:
            rule.leaves_count = float(leaves_count)
        if deduction_percentage is not None:
            rule.deduction_percentage = float(deduction_percentage)

        # If the rule has no week tag yet, stamp it with the current active week
        try:
            existing_wn = int(frappe.db.get_value("Rider Deduction Rule", rule_id, "week_number") or 0)
        except Exception:
            existing_wn = 0
        if existing_wn == 0:
            wn, yr = _get_active_week_tag()
            if wn:
                rule.week_number = wn
                rule.year = yr

        rule.save(ignore_permissions=True)
        _log_rc(f'Deduction rule updated — {rule.leaves_count} leaves → {rule.deduction_percentage}%')
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Deduction rule updated successfully",
            "data": {
                "name": rule.name,
                "leaves_count": rule.leaves_count,
                "deduction_percentage": rule.deduction_percentage
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Update Deduction Rule Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error updating deduction rule: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def delete_deduction_rule(name):
    """
    Delete a deduction rule
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.delete_deduction_rule
    
    Parameters:
    - name: The name/ID of the deduction rule to delete
    """
    try:
        if not name:
            return json.dumps({
                "type": "error",
                "message": "Deduction rule name is required"
            })
        
        if not frappe.db.exists("Rider Deduction Rule", name):
            return json.dumps({
                "type": "error",
                "message": "Deduction rule not found"
            })
        
        frappe.delete_doc("Rider Deduction Rule", name, ignore_permissions=True)
        _log_rc(f'Deduction rule deleted — {name}')
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Deduction rule deleted successfully"
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Delete Deduction Rule Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error deleting deduction rule: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def get_deduction_settings():
    """
    Get deduction settings (cash leakage rule)
    
    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_deduction_settings
    """
    try:
        settings = frappe.db.get_value(
            "Rider Deduction Settings", 
            {"is_active": 1}, 
            ["name", "cash_leakage_rule", "cash_leakage_percentage"],
            as_dict=True
        )
        
        if not settings:
            settings = {
                "name": None,
                "cash_leakage_rule": "100% deduction on cash mismatch",
                "cash_leakage_percentage": 100
            }
        
        _ds_wn, _ds_yr, _ = _get_current_week_info()
        settings['is_enabled'] = _get_week_card_flag('deduction_policy_is_enabled', _ds_wn, _ds_yr)
        return json.dumps({
            "type": "success",
            "data": settings
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Deduction Settings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching deduction settings: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def get_deduction_policy():
    """
    Get full deduction policy: leave deduction rules + cash leakage rule.
    Intended for the rider app to display the deduction policy screen.

    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_deduction_policy

    Example:
    /api/method/sindhiapp.rider.incentive_api.get_deduction_policy

    Response:
    {
      "type": "success",
      "data": {
        "leave_deduction_rules": [
          { "leaves_count": 2, "deduction_percentage": 5000 }
        ],
        "cash_leakage": {
          "rule": "Auto Deductt",
          "percentage": 100.0
        }
      }
    }
    """
    try:
        # Leave deduction rules (Deduction Policy table)
        rules = frappe.get_all(
            "Rider Deduction Rule",
            filters={"is_active": 1},
            fields=["leaves_count", "deduction_percentage"],
            order_by="leaves_count asc"
        )
        leave_rules = [
            {
                "leaves_count":        float(r.get("leaves_count") or 0),
                "deduction_percentage": float(r.get("deduction_percentage") or 0)
            }
            for r in rules
        ]

        # Cash leakage rule (Rider Deduction Settings)
        cs = frappe.db.get_value(
            "Rider Deduction Settings",
            {"is_active": 1},
            ["cash_leakage_rule", "cash_leakage_percentage"],
            as_dict=True
        ) or {"cash_leakage_rule": "Recovery handled by the store manager.", "cash_leakage_percentage": 100}

        return json.dumps({
            "type": "success",
            "data": {
                "leave_deduction_rules": leave_rules,
                "cash_leakage": {
                    "rule":       cs.get("cash_leakage_rule") or "",
                    "percentage": float(cs.get("cash_leakage_percentage") or 100)
                }
            }
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Deduction Policy Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching deduction policy: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def update_deduction_settings(cash_leakage_rule, cash_leakage_percentage=100):
    """
    Update deduction settings (cash leakage rule)
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.update_deduction_settings
    """
    try:
        existing = frappe.db.get_value("Rider Deduction Settings", {"is_active": 1}, "name")
        
        if existing:
            settings = frappe.get_doc("Rider Deduction Settings", existing)
        else:
            settings = frappe.new_doc("Rider Deduction Settings")
            settings.is_active = 1
        
        settings.cash_leakage_rule = cash_leakage_rule
        settings.cash_leakage_percentage = float(cash_leakage_percentage)
        _stamp_week_fields(settings)
        settings.save(ignore_permissions=True)
        _log_rc(f'Cash leakage rule updated — "{cash_leakage_rule}"')
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Deduction settings updated successfully",
            "data": {
                "name": settings.name,
                "cash_leakage_rule": settings.cash_leakage_rule,
                "cash_leakage_percentage": settings.cash_leakage_percentage
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Update Deduction Settings Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error updating deduction settings: {str(e)}"
        })


# ==========================================
# CUSTOM INCENTIVE APIs
# ==========================================

@frappe.whitelist(allow_guest=True)
def get_custom_incentives():
    """
    Get all custom incentives
    
    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_custom_incentives
    """
    try:
        incentives = frappe.get_all(
            "Rider Custom Incentive",
            filters={"is_active": 1},
            fields=["name", "incentive_name", "incentive_type", "amount", "description"],
            order_by="creation desc"
        )
        
        return json.dumps({
            "type": "success",
            "data": incentives
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Custom Incentives Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error fetching custom incentives: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def add_custom_incentive(incentive_name, incentive_type, amount, description=None):
    """
    Add a new custom incentive
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.add_custom_incentive
    """
    try:
        incentive = frappe.new_doc("Rider Custom Incentive")
        incentive.incentive_name = incentive_name
        incentive.incentive_type = incentive_type
        incentive.amount = float(amount)
        incentive.description = description
        incentive.is_active = 1
        incentive.insert(ignore_permissions=True)
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Custom incentive added successfully",
            "data": {
                "name": incentive.name,
                "incentive_name": incentive.incentive_name,
                "incentive_type": incentive.incentive_type,
                "amount": incentive.amount,
                "description": incentive.description
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Add Custom Incentive Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error adding custom incentive: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def update_custom_incentive(incentive_id, incentive_name=None, incentive_type=None, amount=None, description=None):
    """
    Update an existing custom incentive
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.update_custom_incentive
    """
    try:
        if not frappe.db.exists("Rider Custom Incentive", incentive_id):
            return json.dumps({
                "type": "error",
                "message": "Custom incentive not found"
            })
        
        incentive = frappe.get_doc("Rider Custom Incentive", incentive_id)
        
        if incentive_name is not None:
            incentive.incentive_name = incentive_name
        if incentive_type is not None:
            incentive.incentive_type = incentive_type
        if amount is not None:
            incentive.amount = float(amount)
        if description is not None:
            incentive.description = description
            
        incentive.save(ignore_permissions=True)
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Custom incentive updated successfully",
            "data": {
                "name": incentive.name,
                "incentive_name": incentive.incentive_name,
                "incentive_type": incentive.incentive_type,
                "amount": incentive.amount,
                "description": incentive.description
            }
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Update Custom Incentive Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error updating custom incentive: {str(e)}"
        })


@frappe.whitelist(allow_guest=True)
def delete_custom_incentive(name):
    """
    Delete a custom incentive
    
    API Path: POST /api/method/sindhiapp.rider.incentive_api.delete_custom_incentive
    
    Parameters:
    - name: The name/ID of the custom incentive to delete
    """
    try:
        if not name:
            return json.dumps({
                "type": "error",
                "message": "Custom incentive name is required"
            })
        
        if not frappe.db.exists("Rider Custom Incentive", name):
            return json.dumps({
                "type": "error",
                "message": "Custom incentive not found"
            })
        
        frappe.delete_doc("Rider Custom Incentive", name, ignore_permissions=True)
        frappe.db.commit()
        
        return json.dumps({
            "type": "success",
            "message": "Custom incentive deleted successfully"
        })
        
    except Exception as e:
        frappe.log_error(message=str(e), title="Delete Custom Incentive Failed")
        return json.dumps({
            "type": "error",
            "message": f"Error deleting custom incentive: {str(e)}"
        })


# ==========================================
# WEEK-WISE RATE CARD LOOKUP API
# ==========================================

@frappe.whitelist(allow_guest=True)
def get_current_week_info():
    """
    Return current payout week info (week_number, year, week_start_date, week_end_date).
    Uses gap-aware resolution: on gap days returns the NEXT payout week so the
    UI header and data always reflect the currently active rate card.

    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_current_week_info
    """
    try:
        wi = _gap_aware_week_info()
        return json.dumps({"type": "success", "data": {
            "week_number": wi.get("week_number"),
            "year": wi.get("year"),
            "week_start_date": str(wi.get("week_start_date") or ""),
            "week_end_date": str(wi.get("week_end_date") or ""),
        }})
    except Exception:
        # Fallback: Payout Schedule Settings not configured — use ISO calendar week
        from datetime import date
        today = date.today()
        iso = today.isocalendar()
        week_start = today - __import__('datetime').timedelta(days=today.weekday())
        week_end   = week_start + __import__('datetime').timedelta(days=6)
        return json.dumps({"type": "success", "data": {
            "week_number": iso[1],
            "year": iso[0],
            "week_start_date": str(week_start),
            "week_end_date": str(week_end),
        }})


@frappe.whitelist(allow_guest=True)
def get_available_weeks():
    """
    Return the list of distinct payout weeks for which rate-card data exists.
    Includes the next payout week when a draft record has been saved for it.
    Used by the UI week-filter dropdown.

    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_available_weeks
    """
    try:
        # Query each table that holds week-stamped records and union them
        rows = frappe.db.sql("""
            SELECT week_number, year, MIN(week_start_date) AS week_start_date
            FROM `tabRider Pay Settings`
            WHERE week_number > 0 AND year > 0
            GROUP BY week_number, year
            UNION
            SELECT week_number, year, MIN(week_start_date) AS week_start_date
            FROM `tabRider Weekly Milestone`
            WHERE week_number > 0 AND year > 0
            GROUP BY week_number, year
            ORDER BY year DESC, week_number DESC
            LIMIT 104
        """, as_dict=True)

        # Deduplicate while preserving order
        seen = set()
        weeks = []
        for r in rows:
            key = (int(r["week_number"]), int(r["year"]))
            if key not in seen:
                seen.add(key)
                weeks.append({
                    "week_number": int(r["week_number"]),
                    "year": int(r["year"]),
                    "week_start_date": str(r["week_start_date"]) if r.get("week_start_date") else None,
                    "is_draft": False,
                })

        weeks.sort(key=lambda x: (x["year"], x["week_number"]), reverse=True)

        # Check if a draft for the next payout week exists (is_active=0)
        try:
            nwn, nyr, nws = _get_next_week_info()
            if nwn and nyr:
                nw_key = (int(nwn), int(nyr))
                if nw_key not in seen:
                    draft_exists = frappe.db.sql("""
                        SELECT name FROM `tabRider Pay Settings`
                        WHERE week_number=%s AND year=%s AND is_active=0 LIMIT 1
                    """, (nwn, nyr), as_list=True)
                    if draft_exists:
                        weeks.insert(0, {
                            "week_number": int(nwn),
                            "year": int(nyr),
                            "week_start_date": str(nws) if nws else None,
                            "is_draft": True,
                        })
        except Exception:
            pass

        return json.dumps({"type": "success", "data": weeks})
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Available Weeks Failed")
        return json.dumps({"type": "error", "message": str(e)})


@frappe.whitelist(allow_guest=True)
def get_next_week_info():
    """Return week_number, year, week_start_date for the next payout week.

    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_next_week_info
    """
    try:
        nwn, nyr, nws = _get_next_week_info()
        return json.dumps({
            "type": "success",
            "data": {
                "week_number": nwn,
                "year": nyr,
                "week_start_date": str(nws) if nws else None
            }
        })
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Next Week Info Failed")
        return json.dumps({"type": "error", "message": str(e)})


@frappe.whitelist(allow_guest=True)
def save_next_week_rate_card(rate_card_data):
    """
    Save rate card settings for the next payout week as draft records (is_active=0).
    The daily scheduler will activate them automatically when that week starts.

    API Path: POST /api/method/sindhiapp.rider.incentive_api.save_next_week_rate_card

    Parameters:
    - rate_card_data: JSON string with keys:
        pay, milestones, ontime, rating, shifts, referral,
        deduction_rules, cash_leakage_rule, cash_leakage_percentage
    """
    try:
        data = json.loads(rate_card_data) if isinstance(rate_card_data, str) else rate_card_data
        nwn, nyr, nws = _get_next_week_info()
        nws_str = str(nws) if nws else None

        # --- Pay Settings ---
        pay = data.get('pay', {})
        _upsert_week_single_record(
            'Rider Pay Settings', nwn, nyr, nws_str,
            {
                'settings_name': pay.get('settings_name', f'Week {nwn} · {nyr}'),
                'fixed_weekly_pay': float(pay.get('fixed_weekly_pay', 0)),
                'base_pay_per_km': float(pay.get('base_pay_per_km', 0)),
                'return_pay_per_km': float(pay.get('return_pay_per_km', 0)),
                'distance_source': pay.get('distance_source', 'Google Maps API'),
                'fixed_pay_active': 1 if pay.get('fixed_pay_active', 1) else 0,
                'base_pay_forward_active': 1 if pay.get('base_pay_forward_active', 1) else 0,
                'base_pay_return_active': 1 if pay.get('base_pay_return_active', 1) else 0,
            }
        )

        # --- Milestones (multi-record: delete & re-insert via raw SQL) ---
        # Fix delivery_count unique constraint: change from UNIQUE(delivery_count) alone
        # to UNIQUE(delivery_count, week_number, year) so each week has its own milestones.
        # Frappe raises "implicit commit" if DDL runs while transaction_writes > 0, so we
        # must commit before any ALTER TABLE statement.
        frappe.db.commit()   # commit pay-settings upsert; resets transaction_writes to 0

        _has_old_key = frappe.db.sql("""
            SELECT COUNT(*) FROM information_schema.STATISTICS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME   = 'tabRider Weekly Milestone'
              AND INDEX_NAME   = 'delivery_count_unique'
        """, as_list=True)[0][0]
        if _has_old_key:
            # DDL: transaction_writes is 0 after the commit above, so Frappe allows this
            frappe.db.sql("ALTER TABLE `tabRider Weekly Milestone` DROP INDEX `delivery_count_unique`")

        _has_new_key = frappe.db.sql("""
            SELECT COUNT(*) FROM information_schema.STATISTICS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME   = 'tabRider Weekly Milestone'
              AND INDEX_NAME   = 'milestone_week_unique'
        """, as_list=True)[0][0]
        _has_wk_col = frappe.db.sql("""
            SELECT COUNT(*) FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME   = 'tabRider Weekly Milestone'
              AND COLUMN_NAME  = 'week_number'
        """, as_list=True)[0][0]
        if not _has_new_key and _has_wk_col:
            # Deduplicate any rows with identical (delivery_count, week_number, year)
            # so the ADD UNIQUE KEY never fails on existing data conflicts
            frappe.db.sql("""
                DELETE m1 FROM `tabRider Weekly Milestone` m1
                INNER JOIN `tabRider Weekly Milestone` m2
                  ON  m1.delivery_count = m2.delivery_count
                  AND m1.week_number    = m2.week_number
                  AND m1.year           = m2.year
                  AND m1.name           > m2.name
            """)
            # Commit the DML dedup before the next DDL (same reason: transaction_writes > 0)
            frappe.db.commit()
            frappe.db.sql("""
                ALTER TABLE `tabRider Weekly Milestone`
                ADD UNIQUE KEY `milestone_week_unique`
                    (`delivery_count`, `week_number`, `year`)
            """)

        milestones = data.get('milestones', [])
        # Deduplicate by delivery_count: if the UI sends duplicates (e.g. current-week +
        # previously-saved draft rows merged together), keep only the last per count.
        _seen_dc = {}
        for _m in milestones:
            _dc = int(float(_m.get('delivery_count', 0)))
            _seen_dc[_dc] = _m
        milestones = list(_seen_dc.values())

        frappe.db.sql(
            "DELETE FROM `tabRider Weekly Milestone` WHERE week_number=%s AND year=%s",
            (nwn, nyr)
        )
        _user = frappe.session.user or 'Administrator'
        _now  = frappe.utils.now()
        for m in milestones:
            dc = int(float(m.get('delivery_count', 0)))
            ia = float(m.get('incentive_amount', 0))
            rec_name = frappe.generate_hash(length=10)
            frappe.db.sql("""
                INSERT INTO `tabRider Weekly Milestone`
                    (`name`, `owner`, `creation`, `modified`, `modified_by`,
                     `docstatus`, `idx`, `delivery_count`, `incentive_amount`,
                     `is_active`, `week_number`, `year`, `week_start_date`)
                VALUES (%s, %s, %s, %s, %s, 0, 0, %s, %s, 0, %s, %s, %s)
            """, (rec_name, _user, _now, _now, _user, dc, ia, nwn, nyr, nws_str))

        # --- On-Time Bonus ---
        ontime = data.get('ontime', {})
        _upsert_week_single_record(
            'Rider Ontime Bonus Settings', nwn, nyr, nws_str,
            {
                'bonus_per_delivery': float(ontime.get('bonus_per_delivery', 5)),
                'time_limit_minutes': int(float(ontime.get('time_limit_minutes', 30))),
                'max_distance_km': float(ontime.get('max_distance_km', 10)),
                'is_enabled': 1,
            }
        )

        # --- Rating Bonus ---
        rating = data.get('rating', {})
        _upsert_week_single_record(
            'Rider Rating Bonus Settings', nwn, nyr, nws_str,
            {
                'minimum_rating': float(rating.get('minimum_rating', 4.0)),
                'bonus_formula': rating.get('bonus_formula', ''),
                'bonus_multiplier': float(rating.get('bonus_multiplier', 0)),
            }
        )

        # --- Shift Bonuses (multi-record: delete & re-insert via raw SQL) ---
        shifts = data.get('shifts', [])
        frappe.db.sql(
            "DELETE FROM `tabRider Shift Bonus` WHERE week_number=%s AND year=%s",
            (nwn, nyr)
        )
        for s in shifts:
            rec_name = frappe.generate_hash(length=10)
            frappe.db.sql("""
                INSERT INTO `tabRider Shift Bonus`
                    (`name`, `owner`, `creation`, `modified`, `modified_by`,
                     `docstatus`, `idx`, `shift_name`, `start_time`, `end_time`,
                     `bonus_per_hour`, `is_active`, `week_number`, `year`, `week_start_date`)
                VALUES (%s, %s, %s, %s, %s, 0, 0, %s, %s, %s, %s, 0, %s, %s, %s)
            """, (rec_name, _user, _now, _now, _user,
                  s.get('shift_name', ''), s.get('start_time', '00:00:00'),
                  s.get('end_time', '00:00:00'), float(s.get('bonus_per_hour', 0)),
                  nwn, nyr, nws_str))

        # --- Referral Bonus ---
        referral = data.get('referral', {})
        _upsert_week_single_record(
            'Rider Referral Bonus Settings', nwn, nyr, nws_str,
            {
                'bonus_amount': float(referral.get('bonus_amount', 0)),
                'condition': referral.get('condition', ''),
                'min_active_days': int(float(referral.get('min_active_days', 0))),
            }
        )

        # --- Festival Bonus (day-level entries) ---
        festival_days = data.get('festival_days')
        if festival_days is not None:
            import json as _json
            # Normalize: support both 'name' (legacy read) and 'festival_name' (dialog write)
            normalized = []
            for _fd in festival_days:
                normalized.append({
                    'name':             _fd.get('festival_name') or _fd.get('name', ''),
                    'date':             _fd.get('date', ''),
                    'base_pay_forward': float(_fd.get('base_pay_forward', 0)),
                    'base_pay_return':  float(_fd.get('base_pay_return', 0)),
                    'is_active':        1 if _fd.get('is_active', 1) else 0,
                })
            active_names = [f['name'] for f in normalized if f['is_active']]
            _upsert_week_single_record(
                'Rider Festival Bonus Settings', nwn, nyr, nws_str,
                {
                    'festivals_data':     _json.dumps(normalized),
                    'selected_festivals': _json.dumps(active_names),
                    'festivals_list':     _json.dumps([f['name'] for f in normalized]),
                    'double_incentives':  int(data.get('double_incentives', 0)),
                }
            )

        # --- Deduction Rules (multi-record: delete & re-insert via raw SQL) ---
        deduction_rules = data.get('deduction_rules', [])
        frappe.db.sql(
            "DELETE FROM `tabRider Deduction Rule` WHERE week_number=%s AND year=%s",
            (nwn, nyr)
        )
        for r in deduction_rules:
            rec_name = frappe.generate_hash(length=10)
            frappe.db.sql("""
                INSERT INTO `tabRider Deduction Rule`
                    (`name`, `owner`, `creation`, `modified`, `modified_by`,
                     `docstatus`, `idx`, `leaves_count`, `deduction_percentage`,
                     `is_active`, `week_number`, `year`, `week_start_date`)
                VALUES (%s, %s, %s, %s, %s, 0, 0, %s, %s, 0, %s, %s, %s)
            """, (rec_name, _user, _now, _now, _user,
                  float(r.get('leaves_count', 0)), float(r.get('deduction_percentage', 0)),
                  nwn, nyr, nws_str))

        # --- Deduction Settings (Cash Leakage) ---
        _upsert_week_single_record(
            'Rider Deduction Settings', nwn, nyr, nws_str,
            {
                'cash_leakage_rule': data.get('cash_leakage_rule', '100% deduction on cash mismatch'),
                'cash_leakage_percentage': float(data.get('cash_leakage_percentage', 100)),
            }
        )

        # --- Per-week section enable/disable flags ---
        # Stored in tabSingles as nw_{section}_en_{week}_{year} under 'Rider Incentive Settings'
        section_flags = data.get('section_flags', {})
        flag_map = {
            'milestones': f'nw_milestones_en_{nwn}_{nyr}',
            'ontime':     f'nw_ontime_en_{nwn}_{nyr}',
            'rating':     f'nw_rating_en_{nwn}_{nyr}',
            'shift':      f'nw_shift_en_{nwn}_{nyr}',
            'referral':   f'nw_referral_en_{nwn}_{nyr}',
            'festival':   f'nw_festival_en_{nwn}_{nyr}',
            'deduction':  f'nw_deduction_en_{nwn}_{nyr}',
        }
        for section, tabsingles_key in flag_map.items():
            if section in section_flags:
                val = 1 if section_flags[section] else 0
                # Use DELETE + INSERT instead of ON DUPLICATE KEY UPDATE because
                # tabSingles may not have a UNIQUE constraint on (doctype, field),
                # causing duplicate rows.  Multiple rows for the same key would
                # make the LIMIT 1 read return a stale (old) value on reopen.
                frappe.db.sql(
                    "DELETE FROM `tabSingles` WHERE doctype='Rider Incentive Settings' AND field=%s",
                    (tabsingles_key,)
                )
                frappe.db.sql(
                    "INSERT INTO `tabSingles` (doctype, field, value) VALUES ('Rider Incentive Settings', %s, %s)",
                    (tabsingles_key, str(val))
                )

        _log_rc(f'Next week rate card saved for Week {nwn} ({nyr})')
        frappe.db.commit()
        return json.dumps({
            'type': 'success',
            'message': f'Rate card for Week {nwn} · {nyr} saved. It will apply automatically when that week starts.',
            'week_number': nwn,
            'year': nyr,
        })
    except Exception as e:
        frappe.log_error(message=str(e), title='Save Next Week Rate Card Failed')
        return json.dumps({'type': 'error', 'message': str(e)})


@frappe.whitelist(allow_guest=True)
def get_rate_card_for_week(week_number, year):
    """
    Get all rate card settings for a specific payout week.
    Falls back to is_active=1 records if no week-specific data exists.

    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_rate_card_for_week

    Parameters:
    - week_number: int
    - year: int
    """
    try:
        from sindhiapp.rider.rate_card_scheduler import get_rate_card_for_week as _get
        from decimal import Decimal
        from datetime import date, datetime, timedelta

        class _Enc(json.JSONEncoder):
            def default(self, obj):
                if isinstance(obj, Decimal):
                    return float(obj)
                if isinstance(obj, datetime):
                    return obj.strftime('%Y-%m-%d %H:%M:%S')
                if isinstance(obj, date):
                    return str(obj)
                if isinstance(obj, timedelta):
                    total = int(obj.total_seconds())
                    h, rem = divmod(total, 3600)
                    m, s = divmod(rem, 60)
                    return f'{h:02}:{m:02}:{s:02}'
                return super().default(obj)

        data = _get(int(week_number), int(year))
        return json.dumps({"type": "success", "data": data}, cls=_Enc)
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rate Card For Week Failed")
        return json.dumps({"type": "error", "message": str(e)})


@frappe.whitelist(allow_guest=True)
def get_rate_card_activity_logs():
    """
    Get recent activity logs for the Incentive & Rate Card page.
    Returns changes to pay settings, milestones, bonuses, deductions and
    next-week rate card saves, tagged as the real user or 'Auto (Scheduler)'.

    API Path: GET /api/method/sindhiapp.rider.incentive_api.get_rate_card_activity_logs
    """
    try:
        comments = frappe.db.sql("""
            SELECT creation, owner, content
            FROM `tabComment`
            WHERE reference_doctype = 'Rate Card'
              AND reference_name    = 'rate-card'
              AND comment_type      = 'Info'
            ORDER BY creation DESC
            LIMIT 25
        """, as_dict=True)

        activities = []
        now = datetime.now()
        for c in comments:
            ts = c.creation
            if isinstance(ts, str):
                try:
                    ts = datetime.strptime(ts[:19], "%Y-%m-%d %H:%M:%S")
                except Exception:
                    pass
            time_ago = ""
            if hasattr(ts, 'strftime'):
                diff = now - ts
                if diff.days > 30:
                    months = diff.days // 30
                    time_ago = f"{months} month{'s' if months > 1 else ''} ago"
                elif diff.days > 6:
                    weeks = diff.days // 7
                    time_ago = f"{weeks} week{'s' if weeks > 1 else ''} ago"
                elif diff.days > 0:
                    time_ago = f"{diff.days} day{'s' if diff.days > 1 else ''} ago"
                elif diff.seconds > 3600:
                    hours = diff.seconds // 3600
                    time_ago = f"{hours} hour{'s' if hours > 1 else ''} ago"
                elif diff.seconds > 60:
                    minutes = diff.seconds // 60
                    time_ago = f"{minutes} minute{'s' if minutes > 1 else ''} ago"
                else:
                    time_ago = "just now"

            owner = c.owner or "System"
            is_auto = owner == "Auto (Scheduler)"
            activities.append({
                "user": owner,
                "action": "updated",
                "details": c.content or "",
                "time_ago": time_ago,
                "formatted_date": ts.strftime("%Y-%m-%d %H:%M") if hasattr(ts, 'strftime') else str(c.creation or ""),
                "icon": "fa-bolt" if is_auto else "fa-pencil",
                "color": "orange" if is_auto else "blue",
            })

        return json.dumps({"type": "success", "data": {"activities": activities}})

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rate Card Activity Logs Failed")
        return json.dumps({"type": "error", "message": str(e)})
