from . import onboarding_api, rider_api, incentive_api

# Import qr_attendance_api with error handling
try:
    from . import qr_attendance_api
except ImportError as e:
    import frappe
    frappe.logger().warning(f"Failed to load qr_attendance_api: {str(e)}")

