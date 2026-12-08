frappe.ui.form.on("Order", {
	refresh(frm) {
		// Only fetch feedback for delivered orders
		if (frm.is_new() || frm.doc.workflow_state !== "Delivered") {
			return;
		}

		// Fetch order feedback from the server
		frappe.call({
			method: "sindhiapp.api.get_order_feedback",
			args: {
				order_id: frm.doc.name,
				customer_id: frm.doc.customer
			},
			callback: function (r) {
				if (r.message) {
					var response = r.message;

					// Check if feedback exists
					if (response.data && response.data.feedback_id && response.data.feedback_id !== null) {
						var feedback = response.data;
						var rating = parseInt(feedback.rating) || 0;
						var review = feedback.review || "";

						// Populate the Rating And Feedback fields (only 2 fields)
						frm.set_value("customer_rating", rating);
						frm.set_value("customer_review", review);

						// Refresh to show the updated values
						frm.refresh_field("customer_rating");
						frm.refresh_field("customer_review");
					}
				}
			},
			error: function (r) {
				console.error("Error fetching order feedback:", r);
			}
		});
	}
});
