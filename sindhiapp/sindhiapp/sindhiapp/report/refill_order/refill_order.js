// Copyright (c) 2024, Akshat Sharma and contributors
// For license information, please see license.txt
/* eslint-disable */

frappe.query_reports["Refill Order"] = {
	"filters": [

	],
	onload: async function (report) {
		frappe.create_order = function (order_id) {
			frappe.model.open_mapped_doc({
				method:"sindhiapp.sindhiapp.report.refill_order.refill_order.get_data",
				frm:order_id,
				args:{
					doctype:"Refill Schedule Order",
					name: order_id
				}
			})
		}
	},
	formatter: function (value, row, column, data, default_formatter) {
        if (column.fieldname === "actions" && data) {
            // Render the button
            return `<button class="btn btn-primary btn-sm create-order-btn" data-name="${data.refill_order_id}">Create Order</button>`;
        }
        return default_formatter(value, row, column, data);
    },
	after_datatable_render: function (datatable) {
        // Bind click event for the button
        $(document).on("click", ".create-order-btn", function () {
            const name = $(this).data("name");

            frappe.call({
                method: "sindhiapp.sindhiapp.report.refill_order.refill_order.create_order",
                args: { source_name: name },
                callback: function (response) {
                    if (!response.exc) {
                        frappe.msgprint("Order created successfully!");
                    }
                },
            });
        });
	}
};
