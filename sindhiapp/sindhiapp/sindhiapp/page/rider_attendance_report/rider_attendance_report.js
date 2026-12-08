frappe.pages['rider-attendance-report'].on_page_load = function(wrapper) {
	var page = frappe.ui.make_app_page({
		parent: wrapper,
		title: 'Rider Attendance Report',
		single_column: true
	});

	page.set_indicator('Loading...', 'orange');
	var html = '<div class="attendance-container" style="padding: 15px;"><h2>Rider Attendance Report</h2>';
	html += '<p style="color: #666; margin-bottom: 20px;">View all riders attendance with full timeline</p>';
	html += '<div style="margin-bottom: 20px; display: flex; gap: 10px; flex-wrap: wrap;">';
	html += '<div><label style="display: block; margin-bottom: 5px; font-weight: bold;">Date:</label>';
	html += '<input type="date" id="attendance_date" class="form-control" style="width: 150px;" /></div>';
	html += '<div><label style="display: block; margin-bottom: 5px; font-weight: bold;">Search:</label>';
	html += '<input type="text" id="search_rider" class="form-control" placeholder="Rider ID or Name" style="width: 200px;" /></div>';
	html += '<div><label style="display: block; margin-bottom: 5px; font-weight: bold;">Status:</label>';
	html += '<select id="status_filter" class="form-control" style="width: 150px;"><option value="">All</option><option value="online">Online</option><option value="offline">Offline</option><option value="no-qr">No QR</option></select></div>';
	html += '<div style="margin-top: 21px;"><button id="load_btn" class="btn btn-primary">Load</button>';
	html += '<button id="refresh_btn" class="btn btn-secondary">Refresh</button></div></div>';
	html += '<div style="margin-bottom: 15px;"><span style="display: inline-block; margin-right: 20px;"><strong>Total:</strong> <span id="total_count">0</span></span>';
	html += '<span style="display: inline-block; margin-right: 20px; color: #28a745;"><strong>Online:</strong> <span id="online_count">0</span></span>';
	html += '<span style="display: inline-block; margin-right: 20px; color: #dc3545;"><strong>Offline:</strong> <span id="offline_count">0</span></span>';
	html += '<span style="display: inline-block;"><strong>No QR:</strong> <span id="noqr_count">0</span></span></div>';
	html += '<table id="attendance_table" class="table table-striped" style="width: 100%; border: 1px solid #ddd;"><thead style="background-color: #f8f9fa;">';
	html += '<tr><th style="padding: 10px;">Rider ID</th><th style="padding: 10px;">Name</th><th style="padding: 10px;">Status</th>';
	html += '<th style="padding: 10px;">QR Attended</th><th style="padding: 10px;">Toggle State</th><th style="padding: 10px;">QR Scanned At</th>';
	html += '<th style="padding: 10px;">Toggle Count</th><th style="padding: 10px;">Last Toggle</th><th style="padding: 10px;">Action</th></tr></thead>';
	html += '<tbody id="table_body"><tr><td colspan="9" style="text-align: center; padding: 20px;">Loading...</td></tr></tbody></table></div>';
	$(page.body).html(html);
	page.set_indicator('Ready', 'green');

	document.getElementById('attendance_date').valueAsDate = new Date();
	document.getElementById('load_btn').addEventListener('click', load_report);
	document.getElementById('refresh_btn').addEventListener('click', load_report);
	document.getElementById('search_rider').addEventListener('keyup', filter_table);
	document.getElementById('status_filter').addEventListener('change', filter_table);

	setInterval(load_report, 30000);
	load_report();
};

function load_report() {
	var att_date = document.getElementById('attendance_date').value;
	frappe.call({
		method: 'sindhiapp.rider.qr_attendance_api.get_all_riders_attendance',
		args: { attendance_date: att_date },
		callback: function(r) {
			if (r.message && r.message.riders) {
				display_table(r.message.riders);
				update_stats(r.message.riders);
			}
		}
	});
}

function display_table(riders) {
	var tbody = document.getElementById('table_body');
	var html = '';

	if (!riders || riders.length === 0) {
		tbody.innerHTML = '<tr><td colspan="9" style="text-align: center; padding: 20px;">No riders found</td></tr>';
		return;
	}

	riders.forEach(function(r) {
		var status = r.is_online === 1 ? '🟢 Online' : '🔴 Offline';
		var attended = r.is_attended === 1 ? '✅ Yes' : '❌ No';
		var toggle = r.is_active === 1 ? '<span style="background: #28a745; color: white; padding: 3px 8px; border-radius: 3px;">ON</span>' : '<span style="background: #dc3545; color: white; padding: 3px 8px; border-radius: 3px;">OFF</span>';
		var qr_time = r.qr_verified_at ? r.qr_verified_at.substring(0, 19) : '-';
		var last_toggle = r.last_toggle_at ? r.last_toggle_at.substring(0, 19) : '-';

		html += '<tr data-rider-id="' + r.rider_id + '" data-status="' + (r.is_online ? 'online' : r.is_attended ? 'offline' : 'no-qr') + '">';
		html += '<td style="padding: 10px;"><strong>' + r.rider_id + '</strong></td>';
		html += '<td style="padding: 10px;">' + (r.rider_name || '-') + '</td>';
		html += '<td style="padding: 10px;">' + status + '</td>';
		html += '<td style="padding: 10px;">' + attended + '</td>';
		html += '<td style="padding: 10px;">' + toggle + '</td>';
		html += '<td style="padding: 10px;">' + qr_time + '</td>';
		html += '<td style="padding: 10px;"><span style="background: #0066cc; color: white; padding: 3px 8px; border-radius: 3px;">' + (r.toggle_count || 0) + '</span></td>';
		html += '<td style="padding: 10px;">' + last_toggle + '</td>';
		html += '<td style="padding: 10px;"><button class="btn btn-sm btn-info" onclick="view_timeline(\'' + r.rider_id + '\')">View</button></td>';
		html += '</tr>';
	});

	tbody.innerHTML = html;
}

function update_stats(riders) {
	var total = riders.length;
	var online = riders.filter(r => r.is_online === 1).length;
	var offline = riders.filter(r => r.is_online === 0 && r.is_attended === 1).length;
	var noqr = riders.filter(r => r.is_attended === 0).length;

	document.getElementById('total_count').textContent = total;
	document.getElementById('online_count').textContent = online;
	document.getElementById('offline_count').textContent = offline;
	document.getElementById('noqr_count').textContent = noqr;
}

function filter_table() {
	var search = document.getElementById('search_rider').value.toLowerCase();
	var status = document.getElementById('status_filter').value;
	var rows = document.querySelectorAll('#table_body tr');

	rows.forEach(function(row) {
		var rider_id = row.getAttribute('data-rider-id') || '';
		var name = row.cells[1].textContent.toLowerCase();
		var row_status = row.getAttribute('data-status') || '';

		var match_search = rider_id.toLowerCase().includes(search) || name.includes(search);
		var match_status = !status || row_status === status;

		row.style.display = (match_search && match_status) ? '' : 'none';
	});
}

function view_timeline(rider_id) {
	var att_date = document.getElementById('attendance_date').value;

	frappe.call({
		method: 'sindhiapp.rider.qr_attendance_api.get_rider_attendance_timeline',
		args: { rider_id: rider_id, attendance_date: att_date },
		callback: function(r) {
			if (r.message) {
				show_timeline_modal(r.message);
			}
		}
	});
}

function show_timeline_modal(data) {
	var events_html = '';
	if (data.timeline && data.timeline.length > 0) {
		data.timeline.forEach(e => {
			events_html += '
