frappe.query_reports["Product"] = {
	"filters": [
		// {
		// 	"fieldname": "order_id",
		// 	"label": __("Order ID"),
		// 	"fieldtype": "Link",
		// 	"options": "Order",
		// }
		{
			"fieldname": "parent_cat",
			"label":__("Parent Category"),
			"fieldtype": "Link",
			"options": "Product Category"
		},
        {
			"fieldname": "sub_cat",
			"label":__("Sub Category"),
			"fieldtype": "Link",
			"options": "Product Category"
		},
        {
			"fieldname": "child_cat",
			"label":__("Child Category"),
			"fieldtype": "Link",
			"options": "Product Category"
		},
        {
			"fieldname": "product_id",
			"label":__("Product ID"),
			"fieldtype": "Link",
			"options": "Product Master"
		},
        {
			"fieldname": "brand_name",
			"label":__("Brand Name"),
			"fieldtype": "Link",
			"options": "Brand Master"
		},
	]
};
