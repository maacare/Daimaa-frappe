import frappe
from frappe.model.document import Document


class RazorpayCartSnapshot(Document):
    """
    Cart items and amounts frozen when a Razorpay order is created, so the Order built
    after payment matches what the customer paid for even if a product is flagged
    out of stock in between.
    """
    pass
