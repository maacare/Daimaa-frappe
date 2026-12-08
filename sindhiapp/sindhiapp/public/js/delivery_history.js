/**
 * Delivery_History form — Route Map Snapshot
 *
 * Loads the Google Maps Static image saved at arrived_at_store and
 * renders it as a read-only card below the form fields.
 */

frappe.ui.form.on("Delivery_History", {
	refresh(frm) {
		if (frm.is_new()) return;
		_dh_render_route_map(frm);
	}
});

function _dh_render_route_map(frm) {
	const SECTION_ID = "dh-route-map-section";

	// Remove any previously injected section (e.g. on form reload)
	frm.wrapper.find(`#${SECTION_ID}`).remove();

	frappe.call({
		method: "sindhiapp.rider.rider_order_assignment.get_delivery_route_map",
		args: { delivery_name: frm.doc.name },
		callback(r) {
			const url = r && r.message;
			if (!url) return;

			// Build the map card DOM safely (no innerHTML with user data)
			const $section = $("<div>")
				.attr("id", SECTION_ID)
				.css({
					margin: "16px 0",
					border: "1px solid #e0e0e0",
					borderRadius: "8px",
					overflow: "hidden",
					boxShadow: "0 1px 4px rgba(0,0,0,0.08)"
				});

			const $header = $("<div>")
				.css({
					padding: "10px 16px",
					background: "#f7f7f7",
					fontWeight: "600",
					fontSize: "13px",
					borderBottom: "1px solid #e0e0e0"
				})
				.text("🗺️ Delivery Route Map");

			const $img = $("<img>")
				.attr("alt", "Delivery Route Map")
				.css({ width: "100%", display: "block" })
				.on("error", function () {
					$(this).closest(`#${SECTION_ID}`).hide();
				});
			// Set src after attaching error handler
			$img.attr("src", url);

			$section.append($header).append(
				$("<div>").css({ padding: "12px" }).append($img)
			);

			// Inject below the last visible form section
			const $layout = $(frm.wrapper).find(".form-layout-flex, .form-layout").last();
			if ($layout.length) {
				$layout.after($section);
			} else {
				$(frm.wrapper).find(".page-content").append($section);
			}
		}
	});
}
