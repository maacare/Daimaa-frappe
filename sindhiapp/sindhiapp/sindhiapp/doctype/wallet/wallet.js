frappe.ui.form.on("Wallet", {
	refresh(frm) {
		if (!frm.is_new()) {
			// Credit Wallet Button
			frm.add_custom_button(__("Credit Wallet"), function () {
				frappe.prompt(
					[
						{
							label: "Amount",
							fieldname: "amount",
							fieldtype: "Currency",
							reqd: 1
						},
						{
							label: "Description",
							fieldname: "description",
							fieldtype: "Small Text",
							default: "Admin credit"
						}
					],
					function (values) {
						frappe.call({
							method: "sindhiapp.wallet_referral_api.admin_credit_wallet",
							args: {
								customer_id: frm.doc.customer,
								amount: values.amount,
								description: values.description
							},
							freeze: true,
							freeze_message: "Crediting wallet...",
							callback: function (r) {
								var res = r.message || r;
								if (res && res.status === true) {
									frappe.show_alert({
										message: "Credited " + values.amount + ". New balance: " + res.data.new_balance,
										indicator: "green"
									}, 5);
								} else if (res && res.data) {
									frappe.show_alert({
										message: "Credited " + values.amount,
										indicator: "green"
									}, 5);
								}
								frm.reload_doc();
							},
							error: function () {
								frm.reload_doc();
							}
						});
					},
					"Credit Wallet",
					"Credit"
				);
			}, __("Actions"));

			// Debit Wallet Button
			frm.add_custom_button(__("Debit Wallet"), function () {
				frappe.prompt(
					[
						{
							label: "Amount",
							fieldname: "amount",
							fieldtype: "Currency",
							reqd: 1
						},
						{
							label: "Description",
							fieldname: "description",
							fieldtype: "Small Text",
							default: "Admin debit"
						}
					],
					function (values) {
						frappe.call({
							method: "sindhiapp.wallet_referral_api.admin_debit_wallet",
							args: {
								customer_id: frm.doc.customer,
								amount: values.amount,
								description: values.description
							},
							freeze: true,
							freeze_message: "Debiting wallet...",
							callback: function (r) {
								var res = r.message || r;
								if (res && res.status === true) {
									frappe.show_alert({
										message: "Debited " + values.amount + ". New balance: " + res.data.new_balance,
										indicator: "green"
									}, 5);
								} else if (res && res.data) {
									frappe.show_alert({
										message: "Debited " + values.amount,
										indicator: "green"
									}, 5);
								}
								frm.reload_doc();
							},
							error: function () {
								frm.reload_doc();
							}
						});
					},
					"Debit Wallet",
					"Debit"
				);
			}, __("Actions"));

			// Block / Unblock Button
			if (frm.doc.status === "Active") {
				frm.add_custom_button(__("Block Wallet"), function () {
					frappe.confirm(
						"Are you sure you want to block the wallet for " + frm.doc.customer + "?",
						function () {
							frappe.call({
								method: "sindhiapp.wallet_referral_api.admin_block_wallet",
								args: { customer_id: frm.doc.customer },
								callback: function () {
									frappe.show_alert({ message: "Wallet blocked", indicator: "orange" }, 5);
									frm.reload_doc();
								},
								error: function () {
									frm.reload_doc();
								}
							});
						}
					);
				}, __("Actions"));
			} else {
				frm.add_custom_button(__("Unblock Wallet"), function () {
					frappe.confirm(
						"Are you sure you want to unblock the wallet for " + frm.doc.customer + "?",
						function () {
							frappe.call({
								method: "sindhiapp.wallet_referral_api.admin_unblock_wallet",
								args: { customer_id: frm.doc.customer },
								callback: function () {
									frappe.show_alert({ message: "Wallet unblocked", indicator: "green" }, 5);
									frm.reload_doc();
								},
								error: function () {
									frm.reload_doc();
								}
							});
						}
					);
				}, __("Actions"));
			}
		}
	}
});
