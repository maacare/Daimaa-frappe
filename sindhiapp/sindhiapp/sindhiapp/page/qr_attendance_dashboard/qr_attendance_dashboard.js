frappe.pages['qr-attendance-dashboard'].on_page_load = function(wrapper) {
	var me = this;
	var page = frappe.ui.make_app_page({
		parent: wrapper,
		title: 'QR Attendance Dashboard',
		single_column: true
	});

	page.set_indicator('Loading...', 'orange');

	// Render HTML content
	$(page.body).html(`
		<div class="qr-dashboard-container">
			<div class="qr-header">
				<h1>QR Code Attendance Dashboard</h1>
				<p class="description">Share this QR code with riders to mark them online</p>
			</div>

			<div class="qr-main">
				<div class="qr-settings-box">
					<h3>Settings</h3>
					<div class="setting-item">
						<label>Status:</label>
						<span id="qr-status" class="status-badge">Loading...</span>
					</div>
					<div class="setting-item">
						<label>Valid From:</label>
						<span id="qr-valid-from">-</span>
					</div>
					<div class="setting-item">
						<label>Valid Until:</label>
						<span id="qr-valid-until">-</span>
					</div>
					<div class="setting-item">
						<label>Time Window:</label>
						<span id="time-window">-</span>
					</div>
				</div>

				<div class="qr-display-box">
					<div class="qr-image-container">
						<img id="qr-image" src="" alt="QR Code" class="qr-image" />
						<p id="qr-code-text" class="qr-code-text">-</p>
					</div>
					<button id="generate-qr-btn" class="btn btn-primary btn-lg">Generate New QR</button>
					<button id="refresh-qr-btn" class="btn btn-secondary btn-lg">Refresh Current QR</button>
				</div>
			</div>

			<div class="qr-info">
				<h3>Information</h3>
				<ul>
					<li>QR codes rotate every <span id="interval-minutes">-</span> minute(s)</li>
					<li>QR is active between <span id="start-time">-</span> and <span id="end-time">-</span></li>
					<li>Riders can scan with their mobile app camera</li>
					<li>Each scan marks the rider as "Online"</li>
				</ul>
			</div>
		</div>
	`);

	// Initialize dashboard
	init_qr_dashboard(page);
};

function init_qr_dashboard(page) {
	// Load QR settings and display
	frappe.call({
		method: 'sindhiapp.rider.qr_attendance_api.get_qr_settings_api',
		callback: function(r) {
			if (r.message) {
				const settings = r.message;
				update_settings_display(settings);
			}
		}
	});

	// Load active QR
	load_active_qr();

	// Bind button events
	document.getElementById('generate-qr-btn').addEventListener('click', function() {
		generate_new_qr();
	});

	document.getElementById('refresh-qr-btn').addEventListener('click', function() {
		load_active_qr();
	});

	// Auto-refresh every 30 seconds
	setInterval(function() {
		load_active_qr();
	}, 30000);
}

function update_settings_display(settings) {
	document.getElementById('interval-minutes').textContent = settings.qr_interval_minutes || 1;
	document.getElementById('start-time').textContent = settings.qr_start_time || '08:00';
	document.getElementById('end-time').textContent = settings.qr_end_time || '20:00';
	document.getElementById('time-window').textContent = settings.qr_start_time + " to " + settings.qr_end_time;

	if (settings.qr_valid_from) {
		document.getElementById('qr-valid-from').textContent = frappe.format(settings.qr_valid_from, {fieldtype: 'Datetime'});
	}
	if (settings.qr_valid_until) {
		document.getElementById('qr-valid-until').textContent = frappe.format(settings.qr_valid_until, {fieldtype: 'Datetime'});
	}
}

function load_active_qr() {
	frappe.call({
		method: 'sindhiapp.rider.qr_attendance_api.get_active_qr',
		callback: function(r) {
			if (r.message && r.message.type === 'success') {
				const qr = r.message;
				document.getElementById('qr-image').src = qr.qr_image;
				document.getElementById('qr-code-text').textContent = "Code: " + qr.qr_code;
				document.getElementById('qr-valid-from').textContent = qr.valid_from;
				document.getElementById('qr-valid-until').textContent = qr.valid_until;
				document.getElementById('qr-status').textContent = qr.is_within_window ? '✅ ACTIVE' : '⏸ NOT IN WINDOW';
				document.getElementById('qr-status').className = qr.is_within_window ? 'status-badge active' : 'status-badge inactive';
			} else {
				document.getElementById('qr-status').textContent = '❌ NO QR';
				document.getElementById('qr-status').className = 'status-badge none';
				document.getElementById('qr-image').src = '';
				document.getElementById('qr-code-text').textContent = 'No active QR - Generate one';
			}
		},
		error: function() {
			document.getElementById('qr-status').textContent = '❓ ERROR';
			document.getElementById('qr-status').className = 'status-badge error';
		}
	});
}

function generate_new_qr() {
	var btn = document.getElementById('generate-qr-btn');
	btn.disabled = true;
	btn.textContent = 'Generating...';

	frappe.call({
		method: 'sindhiapp.rider.qr_attendance_api.generate_daily_qr',
		callback: function(r) {
			btn.disabled = false;
			btn.textContent = 'Generate New QR';

			if (r.message && r.message.type === 'success') {
				frappe.show_alert({
					message: 'QR generated successfully!',
					indicator: 'green'
				});
				load_active_qr();
			} else {
				frappe.show_alert({
					message: r.message.message || 'Failed to generate QR',
					indicator: 'red'
				});
			}
		},
		error: function(e) {
			btn.disabled = false;
			btn.textContent = 'Generate New QR';
			frappe.show_alert({
				message: 'Error generating QR',
				indicator: 'red'
			});
		}
	});
}
