frappe.query_reports["Monthly Product Report"] = {
    onload: function(report) {
        // Only set defaults if filters are not already set
        const today = frappe.datetime.get_today();
        const firstDay = frappe.datetime.month_start(today);

        if (!report.get_filter_value('from_date')) {
            report.set_filter_value('from_date', firstDay);
        }
        if (!report.get_filter_value('to_date')) {
            report.set_filter_value('to_date', today);
        }
    }
};
