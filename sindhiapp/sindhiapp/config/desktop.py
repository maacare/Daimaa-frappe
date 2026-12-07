from frappe import _

def get_data():
	return [
		{
			"module_name": "Sindhiapp",
			"color": "grey",
			"icon": "octicon octicon-file-directory",
			"type": "module",
			"label": _("Sindhiapp")
			
		},
		{
			"module_name": "Others",
			"color": "blue",
			"icon": "octicon octicon-gear",
			"type": "module",
			"label": _("Others")
		}
	]
