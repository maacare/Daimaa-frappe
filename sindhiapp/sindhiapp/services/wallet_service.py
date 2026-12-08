import frappe
import json
from frappe.utils import nowdate, now_datetime, flt


def get_or_create_wallet(customer_id):
	"""Get existing wallet or create a new one for the customer."""
	# Check for existing wallet first
	wallet_name = frappe.db.get_value("Wallet", {"customer": customer_id}, "name")
	if wallet_name:
		return frappe.get_doc("Wallet", wallet_name)

	wallet = frappe.get_doc({
		"doctype": "Wallet",
		"customer": customer_id,
		"balance": 0,
		"status": "Active"
	})
	wallet.insert(ignore_permissions=True)
	frappe.db.commit()
	frappe.logger("wallet").info(f"Wallet created for customer {customer_id}: {wallet.name}")
	return wallet


def get_wallet_balance(customer_id):
	"""Return the current wallet balance for a customer."""
	wallet_name = frappe.db.get_value("Wallet", {"customer": customer_id}, "name")
	if not wallet_name:
		return 0.0
	return flt(frappe.db.get_value("Wallet", wallet_name, "balance"))


def credit_wallet(customer_id, amount, source, reference_type=None, reference_id=None,
				  admin_user=None, description=None, meta=None):
	"""
	Credit amount to customer wallet with atomic locking.

	Args:
		customer_id: Customer ID
		amount: Amount to credit (must be > 0)
		source: 'Admin', 'Referral', or 'Order'
		reference_type: 'Order' or 'Referral'
		reference_id: ID of the reference document
		admin_user: User who initiated (for admin credits)
		description: Human-readable description
		meta: Dict of additional metadata

	Returns:
		Wallet Transaction document
	"""
	if flt(amount) <= 0:
		frappe.throw("Credit amount must be greater than zero")

	wallet = get_or_create_wallet(customer_id)

	if wallet.status == "Blocked":
		frappe.throw("Wallet is blocked. Cannot credit.")

	# Idempotency check: prevent duplicate transactions for same reference
	if reference_type and reference_id:
		existing = frappe.db.exists("Wallet Transaction", {
			"customer": customer_id,
			"transaction_type": "Credit",
			"source": source,
			"reference_type": reference_type,
			"reference_id": reference_id,
			"status": "Success"
		})
		if existing:
			frappe.logger("wallet").warning(
				f"Duplicate credit blocked: {source}/{reference_type}/{reference_id} for {customer_id}"
			)
			return frappe.get_doc("Wallet Transaction", existing)

	# Lock wallet row for atomic update
	current_balance = flt(frappe.db.get_value("Wallet", wallet.name, "balance", for_update=True))
	new_balance = flt(current_balance + flt(amount), 2)

	# Create transaction record first (ledger is source of truth)
	txn = frappe.get_doc({
		"doctype": "Wallet Transaction",
		"wallet": wallet.name,
		"customer": customer_id,
		"transaction_type": "Credit",
		"amount": flt(amount, 2),
		"balance_after": new_balance,
		"source": source,
		"reference_type": reference_type or "",
		"reference_id": reference_id or "",
		"admin_user": admin_user or "",
		"status": "Success",
		"description": description or f"{source} credit of {amount}",
		"meta_data": json.dumps(meta) if meta else "{}"
	})
	txn.insert(ignore_permissions=True)

	# Now update wallet balance atomically
	frappe.db.set_value("Wallet", wallet.name, "balance", new_balance, update_modified=True)
	frappe.db.commit()

	frappe.logger("wallet").info(
		f"CREDIT: {customer_id} | +{amount} | Balance: {current_balance} -> {new_balance} | "
		f"Source: {source} | Ref: {reference_type}/{reference_id} | Txn: {txn.name}"
	)

	return txn


def debit_wallet(customer_id, amount, source, reference_type=None, reference_id=None,
				 description=None, meta=None):
	"""
	Debit amount from customer wallet with atomic locking.

	Args:
		customer_id: Customer ID
		amount: Amount to debit (must be > 0)
		source: 'Order' typically
		reference_type: 'Order'
		reference_id: Order ID
		description: Human-readable description
		meta: Dict of additional metadata

	Returns:
		Wallet Transaction document

	Raises:
		frappe.ValidationError if insufficient balance or wallet blocked
	"""
	if flt(amount) <= 0:
		frappe.throw("Debit amount must be greater than zero")

	wallet_name = frappe.db.get_value("Wallet", {"customer": customer_id}, "name")
	if not wallet_name:
		frappe.throw("No wallet found for this customer")

	wallet = frappe.get_doc("Wallet", wallet_name)

	if wallet.status == "Blocked":
		frappe.throw("Wallet is blocked. Cannot debit.")

	# Idempotency check: prevent double deduction for same order
	if reference_type and reference_id:
		existing = frappe.db.exists("Wallet Transaction", {
			"customer": customer_id,
			"transaction_type": "Debit",
			"source": source,
			"reference_type": reference_type,
			"reference_id": reference_id,
			"status": "Success"
		})
		if existing:
			frappe.logger("wallet").warning(
				f"Duplicate debit blocked: {source}/{reference_type}/{reference_id} for {customer_id}"
			)
			return frappe.get_doc("Wallet Transaction", existing)

	# Lock wallet row for atomic update
	current_balance = flt(frappe.db.get_value("Wallet", wallet.name, "balance", for_update=True))

	if flt(amount) > current_balance:
		frappe.throw(f"Insufficient wallet balance. Available: {current_balance}, Requested: {amount}")

	new_balance = flt(current_balance - flt(amount), 2)

	# Create transaction record first
	txn = frappe.get_doc({
		"doctype": "Wallet Transaction",
		"wallet": wallet.name,
		"customer": customer_id,
		"transaction_type": "Debit",
		"amount": flt(amount, 2),
		"balance_after": new_balance,
		"source": source,
		"reference_type": reference_type or "",
		"reference_id": reference_id or "",
		"status": "Success",
		"description": description or f"{source} debit of {amount}",
		"meta_data": json.dumps(meta) if meta else "{}"
	})
	txn.insert(ignore_permissions=True)

	# Update wallet balance atomically
	frappe.db.set_value("Wallet", wallet.name, "balance", new_balance, update_modified=True)
	frappe.db.commit()

	frappe.logger("wallet").info(
		f"DEBIT: {customer_id} | -{amount} | Balance: {current_balance} -> {new_balance} | "
		f"Source: {source} | Ref: {reference_type}/{reference_id} | Txn: {txn.name}"
	)

	return txn


def get_transaction_history(customer_id, page=1, page_size=20):
	"""Get paginated wallet transaction history for a customer."""
	start = (int(page) - 1) * int(page_size)

	transactions = frappe.get_all(
		"Wallet Transaction",
		filters={"customer": customer_id, "status": "Success"},
		fields=[
			"name", "transaction_type", "amount", "balance_after",
			"source", "reference_type", "reference_id",
			"description", "creation"
		],
		order_by="creation desc",
		start=start,
		page_length=int(page_size)
	)

	total_count = frappe.db.count("Wallet Transaction", {
		"customer": customer_id, "status": "Success"
	})

	return {
		"transactions": transactions,
		"total": total_count,
		"page": int(page),
		"page_size": int(page_size),
		"has_more": (start + int(page_size)) < total_count
	}


def calculate_wallet_checkout(order_total, customer_id):
	"""
	Calculate how much wallet will be used and what the customer still needs to pay.

	Rules:
	  - If wallet >= order_total  → wallet covers full order, customer pays ₹0
	  - If wallet < order_total   → wallet covers whatever it can, customer pays the rest

	Args:
		order_total: Final order amount (MRP - discounts + delivery fee)
		customer_id: Customer ID

	Returns:
		dict with wallet_balance, wallet_used, remaining_payable
	"""
	wallet_balance = flt(get_wallet_balance(customer_id), 2)
	order_total = flt(order_total, 2)

	wallet_used = flt(min(wallet_balance, order_total), 2)
	remaining_payable = flt(order_total - wallet_used, 2)

	return {
		"wallet_balance": wallet_balance,
		"wallet_used": wallet_used,
		"remaining_payable": remaining_payable
	}
