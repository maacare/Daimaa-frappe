frappe.ui.form.on("Customer", {
	refresh(frm) {
		if (frm.is_new()) return;

		// ── Credit Wallet ──
		frm.add_custom_button(__("Credit Wallet"), function () {
			frappe.prompt(
				[
					{ label: "Amount", fieldname: "amount", fieldtype: "Currency", reqd: 1 },
					{ label: "Description", fieldname: "description", fieldtype: "Small Text", default: "Admin credit" }
				],
				function (values) {
					var amount = parseFloat(values.amount);
					if (amount <= 0) {
						frappe.msgprint({ title: "Error", message: "Amount must be greater than zero", indicator: "red" });
						return;
					}

					// Get or create wallet, then credit
					frappe.db.get_list("Wallet", {
						filters: { customer: frm.doc.name },
						fields: ["name", "balance", "status"],
						limit: 1
					}).then(function (wallets) {
						var wallet_promise;
						if (wallets && wallets.length > 0) {
							wallet_promise = Promise.resolve(wallets[0]);
						} else {
							// Create wallet
							wallet_promise = frappe.db.insert({
								doctype: "Wallet",
								customer: frm.doc.name,
								balance: 0,
								status: "Active"
							}).then(function (doc) {
								return { name: doc.name, balance: 0, status: "Active" };
							});
						}

						wallet_promise.then(function (wallet) {
							if (wallet.status === "Blocked") {
								frappe.msgprint({ title: "Error", message: "Wallet is blocked. Cannot credit.", indicator: "red" });
								return;
							}

							var current_balance = parseFloat(wallet.balance) || 0;
							var new_balance = Math.round((current_balance + amount) * 100) / 100;

							// Insert transaction record
							frappe.db.insert({
								doctype: "Wallet Transaction",
								wallet: wallet.name,
								customer: frm.doc.name,
								transaction_type: "Credit",
								amount: amount,
								balance_after: new_balance,
								source: "Admin",
								admin_user: frappe.session.user,
								status: "Success",
								description: values.description || ("Admin credit by " + frappe.session.user)
							}).then(function () {
								// Update wallet balance
								frappe.db.set_value("Wallet", wallet.name, "balance", new_balance).then(function () {
									frappe.show_alert({ message: "Credited " + amount + ". New Balance: " + new_balance, indicator: "green" }, 5);
									frm.reload_doc();
								});
							});
						});
					});
				},
				"Credit Wallet", "Credit"
			);
		}, __("Wallet"));

		// ── Debit Wallet ──
		frm.add_custom_button(__("Debit Wallet"), function () {
			frappe.prompt(
				[
					{ label: "Amount", fieldname: "amount", fieldtype: "Currency", reqd: 1 },
					{ label: "Description", fieldname: "description", fieldtype: "Small Text", default: "Admin debit" }
				],
				function (values) {
					var amount = parseFloat(values.amount);
					if (amount <= 0) {
						frappe.msgprint({ title: "Error", message: "Amount must be greater than zero", indicator: "red" });
						return;
					}

					frappe.db.get_list("Wallet", {
						filters: { customer: frm.doc.name },
						fields: ["name", "balance", "status"],
						limit: 1
					}).then(function (wallets) {
						if (!wallets || wallets.length === 0) {
							frappe.msgprint({ title: "Error", message: "No wallet found for this customer.", indicator: "red" });
							return;
						}

						var wallet = wallets[0];
						if (wallet.status === "Blocked") {
							frappe.msgprint({ title: "Error", message: "Wallet is blocked. Cannot debit.", indicator: "red" });
							return;
						}

						var current_balance = parseFloat(wallet.balance) || 0;
						if (amount > current_balance) {
							frappe.msgprint({ title: "Error", message: "Insufficient balance. Available: " + current_balance, indicator: "red" });
							return;
						}

						var new_balance = Math.round((current_balance - amount) * 100) / 100;

						// Insert transaction record
						frappe.db.insert({
							doctype: "Wallet Transaction",
							wallet: wallet.name,
							customer: frm.doc.name,
							transaction_type: "Debit",
							amount: amount,
							balance_after: new_balance,
							source: "Admin",
							admin_user: frappe.session.user,
							status: "Success",
							description: values.description || ("Admin debit by " + frappe.session.user)
						}).then(function () {
							// Update wallet balance
							frappe.db.set_value("Wallet", wallet.name, "balance", new_balance).then(function () {
								frappe.show_alert({ message: "Debited " + amount + ". New Balance: " + new_balance, indicator: "orange" }, 5);
								frm.reload_doc();
							});
						});
					});
				},
				"Debit Wallet", "Debit"
			);
		}, __("Wallet"));

		// ── Fetch wallet info for balance display and Block/Unblock ──
		frappe.db.get_list("Wallet", {
			filters: { customer: frm.doc.name },
			fields: ["name", "balance", "status"],
			limit: 1
		}).then(function (wallets) {
			if (wallets && wallets.length > 0) {
				var wallet = wallets[0];
				var color = wallet.status === "Blocked" ? "#e74c3c" : "#27ae60";
				var html = '<div style="padding:8px 12px; border-left:4px solid ' + color + '; background:#f9f9f9; border-radius:4px; margin-bottom:8px;">'
					+ '<b>Wallet Balance:</b> '
					+ '<span style="font-size:15px; font-weight:bold; color:' + color + '; margin-left:8px;">'
					+ parseFloat(wallet.balance).toFixed(2) + '</span>'
					+ '<span style="margin-left:10px; font-size:11px; color:#666;">(' + wallet.status + ')</span>'
					+ '</div>';
				frm.set_intro(html);

				if (wallet.status === "Active") {
					frm.add_custom_button(__("Block Wallet"), function () {
						frappe.confirm("Block wallet for " + (frm.doc.customer_name || frm.doc.name) + "?", function () {
							frappe.db.set_value("Wallet", wallet.name, "status", "Blocked").then(function () {
								frappe.show_alert({ message: "Wallet blocked", indicator: "orange" }, 4);
								frm.reload_doc();
							});
						});
					}, __("Wallet"));
				} else {
					frm.add_custom_button(__("Unblock Wallet"), function () {
						frappe.confirm("Unblock wallet for " + (frm.doc.customer_name || frm.doc.name) + "?", function () {
							frappe.db.set_value("Wallet", wallet.name, "status", "Active").then(function () {
								frappe.show_alert({ message: "Wallet unblocked", indicator: "green" }, 4);
								frm.reload_doc();
							});
						});
					}, __("Wallet"));
				}
			} else {
				frm.set_intro("<b>Wallet:</b> Not created yet. Will be created on first credit.");
			}
		}).catch(function (err) {
			console.error("Wallet fetch error:", err);
		});
	}
});
