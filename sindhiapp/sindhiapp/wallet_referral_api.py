import frappe
from frappe.utils import flt
from sindhiapp.utils.validate_request import validate_request
from sindhiapp.utils.api_response import api_response
from sindhiapp.utils.common_util import validate_mobile_no
from sindhiapp.services.wallet_service import (
	get_or_create_wallet,
	get_wallet_balance,
	credit_wallet,
	debit_wallet,
	get_transaction_history,
	calculate_wallet_checkout,
)
from sindhiapp.services.referral_service import get_referral_dashboard


# ─────────────────────────────────────────────
# CUSTOMER-FACING APIs (Mobile App)
# ─────────────────────────────────────────────

@frappe.whitelist()
def get_customer_wallet(customer_id=None):
	"""Get wallet balance and basic info for a customer."""
	try:
		check_header = validate_request()
		if check_header["status"] != True:
			return api_response(
				check_header["status"], check_header["message"], [],
				check_header["error_type"], status_code=check_header["status_code"]
			)

		if not customer_id:
			return api_response(False, "customer_id is required", [], "VALIDATION_ERROR", 400)

		if not frappe.db.exists("Customer", customer_id):
			return api_response(False, "Customer not found", [], "NOT_FOUND", 404)

		wallet = get_or_create_wallet(customer_id)

		return api_response(True, "Wallet fetched", data={
			"wallet_id": wallet.name,
			"balance": flt(wallet.balance, 2),
			"status": wallet.status
		})

	except Exception as e:
		frappe.log_error(f"get_customer_wallet error: {str(e)}", "Wallet API Error")
		return api_response(False, str(e), [], "SERVER_ERROR", 500)


@frappe.whitelist()
def get_customer_wallet_transactions(customer_id=None, page=1, page_size=20):
	"""Get paginated wallet transaction history for a customer."""
	try:
		check_header = validate_request()
		if check_header["status"] != True:
			return api_response(
				check_header["status"], check_header["message"], [],
				check_header["error_type"], status_code=check_header["status_code"]
			)

		if not customer_id:
			return api_response(False, "customer_id is required", [], "VALIDATION_ERROR", 400)

		# Resolve customer_id: supports mobile number, email, or direct Customer ID
		customer = None
		if validate_mobile_no(customer_id):
			customer = frappe.get_list('Customer', filters={'mobile_number': customer_id}, fields=['name'])
		elif '@' in customer_id:
			customer = frappe.get_list('Customer', filters={'email': customer_id}, fields=['name'])
		elif frappe.db.exists('Customer', customer_id):
			customer = [{'name': customer_id}]

		if not customer:
			return api_response(False, "Customer not found", [], "NOT_FOUND", 404)
		customer_id = customer[0]['name']

		result = get_transaction_history(customer_id, page=page, page_size=page_size)

		return api_response(True, "Transactions fetched", data=result)

	except Exception as e:
		frappe.log_error(f"get_customer_wallet_transactions error: {str(e)}", "Wallet API Error")
		return api_response(False, str(e), [], "SERVER_ERROR", 500)


@frappe.whitelist()
def get_customer_referral_dashboard(customer_id=None):
	"""Get referral dashboard data: total earned, pending, history."""
	try:
		check_header = validate_request()
		if check_header["status"] != True:
			return api_response(
				check_header["status"], check_header["message"], [],
				check_header["error_type"], status_code=check_header["status_code"]
			)

		if not customer_id:
			return api_response(False, "customer_id is required", [], "VALIDATION_ERROR", 400)

		if not frappe.db.exists("Customer", customer_id):
			return api_response(False, "Customer not found", [], "NOT_FOUND", 404)

		result = get_referral_dashboard(customer_id)

		return api_response(True, "Referral dashboard fetched", data=result)

	except Exception as e:
		frappe.log_error(f"get_customer_referral_dashboard error: {str(e)}", "Wallet API Error")
		return api_response(False, str(e), [], "SERVER_ERROR", 500)


@frappe.whitelist()
def get_customer_referral_earnings(customer_id=None, page=1, page_size=20):
	"""
	Get total referral earnings for a customer from wallet transactions.

	Returns:
		- total_earnings: Sum of all referral credits
		- transaction_count: Total number of referral transactions
		- transactions: Paginated list of referral transaction details
	"""
	try:
		check_header = validate_request()
		if check_header["status"] != True:
			return api_response(
				check_header["status"], check_header["message"], [],
				check_header["error_type"], status_code=check_header["status_code"]
			)

		if not customer_id:
			return api_response(False, "customer_id is required", [], "VALIDATION_ERROR", 400)

		# Resolve customer_id: supports mobile number, email, or direct Customer ID
		customer = None

		# Try direct lookup first
		if frappe.db.exists('Customer', customer_id):
			customer = [{'name': customer_id}]
		# Try mobile number
		elif validate_mobile_no(str(customer_id)):
			customer = frappe.get_list('Customer', filters={'mobile_number': customer_id}, fields=['name'])
		# Try email
		elif '@' in str(customer_id):
			customer = frappe.get_list('Customer', filters={'email': customer_id}, fields=['name'])

		if not customer:
			return api_response(False, "Customer not found", [], "NOT_FOUND", 404)
		customer_id = customer[0]['name']

		# Get total referral earnings (sum of all referral credits)
		total_earnings_result = frappe.db.sql("""
			SELECT IFNULL(SUM(amount), 0) as total
			FROM `tabWallet Transaction`
			WHERE customer = %s AND source = 'Referral' AND transaction_type = 'Credit' AND status = 'Success'
		""", customer_id, as_dict=True)
		total_earnings = flt(total_earnings_result[0].get('total', 0), 2) if total_earnings_result else 0

		# Get total count of referral transactions
		count_result = frappe.db.sql("""
			SELECT COUNT(*) as total_count
			FROM `tabWallet Transaction`
			WHERE customer = %s AND source = 'Referral' AND transaction_type = 'Credit' AND status = 'Success'
		""", customer_id, as_dict=True)
		transaction_count = count_result[0].get('total_count', 0) if count_result else 0

		# Get paginated referral transaction details
		offset = (int(page) - 1) * int(page_size)
		transactions = frappe.get_all(
			"Wallet Transaction",
			filters={
				"customer": customer_id,
				"source": "Referral",
				"transaction_type": "Credit",
				"status": "Success"
			},
			fields=[
				"name", "amount", "balance_after", "reference_type",
				"reference_id", "description", "creation"
			],
			order_by="creation desc",
			start=offset,
			page_length=int(page_size)
		)

		# Format transaction details
		formatted_transactions = []
		for txn in transactions:
			formatted_transactions.append({
				"transaction_id": txn.name,
				"amount": flt(txn.amount, 2),
				"balance_after": flt(txn.balance_after, 2),
				"reference_type": txn.reference_type,
				"reference_id": txn.reference_id,
				"description": txn.description,
				"date": txn.creation
			})

		return api_response(True, "Referral earnings fetched", data={
			"total_referral_earnings": total_earnings,
			"transaction_count": transaction_count,
			"paginated_info": {
				"page": int(page),
				"page_size": int(page_size),
				"total_transactions": transaction_count
			},
			"transactions": formatted_transactions
		})

	except Exception as e:
		frappe.log_error(f"get_customer_referral_earnings error: {str(e)}", "Referral Earnings API Error")
		return api_response(False, str(e), [], "SERVER_ERROR", 500)


@frappe.whitelist()
def get_wallet_checkout_info(customer_id=None, order_total=0):
	"""
	Called at checkout screen to show wallet deduction breakdown.

	Scenarios:
	  - Product ₹200, Wallet ₹100  → wallet_used=₹100, remaining_payable=₹100
	  - Product ₹100, Wallet ₹200  → wallet_used=₹100, remaining_payable=₹0
	"""
	try:
		check_header = validate_request()
		if check_header["status"] != True:
			return api_response(
				check_header["status"], check_header["message"], [],
				check_header["error_type"], status_code=check_header["status_code"]
			)

		if not customer_id:
			return api_response(False, "customer_id is required", [], "VALIDATION_ERROR", 400)

		if not frappe.db.exists("Customer", customer_id):
			return api_response(False, "Customer not found", [], "NOT_FOUND", 404)

		result = calculate_wallet_checkout(flt(order_total), customer_id)

		return api_response(True, "Wallet checkout info fetched", data=result)

	except Exception as e:
		frappe.log_error(f"get_wallet_checkout_info error: {str(e)}", "Wallet API Error")
		return api_response(False, str(e), [], "SERVER_ERROR", 500)


@frappe.whitelist()
def pay_with_wallet(customer_id=None, order_id=None, wallet_amount=0):
	"""
	Called after order is placed (post Razorpay success or when total=0).
	Debits wallet and creates the wallet transaction record.

	App sends: customer_id, order_id, wallet_amount
	"""
	try:
		check_header = validate_request()
		if check_header["status"] != True:
			return api_response(
				check_header["status"], check_header["message"], [],
				check_header["error_type"], status_code=check_header["status_code"]
			)

		if not customer_id:
			return api_response(False, "customer_id is required", [], "VALIDATION_ERROR", 400)

		if not order_id:
			return api_response(False, "order_id is required", [], "VALIDATION_ERROR", 400)

		wallet_amount = flt(wallet_amount, 2)
		if wallet_amount <= 0:
			return api_response(False, "wallet_amount must be greater than zero", [], "VALIDATION_ERROR", 400)

		# Resolve customer_id: supports mobile number, email, or direct Customer ID
		customer = None
		if validate_mobile_no(customer_id):
			customer = frappe.get_list('Customer', filters={'mobile_number': customer_id}, fields=['name'])
		elif '@' in customer_id:
			customer = frappe.get_list('Customer', filters={'email': customer_id}, fields=['name'])
		elif frappe.db.exists('Customer', customer_id):
			customer = [{'name': customer_id}]

		if not customer:
			return api_response(False, "Customer not found", [], "NOT_FOUND", 404)
		customer_id = customer[0]['name']

		# Already debited check — prevent double deduction
		already_debited = frappe.db.exists("Wallet Transaction", {
			"customer": customer_id,
			"transaction_type": "Debit",
			"source": "Order",
			"reference_type": "Order",
			"reference_id": order_id,
			"status": "Success"
		})

		if already_debited:
			return api_response(False, "Wallet already debited for this order", [], "ALREADY_PAID", 422)

		# Check balance
		wallet_bal = flt(get_wallet_balance(customer_id), 2)
		if wallet_amount > wallet_bal:
			return api_response(
				False,
				f"Insufficient wallet balance. Available: {wallet_bal}, Requested: {wallet_amount}",
				[], "INSUFFICIENT_BALANCE", 422
			)

		# Debit wallet + create transaction
		txn = debit_wallet(
			customer_id=customer_id,
			amount=wallet_amount,
			source="Order",
			reference_type="Order",
			reference_id=order_id,
			description=f"Wallet payment for order {order_id}",
			meta={"order_id": order_id, "customer_id": customer_id}
		)

		new_balance = flt(get_wallet_balance(customer_id), 2)

		return api_response(True, "Wallet payment successful", data={
			"order_id": order_id,
			"transaction_id": txn.name,
			"wallet_used": wallet_amount,
			"wallet_balance_after": new_balance
		})

	except Exception as e:
		frappe.log_error(f"pay_with_wallet error: {str(e)}", "Wallet API Error")
		return api_response(False, str(e), [], "SERVER_ERROR", 500)


# ─────────────────────────────────────────────
# ADMIN APIs
# ─────────────────────────────────────────────

@frappe.whitelist()
def admin_credit_wallet(customer_id=None, amount=0, description=None):
	"""
	Admin endpoint to credit a customer's wallet.
	Requires System Manager role.
	"""
	try:
		if "System Manager" not in frappe.get_roles():
			return api_response(False, "Permission denied. System Manager role required.", [], "FORBIDDEN", 403)

		if not customer_id:
			return api_response(False, "customer_id is required", [], "VALIDATION_ERROR", 400)

		if flt(amount) <= 0:
			return api_response(False, "Amount must be greater than zero", [], "VALIDATION_ERROR", 400)

		if not frappe.db.exists("Customer", customer_id):
			return api_response(False, "Customer not found", [], "NOT_FOUND", 404)

		txn = credit_wallet(
			customer_id=customer_id,
			amount=flt(amount),
			source="Admin",
			admin_user=frappe.session.user,
			description=description or f"Admin credit by {frappe.session.user}"
		)

		new_balance = get_wallet_balance(customer_id)

		return api_response(True, "Wallet credited successfully", data={
			"transaction_id": txn.name,
			"amount_credited": flt(amount, 2),
			"new_balance": flt(new_balance, 2)
		})

	except Exception as e:
		frappe.log_error(f"admin_credit_wallet error: {str(e)}", "Wallet Admin API Error")
		return api_response(False, str(e), [], "SERVER_ERROR", 500)


@frappe.whitelist()
def admin_debit_wallet(customer_id=None, amount=0, description=None):
	"""
	Admin endpoint to debit a customer's wallet.
	Requires System Manager role.
	"""
	try:
		if "System Manager" not in frappe.get_roles():
			return api_response(False, "Permission denied. System Manager role required.", [], "FORBIDDEN", 403)

		if not customer_id:
			return api_response(False, "customer_id is required", [], "VALIDATION_ERROR", 400)

		if flt(amount) <= 0:
			return api_response(False, "Amount must be greater than zero", [], "VALIDATION_ERROR", 400)

		if not frappe.db.exists("Customer", customer_id):
			return api_response(False, "Customer not found", [], "NOT_FOUND", 404)

		txn = debit_wallet(
			customer_id=customer_id,
			amount=flt(amount),
			source="Admin",
			description=description or f"Admin debit by {frappe.session.user}",
			meta={"admin_user": frappe.session.user}
		)

		new_balance = get_wallet_balance(customer_id)

		return api_response(True, "Wallet debited successfully", data={
			"transaction_id": txn.name,
			"amount_debited": flt(amount, 2),
			"new_balance": flt(new_balance, 2)
		})

	except Exception as e:
		frappe.log_error(f"admin_debit_wallet error: {str(e)}", "Wallet Admin API Error")
		return api_response(False, str(e), [], "SERVER_ERROR", 500)


@frappe.whitelist()
def admin_block_wallet(customer_id=None):
	"""Block a customer's wallet. Requires System Manager role."""
	try:
		if "System Manager" not in frappe.get_roles():
			return api_response(False, "Permission denied.", [], "FORBIDDEN", 403)

		if not customer_id:
			return api_response(False, "customer_id is required", [], "VALIDATION_ERROR", 400)

		wallet_name = frappe.db.get_value("Wallet", {"customer": customer_id}, "name")
		if not wallet_name:
			return api_response(False, "Wallet not found", [], "NOT_FOUND", 404)

		frappe.db.set_value("Wallet", wallet_name, "status", "Blocked", update_modified=True)
		frappe.db.commit()

		return api_response(True, "Wallet blocked successfully", data={"wallet_id": wallet_name, "status": "Blocked"})

	except Exception as e:
		frappe.log_error(f"admin_block_wallet error: {str(e)}", "Wallet Admin API Error")
		return api_response(False, str(e), [], "SERVER_ERROR", 500)


@frappe.whitelist()
def admin_unblock_wallet(customer_id=None):
	"""Unblock a customer's wallet. Requires System Manager role."""
	try:
		if "System Manager" not in frappe.get_roles():
			return api_response(False, "Permission denied.", [], "FORBIDDEN", 403)

		if not customer_id:
			return api_response(False, "customer_id is required", [], "VALIDATION_ERROR", 400)

		wallet_name = frappe.db.get_value("Wallet", {"customer": customer_id}, "name")
		if not wallet_name:
			return api_response(False, "Wallet not found", [], "NOT_FOUND", 404)

		frappe.db.set_value("Wallet", wallet_name, "status", "Active", update_modified=True)
		frappe.db.commit()

		return api_response(True, "Wallet unblocked successfully", data={"wallet_id": wallet_name, "status": "Active"})

	except Exception as e:
		frappe.log_error(f"admin_unblock_wallet error: {str(e)}", "Wallet Admin API Error")
		return api_response(False, str(e), [], "SERVER_ERROR", 500)
