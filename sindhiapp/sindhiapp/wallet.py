import frappe
from frappe import _
from datetime import date, timedelta

@frappe.whitelist()
def credit_referrer_on_first_order(order_id):
    try:
        order = frappe.get_doc("Order", order_id)
        if not order.customer_id:
            return {"status": "error", "message": "Customer ID not found in order"}

        # Check if this is the customer's first successful order
        order_count = frappe.db.count("Order", {
            "customer_id": order.customer_id,
            "workflow_state": "Delivered"
        })
        if order_count > 1:
            return {"status": "skipped", "message": "Not first order"}

        # Get referrer from Customer
        customer = frappe.get_doc("Customer", order.customer_id)
        referrer_id = customer.referred_by
        if not referrer_id:
            return {"status": "skipped", "message": "Customer not referred"}

        # Load coin settings
        coin_setting = frappe.get_value("MAA Coins Settings", {"status": "Active"}, 
            ["max_coins_to_be_given", "min_order_value", "expiry_in_days"], as_dict=True)
        if not coin_setting:
            return {"status": "error", "message": "No active MAA Coins Settings found"}

        if order.total_amount_payable < coin_setting.min_order_value:
            return {"status": "skipped", "message": f"Order below minimum value {coin_setting.min_order_value}"}

        coins_to_credit = coin_setting.max_coins_to_be_given or 50
        expiry_days = coin_setting.expiry_in_days or 90
        expiry_date = date.today() + timedelta(days=expiry_days)

        # Credit coins to referrer's wallet
        wallet = frappe.get_doc("MAA Coins Wallet", {"customer": referrer_id})
        new_balance = wallet.coins + coins_to_credit
        wallet.coins = new_balance
        wallet.save(ignore_permissions=True)

        # Create transaction log
        frappe.get_doc({
            "doctype": "MAA Coins Transaction",
            "coins_wallet": wallet.name,
            "customer": wallet.customer,
            "customer_name": wallet.customer_name,
            "transaction_type": "Referral Bonus",
            "transaction_method": "Referral",
            "transaction_coins": coins_to_credit,
            "reference_doctype": "Order",
            "reference_docname": order.name,
            "remarks": f"Referral bonus for referring customer {order.customer_id}",
            "closing_amount": new_balance,
            "transaction_date": date.today(),
            "coins_expiration_date": expiry_date
        }).insert(ignore_permissions=True)

        return {
            "status": "success",
            "credited_to": referrer_id,
            "coins": coins_to_credit
        }

    except Exception as e:
        frappe.log_error(str(e), "credit_referrer_on_first_order")
        return {"status": "error", "message": str(e)}

import frappe
from datetime import date

@frappe.whitelist()
def expire_expired_maa_coins():
    today = date.today()
    expired_count = 0

    # Get all valid, unused transactions that have passed expiry date
    transactions = frappe.get_all("MAA Coins Transaction",
        filters={
            "coins_status": "Valid",
            "coins_used": 0,
            "coins_expiration_date": ["<", today]
        },
        fields=["name", "transaction_coins", "coins_wallet", "customer"]
    )

    for txn in transactions:
        try:
            # Expire the transaction
            frappe.db.set_value("MAA Coins Transaction", txn.name, {
                "coins_status": "Expired"
            })

            # Deduct coins from wallet
            wallet = frappe.get_doc("MAA Coins Wallet", {"customer": txn.customer})
            wallet.coins = max(wallet.coins - txn.transaction_coins, 0)
            wallet.save(ignore_permissions=True)

            expired_count += 1
        except Exception as e:
            frappe.log_error(f"Error expiring coins for txn {txn.name}: {str(e)}")

    return {
        "status": "success",
        "expired_transactions": expired_count
    }

