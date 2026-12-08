frappe.pages['rider-qr-attendance-report'].on_page_load = function(wrapper) {
	var page = frappe.ui.make_app_page({
		parent: wrapper,
		title: 'Rider QR Attendance Report',
		single_column: true
	});

	page.set_indicator('Loading...', 'orange');

	// Render HTML
	$(page.body).html(`
		<div class="attendance-report-container">
			<div class="report-header">
				<h1>QR Attendance Report</h1>
				<p>View all riders who scanned QR and marked attendance</p>
			</div>

			<div class="filters-section">
				<div class="filter-row">
					<div class="filter-group">
						<label>Select Date:</label>
						<input type="date" id="attendance-date" class="form-control" />
					</div>
					<div class="filter-group">
						<label>Search Rider:</label>
						<input type="text" id="rider-search" class="form-control" placeholder="Search by name or ID" />
					</div>
					<div class="filter-group">
						<label>Status:</label>
						<select id="status-filter" class="form-control">
							<option value="">All</option>
							<option value="attended">Attended (QR Scanned)</option>
							<option value="not_attended">Not Attended</option>
						</select>
					</div>
				</div>
				<div class="filter-actions">
					<button id="load-report-btn" class="btn btn-primary">Load Report</button>
					<button id="refresh-btn" class="btn btn-secondary">Refresh</button>
					<button id="export-btn" class="btn btn-info">Export CSV</button>
				</div>
			</div>

			<div class="stats-section">
				<div class="stat-card">
					<div class="stat-number" id="total-riders">0</div>
					<div class="stat-label">Total Riders</div>
				</div>
				<div class="stat-card">
					<div class="stat-number attended" id="attended-count">0</div>
					<div class="stat-label">✅ Attended (Scanned QR)</div>
				</div>
				<div class="stat-card">
					<div class="stat-number absent" id="absent-count">0</div>
					<div class="stat-label">❌ Not Attended</div>
				</div>
				<div class="stat-card">
					<div class="stat-number" id="attendance-rate">0%</div>
					<div class="stat-label">Attendance Rate</div>
				</div>
			</div>

			<div class="table-section">
				<h3>Attendance Details</h3>
				<div class="table-wrapper">
					<table id="attendance-table" class="table table-striped table-hover">
						<thead>
							<tr>
								<th>Rider ID</th>
								<th>Name</th>
								<th>Status</th>
								<th>QR Scanned At</th>
								<th>Toggle State</th>
								<th>Toggle Count</th>
								<th>Last Toggle</th>
								<th>Action</th>
							</tr>
						</thead>
						<tbody id="attendance-tbody">
							<tr><td colspan="8" style="text-align: center; padding: 20px;">Loading...</td></tr>
						</tbody>
					</table>
				</div>
			</div>

			<div id="rider-detail-modal" class="modal fade" tabindex="-1">
				<div class="modal-dialog modal-lg">
					<div class="modal-content">
						<div class="modal-header">
							<h5 class="modal-title">Rider Details - <span id="modal-rider-name"></span></h5>
							<button type="button" class="close" data-dismiss="modal">&times;</button>
						</div>
						<div class="modal-body">
							<div id="modal-content"></div>
						</div>
					</div>
				</div>
			</div>
		</div>
	`);

	page.set_indicator('Ready', 'green');

	// Set today's date by default
	const today = new Date().toISOString().split('T')[0];
	document.getElementById('attendance-date').value = today;

	// Event listeners
	$('#load-report-btn').click(function() {
		load_attendance_report();
	});

	$('#refresh-btn').click(function() {
		load_attendance_report();
	});

	$('#export-btn').click(function() {
		export_to_csv();
	});

	$('#rider-search').on('keyup', function() {
		filter_table();
	});

	$('#status-filter').on('change', function() {
		filter_table();
	});

	// Auto-refresh every 60 seconds
	setInterval(function() {
		load_attendance_report();
	}, 60000);

	// Load on page load
	load_attendance_report();
};

function load_attendance_report() {
	const attendance_date = document.getElementById('attendance-date').value;

	frappe.call({
		method: 'sindhiapp.rider.qr_attendance_api.get_qr_attendance_report',
		args: {
			attendance_date: attendance_date
		},
		callback: function(r) {
			if (r.message && r.message.type === 'success') {
				display_attendance_data(r.message);
				update_stats(r.message);
			} else {
				frappe.show_alert({
					message: r.message?.message || 'Failed to load attendance report',
					indicator: 'red'
				});
			}
		},
		error: function() {
			frappe.show_alert({
				message: 'Error loading attendance report',
				indicator: 'red'
			});
		}
	});
}

function display_attendance_data(data) {
	const tbody = document.getElementById('attendance-tbody');
	const riders = data.riders || [];

	if (riders.length === 0) {
		tbody.innerHTML = '<tr><td colspan="8" style="text-align: center; padding: 20px;">No attendance records found</td></tr>';
		return;
	}

	const rows = riders.map(rider => {
		const status = rider.is_attended === 1 ? '✅ Attended' : '❌ Not Attended';
		const status_class = rider.is_attended === 1 ? 'status-attended' : 'status-not-attended';
		const toggle_state = rider.is_active === 1 ? '<span class="badge badge-success">ON</span>' : '<span class="badge badge-danger">OFF</span>';
		const qr_time = rider.qr_verified_at ? format_datetime(rider.qr_verified_at) : '-';
		const last_toggle = rider.last_toggle_at ? format_datetime(rider.last_toggle_at) : '-';

		return `
			<tr class="attendance-row" data-attended="${rider.is_attended}">
				<td><strong>${rider.name}</strong></td>
				<td>${rider.rider_name || '-'}</td>
				<td><span class="${status_class}">${status}</span></td>
				<td>${qr_time}</td>
				<td>${toggle_state}</td>
				<td><span class="badge badge-info">${rider.toggle_count || 0}</span></td>
				<td>${last_toggle}</td>
				<td>
					<button class="btn btn-sm btn-info" onclick="show_rider_detail('${rider.name}')">View Details</button>
				</td>
			</tr>
		`;
	}).join('');

	tbody.innerHTML = rows;
}

function update_stats(data) {
	const total = data.total_riders || 0;
	const attended = data.attended_count || 0;
	const absent = data.not_attended_count || 0;
	const rate = total > 0 ? Math.round((attended / total) * 100) : 0;

	document.getElementById('total-riders').textContent = total;
	document.getElementById('attended-count').textContent = attended;
	document.getElementById('absent-count').textContent = absent;
	document.getElementById('attendance-rate').textContent = rate + '%';
}

function filter_table() {
	const search_text = document.getElementById('rider-search').value.toLowerCase();
	const status_filter = document.getElementById('status-filter').value;
	const rows = document.querySelectorAll('#attendance-table tbody tr');

	rows.forEach(row => {
		const rider_id = row.cells[0].textContent.toLowerCase();
		const rider_name = row.cells[1].textContent.toLowerCase();
		const attended = row.getAttribute('data-attended');

		const matches_search = rider_id.includes(search_text) || rider_name.includes(search_text);
		const matches_status = !status_filter ||
			(status_filter === 'attended' && attended === '1') ||
			(status_filter === 'not_attended' && attended === '0');

		row.style.display = (matches_search && matches_status) ? '' : 'none';
	});
}

function show_rider_detail(rider_id) {
	frappe.call({
		method: 'sindhiapp.rider.qr_attendance_api.get_rider_attendance_details',
		args: {
			rider_id: rider_id,
			attendance_date: document.getElementById('attendance-date').value
		},
		callback: function(r) {
			if (r.message && r.message.type === 'success') {
				const data = r.message;
				const attendance_date = document.getElementById('attendance-date').value;
				document.getElementById('modal-rider-name').textContent = `${data.first_name || ''} ${data.last_name || ''}`.trim();

				const html = `
					<div class="detail-grid">
						<div class="detail-row">
							<label>Rider ID:</label>
							<span><strong>${data.name}</strong></span>
						</div>
						<div class="detail-row">
							<label>Email:</label>
							<span>${data.email || '-'}</span>
						</div>
						<div class="detail-row">
							<label>Mobile:</label>
							<span>${data.mobile_number || '-'}</span>
						</div>
						<div class="detail-row">
							<label>Date:</label>
							<span>${attendance_date}</span>
						</div>
						<div class="detail-row">
							<label>QR Scanned At:</label>
							<span>${data.qr_verified_at ? format_datetime(data.qr_verified_at) : '<span style="color:#999;">Not scanned on this date</span>'}</span>
						</div>
						<div class="detail-row">
							<label>Currently Online:</label>
							<span>${data.is_online === 1 ? '🟢 Yes' : '🔴 No'}</span>
						</div>
						<div class="detail-row">
							<label>Current Toggle State:</label>
							<span>${data.is_active === 1 ? '<span class="badge badge-success">ON</span>' : '<span class="badge badge-danger">OFF</span>'}</span>
						</div>
						<div class="detail-row">
							<label><strong>Total Toggles on ${attendance_date}:</strong></label>
							<span><strong style="font-size: 16px; color: #1e7e34;">${data.toggle_count || 0}</strong></span>
						</div>
						<div class="detail-row">
							<label>Last Toggle:</label>
							<span>${data.last_toggle_at ? format_datetime(data.last_toggle_at) : '-'}</span>
						</div>
					</div>

					<div style="margin-top: 25px; border-top: 2px solid #ddd; padding-top: 20px;">
						<h5 style="margin-bottom: 15px; color: #333;"><strong>📊 Toggle History for ${attendance_date}</strong></h5>
						<div id="toggle-timeline" style="max-height: 300px; overflow-y: auto; border: 1px solid #e0e0e0; border-radius: 4px; padding: 10px;"></div>
					</div>
				`;

				document.getElementById('modal-content').innerHTML = html;

				// Load toggle history with better formatting
				if (data.toggle_history && data.toggle_history.length > 0) {
					const timeline = data.toggle_history.map((event, idx) => {
						const badge_class = event.toggle_state === 'ON' ? 'badge-success' : 'badge-danger';
						const icon = event.toggle_state === 'ON' ? '🟢' : '🔴';
						return `
							<div style="display: flex; align-items: center; padding: 10px 8px; border-bottom: 1px solid #f0f0f0; gap: 12px;">
								<span style="flex: 0 0 40px; text-align: center; font-weight: 500; color: #666;">${idx + 1}.</span>
								<span style="flex: 1; font-family: monospace; font-weight: 500; color: #333;">${event.timestamp}</span>
								<span class="badge ${badge_class}" style="flex: 0 0 60px; text-align: center;">${icon} ${event.toggle_state}</span>
							</div>
						`;
					}).join('');
					document.getElementById('toggle-timeline').innerHTML = timeline;
				} else {
					document.getElementById('toggle-timeline').innerHTML = '<p style="color: #999; text-align: center; padding: 20px;">No toggle events recorded for this date</p>';
				}

				// Set modal title with date
				$('#rider-detail-modal .modal-title').html(`Rider Details - <span id="modal-rider-name"></span> <small style="color: #666;">(${attendance_date})</small>`);
				$('#rider-detail-modal').modal('show');
			} else {
				frappe.show_alert({
					message: r.message?.message || 'Failed to load rider details',
					indicator: 'red'
				});
			}
		},
		error: function() {
			frappe.show_alert({
				message: 'Error loading rider details',
				indicator: 'red'
			});
		}
	});
}

function export_to_csv() {
	const rows = document.querySelectorAll('#attendance-table tbody tr');
	let csv = 'Rider ID,Name,Status,QR Scanned At,Toggle State,Toggle Count,Last Toggle\n';

	rows.forEach(row => {
		if (row.style.display !== 'none') {
			const cells = row.querySelectorAll('td');
			const rider_id = cells[0].textContent;
			const name = cells[1].textContent;
			const status = cells[2].textContent;
			const qr_time = cells[3].textContent;
			const toggle_state = cells[4].textContent.replace(/<[^>]*>/g, '');
			const toggle_count = cells[5].textContent;
			const last_toggle = cells[6].textContent;

			csv += `"${rider_id}","${name}","${status}","${qr_time}","${toggle_state}","${toggle_count}","${last_toggle}"\n`;
		}
	});

	// Download CSV
	const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
	const link = document.createElement('a');
	link.href = URL.createObjectURL(blob);
	link.download = `attendance-report-${document.getElementById('attendance-date').value}.csv`;
	link.click();

	frappe.show_alert({
		message: 'Report exported successfully',
		indicator: 'green'
	});
}

function format_datetime(datetime_str) {
	if (!datetime_str) return '-';
	try {
		const dt = new Date(datetime_str);
		return dt.toLocaleString('en-IN', {
			year: '2-digit',
			month: '2-digit',
			day: '2-digit',
			hour: '2-digit',
			minute: '2-digit'
		});
	} catch (e) {
		return datetime_str;
	}
}
