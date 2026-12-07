/**
 * Order form: Delivery Time as a slot dropdown (same slots the mobile app gets).
 *
 * delivery_time is a Select (see patches/set_order_delivery_time_select.py);
 * its options are filled here, so the stored value is still plain text and the
 * mobile APIs / DB schema are unaffected.
 */

frappe.ui.form.on("Order", {
	refresh(frm) {
		load_delivery_slots(frm);
	},

	pincode(frm) {
		load_delivery_slots(frm, true);
	},

	delivery_date(frm) {
		load_delivery_slots(frm, true);
	},

	delivery_time(frm) {
		const slot = (frm._slot_options || []).find((s) => s.title === frm.doc.delivery_time);
		// Only auto-fill the charge for a fresh draft; never touch saved orders.
		if (slot && frm.is_new() && frm.fields_dict.delivery_charges) {
			frm.set_value("delivery_charges", slot.delivery_charge);
		}
	},
});

function load_delivery_slots(frm, clear_invalid) {
	if (!frm.fields_dict.delivery_time || frm.doc.docstatus !== 0) {
		return;
	}
	frappe.call({
		method: "sindhiapp.order.get_order_slot_options",
		args: {
			pincode: frm.doc.pincode,
			delivery_date: frm.doc.delivery_date,
		},
		callback(r) {
			const slots = r.message || [];
			frm._slot_options = slots;

			const titles = slots.map((s) => s.title);
			const current = frm.doc.delivery_time;

			if (current && !titles.includes(current)) {
				if (clear_invalid) {
					frm.set_value("delivery_time", "");
				} else {
					// Keep an existing saved value visible instead of blanking it.
					titles.push(current);
				}
			}

			frm.set_df_property("delivery_time", "options", ["", ...titles].join("\n"));
			frm.refresh_field("delivery_time");
		},
	});
}
