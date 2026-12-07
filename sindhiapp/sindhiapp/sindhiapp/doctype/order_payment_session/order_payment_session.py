# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class OrderPaymentSession(Document):
    """
    Order Payment Session

    Tracks a single Razorpay payment session created when a rider
    taps "Pay Online" on the delivery summary screen.

    Lifecycle:
        OPEN   → session created, QR shown to customer
        PAID   → Razorpay webhook confirmed payment captured
        EXPIRED → 10-minute window elapsed without payment
        CANCELLED → manually or programmatically cancelled
    """
    pass
