
from . import __version__ as app_version

app_name = "sindhiapp"
app_title = "Sindhiapp"
app_publisher = "Akshat Sharma"
app_description = "React App"
app_icon = "octicon octicon-file-directory"
app_color = "grey"
app_email = "akshat@katsamsoft.com"
app_license = "MIT"
app_logo_url = "/assets/sindhiapp/images/transparent-icon.png"

# Includes in <head>
# ------------------
website_context = {
	"favicon": 	"/assets/sindhiapp/images/Maa_png.jpg",
	"splash_image": "/assets/sindhiapp/images/transparent-icon.png"
}

# include js, css files in header of desk.html
app_include_css = [
	"/assets/sindhiapp/css/sindhiapp.css",
	"/assets/sindhiapp/css/qr_attendance_dashboard.css",
	"/assets/sindhiapp/css/rider_qr_attendance_report.css"
]
app_include_js = [
	"/assets/sindhiapp/js/sindhiapp.js",
	"/assets/sindhiapp/js/hide_comment_edit.js",
	"/assets/sindhiapp/js/print_direct.js",
	"/assets/sindhiapp/js/order_delivery_slot.js"
]

# include js, css files in header of web template
# web_include_css = "/assets/sindhiapp/css/sindhiapp.css"
# web_include_js = "/assets/sindhiapp/js/sindhiapp.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "sindhiapp/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doctype_js = {
	"Customer": "public/js/customer_wallet.js",
	"Order": ["public/js/order_rating.js", "public/js/order_rider_assignment.js"],
	"Delivery_History": "public/js/delivery_history.js"
}

# Fixtures — auto-imported on bench migrate
fixtures = []
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
#	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Installation
# ------------

# before_install = "sindhiapp.install.before_install"
# after_install = "sindhiapp.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "sindhiapp.uninstall.before_uninstall"
# after_uninstall = "sindhiapp.uninstall.after_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "sindhiapp.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
permission_query_conditions = {
	"Order": "sindhiapp.api.order_permission",
}
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
	"Product Master": {
		"after_insert": [
			"sindhiapp.custom_api.sales_price_for_product",
			"sindhiapp.custom_api.update_typesense_collection",
			"sindhiapp.custom_api.search_product_name_set"
		],
		"on_update": [
			"sindhiapp.custom_api.search_product_name_set",
			"sindhiapp.custom_api.update_typesense_collection"
		]
        # "on_update":"sindhiapp.custom_api.price_update"
	},
    "Customer Notification":{
      "on_submit":"sindhiapp.firebase.send_notification_on_submit"  
	},
	"Upload Prescription": {
		"on_submit":"sindhiapp.api.update_carts",
        "on_update":"sindhiapp.firebase.reject_upload_pres",
	},
	"Active Cart":{
		"on_update":"sindhiapp.api.product_api",
		"after_insert":"sindhiapp.api.product_api",
		"on_update":"sindhiapp.api.active_cart_amounts",
		"after_insert":"sindhiapp.api.active_cart_amounts",

	},
	"Refill Schedule Order":{
		# "on_update":"sindhiapp.api.refill_order",
		"on_update":"sindhiapp.api.refill_amounts",
		# "after_insert":"sindhiapp.api.refill_amounts",
	},
	"Delivery Trip":{
		"after_insert":"sindhiapp.new_api2.workflow_state_change",
		# "on_update":"sindhiapp.new_api2.workflow_state_change",
		# "on_update":"sindhiapp.new_api2.delivery_trip_amounts",
	},
	"Delivery Boys":{
		"after_insert":"sindhiapp.custom_api.delivery_user_crt"
	},
	"Order":{
		"after_insert":["sindhiapp.custom_doc_events.order_event_stage","sindhiapp.payments.create_rp_order_id","sindhiapp.wallet_referral_events.handle_order_wallet_referral","sindhiapp.marg.marg_order_push.enqueue_push_to_marg"],
		"on_update":["sindhiapp.custom_doc_events.order_event_stage","sindhiapp.wallet_referral_events.handle_order_wallet_referral","sindhiapp.marg.marg_inventory_sync.handle_order_inventory_on_workflow"],
		"doc_workflow_action": "sindhiapp.rider.rider_order_assignment.handle_workflow_action"
	},
	"Product Category":{
		"autoname": "sindhiapp.custom_api.autoname_call",
		"on_update": "sindhiapp.custom_api.sales_percentage_data"
	},
	"Schedule Appointment":{
		"on_submit": "sindhiapp.firebase.p_app_ready_not",
	},
	"Registered Doctors":{
		"after_insert": "sindhiapp.custom_api.doctor_user_create",
	},
	"Pharma Notification":{
		"after_insert":"sindhiapp.firebase.send_notifications",
	},
	"Rider":{
		"autoname": "sindhiapp.rider.rider_api.autoname_rider",
		"after_insert":"sindhiapp.rider.rider_earnings_api.create_rider_earnings_on_insert",
		"on_update":"sindhiapp.rider.rider_earnings_api.sync_rider_earnings_on_status_change"
	},
	"Order Feedback": {
		"after_insert": "sindhiapp.custom_doc_events.recalculate_rider_overall_rating",
		"on_update": "sindhiapp.custom_doc_events.recalculate_rider_overall_rating"
	}
}


# Scheduled Tasks
# ---------------

scheduler_events = {
# 	"all": [
# 		"sindhiapp.tasks.all"
# 	],
	"daily": [
		"sindhiapp.api.refill_order",
		"sindhiapp.rider.rider_earnings_api.sync_active_riders_to_earnings",
		"sindhiapp.rider.rate_card_scheduler.auto_rollover_rate_card",
		"sindhiapp.rider.rate_card_scheduler.activate_current_week_rate_card"
	],
	"hourly": [
		"sindhiapp.api.refill_order",
		"sindhiapp.sindhiapp.doctype.rider_payout.rider_payout.auto_generate_draft_payouts"
	],
    "cron":{
        "0 3 20 * *":[
            "sindhiapp.custom_api.run_cron_for_search",
		],
		"*/2 * * * *":[
			"sindhiapp.custom_api.check_product_master_and_notify",
		],
		"0 * * * *": [
			"sindhiapp.firebase.process_recurring_notifications"
		],
		"20 18 * * *": [
            "sindhiapp.custom_api.auto_create_repeat_cart_for_customers"
        ],
		"0 8 * * *": [
			"sindhiapp.subscription_api.auto_sync_subscription_deliveries"
		],
		"*/30 * * * *": [
            "sindhiapp.custom_api.check_otp_last_30_min"
        ],
		"* * * * *": [
			"sindhiapp.rider.qr_attendance_api.rotate_qr_codes",
			"sindhiapp.rider.qr_attendance_api.reset_riders_end_of_day",
			"sindhiapp.rider.payment_qr_api.expire_payment_sessions"
		],
		# --- Marg ERP Integration (POC) ---
		"0 */4 * * *": [
			"sindhiapp.marg.marg_product_sync.sync_products_from_marg"
		],
		"*/10 * * * *": [
			"sindhiapp.marg.marg_inventory_sync.check_dispatch_status"
		],
		# --- End-of-week: lock cash wallets then complete payouts at 23:59 ---
		"59 23 * * *": [
			"sindhiapp.rider.cash_wallet_api.auto_lock_and_refresh_cash_wallets_end_of_week",
			"sindhiapp.rider.payout_api.auto_complete_week_payouts"
		]


	},
# 	"weekly": [
# 		"sindhiapp.tasks.weekly"
# 	]
# 	"monthly": [
# 		"sindhiapp.tasks.monthly"
# 	]
}

# Testing
# -------

# before_tests = "sindhiapp.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "sindhiapp.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "sindhiapp.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]


# User Data Protection
# --------------------

user_data_fields = [
	{
		"doctype": "{doctype_1}",
		"filter_by": "{filter_by}",
		"redact_fields": ["{field_1}", "{field_2}"],
		"partial": 1,
	},
	{
		"doctype": "{doctype_2}",
		"filter_by": "{filter_by}",
		"partial": 1,
	},
	{
		"doctype": "{doctype_3}",
		"strict": False,
	},
	{
		"doctype": "{doctype_4}"
	}
]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"sindhiapp.auth.validate"
# ]

# Translation
# --------------------------------

# Make link fields search translated document names for these DocTypes
# Recommended only for DocTypes which have limited documents with untranslated names
# For example: Role, Gender, etc.
# translated_search_doctypes = []
