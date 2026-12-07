import frappe
from sindhiapp.utils.api_response import API_STATUS_CODES

@frappe.whitelist(allow_guest=False)
def validate_request():
    try:
        auth_header = frappe.request.headers.get("Authorization")
        if not auth_header:
            return {**API_STATUS_CODES["MISSING"]}            
        try:
            auth_type, credentials = auth_header.split(" ")
            if auth_type.lower() != "token":
                return {**API_STATUS_CODES["INVALID_CREDENTIALS"]}
            api_key, api_secret = credentials.split(":")
        except ValueError:
            return {**API_STATUS_CODES["INVALID_TOKEN"]}            
        user = frappe.db.get_value("User", {"api_key": api_key}, "name")
        if not user:
            return {**API_STATUS_CODES["INVALID_CREDENTIALS"]}
        try:
            stored_secret = frappe.utils.password.get_decrypted_password("User", user, "api_secret")
        except frappe.exceptions.DoesNotExistError:
            return {**API_STATUS_CODES["INVALID_CREDENTIALS"]}            
        if not api_secret:
            return {**API_STATUS_CODES["INVALID_CREDENTIALS"]}            
        if stored_secret != api_secret:
            return {**API_STATUS_CODES["INVALID_CREDENTIALS"]}

        return {**API_STATUS_CODES["SUCCESS"]}

    except frappe.AuthenticationError:
        return {**API_STATUS_CODES["INVALID_CREDENTIALS"]}        

    except Exception as e:
        frappe.log_error(f"Unexpected error in search_product: {str(e)}", "API Error")
        return {"status": False, "message": str(e), "status_code": 500}
