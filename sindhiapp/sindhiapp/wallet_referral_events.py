"""
Wallet & Referral doc event handlers for the Order doctype.

Hooks into Order lifecycle:
- on_update: wallet debit on order placement, referral tracking on delivery
"""
import frappe
from frappe.utils import flt
from sindhiapp.services.wallet_service import debit_wallet, credit_wallet, get_wallet_balance
from sindhiapp.services.referral_service import on_first_order_placed, on_order_delivered


def handle_order_wallet_referral(doc, method):
	"""
	Main handler called on Order after_insert and on_update.
	Routes to the appropriate sub-handler based on workflow_state.
	"""
	try:
		state = doc.workflow_state

		if state == "Order Placed":
			_handle_wallet_debit_on_order(doc)
			_handle_referral_first_order(doc)

		elif state == "Delivered":
			_handle_referral_on_delivery(doc)

		elif state == "Cancelled":
			# App-side cancellation (cancelled_order API). The API handles the
			# Razorpay refund itself, so only the wallet is refunded here.
			_handle_wallet_refund_on_cancel(doc)

		elif state == "Order Cancelled":
			# Admin-side / rider-side cancellation: refund wallet AND Razorpay.
			_handle_wallet_refund_on_cancel(doc)
			_handle_razorpay_refund_on_cancel(doc)

	except Exception as e:
		frappe.log_error(
			f"Wallet/Referral handler error for Order {doc.name}: {str(e)}",
			"Wallet Referral Doc Event Error"
		)


def _handle_wallet_debit_on_order(doc):
	"""
	Debit wallet when order is placed with wallet usage.

	wallet_amount sent by app is trusted but capped at:
	  - customer's actual wallet balance
	  - order total (can't deduct more than the order)
	"""
	wallet_amount = flt(getattr(doc, "wallet_amount", 0))
	if wallet_amount <= 0:
		return

	customer_id = doc.customer_id
	if not customer_id:
		return

	# Cap wallet_amount: cannot exceed balance and cannot exceed order total
	wallet_balance = get_wallet_balance(customer_id)
	order_total = flt(doc.total_amount_payable, 2) + flt(wallet_amount, 2)  # restore original total
	wallet_amount = flt(min(wallet_amount, wallet_balance, order_total), 2)

	if wallet_amount <= 0:
		return

	try:
		debit_wallet(
			customer_id=customer_id,
			amount=wallet_amount,
			source="Order",
			reference_type="Order",
			reference_id=doc.name,
			description=f"Wallet debit for order {doc.name}",
			meta={"order_id": doc.name, "order_total": str(doc.total_amount_payable)}
		)
		# Persist the actual deducted amount on the order row (no hook re-trigger)
		frappe.db.set_value("Order", doc.name, "wallet_deducted", wallet_amount, update_modified=False)
		frappe.logger("wallet").info(
			f"Order {doc.name}: debited {wallet_amount} from wallet of {customer_id}"
		)
	except Exception as e:
		frappe.log_error(
			f"Wallet debit failed for Order {doc.name}: {str(e)}",
			"Wallet Debit Error"
		)


def _handle_referral_first_order(doc):
	"""Check if this is the referee's first order and update referral."""
	try:
		on_first_order_placed(doc)
	except Exception as e:
		frappe.log_error(
			f"Referral first order tracking failed for Order {doc.name}: {str(e)}",
			"Referral Tracking Error"
		)


def _handle_referral_on_delivery(doc):
	"""On delivery, credit referrer wallet if applicable."""
	try:
		on_order_delivered(doc)
	except Exception as e:
		frappe.log_error(
			f"Referral delivery reward failed for Order {doc.name}: {str(e)}",
			"Referral Reward Error"
		)


def _handle_wallet_refund_on_cancel(doc):
	"""
	On order cancellation, find the wallet Debit transaction for this order
	and credit the same amount back to the customer's wallet.

	Uses credit_wallet with source="Order" and a unique reference_id
	(Cancellation-<order_id>) to prevent duplicate refunds via idempotency.
	"""
	customer_id = doc.customer_id
	if not customer_id:
		return 0

	# Find the original debit transaction for this order
	debit_txn = frappe.db.get_value(
		"Wallet Transaction",
		{
			"customer": customer_id,
			"transaction_type": "Debit",
			"reference_type": "Order",
			"reference_id": doc.name,
			"status": "Success"
		},
		["name", "amount"],
		as_dict=True
	)

	if not debit_txn or flt(debit_txn.amount) <= 0:
		return 0

	refund_amount = flt(debit_txn.amount, 2)

	try:
		credit_wallet(
			customer_id=customer_id,
			amount=refund_amount,
			source="Order",
			reference_type="Order",
			reference_id=f"Cancellation-{doc.name}",
			description=f"Wallet refund for cancelled order {doc.name}",
			meta={"order_id": doc.name, "original_debit_txn": debit_txn.name}
		)
		frappe.logger("wallet").info(
			f"Order {doc.name}: refunded {refund_amount} to wallet of {customer_id}"
		)
		return refund_amount
	except Exception as e:
		frappe.log_error(
			f"Wallet refund failed for cancelled Order {doc.name}: {str(e)}",
			"Wallet Refund Error"
		)
		return 0


def _handle_razorpay_refund_on_cancel(doc):
	"""
	On "Order Cancelled" (admin/rider cancellation), refund the online (Razorpay)
	portion of the order. total_amount_payable is stored net of wallet, so it is
	exactly the amount charged on Razorpay.

	Guarded against duplicates: on_update fires on every save, so we skip if
	Razorpay already has a refund recorded for this payment.
	Returns a dict with the refund result, or None if not applicable.
	"""
	if doc.payment_mode != "Razorpay":
		return None

	payment_id = getattr(doc, "rzp_payment_id", None)
	if not payment_id:
		return None

	amount = flt(doc.total_amount_payable, 2)
	if amount <= 0:
		return None

	try:
		from sindhiapp.payments import refund_razorpay_payment, razorpay_payment_has_refund

		if razorpay_payment_has_refund(payment_id):
			frappe.logger("payments").info(
				f"Order {doc.name}: Razorpay refund already exists for {payment_id}, skipping"
			)
			return None

		return refund_razorpay_payment(doc, amount)
	except Exception as e:
		frappe.log_error(
			f"Razorpay refund failed for cancelled Order {doc.name}: {str(e)}",
			"Razorpay Refund Error"
		)
		return None
