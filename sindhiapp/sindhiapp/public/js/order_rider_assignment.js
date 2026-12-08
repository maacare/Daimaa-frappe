/**
 * Order Rider Assignment UI
 * Uses CUSTOM BUTTON approach (no workflow interception)
 *
 * Why: Custom buttons work reliably in Frappe. Workflow actions
 * apply directly, preventing JS interception. This is simpler & works!
 */

frappe.ui.form.on("Order", {
    refresh: function(frm) {
        // Add custom button for "Alert to Rider"
        // This shows popup directly when clicked
        if (frm.doc.workflow_state === "Order In Process" && !frm.doc.assigned_rider) {
            frm.add_custom_button("Alert to Rider", function() {
                show_rider_selection_popup(frm);
            }, __("Actions"));
        }

        // Patch OrderUtils.showRiderPopup (defined in the Frappe Client Script)
        // so both the workflow action intercept (before_workflow_action) and the
        // custom button in the Client Script call our fixed dialog.
        // By this point (refresh event), the Client Script has already been
        // evaluated and OrderUtils is defined.
        if (typeof OrderUtils !== "undefined") {
            OrderUtils.showRiderPopup = show_rider_selection_popup;
        }
    }
});

/**
 * Show rider selection popup dialog.
 *
 * Online riders are fetched BEFORE the dialog is created so the Select
 * field has real options from the moment it renders.  Updating options
 * on an already-open Select via set_df_property does not re-render the
 * visible dropdown list, hence the "Loading..." placeholder approach
 * fails in practice.
 */
function show_rider_selection_popup(frm) {
    frappe.call({
        method: "frappe.client.get_list",
        args: {
            doctype: "Rider",
            filters: { is_online: 1 },
            fields: ["name", "full_name"],
            limit_page_length: 200
        },
        callback: function(r) {
            let rider_options = ["-- select a rider --"];
            if (r.message && r.message.length) {
                r.message.forEach(function(rider) {
                    let display = rider.full_name || rider.name;
                    rider_options.push(display + " (" + rider.name + ")");
                });
            } else {
                rider_options.push("-- No online riders --");
            }

            let dialog = new frappe.ui.Dialog({
                title: "Alert Riders for Order Assignment",
                fields: [
                    {
                        fieldtype: "Section Break",
                        label: "Select Rider(s) to Alert"
                    },
                    {
                        fieldtype: "Select",
                        fieldname: "rider_selection_type",
                        label: "Selection Type",
                        options: "All Online Riders\nSpecific Rider (by Name)\nSpecific Rider (by ID)",
                        default: "All Online Riders",
                        reqd: 1
                    },
                    {
                        fieldtype: "Section Break",
                        fieldname: "specific_rider_section",
                        label: "Specific Rider"
                    },
                    {
                        fieldtype: "Select",
                        fieldname: "rider_name",
                        label: "Rider Name",
                        // depends_on lets Frappe handle parent-container visibility
                        depends_on: "eval:doc.rider_selection_type === 'Specific Rider (by Name)'",
                        options: rider_options.join("\n")
                    },
                    {
                        fieldtype: "Data",
                        fieldname: "rider_id",
                        label: "Rider ID",
                        depends_on: "eval:doc.rider_selection_type === 'Specific Rider (by ID)'"
                    },
                    {
                        fieldtype: "Section Break",
                        fieldname: "order_info",
                        label: "Order Information"
                    },
                    {
                        fieldtype: "Data",
                        fieldname: "order_id_display",
                        label: "Order ID",
                        read_only: 1,
                        default: frm.doc.name
                    },
                    {
                        fieldtype: "Currency",
                        fieldname: "order_amount",
                        label: "Order Amount",
                        read_only: 1,
                        default: frm.doc.total_amount_payable || 0
                    }
                ],
                primary_action_label: "Send Alert",
                primary_action: function(values) {
                    send_rider_alert(frm, values, dialog);
                }
            });
            dialog.show();
        }
    });
}

/**
 * Send rider alert via API
 */
function send_rider_alert(frm, values, dialog) {
    let rider_selection_type = "all";
    let rider_id = null;

    // Use dialog.get_value() directly — Frappe excludes hidden fields from
    // the `values` object passed to primary_action, so values.rider_name and
    // values.rider_id can be undefined even when the user filled them in.
    let selection = dialog.get_value("rider_selection_type");

    if (selection === "Specific Rider (by Name)") {
        // The Select field value is "Trilok (RIDER-260407-0004)".
        // Extract the rider's document name from inside the parentheses.
        rider_selection_type = "by_id";
        let display_val = dialog.get_value("rider_name") || "";
        let match = display_val.match(/\(([^)]+)\)$/);
        rider_id = match ? match[1] : display_val;
    } else if (selection === "Specific Rider (by ID)") {
        rider_selection_type = "by_id";
        rider_id = dialog.get_value("rider_id");
    }

    frappe.call({
        method: "sindhiapp.rider.rider_order_assignment.alert_to_rider",
        args: {
            order_id: frm.doc.name,
            rider_selection_type: rider_selection_type,
            rider_id: rider_id
        },
        callback: function(r) {
            if (r.message && (r.message.status === true || r.message.exc === null)) {
                frappe.msgprint({
                    title: "Success",
                    indicator: "green",
                    message: `Alert sent to ${r.message.data.riders_alerted} rider(s)`
                });
                dialog.hide();
                frm.reload_doc();
            } else {
                frappe.msgprint({
                    title: "Error",
                    indicator: "red",
                    message: (r.message && r.message.message) || "Failed to send alert"
                });
            }
        },
        error: function(err) {
            frappe.msgprint({
                title: "Error",
                indicator: "red",
                message: "Network error while sending alert"
            });
        }
    });
}
