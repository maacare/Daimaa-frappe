import frappe
from sindhiapp.utils.api_response import api_response


@frappe.whitelist(allow_guest=True)
def get_store_address(pincode=""):
    """Return the store address for self-pickup based on pincode."""
    try:
        filters = {"enable": 1}
        if pincode:
            filters["pincode"] = str(pincode)

        store = frappe.get_list(
            "Store Location",
            filters=filters,
            fields=["store_name", "store_phone", "store_address", "pincode"],
            order_by="modified desc",
            limit_page_length=1,
        )

        if store:
            return api_response(success=True, message="Success", data=store[0])

        # No store found for this pincode
        return api_response(success=False, message="No store found for this pincode", data={})

    except Exception as e:
        frappe.log_error(f"get_store_address error: {e}")
        return api_response(success=False, message="Could not fetch store address", status_code=500)
