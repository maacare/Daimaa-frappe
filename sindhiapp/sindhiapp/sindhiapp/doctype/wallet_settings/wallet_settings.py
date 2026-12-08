import frappe
from frappe.model.document import Document


class WalletSettings(Document):
	def validate(self):
		if self.referral_bonus_amount < 0:
			frappe.throw("Referral Bonus Amount cannot be negative")
