// Desk "Print" preview (/app/print/Order/<name>) opens a SECOND browser tab
// (/printview?...) when the "Print" button is clicked, which looks like the
// print page opening twice. Scoped to the Order doctype only: patch it to
// print the preview shown on screen directly instead of navigating away, so
// only one page/PDF is ever shown. Every other doctype keeps Frappe's
// original two-tab behaviour untouched.
(function () {
    "use strict";

    function patch() {
        if (!(window.frappe && frappe.ui && frappe.ui.form && frappe.ui.form.PrintView)) {
            return false;
        }

        var PrintView = frappe.ui.form.PrintView;
        if (PrintView.prototype.__sindhiapp_direct_print_patched) {
            return true;
        }

        var original_printit = PrintView.prototype.printit;

        PrintView.prototype.print_current_preview = function () {
            var $iframe = this.print_wrapper.find("iframe.print-format-container");
            var iframe_window = $iframe.get(0) && $iframe.get(0).contentWindow;
            if (iframe_window && iframe_window.print) {
                iframe_window.focus();
                iframe_window.print();
            } else {
                // fall back to the old behaviour if the preview iframe isn't ready
                this.render_page("/printview?", true);
            }
        };

        PrintView.prototype.printit = function () {
            if (!this.frm || this.frm.doctype !== "Order") {
                // any doctype other than Order: untouched core behaviour
                return original_printit.apply(this, arguments);
            }

            var me = this;

            if (cint(me.print_settings.enable_print_server)) {
                if (localStorage.getItem("network_printer")) {
                    me.print_by_server();
                } else {
                    me.network_printer_setting_dialog(function () { me.print_by_server(); });
                }
            } else if (me.get_mapped_printer().length === 1) {
                if (me.is_raw_printing()) {
                    me.get_raw_commands(function (out) {
                        frappe.ui.form
                            .qz_connect()
                            .then(function () {
                                var printer_map = me.get_mapped_printer()[0];
                                var data = [out.raw_commands];
                                var config = qz.configs.create(printer_map.printer);
                                return qz.print(config, data);
                            })
                            .then(frappe.ui.form.qz_success)
                            .catch(function (err) {
                                frappe.ui.form.qz_fail(err);
                            });
                    });
                } else {
                    frappe.show_alert(
                        {
                            message: __('PDF printing via "Raw Print" is not supported.'),
                            subtitle: __(
                                "Please remove the printer mapping in Printer Settings and try again."
                            ),
                            indicator: "info",
                        },
                        14
                    );
                }
            } else if (me.is_raw_printing()) {
                frappe.show_alert(
                    {
                        message: __("Printer mapping not set."),
                        subtitle: __(
                            "Please set a printer mapping for this print format in the Printer Settings"
                        ),
                        indicator: "warning",
                    },
                    14
                );
                me.printer_setting_dialog();
            } else {
                // was: me.render_page('/printview?', true) — opened a second tab
                me.print_current_preview();
            }
        };

        PrintView.prototype.__sindhiapp_direct_print_patched = true;
        return true;
    }

    if (!patch()) {
        var interval = setInterval(function () {
            if (patch()) clearInterval(interval);
        }, 200);
    }
})();
