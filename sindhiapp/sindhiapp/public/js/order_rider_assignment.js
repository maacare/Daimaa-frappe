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

/**
 * Rider status panel for the "Alert Riders for Order Assignment" dialog.
 *
 * The dialog itself is built in two places (the "Order-Form" Client Script and
 * show_rider_selection_popup above), so instead of editing either, we attach to
 * ANY dialog with that title when it opens and add a read-only panel showing:
 *   - Available riders (toggle ON, at store) and whether "Send Alert" will reach them
 *   - Riders out for delivery / returning to store
 */
(function () {
    if (window.__sindhi_rider_board_bound) return;
    window.__sindhi_rider_board_bound = true;

    const DIALOG_TITLE = "Alert Riders for Order Assignment";

    $(document).on("frappe.ui.Dialog:shown", function () {
        const dlg = window.cur_dialog;
        if (!dlg || dlg.title !== DIALOG_TITLE || dlg.__rider_board_added) return;
        const frm = window.cur_frm;
        if (!frm || frm.doctype !== "Order") return;
        dlg.__rider_board_added = true;

        const $panel = $(`<div class="rider-status-board" style="margin-top: var(--margin-md, 12px);">
            <div class="text-muted small">${__("Loading riders...")}</div></div>`);
        $(dlg.body).append($panel);
        load_rider_board(frm.doc.name, $panel);
    });

    function esc(v) {
        return frappe.utils.escape_html(v == null ? "" : String(v));
    }

    function load_rider_board(order_id, $panel) {
        frappe.call({
            method: "sindhiapp.rider.multi_order.get_rider_status_board",
            args: { order_id: order_id },
            callback: function (r) {
                if (!r.message) {
                    $panel.html(`<div class="text-muted small">${__("Could not load riders.")}</div>`);
                    return;
                }
                $panel.html(render_board(r.message));
                $panel.find(".rider-board-refresh").on("click", function () {
                    $panel.html(`<div class="text-muted small">${__("Loading riders...")}</div>`);
                    load_rider_board(order_id, $panel);
                });
            },
            error: function () {
                $panel.html(`<div class="text-muted small">${__("Could not load riders.")}</div>`);
            }
        });
    }

    function orders_cell(x, max_orders) {
        let txt = `${x.open_orders} / ${max_orders}`;
        if (x.order_ids && x.order_ids.length) {
            txt += `<div class="text-muted small">${esc(x.order_ids.join(", "))}${x.open_orders > x.order_ids.length ? ", ..." : ""}</div>`;
        }
        return txt;
    }

    function render_board(d) {
        const table_style = 'style="margin-bottom: 8px; font-size: 12px;"';
        const head = (title, count, color) =>
            `<div style="display:flex; align-items:center; justify-content:space-between; margin: 12px 0 6px;">
                <span class="indicator-pill ${color}">${esc(title)}: ${count}</span>
             </div>`;

        // ---- Available riders ----
        let html = `<div style="display:flex; justify-content:space-between; align-items:center;">
                <div class="small text-muted">${__("Send Alert reaches")}
                    <b>${d.available_alertable_count}</b> ${__("rider(s) for this order")}</div>
                <button class="btn btn-xs btn-default rider-board-refresh">${__("Refresh")}</button>
            </div>`;

        html += head(__("Available riders"), d.available.length, "green");
        if (!d.available.length) {
            html += `<div class="text-muted small">${__("No rider is at the store with the toggle ON.")}</div>`;
        } else {
            html += `<div style="max-height: 200px; overflow-y: auto;"><table class="table table-bordered table-condensed" ${table_style}>
                <thead><tr><th>${__("Rider")}</th><th>${__("Orders")}</th><th>${__("Alert")}</th></tr></thead><tbody>`;
            d.available.forEach(function (x) {
                const alert = x.will_be_alerted
                    ? `<span class="indicator-pill green">${__("Yes")}</span>`
                    : `<span class="indicator-pill orange">${__("No")}</span><div class="text-muted small">${esc(x.reason)}</div>`;
                html += `<tr>
                    <td><b>${esc(x.rider_name)}</b><div class="text-muted small">${esc(x.rider_id)}${x.mobile_number ? " · " + esc(x.mobile_number) : ""}</div>
                        <div class="text-muted small">${esc(x.state)}</div></td>
                    <td>${orders_cell(x, d.max_orders)}</td>
                    <td>${alert}</td></tr>`;
            });
            html += `</tbody></table></div>`;
        }

        // ---- Out for delivery ----
        html += head(__("Out for delivery"), d.out_for_delivery.length, "blue");
        if (!d.out_for_delivery.length) {
            html += `<div class="text-muted small">${__("No rider is out for delivery.")}</div>`;
        } else {
            html += `<div style="max-height: 200px; overflow-y: auto;"><table class="table table-bordered table-condensed" ${table_style}>
                <thead><tr><th>${__("Rider")}</th><th>${__("Status")}</th><th>${__("Orders")}</th></tr></thead><tbody>`;
            d.out_for_delivery.forEach(function (x) {
                const stale = x.has_stale_orders
                    ? `<div class="small" style="color: var(--red-500, #e24c4c);">${__("Has orders open since")} ${esc(frappe.datetime.str_to_user(x.oldest_open_order_at))}</div>`
                    : "";
                html += `<tr>
                    <td><b>${esc(x.rider_name)}</b><div class="text-muted small">${esc(x.rider_id)}${x.mobile_number ? " · " + esc(x.mobile_number) : ""}</div></td>
                    <td>${esc(x.state)}${x.toggle_on ? "" : `<div class="text-muted small">${__("Toggle OFF")}</div>`}${stale}</td>
                    <td>${orders_cell(x, d.max_orders)}</td></tr>`;
            });
            html += `</tbody></table></div>`;
        }

        html += `<div class="text-muted small">${__("Offline (toggle OFF)")}: ${d.offline_count}</div>`;
        return html;
    }
})();
