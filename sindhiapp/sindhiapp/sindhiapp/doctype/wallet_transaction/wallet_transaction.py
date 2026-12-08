import frappe
from frappe.model.document import Document


class WalletTransaction(Document):
	def validate(self):
		if self.amount <= 0:
			frappe.throw("Transaction amount must be greater than zero")
