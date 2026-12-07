"""
Rider App - Online Payment QR API
==================================
Enables the rider to collect online payments from customers by
showing a Razorpay-native QR code on the order summary screen.

Flow:
  1. Rider taps "Pay Online" → POST generate_order_payment_qr
  2. Backend calls POST /v1/payments/qr_codes on Razorpay
     → Razorpay returns a hosted QR image URL (image_url)
  3. App displays the Razorpay QR image + countdown timer; polls get_payment_status
  4. Customer scans QR → pays via UPI/card/netbanking
  5. Razorpay fires webhook (qr_code.credited / payment.captured)
     → session marked PAID → order updated → app polling detects PAID

Rider endpoints:
  POST /api/method/sindhiapp.rider.payment_qr_api.generate_order_payment_qr
       body: { "order_id": "ORD-...", "rider_id": "RIDER-..." }

  GET  /api/method/sindhiapp.rider.payment_qr_api.get_payment_status
       ?payment_session_id=xxx

Webhook (allow_guest=True):
  POST /api/method/sindhiapp.rider.payment_qr_api.handle_payment_webhook
"""

import hmac
import hashlib
import requests

from datetime import datetime, timedelta

import frappe
from frappe.utils import now, now_datetime, getdate

from sindhiapp.utils.api_response import api_response

# ---------------------------------------------------------------------------
# Razorpay credentials — same account used across the project (payments.py)
# ---------------------------------------------------------------------------

# test credentials, change it to prod when deploy to prod

RZP_KEY_ID      = "rzp_live_Yis9KRfBD79GMi"
# rzp_test_TlgOgUAU1KcKcm
RZP_KEY_SECRET  = "qCBc2xK3HxOljDA08q3KcTUu"
# mkNaPAfh1pFoVWQmOM5Xv5GG
WEBHOOK_SECRET  = "sindhi@app^%^&%_&)*^&&*(^hsdvsmfuydgs$^%$^&R%$bdfsfgsflfsd.*^%jhg"

# RZP_KEY_ID      = "rzp_live_Yis9KRfBD79GMi"
# RZP_KEY_SECRET  = "qCBc2xK3HxOljDA08q3KcTUu"

# Payment session window: 15 minutes
# Note: Razorpay requires expire_by to be at least 15 minutes from now.
SESSION_EXPIRY_MINUTES = 15


# ===========================================================================
# INTERNAL HELPERS
# ===========================================================================

def _expiry_datetime(minutes=SESSION_EXPIRY_MINUTES):
    """
    Return (frappe_datetime_str, unix_timestamp_int) for now + `minutes`.

    frappe_datetime_str is used to store in the DocType.
    unix_timestamp_int is required by Razorpay's close_by parameter.
    """
    expiry_dt = now_datetime() + timedelta(minutes=minutes)
    frappe_str = expiry_dt.strftime("%Y-%m-%d %H:%M:%S.%f")
    unix_ts    = int(expiry_dt.timestamp())
    return frappe_str, unix_ts


def _create_razorpay_qr_code(order_id, rider_id, amount_inr, expiry_unix_ts):
    """
    Create a Razorpay native QR code via REST API.

    POST https://api.razorpay.com/v1/payments/qr_codes

    Returns the full response dict which contains:
        id        → qr_code_id  (stored in payment_link_id column)
        image_url → hosted QR PNG served by Razorpay (returned to app)
    """
    payload = {
        "type"           : "upi_qr",
        "name"           : f"Order {order_id}",
        "usage"          : "single_use",
        "fixed_amount"   : True,
        "payment_amount" : int(round(amount_inr * 100)),  # paise
        "description"    : f"Payment for Order {order_id}",
        "close_by"       : expiry_unix_ts,
        "notes"          : {
            "order_id" : order_id,
            "rider_id" : rider_id
        }
    }
    resp = requests.post(
        "https://api.razorpay.com/v1/payments/qr_codes",
        json=payload,
        auth=(RZP_KEY_ID, RZP_KEY_SECRET),
        timeout=15
    )
    resp.raise_for_status()   # raises HTTPError on 4xx/5xx
    return resp.json()


# ===========================================================================
# 1. GENERATE ORDER PAYMENT QR
# ===========================================================================

@frappe.whitelist(allow_guest=False)
def generate_order_payment_qr(order_id, rider_id):
    """
    Rider API: Called when rider taps "Pay Online".

    POST /api/method/sindhiapp.rider.payment_qr_api.generate_order_payment_qr
    Body (JSON): { "order_id": "ORD-...", "rider_id": "RIDER-..." }

    Success response:
    {
        "status": true,
        "message": "Payment QR generated",
        "data": {
            "payment_session_id": "<hash>",
            "amount": 235,
            "qr_image_url": "/files/payment_qr_ORD-xxx_<hash>.png",
            "expires_at": "2026-06-02 10:10:00.000000",
            "status": "OPEN"
        }
    }
    """
    try:
        # ── 1. Basic validation ────────────────────────────────────────────
        if not order_id or not rider_id:
            return api_response(False, "order_id and rider_id are required",
                                [], "MISSING_PARAMS", 400)

        if not frappe.db.exists("Order", order_id):
            return api_response(False, "Order not found", [], "ORDER_NOT_FOUND", 404)

        if not frappe.db.exists("Rider", rider_id):
            return api_response(False, "Rider not found", [], "RIDER_NOT_FOUND", 404)

        order = frappe.get_doc("Order", order_id)

        # ── 2. Verify rider is assigned to this order ──────────────────────
        if order.assigned_rider != rider_id:
            return api_response(False, "This order is not assigned to you",
                                [], "UNAUTHORIZED_RIDER", 403)

        # ── 3. Prevent double-payment: if already PAID, block ─────────────
        if order.payment_status in ("Paid", "Paid Online"):
            return api_response(False, "This order is already paid",
                                [], "ALREADY_PAID", 400)

        # total_amount_payable is already NET of any wallet deduction — do NOT
        # subtract the wallet again (that double-counts it and generates a QR
        # for a wrongly-reduced amount).
        amount = max(0.0, float(order.total_amount_payable or 0))
        if amount <= 0:
            return api_response(False, "Order amount must be greater than zero",
                                [], "INVALID_AMOUNT", 400)

        # ── 4. Return existing OPEN unexpired session (idempotent) ─────────
        # If the stored amount doesn't match the computed amount_due (e.g. stale
        # session created before wallet-deduction fix), close it so a fresh QR
        # is generated for the correct amount.
        existing = frappe.db.get_all(
            "Order Payment Session",
            filters={
                "order_id" : order_id,
                "status"   : "OPEN",
                "expires_at": [">", now()]
            },
            fields=["name", "amount", "qr_image_url", "expires_at", "status"],
            order_by="creation desc",
            limit=1
        )
        if existing:
            s = existing[0]
            if abs(float(s["amount"]) - amount) < 0.01:
                # Correct amount — return as-is
                return api_response(True, "Active payment session already exists", {
                    "payment_session_id" : s["name"],
                    "amount"             : amount,
                    "qr_image_url"       : s["qr_image_url"],
                    "expires_at"         : str(s["expires_at"]),
                    "status"             : s["status"]
                })
            else:
                # Stale amount (pre-fix session) — cancel it and fall through
                # to create a new session with the correct wallet-deducted amount
                frappe.db.set_value("Order Payment Session", s["name"], "status", "CANCELLED")
                frappe.db.commit()

        # ── 5. Calculate expiry ────────────────────────────────────────────
        expires_at_str, expiry_unix_ts = _expiry_datetime(SESSION_EXPIRY_MINUTES)

        # ── 6. Create Razorpay QR Code (POST /v1/payments/qr_codes) ───────
        try:
            qr_code = _create_razorpay_qr_code(order_id, rider_id, amount, expiry_unix_ts)
        except Exception as rzp_err:
            rzp_msg = str(rzp_err)
            frappe.log_error(
                title="Payment QR – Razorpay QR Code Creation Failed",
                message=f"order_id={order_id}\n{rzp_msg}"
            )
            return api_response(False, f"Razorpay error: {rzp_msg}",
                                [], "RAZORPAY_ERROR", 502)

        qr_code_id  = qr_code.get("id", "")
        qr_image_url = qr_code.get("image_url", "")   # hosted PNG from Razorpay

        if not qr_image_url:
            return api_response(False, "Razorpay did not return a QR image URL",
                                [], "RAZORPAY_NO_URL", 502)

        # ── 7. Insert Order Payment Session ───────────────────────────────
        # payment_link_id column stores the Razorpay QR Code ID (qr_xxx)
        # qr_payload stores the image_url for reference
        session_doc = frappe.get_doc({
            "doctype"          : "Order Payment Session",
            "order_id"         : order_id,
            "rider_id"         : rider_id,
            "amount"           : amount,
            "payment_link_id"  : qr_code_id,
            "qr_payload"       : qr_image_url,
            "qr_image_url"     : qr_image_url,
            "status"           : "OPEN",
            "expires_at"       : expires_at_str,
            "created_at"       : now()
        }).insert(ignore_permissions=True)

        frappe.db.commit()

        return api_response(True, "Payment QR generated", {
            "payment_session_id" : session_doc.name,
            "amount"             : amount,
            "qr_image_url"       : qr_image_url,
            "expires_at"         : expires_at_str,
            "status"             : "OPEN"
        })

    except Exception as e:
        try:
            frappe.log_error(
                title="Payment QR – generate_order_payment_qr Error",
                message=f"order_id={order_id}, rider_id={rider_id}\n{str(e)}"
            )
        except Exception:
            pass
        return api_response(False, "Server error while generating payment QR",
                            [], "SERVER_ERROR", 500)


# ===========================================================================
# 2. GET PAYMENT STATUS  (polled by app every 3–5 seconds)
# ===========================================================================

@frappe.whitelist(allow_guest=False)
def get_payment_status(payment_session_id):
    """
    GET /api/method/sindhiapp.rider.payment_qr_api.get_payment_status
        ?payment_session_id=<hash>

    Response (any state):
    {
        "status": true,
        "data": {
            "payment_session_id": "<hash>",
            "status": "OPEN" | "PAID" | "EXPIRED" | "CANCELLED",
            "paid_at": "" | "2026-06-02 10:05:33.000000",
            "razorpay_payment_id": "" | "pay_xxx"
        }
    }
    """
    try:
        if not payment_session_id:
            return api_response(False, "payment_session_id is required",
                                [], "MISSING_PARAMS", 400)

        session = frappe.db.get_value(
            "Order Payment Session",
            payment_session_id,
            ["name", "status", "expires_at", "paid_at", "razorpay_payment_id"],
            as_dict=True
        )

        if not session:
            return api_response(False, "Payment session not found",
                                [], "SESSION_NOT_FOUND", 404)

        # Auto-expire if OPEN and window has passed (guard for missed scheduler)
        if session["status"] == "OPEN":
            expires_str = str(session["expires_at"])
            try:
                expires_dt = datetime.strptime(expires_str, "%Y-%m-%d %H:%M:%S.%f")
            except ValueError:
                expires_dt = datetime.strptime(expires_str, "%Y-%m-%d %H:%M:%S")

            if datetime.now() > expires_dt:
                frappe.db.set_value(
                    "Order Payment Session", payment_session_id, "status", "EXPIRED",
                    update_modified=False
                )
                frappe.db.commit()
                session["status"] = "EXPIRED"

        # ── Live Razorpay poll (webhook fallback) ──────────────────────────
        # If still OPEN, query Razorpay directly in case the webhook was missed.
        # GET /v1/payments/qr_codes/{qr_code_id}/payments
        if session["status"] == "OPEN":
            session = _sync_from_razorpay(payment_session_id, session)

        return api_response(True, "Payment status fetched", {
            "payment_session_id"  : session["name"],
            "status"              : session["status"],
            "paid_at"             : str(session["paid_at"]) if session["paid_at"] else "",
            "razorpay_payment_id" : session["razorpay_payment_id"] or ""
        })

    except Exception as e:
        try:
            frappe.log_error(
                title="Payment QR – get_payment_status Error",
                message=f"payment_session_id={payment_session_id}\n{str(e)}"
            )
        except Exception:
            pass
        return api_response(False, "Server error fetching payment status",
                            [], "SERVER_ERROR", 500)


# ===========================================================================
# 3. RAZORPAY WEBHOOK  (payment_link.paid  |  payment.captured)
# ===========================================================================

@frappe.whitelist(allow_guest=True)
def handle_payment_webhook(**kwargs):
    """
    Razorpay Webhook Endpoint

    POST /api/method/sindhiapp.rider.payment_qr_api.handle_payment_webhook

    Configure this URL in your Razorpay dashboard under:
        Settings → Webhooks → Add new webhook

    Active events:
        • qr_code.credited
        • payment.captured

    Signature verification uses HMAC-SHA256 with WEBHOOK_SECRET
    (same secret already defined in payments.py).
    """
    try:
        # ── 1. Read raw body (must happen before Frappe parses kwargs) ─────
        raw_body = frappe.request.get_data(as_text=True)
        if not raw_body:
            frappe.local.response["http_status_code"] = 400
            return {"status": "error", "message": "Empty request body"}

        # ── 2. Verify HMAC-SHA256 signature ───────────────────────────────
        rzp_signature = frappe.get_request_header("X-Razorpay-Signature") or ""
        if not rzp_signature:
            frappe.local.response["http_status_code"] = 401
            return {"status": "error", "message": "Missing Razorpay signature header"}

        expected_sig = hmac.new(
            WEBHOOK_SECRET.encode("utf-8"),
            raw_body.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(expected_sig, rzp_signature):
            frappe.log_error(
                title="Payment Webhook – Invalid Signature",
                message=f"expected={expected_sig}, received={rzp_signature}"
            )
            frappe.local.response["http_status_code"] = 401
            return {"status": "error", "message": "Invalid webhook signature"}

        # ── 3. Parse payload ───────────────────────────────────────────────
        import json
        try:
            payload = json.loads(raw_body)
        except Exception:
            frappe.local.response["http_status_code"] = 400
            return {"status": "error", "message": "Malformed JSON body"}

        event = payload.get("event", "")

        frappe.logger("payment_qr").info(
            f"Payment webhook received: event={event}"
        )

        # ── 4a. Handle qr_code.credited ───────────────────────────────────
        if event == "qr_code.credited":
            _handle_qr_code_credited(payload)
            return {"status": "ok"}

        # ── 4b. Handle payment.captured ───────────────────────────────────
        if event == "payment.captured":
            _handle_payment_captured(payload)
            return {"status": "ok"}

        # Other events — acknowledge and ignore
        return {"status": "ok", "note": f"event '{event}' not handled"}

    except Exception as e:
        try:
            frappe.log_error(
                title="Payment Webhook – Unhandled Error",
                message=str(e)
            )
        except Exception:
            pass
        frappe.local.response["http_status_code"] = 500
        return {"status": "error", "message": "Internal server error"}


# ---------------------------------------------------------------------------
# Webhook sub-handlers
# ---------------------------------------------------------------------------

def _handle_qr_code_credited(payload):
    """
    Process `qr_code.credited` event.

    Razorpay payload paths:
        payload.qr_code.entity.id   → qr_code_id (our payment_link_id)
        payload.payment.entity.id   → razorpay_payment_id
    """
    try:
        qr_entity      = payload.get("payload", {}).get("qr_code", {}).get("entity", {})
        payment_entity = payload.get("payload", {}).get("payment", {}).get("entity", {})

        qr_code_id          = qr_entity.get("id", "")
        razorpay_payment_id = payment_entity.get("id", "")

        if not qr_code_id:
            frappe.log_error(
                title="Webhook qr_code.credited – Missing qr_code_id",
                message=str(payload)
            )
            return

        _mark_session_paid(
            lookup_field="payment_link_id",
            lookup_value=qr_code_id,
            razorpay_payment_id=razorpay_payment_id
        )

    except Exception as e:
        frappe.log_error(
            title="Webhook qr_code.credited – Error",
            message=str(e)
        )


def _handle_payment_captured(payload):
    """
    Process `payment.captured` event.

    Razorpay payload path:
        payload.payment.entity.id         → razorpay_payment_id
        payload.payment.entity.notes.order_id → our internal order_id
    """
    try:
        payment_entity = payload.get("payload", {}).get("payment", {}).get("entity", {})

        razorpay_payment_id = payment_entity.get("id", "")
        notes               = payment_entity.get("notes", {})
        order_id            = notes.get("order_id", "")

        if not order_id:
            # Possibly not a rider-app payment — ignore silently
            return

        _mark_session_paid(
            lookup_field="order_id",
            lookup_value=order_id,
            razorpay_payment_id=razorpay_payment_id
        )

    except Exception as e:
        frappe.log_error(
            title="Webhook payment.captured – Error",
            message=str(e)
        )


def _sync_from_razorpay(payment_session_id, session):
    """
    Webhook fallback: query Razorpay directly for payments on this QR code.

    Called from get_payment_status when the DB still shows OPEN.
    If Razorpay returns a captured payment, marks the session PAID in DB
    and returns the updated session dict so the caller gets the live status.

    GET https://api.razorpay.com/v1/payments/qr_codes/{qr_code_id}/payments
    """
    try:
        qr_code_id = frappe.db.get_value(
            "Order Payment Session", payment_session_id, "payment_link_id"
        )
        if not qr_code_id:
            return session

        resp = requests.get(
            f"https://api.razorpay.com/v1/payments/qr_codes/{qr_code_id}/payments",
            auth=(RZP_KEY_ID, RZP_KEY_SECRET),
            timeout=10
        )
        if resp.status_code != 200:
            return session

        data  = resp.json()
        items = data.get("items", [])

        for payment in items:
            if payment.get("status") in ("captured", "authorized"):
                rzp_payment_id = payment.get("id", "")
                _mark_session_paid(
                    lookup_field="name",
                    lookup_value=payment_session_id,
                    razorpay_payment_id=rzp_payment_id
                )
                # Refresh the session dict so the response reflects PAID
                session["status"]              = "PAID"
                session["paid_at"]             = now_datetime()
                session["razorpay_payment_id"] = rzp_payment_id
                return session

    except Exception as e:
        frappe.log_error(
            title="Payment QR – _sync_from_razorpay Error",
            message=f"payment_session_id={payment_session_id}\n{str(e)}"
        )

    return session


def _mark_session_paid(lookup_field, lookup_value, razorpay_payment_id):
    """
    Find the OPEN Order Payment Session by `lookup_field = lookup_value`,
    mark it PAID, update the Order's payment_status and payment_mode.

    lookup_field: "payment_link_id" or "order_id"
    """
    sessions = frappe.db.get_all(
        "Order Payment Session",
        filters={
            lookup_field : lookup_value,
            "status"     : "OPEN"
        },
        fields=["name", "order_id", "amount"],
        limit=1
    )

    if not sessions:
        frappe.logger("payment_qr").warning(
            f"_mark_session_paid: No OPEN session for {lookup_field}={lookup_value}"
        )
        return

    session     = sessions[0]
    session_name = session["name"]
    order_id     = session["order_id"]
    paid_at_str  = now()

    # ── Mark session PAID ────────────────────────────────────────────────
    frappe.db.sql("""
        UPDATE `tabOrder Payment Session`
        SET status               = 'PAID',
            paid_at              = %s,
            razorpay_payment_id  = %s,
            modified             = %s,
            modified_by          = %s
        WHERE name = %s
    """, (paid_at_str, razorpay_payment_id or "", paid_at_str,
          frappe.session.user or "Administrator", session_name))

    # ── Update Order payment fields ──────────────────────────────────────
    if frappe.db.exists("Order", order_id):
        frappe.db.sql("""
            UPDATE `tabOrder`
            SET payment_status      = 'Paid Online',
                payment_mode        = 'Razorpay',
                payment_received    = 1,
                rzp_payment_id      = %s,
                modified            = %s,
                modified_by         = %s
            WHERE name = %s
        """, (razorpay_payment_id or "", paid_at_str,
              frappe.session.user or "Administrator", order_id))

    frappe.db.commit()

    frappe.logger("payment_qr").info(
        f"Session {session_name} marked PAID | order={order_id} "
        f"| rzp_payment_id={razorpay_payment_id}"
    )


# ===========================================================================
# 4. SCHEDULER JOB  — expire OPEN sessions past their window
# ===========================================================================

def expire_payment_sessions():
    """
    Scheduler cron (every minute): expire OPEN sessions whose 10-minute
    window has elapsed without payment.

    Registered in hooks.py under scheduler_events → cron → "* * * * *".
    """
    try:
        current_time = now()
        frappe.db.sql("""
            UPDATE `tabOrder Payment Session`
            SET  status      = 'EXPIRED',
                 modified    = %s,
                 modified_by = %s
            WHERE status    = 'OPEN'
              AND expires_at < %s
        """, (current_time, "Administrator", current_time))
        frappe.db.commit()
    except Exception as e:
        try:
            frappe.log_error(
                title="Payment QR – expire_payment_sessions Error",
                message=str(e)
            )
        except Exception:
            pass
