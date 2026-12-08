"""
API endpoints for Rider Help Options.
Used by the rider mobile app to fetch the help reasons list.
Admin can manage these options via the 'Rider Help Option' DocType.
"""

import frappe


@frappe.whitelist(allow_guest=False)
def get_help_options():
    """
    Returns the list of active help options for the rider app.

    Response:
        {
            "status": true,
            "data": [
                {"name": "Customer requested cancellation", "title": "Customer requested cancellation"},
                ...
            ]
        }
    """
    try:
        options = frappe.get_all(
            "Rider Help Option",
            filters={"is_active": 1},
            fields=["name", "title"],
            order_by="creation asc"
        )
        return {"status": True, "data": options}
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "get_help_options Error")
        return {"status": False, "message": str(e)}
