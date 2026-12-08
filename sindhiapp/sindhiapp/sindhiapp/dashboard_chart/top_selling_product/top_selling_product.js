frappe.dashboards.chart_sources["Top Selling Product"] = {
	method: "erpnext.stock.dashboard_chart_source.top_selling_product.top_selling_product.get",
	filters: [
		{
			fieldname: "product",
			label: __("Product"),
			fieldtype: "Link",
			options: "Product",
			// default: frappe.defaults.get_user_default("Product")
		}
	]
};