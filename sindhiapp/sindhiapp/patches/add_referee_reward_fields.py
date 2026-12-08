"""
Migration: Add referee reward fields to support dual wallet credits
Date: 2026-04-06

Adds:
- referee_reward_amount (Currency) - reward amount for referee (new customer)
- referee_reward_given (Check) - idempotency flag to prevent double-crediting

Also updates Wallet Settings with:
- referee_reward_amount field (Currency, default=0)
"""

import frappe


def execute():
	"""Add referee reward fields to Referral table and Wallet Settings"""

	# Add referee_reward_amount column to tabReferral if not exists
	if not frappe.db.has_column("tabReferral", "referee_reward_amount"):
		frappe.db.add_column(
			"tabReferral",
			"referee_reward_amount",
			"decimal(9, 2) DEFAULT 0",
			nullable=True
		)
		frappe.logger("migration").info(
			"Added referee_reward_amount column to tabReferral"
		)

	# Add referee_reward_given column to tabReferral if not exists
	if not frappe.db.has_column("tabReferral", "referee_reward_given"):
		frappe.db.add_column(
			"tabReferral",
			"referee_reward_given",
			"tinyint(1) DEFAULT 0",
			nullable=True
		)
		# Set existing referrals' referee_reward_given = 1 to skip re-crediting
		# (they were created before this feature existed)
		frappe.db.sql("""
			UPDATE `tabReferral`
			SET `referee_reward_given` = 1
			WHERE `referee_reward_given` IS NULL OR `referee_reward_given` = 0
		""")
		frappe.logger("migration").info(
			"Added referee_reward_given column to tabReferral"
		)

	# Add referee_reward_amount column to Wallet Settings if not exists
	if not frappe.db.has_column("tabWallet Settings", "referee_reward_amount"):
		frappe.db.add_column(
			"tabWallet Settings",
			"referee_reward_amount",
			"decimal(9, 2) DEFAULT 0",
			nullable=True
		)
		frappe.logger("migration").info(
			"Added referee_reward_amount column to tabWallet Settings"
		)

	frappe.db.commit()
	frappe.logger("migration").info(
		"Migration: add_referee_reward_fields completed successfully"
	)
