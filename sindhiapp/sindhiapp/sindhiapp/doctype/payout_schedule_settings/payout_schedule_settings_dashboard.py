from frappe import _


def get_data():
	return {
		'fieldname': 'payout_schedule_settings',
		'transactions': [
			{'label': _('Payouts'), 'items': ['Rider Payout']}
		]
	}
