import frappe


def execute():
	"""
	Add is_reviewed field to Order Feedback doctype.
	This migration ensures the column exists in the database.
	"""
	try:
		# Check if Order Feedback doctype exists
		if frappe.db.table_exists("tabOrder Feedback"):
			# Check if is_reviewed column already exists
			if not frappe.db.has_column("tabOrder Feedback", "is_reviewed"):
				# Add is_reviewed column with default value 0
				frappe.db.add_column(
					"tabOrder Feedback",
					"is_reviewed",
					"Check",
					default=0
				)
				frappe.db.commit()
				print("is_reviewed column added to Order Feedback")
			else:
				print("is_reviewed column already exists in Order Feedback")
		else:
			print("Order Feedback doctype does not exist")
	except Exception as e:
		frappe.logger().error(f"Error in add_is_reviewed_field migration: {str(e)}")
		raise
