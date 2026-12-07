"""
Rider QR Attendance System
API Endpoints for QR code generation and verification

Admin APIs:
- POST /api/method/sindhiapp.rider.qr_attendance_api.generate_daily_qr - Generate today's QR code image
- GET /api/method/sindhiapp.rider.qr_attendance_api.get_active_qr - Get active QR for today
- GET /api/method/sindhiapp.rider.qr_attendance_api.get_qr_dashboard - Admin dashboard with QR image

Rider APIs:
- POST /api/method/sindhiapp.rider.qr_attendance_api.verify_rider_qr - Scan QR to go online
- GET /api/method/sindhiapp.rider.qr_attendance_api.get_rider_online_status - Check if rider is online
"""

import frappe
import json
import uuid
import hashlib
import qrcode
from io import BytesIO
from datetime import datetime, timedelta
from frappe.utils import now, getdate, get_time


def generate_qr_code_string():
    """Generate a unique QR code string"""
    timestamp = str(now())
    random_str = str(uuid.uuid4())
    qr_string = hashlib.sha256(f"{timestamp}{random_str}".encode()).hexdigest()[:16].upper()
    return qr_string


def generate_qr_image(qr_string):
    """
    Generate QR code image (PNG) from QR string
    Returns: PNG image bytes
    """
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(qr_string)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    img_byte_arr = BytesIO()
    img.save(img_byte_arr, format='PNG')
    img_byte_arr.seek(0)
    return img_byte_arr.getvalue()


def save_qr_image_to_frappe(qr_string, qr_date):
    """
    Save QR image directly to Frappe public files directory
    Returns: file URL
    """
    try:
        import os

        # Generate image
        image_data = generate_qr_image(qr_string)

        # Create filename
        filename = f"qr_code_{str(qr_date)}_{qr_string}.png"

        # Get the site's public files directory
        public_path = frappe.get_site_path("public", "files")

        # Create directory if it doesn't exist
        os.makedirs(public_path, exist_ok=True)

        # Full file path
        file_path = os.path.join(public_path, filename)

        # Write image to disk
        with open(file_path, 'wb') as f:
            f.write(image_data)

        # Return the URL path
        return f"/files/{filename}"

    except Exception as e:
        frappe.log_error(
            title="Save QR Image Failed",
            message=f"Error saving QR image: {str(e)}"
        )
        return None


def get_qr_settings():
    """Get QR Settings - Single DocType, data stored in tabSingles"""
    # QR Settings is a Single DocType - must use get_single(), NOT get_list()
    settings = frappe.get_single("QR Settings")

    # Set defaults if fields are empty (first time)
    if not settings.qr_interval_minutes:
        settings.qr_interval_minutes = 1
        settings.qr_start_time = "08:00:00"
        settings.qr_end_time = "20:00:00"
        settings.is_qr_active_today = 1
        settings.save(ignore_permissions=True)
        frappe.db.commit()

    return settings


@frappe.whitelist()
def get_qr_settings_api():
    """Get QR Settings (API endpoint for dashboard)"""
    return get_qr_settings()


def calculate_qr_expiry_time(qr_settings):
    """Calculate when the current QR code expires"""
    from datetime import datetime

    interval_minutes = qr_settings.qr_interval_minutes or 1
    current_time_str = now()

    # Convert string to datetime
    current_time = datetime.strptime(current_time_str, "%Y-%m-%d %H:%M:%S.%f")

    # Add interval
    expiry_time = current_time + timedelta(minutes=interval_minutes)

    # Convert back to Frappe datetime string format
    return expiry_time.strftime("%Y-%m-%d %H:%M:%S.%f")


def deactivate_old_qrs():
    """Deactivate old QR codes (scheduler job)"""
    today = getdate()

    # Deactivate all QRs from today that are no longer valid
    old_qrs = frappe.db.get_list(
        "Rider QR Codes",
        filters={
            "qr_date": today,
            "is_active": 1,
            "expires_at": ["<", now()]
        },
        fields=["name"]
    )

    for qr_doc in old_qrs:
        doc = frappe.get_doc("Rider QR Codes", qr_doc['name'])
        doc.is_active = 0
        doc.save(ignore_permissions=True)

    frappe.db.commit()


def is_within_qr_window(qr_settings):
    """Check if current time is within QR operation window"""
    current_time = frappe.utils.get_time(now())
    start_time = frappe.utils.get_time(qr_settings.qr_start_time)
    end_time = frappe.utils.get_time(qr_settings.qr_end_time)

    return start_time <= current_time < end_time


def reset_riders_end_of_day():
    """
    Scheduler job: At QR end time, mark all riders offline and inactive.
    Cron: * * * * * (every minute)

    Runs every minute. Once current time >= qr_end_time:
    - Sets is_online = 0 for every rider (QR shift is over)
    - Sets is_active = 0 for every rider (ready for next day)
    Idempotent: once all riders are already 0, the SQL touches 0 rows.
    """
    try:
        qr_settings = get_qr_settings()

        # Only run when QR is enabled today
        if not qr_settings.is_qr_active_today:
            return

        current_time = frappe.utils.get_time(now())
        end_time = frappe.utils.get_time(qr_settings.qr_end_time)

        # Do nothing until end_time is reached
        if current_time < end_time:
            return

        # Reset every rider that is still online or active
        frappe.db.sql("""
            UPDATE `tabRider`
            SET is_online = 0,
                is_active = 0,
                modified = %s,
                modified_by = %s
            WHERE is_online = 1 OR is_active = 1
        """, (now(), frappe.session.user or "Administrator"))

        frappe.db.commit()

    except Exception as e:
        frappe.log_error(
            title="Reset Riders End of Day Failed",
            message=f"Error resetting riders at end of day: {str(e)}"
        )


def rotate_qr_codes():
    """
    Scheduler job: Proactively rotate QR codes before expiry
    Cron: * * * * * (every minute)

    PROACTIVE approach: Generate new QR BEFORE current one expires
    to prevent gaps in QR availability on dashboard.
    """
    try:
        qr_settings = get_qr_settings()
        today = getdate()
        current_time_str = now()

        # Check if QR is active today
        if not qr_settings.is_qr_active_today:
            return

        # Check if within operation window
        if not is_within_qr_window(qr_settings):
            return

        # Get currently active QR
        active_qrs = frappe.db.get_list(
            "Rider QR Codes",
            filters={
                "qr_date": today,
                "is_active": 1,
                "expires_at": [">", now()]
            },
            fields=["name", "expires_at"],
            order_by="created_at desc",
            limit=1
        )

        should_generate_new = False
        old_qr_name = None

        if active_qrs:
            # Get expiry time of current QR
            expires_at_str = str(active_qrs[0]['expires_at'])
            expires_at = datetime.strptime(expires_at_str, "%Y-%m-%d %H:%M:%S.%f")
            current_time = datetime.strptime(current_time_str, "%Y-%m-%d %H:%M:%S.%f")
            old_qr_name = active_qrs[0]['name']

            # Calculate time until expiry
            time_until_expiry = expires_at - current_time

            # If expires in < 70 seconds (scheduler runs every 60s, need buffer)
            # Generate new QR PROACTIVELY before it expires
            if time_until_expiry.total_seconds() < 70:
                should_generate_new = True
        else:
            # No active QR at all, generate one
            should_generate_new = True

        # Generate new QR if needed
        if should_generate_new:
            qr_code = generate_qr_code_string()
            expiry_time = calculate_qr_expiry_time(qr_settings)

            # Generate QR image
            qr_image_url = save_qr_image_to_frappe(qr_code, today)

            if qr_image_url:
                # Create NEW QR document FIRST with is_active=1
                new_qr_doc = frappe.get_doc({
                    "doctype": "Rider QR Codes",
                    "qr_code": qr_code,
                    "qr_image": qr_image_url,
                    "qr_date": today,
                    "created_at": current_time_str,
                    "expires_at": expiry_time,
                    "is_active": 1,
                    "generated_by": "Administrator"
                }).insert(ignore_permissions=True)

                # THEN deactivate OLD QR (only after new one is ready)
                if old_qr_name:
                    old_doc = frappe.get_doc("Rider QR Codes", old_qr_name)
                    old_doc.is_active = 0
                    old_doc.save(ignore_permissions=True)

                # Update QR Settings with new times
                qr_settings.qr_valid_from = current_time_str
                qr_settings.qr_valid_until = expiry_time
                qr_settings.save(ignore_permissions=True)

                frappe.db.commit()

    except Exception as e:
        frappe.log_error(
            title="QR Rotation Failed",
            message=f"Error rotating QR codes: {str(e)}"
        )


@frappe.whitelist()
def generate_daily_qr():
    """
    Admin API: Generate today's QR code image

    API Path: POST /api/method/sindhiapp.rider.qr_attendance_api.generate_daily_qr

    Response (Success):
    {
        "type": "success",
        "message": "QR generated successfully",
        "qr_code": "A1B2C3D4E5F6G7H8",
        "qr_image": "/files/qr_code_2026-04-15_A1B2C3D4E5F6G7H8.png",
        "qr_date": "2026-04-15",
        "valid_from": "2026-04-15 08:00:00",
        "valid_until": "2026-04-15 08:01:00",
        "interval_minutes": 1
    }

    Response (Error):
    {
        "type": "error",
        "message": "Error message here"
    }
    """
    try:
        # Admin authorization check
        if not frappe.session.user or frappe.session.user == "Guest":
            return {
                "type": "error",
                "message": "Admin authorization required"
            }

        # Get QR settings
        qr_settings = get_qr_settings()

        # Check if QR is active today
        if not qr_settings.is_qr_active_today:
            return {
                "type": "error",
                "message": "QR attendance is disabled for today"
            }

        # Deactivate previous QRs from today first
        deactivate_old_qrs()

        # Generate new QR code
        qr_code = generate_qr_code_string()
        today = getdate()

        # Calculate expiry time
        expiry_time = calculate_qr_expiry_time(qr_settings)

        # Generate QR image and save to Frappe
        qr_image_url = save_qr_image_to_frappe(qr_code, today)

        if not qr_image_url:
            return {
                "type": "error",
                "message": "Failed to generate QR image"
            }

        # Create QR record
        qr_doc = frappe.get_doc({
            "doctype": "Rider QR Codes",
            "qr_code": qr_code,
            "qr_image": qr_image_url,
            "qr_date": today,
            "created_at": now(),
            "expires_at": expiry_time,
            "is_active": 1,
            "generated_by": frappe.session.user
        }).insert(ignore_permissions=True)

        # Update QR Settings with current QR times
        qr_settings.qr_valid_from = now()
        qr_settings.qr_valid_until = expiry_time
        qr_settings.save(ignore_permissions=True)

        frappe.db.commit()

        return {
            "type": "success",
            "message": "QR generated successfully",
            "qr_code": qr_code,
            "qr_image": qr_image_url,
            "qr_date": str(today),
            "valid_from": str(now()),
            "valid_until": str(expiry_time),
            "interval_minutes": qr_settings.qr_interval_minutes
        }

    except Exception as e:
        frappe.log_error(
            title="Generate Daily QR Failed",
            message=f"Error generating daily QR: {str(e)}"
        )
        return {
            "type": "error",
            "message": "Failed to generate QR code",
            "error_details": str(e) if frappe.conf.developer_mode else "Contact support"
        }


@frappe.whitelist()
def get_active_qr():
    """
    Get currently active QR code image for today

    API Path: GET /api/method/sindhiapp.rider.qr_attendance_api.get_active_qr

    Response (Success):
    {
        "type": "success",
        "qr_code": "A1B2C3D4E5F6G7H8",
        "qr_image": "/files/qr_code_2026-04-15_A1B2C3D4E5F6G7H8.png",
        "qr_date": "2026-04-15",
        "valid_from": "2026-04-15 08:00:00",
        "valid_until": "2026-04-15 08:01:00",
        "is_within_window": 1,
        "message": "QR is currently active"
    }

    Response (No Active QR):
    {
        "type": "error",
        "message": "No active QR code for today"
    }
    """
    try:
        today = getdate()

        # Get active QR for today
        active_qrs = frappe.db.get_list(
            "Rider QR Codes",
            filters={
                "qr_date": today,
                "is_active": 1,
                "expires_at": [">", now()]
            },
            fields=["qr_code", "qr_image", "qr_date", "created_at", "expires_at"],
            order_by="created_at desc",
            limit=1
        )

        if not active_qrs:
            return {
                "type": "error",
                "message": "No active QR code for today"
            }

        qr = active_qrs[0]
        qr_settings = get_qr_settings()

        return {
            "type": "success",
            "qr_code": qr['qr_code'],
            "qr_image": qr['qr_image'],
            "qr_date": str(qr['qr_date']),
            "valid_from": str(qr['created_at']),
            "valid_until": str(qr['expires_at']),
            "is_within_window": 1 if is_within_qr_window(qr_settings) else 0,
            "message": "QR is currently active"
        }

    except Exception as e:
        frappe.log_error(
            title="Get Active QR Failed",
            message=f"Error retrieving active QR: {str(e)}"
        )
        return {
            "type": "error",
            "message": "Failed to retrieve active QR"
        }


@frappe.whitelist()
def verify_rider_qr(rider_id, qr_code=None, lat=None, lng=None):
    """
    Rider API: Verify QR code and mark rider as online

    API Path: POST /api/method/sindhiapp.rider.qr_attendance_api.verify_rider_qr

    Parameters (JSON body):
    {
        "rider_id": "RIDER-26-04-08-0001",
        "qr_code": "A1B2C3D4E5F6G7H8",
        "lat": 19.0760,  ← Optional
        "lng": 72.8880   ← Optional
    }

    Response (Success):
    {
        "type": "success",
        "message": "QR verified. You are now online",
        "rider_id": "RIDER-26-04-08-0001",
        "is_attended": 1,
        "verified_at": "2026-04-15 08:00:30",
        "qr_valid_until": "2026-04-15 08:01:00"
    }

    Response (Error):
    {
        "type": "error",
        "message": "Invalid or expired QR code"
    }
    """
    try:
        # Step 1: Validate rider exists
        if not frappe.db.exists("Rider", rider_id):
            return {
                "type": "error",
                "message": "Rider not found"
            }

        # Step 1b: Check rider account status — block non-Active riders early
        rider_status = frappe.db.get_value("Rider", rider_id, "status")
        if rider_status == "Inactive":
            return {
                "type": "error",
                "message": "Your account is inactive. Please contact admin to reactivate."
            }
        if rider_status == "Suspended":
            return {
                "type": "error",
                "message": "Your account has been suspended. Please contact admin."
            }
        if rider_status == "Onboarding Pending":
            return {
                "type": "error",
                "message": "Your onboarding is pending admin approval. You cannot mark attendance yet."
            }

        # Step 2-4: QR checks. Skipped when QR attendance is switched off in QR Settings
        # (riders then become available simply by turning their toggle ON).
        from sindhiapp.rider.multi_order import get_rider_delivery_settings
        qr_required = get_rider_delivery_settings().qr_required
        qr_record = None
        today = getdate()

        if qr_required:
            # Step 2: Get QR settings
            qr_settings = get_qr_settings()

            # Step 3: Check if within QR operation window
            if not is_within_qr_window(qr_settings):
                return {
                    "type": "error",
                    "message": f"QR scanning not available. Operating hours: {qr_settings.qr_start_time} to {qr_settings.qr_end_time}"
                }

            # Step 4: Validate QR code
            today = getdate()
            qr_records = frappe.db.get_list(
                "Rider QR Codes",
                filters={
                    "qr_code": qr_code,
                    "qr_date": today,
                    "is_active": 1,
                    "expires_at": [">", now()]
                },
                fields=["name", "expires_at"],
                limit=1
            )

            if not qr_records:
                return {
                    "type": "error",
                    "message": "Invalid or expired QR code"
                }

            qr_record = qr_records[0]

        # Step 5: Check if this is a first-time scan or a return scan
        existing_attendance = frappe.db.exists(
            "Rider Daily Attendance",
            {"rider_id": rider_id, "attendance_date": today}
        )
        is_return_scan = bool(existing_attendance)  # already attended today

        # Step 6: Update rider online status
        rider_doc = frappe.get_doc("Rider", rider_id)
        rider_doc.is_online = 1
        rider_doc.qr_verified_at = now()
        rider_doc.last_online_at = now()
        if not qr_required:
            # No QR scan needed: marking attendance also switches the availability toggle ON
            rider_doc.is_active = 1

        # Update location if provided
        if lat and lng:
            rider_doc.last_lat = float(lat)
            rider_doc.last_lng = float(lng)
            rider_doc.last_location_updated_at = now()

        rider_doc.save(ignore_permissions=True)

        # Step 7: First scan → create attendance record
        # Return scan → skip attendance (already recorded), just reset workflow below
        if not is_return_scan:
            frappe.get_doc({
                "doctype": "Rider Daily Attendance",
                "rider_id": rider_id,
                "attendance_date": today,
                "qr_verified_at": now(),
                "is_attended": 1
            }).insert(ignore_permissions=True)

        # Step 8: Always set rider_workflow to "Awaiting New Order"
        # First scan: rider starts the shift
        # Return scan: rider is back at store after a delivery (replaces arrived_at_store for workflow)
        # Multi-order: never reset the workflow while the rider still holds open orders
        from sindhiapp.rider.multi_order import derive_rider_workflow
        _open_wf = derive_rider_workflow(rider_id)
        frappe.db.set_value(
            "Rider", rider_id, "rider_workflow", _open_wf or "Awaiting New Order",
            update_modified=False
        )

        frappe.db.commit()

        if not _open_wf:
            from sindhiapp.rider.multi_order import queue_realert
            queue_realert()

        scan_type = "return_scan" if is_return_scan else "first_scan"
        message = "Back at store. Ready for new orders" if is_return_scan else "QR verified. You are now online"

        return {
            "type": "success",
            "message": message,
            "rider_id": rider_id,
            "scan_type": scan_type,
            "is_attended": 1,
            "rider_workflow": _open_wf or "Awaiting New Order",
            "verified_at": str(now()),
            "qr_valid_until": str(qr_record['expires_at']) if qr_record else ""
        }

    except Exception as e:
        frappe.log_error(
            title="Verify Rider QR Failed",
            message=f"Error verifying QR for rider {rider_id}: {str(e)}"
        )
        return {
            "type": "error",
            "message": "Failed to verify QR code",
            "error_details": str(e) if frappe.conf.developer_mode else "Contact support"
        }


@frappe.whitelist()
def get_rider_online_status(rider_id):
    """
    Get rider's current online status

    API Path: GET /api/method/sindhiapp.rider.qr_attendance_api.get_rider_online_status?rider_id=RIDER-26-04-08-0001

    Response (Success):
    {
        "type": "success",
        "rider_id": "RIDER-26-04-08-0001",
        "is_attended": 1,
        "is_active": 1,
        "last_online_at": "2026-04-15 08:00:30",
        "qr_verified_at": "2026-04-15 08:00:30"
    }
    """
    try:
        if not frappe.db.exists("Rider", rider_id):
            return {
                "type": "error",
                "message": "Rider not found"
            }

        rider_doc = frappe.get_doc("Rider", rider_id)

        return {
            "type": "success",
            "rider_id": rider_id,
            "is_attended": rider_doc.is_online or 0,
            "is_active": rider_doc.is_active or 0,
            "last_online_at": str(rider_doc.last_online_at) if rider_doc.last_online_at else "",
            "qr_verified_at": str(rider_doc.qr_verified_at) if rider_doc.qr_verified_at else ""
        }

    except Exception as e:
        frappe.log_error(
            title="Get Rider Online Status Failed",
            message=f"Error getting online status for rider {rider_id}: {str(e)}"
        )
        return {
            "type": "error",
            "message": "Failed to retrieve online status"
        }


@frappe.whitelist()
def go_offline(rider_id):
    """
    Rider goes offline and FCM token is cleared

    API Path: POST /api/method/sindhiapp.rider.qr_attendance_api.go_offline

    Parameters (JSON body):
    {
        "rider_id": "RIDER-26-04-08-0001"
    }

    Response (Success):
    {
        "type": "success",
        "message": "Logged out successfully, you are now offline",
        "rider_id": "RIDER-26-04-08-0001",
        "is_attended": 0,
        "fcm_token_cleared": true
    }
    """
    try:
        if not frappe.db.exists("Rider", rider_id):
            return {
                "type": "error",
                "message": "Rider not found"
            }

        today = getdate()
        has_attendance_today = frappe.db.exists(
            "Rider Daily Attendance",
            {"rider_id": rider_id, "attendance_date": today}
        )

        rider_doc = frappe.get_doc("Rider", rider_id)
        # Do NOT go offline if rider has marked attendance today
        if not has_attendance_today:
            rider_doc.is_online = 0
        # Always clear FCM token on logout
        rider_doc.fcm_token = ""
        rider_doc.save(ignore_permissions=True)
        frappe.db.commit()

        return {
            "type": "success",
            "message": "Logged out successfully, you are now offline",
            "rider_id": rider_id,
            "is_attended": rider_doc.is_online or 0,
            "fcm_token_cleared": True
        }

    except Exception as e:
        frappe.log_error(
            title="Go Offline Failed",
            message=f"Error setting offline for rider {rider_id}: {str(e)}"
        )
        return {
            "type": "error",
            "message": "Failed to go offline"
        }



def create_toggle_history_record_sql(rider_id, toggle_date, toggle_state, toggled_at_str, is_on, is_off):
    """
    Direct SQL insert for toggle history record (fallback method)
    """
    import uuid

    record_name = f"RTHIST-{toggle_date.strftime('%y.%m.%d')}-{str(uuid.uuid4())[:5].upper()}"
    current_time = now()
    current_user = frappe.session.user or "Administrator"

    # Convert date to string if needed
    toggle_date_str = str(toggle_date) if toggle_date else str(getdate())

    # Ensure boolean values are int
    is_on_int = int(is_on) if is_on else 0
    is_off_int = int(is_off) if is_off else 0

    try:
        sql_query = """
            INSERT INTO `tabRider Toggle History`
            (name, creation, modified, modified_by, owner, docstatus, idx, rider_id, toggle_date, toggle_state, toggled_at, is_on, is_off)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """

        frappe.db.sql(sql_query, (
            record_name,       # name
            current_time,      # creation
            current_time,      # modified
            current_user,      # modified_by
            current_user,      # owner
            0,                 # docstatus
            0,                 # idx
            rider_id,          # rider_id
            toggle_date_str,   # toggle_date
            toggle_state,      # toggle_state
            toggled_at_str,    # toggled_at
            is_on_int,         # is_on
            is_off_int         # is_off
        ))

        frappe.db.commit()

        frappe.logger().info(f"✅ Toggle history inserted via SQL: {record_name} for {rider_id}")
        return True

    except Exception as e:
        error_msg = f"""SQL Insert Error:
        Rider: {rider_id}
        Date: {toggle_date_str}
        State: {toggle_state}
        Error: {str(e)}
        Query: {sql_query}
        """

        frappe.logger().error(error_msg)
        frappe.log_error(title="Toggle History SQL Insert Failed", message=error_msg)
        return False



def _mark_available_without_qr(rider_id):
    """
    Used when "Require QR Scan For Attendance" is OFF (QR Settings).

    Toggle ON now does what a QR scan used to do:
      - rider is_online = 1 (+ timestamps)
      - first time today -> Rider Daily Attendance row
      - rider_workflow -> "Awaiting New Order" unless the rider still has open orders
      - waiting "Rider Not Assigned" orders get offered again
    """
    from sindhiapp.rider.multi_order import (
        get_rider_delivery_settings, derive_rider_workflow, queue_realert
    )

    if get_rider_delivery_settings().qr_required:
        return

    status = frappe.db.get_value("Rider", rider_id, "status")
    if status in ("Inactive", "Suspended", "Onboarding Pending"):
        return

    today = getdate()
    frappe.db.set_value(
        "Rider", rider_id,
        {"is_online": 1, "last_online_at": now(), "qr_verified_at": now()},
        update_modified=False
    )

    if not frappe.db.exists("Rider Daily Attendance", {"rider_id": rider_id, "attendance_date": today}):
        frappe.get_doc({
            "doctype": "Rider Daily Attendance",
            "rider_id": rider_id,
            "attendance_date": today,
            "qr_verified_at": now(),
            "is_attended": 1
        }).insert(ignore_permissions=True)

    open_wf = derive_rider_workflow(rider_id)
    frappe.db.set_value(
        "Rider", rider_id, "rider_workflow", open_wf or "Awaiting New Order",
        update_modified=False
    )
    frappe.db.commit()

    if not open_wf:
        queue_realert()


@frappe.whitelist()
def toggle_rider_active_state(rider_id, is_active):
    """
    Rider API: Toggle active/inactive state and log the state change

    API Path: POST /api/method/sindhiapp.rider.qr_attendance_api.toggle_rider_active_state

    Parameters (JSON body):
    {
        "rider_id": "RIDER-26-04-15-0001",
        "is_active": 1  ← 1 for toggle ON, 0 for toggle OFF
    }

    Response (Success):
    {
        "type": "success",
        "message": "State toggled successfully",
        "rider_id": "RIDER-26-04-15-0001",
        "is_active": 1,
        "is_attended": 1,
        "toggle_count_today": 5,
        "last_toggle_at": "2026-04-15 14:32:45",
        "toggled_at": "2026-04-15 14:32:45"
    }

    Response (Error):
    {
        "type": "error",
        "message": "Rider not found"
    }
    """
    try:
        # Convert is_active to int
        is_active = int(is_active)

        # Step 1: Validate rider exists
        if not frappe.db.exists("Rider", rider_id):
            return {
                "type": "error",
                "message": "Rider not found"
            }

        today = getdate()

        # Step 2: Prepare toggle data
        toggle_state = "ON" if is_active == 1 else "OFF"
        is_on_value = 1 if is_active == 1 else 0
        is_off_value = 1 if is_active == 0 else 0
        toggled_at_str = now()

        frappe.logger().info(f"🔄 Toggle START: rider={rider_id}, state={toggle_state}")

        # Step 3: CREATE TOGGLE HISTORY FIRST (independent insert - no rider validation issues)
        insert_success = create_toggle_history_record_sql(
            rider_id, today, toggle_state, toggled_at_str, is_on_value, is_off_value
        )

        if insert_success:
            frappe.logger().info(f"✅ Toggle history saved")
        else:
            frappe.logger().warning(f"⚠️ Toggle history insert failed")

        # Step 4: Get current toggle count from database
        toggle_count_today = frappe.db.count(
            "Rider Toggle History",
            filters={
                "rider_id": rider_id,
                "toggle_date": today
            }
        )

        # Step 5: UPDATE RIDER USING RAW SQL (avoids validation errors on .save())
        try:
            frappe.db.sql("""
                UPDATE `tabRider`
                SET is_active = %s,
                    last_toggle_at = %s,
                    toggle_on_off_count = %s,
                    modified = %s,
                    modified_by = %s
                WHERE name = %s
            """, (
                is_active,
                toggled_at_str,
                toggle_count_today,
                now(),
                frappe.session.user or "Administrator",
                rider_id
            ))
            frappe.db.commit()
            frappe.logger().info(f"✅ Rider updated via SQL: is_active={is_active}, count={toggle_count_today}")
        except Exception as update_error:
            frappe.logger().error(f"❌ Rider SQL update failed: {str(update_error)}")
            # Continue - toggle history is already saved

        # Step 5b: QR attendance switched off -> toggle ON is what makes the rider available
        if is_active == 1:
            try:
                _mark_available_without_qr(rider_id)
            except Exception as _avail_err:
                frappe.log_error(
                    title="Toggle ON Availability Failed",
                    message=f"Rider {rider_id}: {_avail_err}"
                )

        # Step 6: Get rider info for response (reload from DB to get fresh values)
        rider_doc = frappe.get_doc("Rider", rider_id)
        current_is_online = rider_doc.is_online or 0

        return {
            "type": "success",
            "message": "State toggled successfully",
            "rider_id": rider_id,
            "is_active": is_active,
            "is_attended": current_is_online,
            "toggle_count_today": toggle_count_today,
            "last_toggle_at": str(toggled_at_str),
            "toggled_at": str(toggled_at_str),
            "toggle_state": toggle_state
        }

    except Exception as e:
        error_msg = f"Error toggling state for rider {rider_id}: {str(e)}"
        frappe.logger().error(error_msg)
        frappe.log_error(
            title="Toggle Rider State Failed",
            message=error_msg
        )
        return {
            "type": "error",
            "message": "Failed to toggle rider state",
            "error_details": str(e) if frappe.conf.developer_mode else "Contact support"
        }


@frappe.whitelist()
def get_rider_toggle_summary(rider_id):
    """
    Get today's toggle summary for a rider

    API Path: GET /api/method/sindhiapp.rider.qr_attendance_api.get_rider_toggle_summary?rider_id=RIDER-26-04-15-0001

    Response (Success):
    {
        "type": "success",
        "rider_id": "RIDER-26-04-15-0001",
        "toggle_date": "2026-04-15",
        "toggle_count": 5,
        "current_state": "ON",
        "is_active": 1,
        "last_toggle_at": "2026-04-15 14:32:45",
        "toggle_history": [
            {
                "toggle_state": "ON",
                "toggled_at": "2026-04-15 08:10:25",
                "timestamp": "08:10:25"
            },
            {
                "toggle_state": "OFF",
                "toggled_at": "2026-04-15 08:15:30",
                "timestamp": "08:15:30"
            }
        ]
    }
    """
    try:
        # Validate rider exists
        if not frappe.db.exists("Rider", rider_id):
            return {
                "type": "error",
                "message": "Rider not found"
            }

        # Get rider info
        rider_doc = frappe.get_doc("Rider", rider_id)
        today = getdate()

        # Get today's toggle history
        toggle_records = frappe.db.get_list(
            "Rider Toggle History",
            filters={
                "rider_id": rider_id,
                "toggle_date": today
            },
            fields=["toggle_state", "toggled_at"],
            order_by="toggled_at asc"
        )

        # Format history with just timestamp
        toggle_history = []
        for record in toggle_records:
            toggled_at_str = str(record['toggled_at'])
            # Extract time portion (HH:MM:SS)
            time_portion = toggled_at_str.split(" ")[1] if " " in toggled_at_str else toggled_at_str

            toggle_history.append({
                "toggle_state": record['toggle_state'],
                "toggled_at": toggled_at_str,
                "timestamp": time_portion
            })

        # Determine current state
        current_state = "ON" if rider_doc.is_active == 1 else "OFF"

        return {
            "type": "success",
            "rider_id": rider_id,
            "toggle_date": str(today),
            "toggle_count": len(toggle_records),
            "current_state": current_state,
            "is_active": rider_doc.is_active or 0,
            "last_toggle_at": str(rider_doc.last_toggle_at) if rider_doc.last_toggle_at else "",
            "toggle_history": toggle_history
        }

    except Exception as e:
        frappe.log_error(
            title="Get Toggle Summary Failed",
            message=f"Error getting toggle summary for rider {rider_id}: {str(e)}"
        )
        return {
            "type": "error",
            "message": "Failed to retrieve toggle summary"
        }

@frappe.whitelist()
def get_all_riders_attendance(attendance_date):
    try:
        attendance_date_str = str(attendance_date)[:10]

        riders = frappe.db.get_list(
            "Rider",
            fields=["name", "first_name", "last_name", "is_online", "is_active", "last_online_at", "last_toggle_at"]
        )

        # Build attendance lookup from Rider Daily Attendance
        attendance_records = frappe.db.get_list(
            "Rider Daily Attendance",
            filters={"attendance_date": attendance_date_str},
            fields=["rider_id", "qr_verified_at"],
            limit_page_length=None
        )
        attended_map = {
            r["rider_id"]: str(r["qr_verified_at"]) if r["qr_verified_at"] else ""
            for r in attendance_records
        }

        riders_data = []
        for rider in riders:
            toggle_count = frappe.db.count(
                "Rider Toggle History",
                filters={
                    "rider_id": rider['name'],
                    "toggle_date": attendance_date_str
                }
            )

            rider_name = f"{rider.get('first_name', '')} {rider.get('last_name', '')}".strip()

            riders_data.append({
                "rider_id": rider['name'],
                "rider_name": rider_name,
                "is_online": rider.get('is_online') or 0,
                "is_attended": 1 if rider['name'] in attended_map else 0,
                "is_active": rider.get('is_active') or 0,
                "qr_verified_at": attended_map.get(rider['name'], ""),
                "last_online_at": str(rider.get('last_online_at')) if rider.get('last_online_at') else "",
                "last_toggle_at": str(rider.get('last_toggle_at')) if rider.get('last_toggle_at') else "",
                "toggle_count": toggle_count
            })

        return {
            "type": "success",
            "riders": riders_data
        }

    except Exception as e:
        frappe.log_error(
            title="Get All Riders Attendance Failed",
            message=f"Error getting attendance: {str(e)}"
        )
        return {
            "type": "error",
            "message": "Failed to retrieve attendance data"
        }


@frappe.whitelist()
def get_rider_attendance_timeline(rider_id, attendance_date):
    try:
        if not frappe.db.exists("Rider", rider_id):
            return {
                "type": "error",
                "message": "Rider not found"
            }

        rider_doc = frappe.get_doc("Rider", rider_id)
        rider_name = f"{rider_doc.first_name or ''} {rider_doc.last_name or ''}".strip()

        toggle_count = frappe.db.count(
            "Rider Toggle History",
            filters={
                "rider_id": rider_id,
                "toggle_date": attendance_date
            }
        )

        toggle_records = frappe.db.get_list(
            "Rider Toggle History",
            filters={
                "rider_id": rider_id,
                "toggle_date": attendance_date
            },
            fields=["toggled_at", "toggle_state"],
            order_by="toggled_at asc"
        )

        timeline = []

        # Use Rider Daily Attendance for accurate QR scan time on this date
        attendance_date_str = str(attendance_date)[:10]
        daily_attendance = frappe.db.get_value(
            "Rider Daily Attendance",
            {"rider_id": rider_id, "attendance_date": attendance_date_str},
            "qr_verified_at"
        )
        if daily_attendance:
            qr_time_str = str(daily_attendance)
            qr_time_only = qr_time_str.split(" ")[1] if " " in qr_time_str else qr_time_str
            timeline.append({
                "type": "qr",
                "timestamp": qr_time_only[:8],
                "description": "QR Scanned - Marked Online"
            })

        for record in toggle_records:
            toggled_at_str = str(record['toggled_at'])
            time_portion = toggled_at_str.split(" ")[1] if " " in toggled_at_str else toggled_at_str
            toggle_desc = f"Toggled {record['toggle_state']}"

            timeline.append({
                "type": "toggle",
                "timestamp": time_portion[:8],
                "description": toggle_desc
            })

        timeline.sort(key=lambda x: x['timestamp'])

        return {
            "type": "success",
            "rider_id": rider_id,
            "rider_name": rider_name,
            "is_online": rider_doc.is_online or 0,
            "is_attended": 1 if daily_attendance else 0,
            "is_active": rider_doc.is_active or 0,
            "qr_verified_at": str(daily_attendance) if daily_attendance else "",
            "last_online_at": str(rider_doc.last_online_at) if rider_doc.last_online_at else "",
            "last_toggle_at": str(rider_doc.last_toggle_at) if rider_doc.last_toggle_at else "",
            "toggle_count": toggle_count,
            "timeline": timeline
        }

    except Exception as e:
        frappe.log_error(
            title="Get Rider Attendance Timeline Failed",
            message=f"Error getting timeline for rider {rider_id}: {str(e)}"
        )
        return {
            "type": "error",
            "message": "Failed to retrieve attendance timeline"
        }


@frappe.whitelist()
def get_qr_attendance_report(attendance_date):
    """
    Get QR attendance report for a specific date - all riders with attendance data

    API Path: GET /api/method/sindhiapp.rider.qr_attendance_api.get_qr_attendance_report?attendance_date=2026-04-16

    FIXED: Checks if rider's qr_verified_at date matches the selected date
    (qr_verified_at stores the LAST time rider scanned any QR code)
    """
    try:
        # Convert attendance_date to string if needed
        attendance_date_str = str(attendance_date)[:10]  # Ensure format YYYY-MM-DD

        # Get all riders
        all_riders = frappe.db.get_list(
            "Rider",
            fields=["name", "first_name", "last_name", "is_online", "is_active",
                   "qr_verified_at", "last_online_at", "last_toggle_at", "toggle_on_off_count"],
            limit_page_length=None
        )

        # Build a lookup of riders who have a Rider Daily Attendance record for this date
        attendance_records = frappe.db.get_list(
            "Rider Daily Attendance",
            filters={"attendance_date": attendance_date_str},
            fields=["rider_id", "qr_verified_at"],
            limit_page_length=None
        )
        attended_map = {
            r["rider_id"]: str(r["qr_verified_at"]) if r["qr_verified_at"] else ""
            for r in attendance_records
        }

        riders_data = []

        for rider in all_riders:
            rider_name = f"{rider.get('first_name', '')} {rider.get('last_name', '')}".strip()

            # Use Rider Daily Attendance for accurate per-day history
            is_attended = 1 if rider["name"] in attended_map else 0
            qr_verified_at_for_date = attended_map.get(rider["name"], "")

            # Get toggle count for this date
            toggle_count = frappe.db.count(
                "Rider Toggle History",
                filters={
                    "rider_id": rider["name"],
                    "toggle_date": attendance_date_str
                }
            )

            # Get last toggle time for this date
            last_toggle_today = ""
            last_toggle_records = frappe.db.get_list(
                "Rider Toggle History",
                filters={
                    "rider_id": rider["name"],
                    "toggle_date": attendance_date_str
                },
                fields=["toggled_at"],
                order_by="toggled_at desc",
                limit=1
            )
            if last_toggle_records:
                last_toggle_today = str(last_toggle_records[0]['toggled_at'])

            riders_data.append({
                "name": rider["name"],
                "rider_name": rider_name,
                "is_attended": is_attended,  # 1 if QR scanned on THIS DATE, 0 otherwise
                "is_online": rider.get("is_online") or 0,
                "is_active": rider.get("is_active") or 0,
                "qr_verified_at": qr_verified_at_for_date,  # Time scanned on this specific date
                "last_toggle_at": last_toggle_today,  # Last toggle on this specific date
                "toggle_count": toggle_count
            })

        # Calculate statistics
        attended_count = len([r for r in riders_data if r["is_attended"] == 1])
        not_attended_count = len(riders_data) - attended_count

        return {
            "type": "success",
            "attendance_date": attendance_date_str,
            "total_riders": len(riders_data),
            "attended_count": attended_count,
            "not_attended_count": not_attended_count,
            "attendance_rate": round((attended_count / len(riders_data) * 100)) if len(riders_data) > 0 else 0,
            "riders": riders_data
        }

    except Exception as e:
        frappe.log_error(
            title="Get QR Attendance Report Failed",
            message=f"Error generating attendance report for {attendance_date}: {str(e)}"
        )
        return {
            "type": "error",
            "message": "Failed to generate attendance report",
            "error_details": str(e) if frappe.conf.developer_mode else "Contact support"
        }


@frappe.whitelist()
def get_rider_attendance_details(rider_id, attendance_date):
    """
    Get detailed attendance info for a specific rider including toggle history

    API Path: GET /api/method/sindhiapp.rider.qr_attendance_api.get_rider_attendance_details?rider_id=RIDER-260407-0001&attendance_date=2026-04-16
    """
    try:
        # Validate rider exists
        if not frappe.db.exists("Rider", rider_id):
            return {
                "type": "error",
                "message": "Rider not found"
            }

        # Get rider document
        rider_doc = frappe.get_doc("Rider", rider_id)

        # Convert attendance_date to string if needed
        attendance_date_str = str(attendance_date)[:10]

        # Check Rider Daily Attendance for accurate per-day history
        attendance_record = frappe.db.get_value(
            "Rider Daily Attendance",
            {"rider_id": rider_id, "attendance_date": attendance_date_str},
            ["is_attended", "qr_verified_at"],
            as_dict=True
        )
        is_attended = 1 if attendance_record else 0
        qr_verified_at_for_date = str(attendance_record["qr_verified_at"]) if attendance_record and attendance_record.get("qr_verified_at") else ""

        # Get toggle history for this date
        toggle_history = frappe.db.get_list(
            "Rider Toggle History",
            filters={
                "rider_id": rider_id,
                "toggle_date": attendance_date_str
            },
            fields=["toggle_state", "toggled_at"],
            order_by="toggled_at asc"
        )

        # Format toggle history with timestamps only
        formatted_toggle_history = []
        for record in toggle_history:
            toggled_at_str = str(record['toggled_at'])
            time_only = toggled_at_str.split(" ")[1] if " " in toggled_at_str else toggled_at_str
            formatted_toggle_history.append({
                "toggle_state": record['toggle_state'],
                "timestamp": time_only[:8]
            })

        # Get toggle count for the date
        toggle_count = len(toggle_history)

        # Get last toggle for this date
        last_toggle_at_for_date = ""
        if toggle_history:
            last_toggle_at_for_date = str(toggle_history[-1]['toggled_at'])

        return {
            "type": "success",
            "name": rider_doc.name,
            "first_name": rider_doc.first_name or "",
            "last_name": rider_doc.last_name or "",
            "email": rider_doc.email or "",
            "mobile_number": rider_doc.mobile_number or "",
            "is_attended": is_attended,  # 1 if scanned on this date, 0 otherwise
            "is_online": rider_doc.is_online or 0,
            "is_active": rider_doc.is_active or 0,
            "qr_verified_at": qr_verified_at_for_date,  # scan time on this specific date
            "last_online_at": str(rider_doc.last_online_at) if rider_doc.last_online_at else "",
            "last_toggle_at": last_toggle_at_for_date,  # Last toggle on THIS date
            "toggle_count": toggle_count,
            "toggle_history": formatted_toggle_history
        }

    except Exception as e:
        frappe.log_error(
            title="Get Rider Details Failed",
            message=f"Error getting details for rider {rider_id}: {str(e)}"
        )
        return {
            "type": "error",
            "message": "Failed to retrieve rider details"
        }
