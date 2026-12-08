import frappe
from frappe.utils import flt, nowdate
from sindhiapp.services.wallet_service import credit_wallet, get_or_create_wallet


def apply_referral_code(referee_customer_id, promo_code):
	"""
	Apply a promo code during signup/profile update (STAGE 1).

	Validates and creates a Referral record when a new customer enters a promo code.

	Args:
		referee_customer_id: Customer using the code (new customer)
		promo_code: Code to apply (should match referrer's promo code)

	Returns:
		dict: {"status": "success/error", "message": "...", "referral_id": "...", "reward_amount": ...}
	"""
	# Find referrer by promo code
	referrer = frappe.db.get_value(
		"Customer",
		{"promo_code": promo_code},
		["name", "mobile_number"]
	)

	if not referrer:
		return {
			"status": "error",
			"message": "Invalid promo code"
		}

	referrer_customer_id = referrer[0]

	# Prevent self-referral
	if referrer_customer_id == referee_customer_id:
		frappe.logger("referral").warning(f"Self-referral attempt: {referee_customer_id}")
		return {
			"status": "error",
			"message": "Cannot apply your own referral code"
		}

	# Prevent duplicate referral
	existing = frappe.db.exists("Referral", {
		"referrer_customer": referrer_customer_id,
		"referee_customer": referee_customer_id
	})

	if existing:
		frappe.logger("referral").warning(
			f"Duplicate referral blocked: {referrer_customer_id} -> {referee_customer_id}"
		)
		return {
			"status": "error",
			"message": "Referral already applied for this customer"
		}

	# Create referral record
	try:
		referral = create_referral(referrer_customer_id, referee_customer_id)
		if referral:
			return {
				"status": "success",
				"message": f"Referral code applied! You will earn ₹{referral.referee_reward_amount} when you place your first delivered order",
				"referral_id": referral.name,
				"referee_reward_amount": flt(referral.referee_reward_amount, 2)
			}
		else:
			return {
				"status": "error",
				"message": "Failed to create referral"
			}
	except Exception as e:
		frappe.log_error(f"apply_referral_code error: {str(e)}")
		return {
			"status": "error",
			"message": str(e)
		}


def create_referral(referrer_customer_id, referee_customer_id):
	"""
	Stage 1: Create a referral record when a new user signs up with a referral code.

	Args:
		referrer_customer_id: The customer who shared the referral code
		referee_customer_id: The new customer who used the code

	Returns:
		Referral document
	"""
	# Prevent self-referral
	if referrer_customer_id == referee_customer_id:
		frappe.logger("referral").warning(f"Self-referral attempt: {referrer_customer_id}")
		return None

	# Check if referral already exists between these two customers
	existing = frappe.db.exists("Referral", {
		"referrer_customer": referrer_customer_id,
		"referee_customer": referee_customer_id
	})
	if existing:
		frappe.logger("referral").warning(
			f"Duplicate referral blocked: {referrer_customer_id} -> {referee_customer_id}"
		)
		return frappe.get_doc("Referral", existing)

	# Get BOTH reward amounts from settings
	settings = frappe.get_single("Wallet Settings")
	referrer_reward = flt(settings.referral_bonus_amount, 2)
	referee_reward = flt(settings.referee_reward_amount, 2)

	# Ensure both customers have wallets
	get_or_create_wallet(referrer_customer_id)
	get_or_create_wallet(referee_customer_id)

	referral = frappe.get_doc({
		"doctype": "Referral",
		"referrer_customer": referrer_customer_id,
		"referee_customer": referee_customer_id,
		"status": "Invited",
		"order_status": "None",
		"reward_amount": referrer_reward,
		"referee_reward_amount": referee_reward,
		"reward_given": 0,
		"referee_reward_given": 0
	})

	try:
		# Disable validation for OTP-based customers (no User links)
		referral.insert(ignore_permissions=True, ignore_validate=True)
	except Exception as e:
		frappe.logger("referral").warning(f"Insert failed, using direct SQL: {str(e)}")
		referral_id = frappe.generate_hash(length=10)
		frappe.db.sql("""
			INSERT INTO `tabReferral`
			(name, referrer_customer, referee_customer, status, order_status, reward_amount, referee_reward_amount, reward_given, referee_reward_given, creation, modified, modified_by, owner, docstatus)
			VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW(), %s, %s, 0)
		""", (
			referral_id,
			referrer_customer_id,
			referee_customer_id,
			"Invited",
			"None",
			referrer_reward,
			referee_reward,
			0,
			0,
			frappe.session.user,
			frappe.session.user
		))
		frappe.db.commit()
		referral.name = referral_id

	frappe.db.commit()

	frappe.logger("referral").info(
		f"Referral created: {referral.name} | "
		f"{referrer_customer_id} -> {referee_customer_id} | "
		f"Referrer Reward: {referrer_reward} | Referee Reward: {referee_reward}"
	)

	return referral


def on_first_order_placed(order_doc):
	"""
	Stage 2: When the referee places their first order, update the referral record.

	Called from Order doc_event (after_insert or on_update when status = Order Placed).
	"""
	customer_id = order_doc.customer_id
	if not customer_id:
		return

	# Find referral where this customer is the referee and order is not yet tracked
	referral_name = frappe.db.get_value("Referral", {
		"referee_customer": customer_id,
		"order_status": "None",
		"reward_given": 0
	}, "name")

	if not referral_name:
		return  # No pending referral for this customer

	# Check this is actually the customer's first order
	order_count = frappe.db.count("Order", {
		"customer_id": customer_id,
		"workflow_state": ["not in", ["Cancelled", "Payment Pending"]]
	})

	# Only process if this is the first valid order (count=1 means just this one)
	if order_count > 1:
		return

	# Update referral: Stage 2
	frappe.db.set_value("Referral", referral_name, {
		"order_status": "Placed",
		"first_order_id": order_doc.name
	}, update_modified=True)
	frappe.db.commit()

	frappe.logger("referral").info(
		f"Referral {referral_name} updated: order_status=Placed, first_order={order_doc.name}"
	)


def on_order_delivered(order_doc):
	"""
	Stage 3 (CRITICAL): When the referee's first order is delivered,
	credit both referrer AND referee wallets with their respective reward amounts.

	Called from Order doc_event (on_update when workflow_state = Delivered).
	"""
	customer_id = order_doc.customer_id
	if not customer_id:
		return

	# Find referral where this order is the first order
	referral_name = frappe.db.get_value("Referral", {
		"referee_customer": customer_id,
		"first_order_id": order_doc.name
	}, "name")

	if not referral_name:
		return  # No referral to process for this order

	referral = frappe.get_doc("Referral", referral_name)

	# Idempotency check: if both rewards already given, skip
	if referral.reward_given and referral.referee_reward_given:
		frappe.logger("referral").warning(
			f"Referral {referral.name}: both rewards already given, skipping"
		)
		return

	reward_given_referrer = False
	reward_given_referee = False
	txn_referrer = None
	txn_referee = None

	# Credit referrer wallet (if not already done)
	if not referral.reward_given and flt(referral.reward_amount, 2) > 0:
		try:
			referrer_amount = flt(referral.reward_amount, 2)
			txn_referrer = credit_wallet(
				customer_id=referral.referrer_customer,
				amount=referrer_amount,
				source="Referral",
				reference_type="Referral",
				reference_id=referral.name,
				description=f"Referral bonus: {referral.referee_customer} placed first order {order_doc.name}",
				meta={
					"role": "referrer",
					"referee_customer": referral.referee_customer,
					"order_id": order_doc.name,
					"referral_id": referral.name
				}
			)
			reward_given_referrer = True
			frappe.logger("referral").info(
				f"Referral {referral.name}: credited {referrer_amount} to referrer {referral.referrer_customer}"
			)
		except Exception as e:
			frappe.log_error(
				f"Referral referrer credit failed: {referral.name} | Error: {str(e)}",
				"Referral Reward Error"
			)
			# Don't raise - continue to try referee reward

	# Credit referee wallet (NEW - if not already done)
	if not referral.referee_reward_given and flt(referral.referee_reward_amount, 2) > 0:
		try:
			referee_amount = flt(referral.referee_reward_amount, 2)
			txn_referee = credit_wallet(
				customer_id=referral.referee_customer,
				amount=referee_amount,
				source="Referral",
				reference_type="Referral",
				reference_id=referral.name,
				description=f"Referral signup bonus: You joined via referral code from {referral.referrer_customer}",
				meta={
					"role": "referee",
					"referrer_customer": referral.referrer_customer,
					"order_id": order_doc.name,
					"referral_id": referral.name
				}
			)
			reward_given_referee = True
			frappe.logger("referral").info(
				f"Referral {referral.name}: credited {referee_amount} to referee {referral.referee_customer}"
			)
		except Exception as e:
			frappe.log_error(
				f"Referral referee credit failed: {referral.name} | Error: {str(e)}",
				"Referral Reward Error"
			)
			# Don't raise - allow referrer credit to stand

	# Update referral record atomically, but only if we made progress
	if reward_given_referrer or reward_given_referee:
		update_dict = {}

		if reward_given_referrer:
			update_dict["reward_given"] = 1
		if reward_given_referee:
			update_dict["referee_reward_given"] = 1

		# Set status=Completed only if BOTH rewards are now complete
		if (referral.reward_given or reward_given_referrer) and (referral.referee_reward_given or reward_given_referee):
			update_dict["status"] = "Completed"

		update_dict["order_status"] = "Delivered"

		frappe.db.set_value("Referral", referral.name, update_dict, update_modified=True)
		frappe.db.commit()

		frappe.logger("referral").info(
			f"Referral {referral.name} DELIVERED: "
			f"referrer_credited={reward_given_referrer} ({txn_referrer.name if txn_referrer else 'skipped'}) | "
			f"referee_credited={reward_given_referee} ({txn_referee.name if txn_referee else 'skipped'})"
		)


def get_referral_dashboard(customer_id):
	"""
	Get referral dashboard data for a customer (the referrer).

	Returns:
		dict with total_earned, pending_earnings, referral_history
	"""
	# Total earned (completed referrals)
	total_earned = frappe.db.sql("""
		SELECT IFNULL(SUM(reward_amount), 0) as total
		FROM `tabReferral`
		WHERE referrer_customer = %s AND status = 'Completed'
	""", customer_id, as_dict=True)[0].total

	# Pending earnings (invited or placed, not yet completed)
	pending_earnings = frappe.db.sql("""
		SELECT IFNULL(SUM(reward_amount), 0) as total
		FROM `tabReferral`
		WHERE referrer_customer = %s AND status = 'Invited'
	""", customer_id, as_dict=True)[0].total

	# Referral history
	referral_history = frappe.get_all(
		"Referral",
		filters={"referrer_customer": customer_id},
		fields=[
			"name", "referee_customer", "status", "order_status",
			"reward_amount", "reward_given", "creation"
		],
		order_by="creation desc"
	)

	# Enrich with referee customer names
	for ref in referral_history:
		referee_name = frappe.db.get_value("Customer", ref.referee_customer, "full_name")
		ref["referee_name"] = referee_name or ref.referee_customer

	return {
		"total_earned": flt(total_earned, 2),
		"pending_earnings": flt(pending_earnings, 2),
		"referral_count": len(referral_history),
		"referral_history": referral_history
	}


def _get_user_for_customer(customer_id):
	"""Get the linked User for a Customer via email lookup."""
	email = frappe.db.get_value("Customer", customer_id, "email")
	if email:
		return frappe.db.get_value("User", {"email": email}, "name")
	return None
