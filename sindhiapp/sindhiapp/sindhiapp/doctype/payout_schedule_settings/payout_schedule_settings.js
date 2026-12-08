// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on('Payout Schedule Settings', {
	refresh: function(frm) {
		// Add custom styling
		frm.page.set_indicator(__('Active Schedule'), 'green');
	}
});
