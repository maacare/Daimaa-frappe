import frappe
from frappe.model.document import Document


class Referral(Document):
	def validate(self):
		if self.referrer == self.referee:
			frappe.throw("Referrer and Referee cannot be the same user")
