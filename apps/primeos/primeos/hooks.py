app_name = "primeos"
app_title = "Prime OS"
app_publisher = "Prime Lands PLC"
app_description = "Prime Group / Prime Lands PLC real-estate ERP extensions for Frappe and ERPNext"
app_email = "engineering@primelands.lk"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "primeos",
# 		"logo": "/assets/primeos/logo.png",
# 		"title": "Prime OS",
# 		"route": "/primeos",
# 		"has_permission": "primeos.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/primeos/css/primeos.css"
# app_include_js = "/assets/primeos/js/primeos.js"

# include js, css files in header of web template
# web_include_css = "/assets/primeos/css/primeos.css"
# web_include_js = "/assets/primeos/js/primeos.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "primeos/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "primeos/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# The bare address opens PRIME OS. Without this, Frappe shows its own sign-in page to a guest and its
# own account page to somebody signed in. Not a permanent redirect: browsers would keep that for good.
home_page = "prime-os"
website_redirects = [{"source": "/", "target": "/prime-os", "redirect_http_status": 302}]

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "primeos.utils.jinja_methods",
# 	"filters": "primeos.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "primeos.install.before_install"
after_install = "primeos.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "primeos.uninstall.before_uninstall"
# after_uninstall = "primeos.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "primeos.utils.before_app_install"
# after_app_install = "primeos.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "primeos.utils.before_app_uninstall"
# after_app_uninstall = "primeos.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "primeos.build.after_build"

# To hook into the build process of other apps
# The list of apps being built is passed as an argument

# after_app_build = "primeos.build.after_app_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "primeos.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["primeos.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# The platform's list of businesses: out of reach on a business's own site whatever roles a
# person holds there, and on the platform's site for anyone but a platform admin.
permission_query_conditions = {
	# what the business's subscription does not include (plans.py)
	"*": ["primeos.plans.query_conditions", "primeos.prime_os.staff.query_conditions"],
	# hidden projects and what stands in them
	**{d: "primeos.property.hidden.conditions" for d in ("Project", "Property Unit", "Unit Type", "Construction Milestone", "Site Progress Report", "BOQ")},
	"Tenant": "primeos.saas_platform.api.tenant_query_conditions",
	"Platform Enquiry": "primeos.saas_platform.api.tenant_query_conditions",
	"Tenant Check Run": "primeos.saas_platform.api.tenant_query_conditions",
	"Support Ticket": "primeos.saas_platform.api.tenant_query_conditions",
	"Support Mailbox": "primeos.saas_platform.api.tenant_query_conditions",
}
has_permission = {
	"*": ["primeos.plans.has_permission", "primeos.prime_os.staff.has_permission"],
	"Tenant": "primeos.saas_platform.api.tenant_has_permission",
	"File": "primeos.accounts_desk.receipts.has_permission",
	"Platform Enquiry": "primeos.saas_platform.api.tenant_has_permission",
	"Tenant Check Run": "primeos.saas_platform.api.tenant_has_permission",
	"Support Ticket": "primeos.saas_platform.api.tenant_has_permission",
	"Support Mailbox": "primeos.saas_platform.api.tenant_has_permission",
}

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# ERPNext settings PRIME OS relies on (see install.py), re-applied after every migrate.
after_migrate = ["primeos.install.after_migrate"]

# PRIME OS's fields and permissions on ERPNext's own doctypes. They travel with the app, so a new
# tenant site gets exactly what an upgraded one has (see DECISIONS.md, SaaS). Fixtures load after
# after_install, which has already made the roles the permissions name.
fixtures = [
	{
		"dt": "Custom Field",
		"filters": [
			[
				"name",
				"in",
				[
					"Budget-primeos_limit",
					"Contract-company",
					"Issue-prime_property_unit",
					"Lead-prime_enquiry",
					"Lead-prime_marketing_link",
					"Lead-prime_project",
					"Leave Application-prime_answer",
					"Payment Entry-prime_installment_row",
					"Payment Entry-prime_sale_payment_plan",
					"Lead-prime_unit_interest",
					"Project-budget_approved_by",
					"Project-budget_approved_on",
					"Project-budget_lines",
					"Project-budget_remarks",
					"Project-budget_status",
					"Project-land_parcel",
					"Project-plan_documents",
					"Project-prime_budget_column_break",
					"Project-prime_budget_section",
					"Project-prime_plans_section",
					"Project-prime_plate",
					"Project-prime_sunlight",
					"Project-total_budget",
					"Supplier-is_contractor",
					"Supplier-license_no",
					"Supplier-trade",
					"Warehouse-project",
				],
			]
		],
	},
	{"dt": "Custom DocPerm", "filters": [["parent", "in", ["Contract", "Issue"]]]},
]

doc_events = {
	"*": {
		"before_validate": "primeos.prime_os.access.guard_company_scope",
	},
	"Company": {
		"before_insert": "primeos.plans.one_company",
	},
	"Contract": {
		"validate": "primeos.prime_os.legal.check_signature",
		"before_update_after_submit": "primeos.prime_os.legal.check_signature",
	},
	"Payment Entry": {
		"validate": "primeos.prime_os.collections.guard_tags",
		"on_submit": "primeos.prime_os.collections.receipt_submitted",
		"on_cancel": "primeos.prime_os.collections.receipt_cancelled",
	},
	"GL Entry": {"on_submit": "primeos.accounts_desk.budgets.check_limit"},
	"File": {"validate": "primeos.accounts_desk.receipts.keep_with_entry"},
	"Project": {
		"validate": [
			"primeos.prime_os.project_budget.validate_project_budget",
			"primeos.land.doctype.land_parcel.land_parcel.check_project_parcel",
		],
		"on_update": "primeos.land.doctype.land_parcel.land_parcel.link_project_parcel",
		"on_trash": ["primeos.sales_pipeline.meeting.let_go_of_project", "primeos.sales_pipeline.answers.forget_project"],
	},
	"Employee": {"validate": "primeos.prime_os.staff.check_sign_in", "on_update": "primeos.prime_os.staff.sign_in_joined"},
	"Leave Application": {"validate": "primeos.prime_os.staff.check_request"},
	"Lead": {
		"validate": "primeos.prime_os.crm_report.validate_lead",
		"on_update": "primeos.sales_pipeline.follow_up.lead_changed",
		"on_trash": "primeos.sales_pipeline.meeting.forget_lead",
	},
	"Customer": {"on_trash": ["primeos.sales_pipeline.assistant.forget", "primeos.prime_os.reminders.forget", "primeos.property.offer.forget_customer"]},
	"Sale Payment Plan": {"on_trash": "primeos.prime_os.reminders.forget"},
	"Buyer Link": {"on_trash": ["primeos.sales_pipeline.assistant.forget", "primeos.property.family.forget_link"]},
	"Client Meeting": {
		"on_trash": "primeos.sales_pipeline.follow_up.forget_meeting",
	},
}

# Scheduled Tasks
# ---------------

scheduler_events = {
	# the support mailbox: does nothing on a business's own site, nor before one is set up
	"cron": {
		"*/5 * * * *": ["primeos.saas_platform.support_mail.run"],
		# My Workspace: a word in the bell before work begins, in the site's own time
		"30 6 * * *": ["primeos.prime_os.morning.send"],
	},
	# the Management Panel: tells whoever is responsible for work that has been missed
	"hourly": ["primeos.prime_os.watch.notify"],
	"daily": [
		"primeos.currency_sync.sync_exchange_rates",
		"primeos.sales_pipeline.doctype.reservation.reservation.expire_lapsed",
		"primeos.automation.run_daily_alerts",
	],
}

# Testing
# -------

# before_tests = "primeos.install.before_tests"

# Overriding Methods
# ------------------------------
#
# the framework's ways to staff records that ask nobody's leave (prime_os/staff.py)
override_whitelisted_methods = {
	"frappe.utils.global_search.search": "primeos.prime_os.staff.search",
	"hrms.hr.page.organizational_chart.organizational_chart.get_children": "primeos.prime_os.staff.chart",
	"hrms.utils.hierarchy_chart.get_all_nodes": "primeos.prime_os.staff.whole_chart",
	"erpnext.controllers.queries.employee_query": "primeos.prime_os.staff.pick",
}
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "primeos.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "primeos.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# a payment plan may be deleted though a private link once showed it; the page then shows the price alone
# a client sheet goes with its lead, and lets go of a home or a project that is deleted
ignore_links_on_delete = [
	"Buyer Link", "Client Meeting", "Meeting Follow-up", "Sales Answer", "Buyer Contact", "Hold Request", "Home Offer", "Family Opinion", "Home Look", "Payment Reminder",
	"Marketing Link",
]

# Request Events
# ----------------
before_request = ["primeos.plans.check_request"]
# after_request = ["primeos.utils.after_request"]

# Job Events
# ----------
# before_job = ["primeos.utils.before_job"]
# after_job = ["primeos.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"primeos.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []


# The PRIME OS single-page app owns every path under /prime-os, so a bookmarked or
# refreshed page (e.g. /prime-os/studio) loads the app instead of a 404.
website_route_rules = [
	{"from_route": "/prime-os/<path:app_path>", "to_route": "prime-os"},
]
