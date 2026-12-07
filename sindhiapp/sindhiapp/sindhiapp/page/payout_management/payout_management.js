frappe.pages['payout-management'].on_page_load = function(wrapper) {
	var page = frappe.ui.make_app_page({
		parent: wrapper,
		title: 'Payout Management',
		single_column: true
	});

	frappe.require('assets/sindhiapp/css/payout_management.css');
	new PayoutManagement(page);
}

class PayoutManagement {
	constructor(page) {
		this.page = page;
		this.wrapper = $(page.body);
		this.payouts = [];
		this.riders = [];
		this.pagination = { page: 1, page_size: 20, total: 0, total_pages: 0 };
		this.filters = { search: '', status: '', city: '', period: '', month: '', payment_method: '', week_no: null, year: null };
		this.filter_options = { cities: [], periods: [], months: [], statuses: [], payment_methods: [] };
		this.sort = { field: 'creation', order: 'desc' };
		this.show_filters = false;
		this.schedule_settings = {};
		this.show_schedule_settings = false;
		this.weeks = [];
		this.current_week_no = null;
		this.current_year = null;
		this.current_week_end_date = null;
		this.init();
	}

	formatTimeForInput(timeValue, fallback = '00:00') {
		if (!timeValue) {
			return fallback;
		}

		let value = String(timeValue).trim();
		if (!value) {
			return fallback;
		}

		if (value.includes('.')) {
			value = value.split('.')[0];
		}

		const parts = value.split(':');
		if (parts.length < 2) {
			return fallback;
		}

		const hour = (parts[0] || '0').padStart(2, '0');
		const minute = (parts[1] || '0').padStart(2, '0');
		return `${hour}:${minute}`;
	}

	async init() {
		this.render_skeleton();
		await this.load_schedule_settings();
		await this.load_weeks();
		await this.load_data();
		this.render();
		this.bind_events();
	}

	render_skeleton() {
		this.wrapper.html(`<div class="payout-container"><div class="loading-indicator text-muted">Loading payouts...</div></div>`);
	}

	async load_schedule_settings() {
		try {
			const response = await frappe.call({
				method: 'sindhiapp.sindhiapp.doctype.payout_schedule_settings.payout_schedule_settings.get_payout_schedule_settings',
				freeze: false
			});
			if (response.message && response.message.success) {
				this.schedule_settings = response.message.data;
			}
		} catch (err) {
			console.error('Error loading schedule settings:', err);
		}
	}

	async load_weeks() {
		try {
			const res = await frappe.call({
				method: 'sindhiapp.rider.cash_wallet_api.get_payout_weeks_for_cash_wallet',
				args: { count: 20 },
				freeze: false,
			});
			if (res.message && res.message.success) {
				this.weeks = res.message.weeks || [];
				if (res.message.current_week_no != null) {
					this.filters.week_no    = res.message.current_week_no;
					this.filters.year       = res.message.current_year || null;
					this.filters.week_start = res.message.current_week_start || null;
					this.current_week_no       = res.message.current_week_no;
					this.current_year          = res.message.current_year || null;
					// Use complete_week_end (the last ENDED week) for the "Complete Week"
					// button so it targets the correct week even during the gap period
					// (e.g. Thursday when the payout week ends on Wednesday).
					this.current_week_end_date = res.message.complete_week_end
						|| res.message.current_week_end
						|| null;
				}
			}
		} catch (err) {
			console.error('Error loading payout weeks:', err);
		}
	}

	async load_data() {
		try {
			const response = await frappe.call({
				method: 'sindhiapp.rider.payout_api.get_payouts',
				args: {
					page: this.pagination.page, page_size: this.pagination.page_size,
					search: this.filters.search || null, status: this.filters.status || null,
					city: this.filters.city || null, period: this.filters.period || null,
					month: this.filters.month || null,
					payment_method: this.filters.payment_method || null,
					week_start: this.filters.week_start || null,
					sort_field: this.sort.field, sort_order: this.sort.order
				},
				freeze: false
			});
			if (response.message) {
				const data = JSON.parse(response.message);
				if (data.type === 'success') {
					this.payouts = data.data.payouts || [];
					this.pagination = data.data.pagination;
					this.filter_options = data.data.filters;
				}
			}
		} catch (err) {
			console.error('Error loading payouts:', err);
		}
	}

	render() {
		this.wrapper.html(`
			<div class="payout-container">				<!-- Schedule Settings Section -->
				<div class="schedule-settings-section" style="margin-bottom: 20px; background: #f8f9fa; border-radius: 5px; padding: 15px;">
					<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;">
						<h5 style="margin: 0; color: #2490ef;">
							<i class="fa fa-calendar"></i> Payout Schedule Settings
						</h5>
						<button class="btn btn-sm btn-default toggle-schedule-btn">
							<i class="fa fa-${this.show_schedule_settings ? 'chevron-up' : 'chevron-down'}"></i>
							${this.show_schedule_settings ? 'Hide' : 'Show'} Settings
						</button>
					</div>
					
					<div class="schedule-settings-form" style="display: ${this.show_schedule_settings ? 'block' : 'none'};">
						<div class="row">
							<div class="col-md-3">
								<div class="form-group">
									<label>Week Start Day</label>
									<select class="form-control schedule-week-start" style="font-size: 13px;">
										<option value="Monday" ${this.schedule_settings.week_start_day === 'Monday' ? 'selected' : ''}>Monday</option>
										<option value="Tuesday" ${this.schedule_settings.week_start_day === 'Tuesday' ? 'selected' : ''}>Tuesday</option>
										<option value="Wednesday" ${this.schedule_settings.week_start_day === 'Wednesday' ? 'selected' : ''}>Wednesday</option>
										<option value="Thursday" ${this.schedule_settings.week_start_day === 'Thursday' ? 'selected' : ''}>Thursday</option>
										<option value="Friday" ${this.schedule_settings.week_start_day === 'Friday' ? 'selected' : ''}>Friday</option>
										<option value="Saturday" ${this.schedule_settings.week_start_day === 'Saturday' ? 'selected' : ''}>Saturday</option>
										<option value="Sunday" ${this.schedule_settings.week_start_day === 'Sunday' ? 'selected' : ''}>Sunday</option>
									</select>
									<small class="text-muted">First day of payout week</small>
								</div>
							</div>
							<div class="col-md-3">
								<div class="form-group">
									<label>Week End Day</label>
									<select class="form-control schedule-week-end" style="font-size: 13px;">
										<option value="Monday" ${this.schedule_settings.week_end_day === 'Monday' ? 'selected' : ''}>Monday</option>
										<option value="Tuesday" ${this.schedule_settings.week_end_day === 'Tuesday' ? 'selected' : ''}>Tuesday</option>
										<option value="Wednesday" ${this.schedule_settings.week_end_day === 'Wednesday' ? 'selected' : ''}>Wednesday</option>
										<option value="Thursday" ${this.schedule_settings.week_end_day === 'Thursday' ? 'selected' : ''}>Thursday</option>
										<option value="Friday" ${this.schedule_settings.week_end_day === 'Friday' ? 'selected' : ''}>Friday</option>
										<option value="Saturday" ${this.schedule_settings.week_end_day === 'Saturday' ? 'selected' : ''}>Saturday</option>
										<option value="Sunday" ${this.schedule_settings.week_end_day === 'Sunday' ? 'selected' : ''}>Sunday</option>
									</select>
									<small class="text-muted">Last day of payout week</small>
								</div>
							</div>
							<div class="col-md-2">
								<div class="form-group">
									<label>Start Time</label>
									<input type="time" class="form-control schedule-start-time" 
										   value="${this.formatTimeForInput(this.schedule_settings.payout_start_time, '00:00')}" 
										   style="font-size: 13px;">
									<small class="text-muted">Period start</small>
								</div>
							</div>
							<div class="col-md-2">
								<div class="form-group">
									<label>End Time</label>
									<input type="time" class="form-control schedule-end-time" 
										   value="${this.formatTimeForInput(this.schedule_settings.payout_end_time, '23:59')}" 
										   style="font-size: 13px;">
									<small class="text-muted">Period end</small>
								</div>
							</div>
							<div class="col-md-2">
								<div class="form-group">
									<label>Month</label>
									<select class="form-control schedule-month" style="font-size: 13px;">
										<option value="">Select Month</option>
										<option value="January" ${this.schedule_settings.processing_month === 'January' ? 'selected' : ''}>January</option>
										<option value="February" ${this.schedule_settings.processing_month === 'February' ? 'selected' : ''}>February</option>
										<option value="March" ${this.schedule_settings.processing_month === 'March' ? 'selected' : ''}>March</option>
										<option value="April" ${this.schedule_settings.processing_month === 'April' ? 'selected' : ''}>April</option>
										<option value="May" ${this.schedule_settings.processing_month === 'May' ? 'selected' : ''}>May</option>
										<option value="June" ${this.schedule_settings.processing_month === 'June' ? 'selected' : ''}>June</option>
										<option value="July" ${this.schedule_settings.processing_month === 'July' ? 'selected' : ''}>July</option>
										<option value="August" ${this.schedule_settings.processing_month === 'August' ? 'selected' : ''}>August</option>
										<option value="September" ${this.schedule_settings.processing_month === 'September' ? 'selected' : ''}>September</option>
										<option value="October" ${this.schedule_settings.processing_month === 'October' ? 'selected' : ''}>October</option>
										<option value="November" ${this.schedule_settings.processing_month === 'November' ? 'selected' : ''}>November</option>
										<option value="December" ${this.schedule_settings.processing_month === 'December' ? 'selected' : ''}>December</option>
									</select>
									<small class="text-muted">Processing month</small>
								</div>
							</div>
						</div>
						<div style="text-align: right; margin-top: 10px;">
							<button class="btn btn-primary save-schedule-btn">
								<i class="fa fa-save"></i> Save Schedule Settings
							</button>
						</div>
					</div>
					
					<div class="schedule-settings-display" style="display: ${this.show_schedule_settings ? 'none' : 'block'}; font-size: 13px;">
						<span class="text-muted">
							<strong>Schedule:</strong> ${this.schedule_settings.week_start_day || 'Monday'} to ${this.schedule_settings.week_end_day || 'Sunday'} | 
							<strong>Time:</strong> ${this.formatTimeForInput(this.schedule_settings.payout_start_time, '00:00')} - ${this.formatTimeForInput(this.schedule_settings.payout_end_time, '23:59')}
							${this.schedule_settings.processing_month ? ' | <strong>Month:</strong> ' + this.schedule_settings.processing_month : ''}
						</span>
					</div>
				</div>
				<!-- Header -->
				<div class="payout-header">
					<div class="header-left">
						<h3>Payout Management</h3>
						<p class="text-muted">Track and process rider payouts</p>
					</div>
					<div class="header-right">
						<button class="btn btn-success generate-payouts-btn" ${!this.is_current_week() ? 'disabled' : ''} title="${!this.is_current_week() ? 'Generate Payouts is only available for the current week' : 'Auto-generate Draft payouts from deliveries'}">
							<i class="fa fa-refresh"></i> Generate Payouts
						</button>
						<button class="btn btn-warning complete-week-btn" title="Manually complete all pending payouts for the current payout week (use if scheduler missed the week-end window)">
							<i class="fa fa-check-circle"></i> Complete Week
						</button>
						<button class="btn btn-default filters-btn">
							<i class="fa fa-filter"></i> Filters
						</button>
						<button class="btn btn-default export-btn">
							<i class="fa fa-download"></i> Export CSV
						</button>
						<!-- Add button temporarily disabled
						<button class="btn btn-primary add-btn">
							<i class="fa fa-plus"></i> Add
						</button>
						-->
					</div>
				</div>

				<!-- Week Filter -->
				<div class="payout-week-filter" style="display:flex;align-items:center;gap:10px;margin-bottom:12px;padding:8px 0;border-bottom:1px solid var(--border-color);">
					<label style="font-size:12px;font-weight:600;color:var(--text-muted);white-space:nowrap;text-transform:uppercase;letter-spacing:0.5px;margin:0;">WEEK</label>
					<select class="form-control week-select" style="height:30px;padding:0 10px;border:1px solid var(--border-color);border-radius:4px;font-size:13px;max-width:360px;">
						<option value="">— All Weeks —</option>
						${this.weeks.map(w =>
							`<option value="${w.week_no}" data-year="${w.year}" ${this.filters.week_no == w.week_no ? 'selected' : ''}>${w.label}</option>`
						).join('')}
					</select>
				</div>

				<!-- Search -->
				<div class="search-section">
					<div class="search-box">
						<i class="fa fa-search"></i>
						<input type="text" class="form-control search-input" 
							placeholder="Search by rider name, ID, or payout ID..." 
							value="${this.filters.search || ''}">
					</div>
				</div>

				<!-- Filters (Hidden by default) -->
				<div class="filters-section" style="display: ${this.show_filters ? 'flex' : 'none'};">
					<select class="form-control filter-status">
						<option value="">All Status</option>
						<option value="Draft" ${this.filters.status === 'Draft' ? 'selected' : ''}>Draft</option>
						<option value="Completed" ${this.filters.status === 'Completed' ? 'selected' : ''}>Completed</option>
					</select>
					<select class="form-control filter-period">
						<option value="">All Periods</option>
						${this.filter_options.periods.map(p => `<option value="${p}" ${this.filters.period === p ? 'selected' : ''}>${p}</option>`).join('')}
					</select>
					<select class="form-control filter-month">
						<option value="">All Months</option>
						${(this.filter_options.months || []).map(m => `<option value="${m}" ${this.filters.month === m ? 'selected' : ''}>${m}</option>`).join('')}
					</select>
					<button class="btn btn-link clear-btn"><i class="fa fa-times"></i> Clear</button>
				</div>

				<!-- Table -->
				<div class="table-container">
					<table class="payout-table">
						<thead>
							<tr>
								<th class="sortable" data-field="name">Payout ID ${this.sort_icon('name')}</th>
								<th class="sortable" data-field="rider_id">Rider ID ${this.sort_icon('rider_id')}</th>
								<th class="sortable" data-field="rider_name">Name ${this.sort_icon('rider_name')}</th>
								<th>Week</th>
								<th class="sortable" data-field="period">Period ${this.sort_icon('period')}</th>
								<th class="sortable text-right" data-field="base_pay">Base ${this.sort_icon('base_pay')}</th>
								<th class="sortable text-right" data-field="incentives">Incentives ${this.sort_icon('incentives')}</th>
								<th class="text-right">Bonuses</th>
								<th class="text-right">Cash Settlement</th>
								<th class="text-right">Deductions</th>
								<th class="text-right">Leave<br>Deduction</th>
								<th class="text-right">Deduction by<br>Store Manager</th>
								<th class="text-right">Pending<br>Cash</th>
								<th class="sortable text-right" data-field="net_payout">Net Payout ${this.sort_icon('net_payout')}</th>
								<th class="sortable text-center" data-field="total_orders">Total/Order ${this.sort_icon('total_orders')}</th>
								<th class="sortable" data-field="scheduled_date">Scheduled ${this.sort_icon('scheduled_date')}</th>
								<th class="sortable" data-field="processed_date">Processed ${this.sort_icon('processed_date')}</th>
								<th class="sortable" data-field="status">Status ${this.sort_icon('status')}</th>
								<th>Actions</th>
							</tr>
						</thead>
						<tbody>${this.render_rows()}</tbody>
					</table>
				</div>

				<!-- Pagination -->
				<div class="pagination-section">
					<span class="page-info">
						Showing ${this.pagination.total > 0 ? ((this.pagination.page - 1) * this.pagination.page_size) + 1 : 0} - 
						${Math.min(this.pagination.page * this.pagination.page_size, this.pagination.total)} of ${this.pagination.total}
					</span>
					<div class="page-controls">
						<button class="btn btn-sm prev-btn" ${this.pagination.page <= 1 ? 'disabled' : ''}>
							<i class="fa fa-chevron-left"></i> Prev
						</button>
						<span class="page-num">Page ${this.pagination.page} of ${this.pagination.total_pages || 1}</span>
						<button class="btn btn-sm next-btn" ${this.pagination.page >= this.pagination.total_pages ? 'disabled' : ''}>
							Next <i class="fa fa-chevron-right"></i>
						</button>
					</div>
				</div>
			</div>
		`);
	}

	// Returns true when the selected week filter is the current week (or 'All Weeks').
	// Used to enable/disable Generate Payouts and dialog Save button.
	is_current_week() {
		if (this.filters.week_no === null) return true; // 'All Weeks' → neutral, allow
		if (this.current_week_no === null) return true; // current week not yet known → allow
		return this.filters.week_no === this.current_week_no;
	}

	sort_icon(field) {
		if (this.sort.field !== field) return '<i class="fa fa-sort text-muted"></i>';
		return this.sort.order === 'asc' ? '<i class="fa fa-sort-up"></i>' : '<i class="fa fa-sort-down"></i>';
	}

	render_rows() {
		if (!this.payouts.length) {
			return '<tr><td colspan="19" class="text-center text-muted py-4">No payouts found</td></tr>';
		}
		return this.payouts.map(p => `
			<tr class="payout-row" data-id="${p.payout_id}" style="cursor:pointer;">
				<td>${p.payout_id}</td>
				<td>${p.rider_id || '-'}</td>
				<td>${p.rider_name || '-'}</td>
				<td><small class="text-muted">${p.payout_week_no ? 'W' + p.payout_week_no : '-'}</small></td>
				<td>${p.period || '-'}</td>
				<td class="text-right">₹${this.fmt(p.base_pay)}</td>
				<td class="text-right">₹${this.fmt(p.incentives)}</td>
				<td class="text-right">₹${this.fmt(p.bonuses)}</td>
				<td class="text-right">₹${this.fmt(p.cash_settlement)}</td>
				<td class="text-right text-danger">₹${this.fmt(p.deductions)}</td>
				<td class="text-right text-danger">${p.leave_deduction > 0 ? '₹' + this.fmt(p.leave_deduction) : '₹0'}</td>
				<td class="text-right text-danger">${p.store_manager_deduction > 0 ? '₹' + this.fmt(p.store_manager_deduction) : '0'}</td>
				<td class="text-right text-danger">${(p.cash_mismatch_deduction || 0) > 0 ? '₹' + this.fmt(p.cash_mismatch_deduction) : '₹0'}</td>
				<td class="text-right text-primary font-weight-bold">₹${this.fmt((p.base_pay||0) + (p.distance_earning||0) + (p.incentives||0) + (p.bonuses||0) - (p.deductions||0))}</td>
				<td class="text-center">${p.total_orders || 0}</td>
				<td>${p.scheduled_date || '-'}</td>
				<td>${p.processed_date || '-'}</td>
				<td>${this.status_badge(p.status)}</td>
				<td><a href="#" class="view-btn text-primary" data-id="${p.payout_id}">View</a></td>
			</tr>
		`).join('');
	}

	status_badge(status) {
		const colors = {
			'Pending': '#fff3cd;color:#856404', 'Processing': '#cce5ff;color:#004085',
			'Completed': '#d4edda;color:#155724', 'Failed': '#f8d7da;color:#721c24'
		};
		return `<span class="status-badge" style="background:${colors[status] || '#e9ecef;color:#495057'}">${status}</span>`;
	}

	fmt(val) {
		return val ? parseFloat(val).toLocaleString('en-IN', { maximumFractionDigits: 0 }) : '0';
	}

	bind_events() {
		const self = this;

		// Unbind all previous event handlers to prevent duplicates
		this.wrapper.off('click', '.toggle-schedule-btn');
		this.wrapper.off('click', '.save-schedule-btn');
		this.wrapper.off('click', '.generate-payouts-btn');
		this.wrapper.off('click', '.filters-btn');
		this.wrapper.off('input', '.search-input');
		this.wrapper.off('change', '.filter-status');
		this.wrapper.off('change', '.filter-period');
		this.wrapper.off('change', '.filter-month');
		this.wrapper.off('change', '.week-select');
		this.wrapper.off('click', '.clear-btn');
		this.wrapper.off('click', '.add-btn');
		this.wrapper.off('click', '.sortable');
		this.wrapper.off('click', '.prev-btn');
		this.wrapper.off('click', '.next-btn');
		this.wrapper.off('click', '.view-btn');
		this.wrapper.off('click', '.payout-row');
		this.wrapper.off('click', '.export-btn');

		// Toggle schedule settings
		this.wrapper.on('click', '.toggle-schedule-btn', function() {
			self.show_schedule_settings = !self.show_schedule_settings;
			self.wrapper.find('.schedule-settings-form').slideToggle(200);
			self.wrapper.find('.schedule-settings-display').slideToggle(200);
			$(this).html(`
				<i class="fa fa-${self.show_schedule_settings ? 'chevron-up' : 'chevron-down'}"></i>
				${self.show_schedule_settings ? 'Hide' : 'Show'} Settings
			`);
		});

		// Save schedule settings
		this.wrapper.on('click', '.save-schedule-btn', async function() {
			const week_start_day = self.wrapper.find('.schedule-week-start').val();
			const week_end_day = self.wrapper.find('.schedule-week-end').val();
			
			// Format time properly - handle HH:MM or HH:MM:SS formats
			let start_time_val = self.wrapper.find('.schedule-start-time').val();
			let end_time_val = self.wrapper.find('.schedule-end-time').val();
			
			// If time is in HH:MM format, append :00 for seconds
			// If already HH:MM:SS, use as-is
			const payout_start_time = start_time_val.split(':').length === 2 ? start_time_val + ':00' : start_time_val;
			const payout_end_time = end_time_val.split(':').length === 2 ? end_time_val + ':00' : end_time_val;
			const processing_month = self.wrapper.find('.schedule-month').val();

			try {
				const response = await frappe.call({
					method: 'sindhiapp.sindhiapp.doctype.payout_schedule_settings.payout_schedule_settings.save_payout_schedule_settings',
					args: {
						week_start_day: week_start_day,
						week_end_day: week_end_day,
						payout_start_time: payout_start_time,
						payout_end_time: payout_end_time,
						processing_month: processing_month,
						auto_process_enabled: 0
					},
					freeze: true,
					freeze_message: 'Saving schedule settings...'
				});

				if (response.message && response.message.success) {
					frappe.show_alert({
						message: __('Schedule settings saved successfully'),
						indicator: 'green'
					}, 3);
					
					// Reload settings and refresh display
					await self.load_schedule_settings();
					self.wrapper.find('.schedule-settings-display').html(`
						<span class="text-muted">
							<strong>Schedule:</strong> ${week_start_day} to ${week_end_day} | 
							<strong>Time:</strong> ${payout_start_time.substring(0, 5)} - ${payout_end_time.substring(0, 5)}
							${processing_month ? ' | <strong>Month:</strong> ' + processing_month : ''}
						</span>
					`);
				} else {
					frappe.msgprint({
						title: __('Error'),
						message: response.message?.message || 'Failed to save schedule settings',
						indicator: 'red'
					});
				}
			} catch (err) {
				frappe.msgprint({
					title: __('Error'),
					message: 'Error saving schedule settings: ' + err.toString(),
					indicator: 'red'
				});
			}
		});

		// Generate Draft Payouts button
		this.wrapper.on('click', '.generate-payouts-btn', () => self.generate_draft_payouts());

		// Toggle filters
		this.wrapper.on('click', '.filters-btn', function() {
			self.show_filters = !self.show_filters;
			self.wrapper.find('.filters-section').slideToggle(200);
		});

		// Search
		let timeout;
		this.wrapper.on('input', '.search-input', function() {
			clearTimeout(timeout);
			timeout = setTimeout(async () => {
				self.filters.search = $(this).val();
				self.pagination.page = 1;
				await self.load_data();
				self.render();
				self.bind_events();
			}, 300);
		});

		// Filters
		['status', 'period', 'month'].forEach(f => {
			this.wrapper.on('change', `.filter-${f}`, async function() {
				self.filters[f] = $(this).val();
				self.pagination.page = 1;
				await self.load_data();
				self.render();
				self.bind_events();
			});
		});

		// Week filter
		this.wrapper.on('change', '.week-select', async function() {
			const val = $(this).val();
			if (val !== '') {
				const wno = parseInt(val);
				self.filters.week_no = wno;
				const wobj = self.weeks.find(w => w.week_no === wno);
				self.filters.year       = wobj ? wobj.year : null;
				self.filters.week_start = wobj ? (wobj.week_start_date || null) : null;
			} else {
				self.filters.week_no    = null;
				self.filters.year       = null;
				self.filters.week_start = null;
			}
			self.pagination.page = 1;
			await self.load_data();
			self.render();
			self.bind_events();
		});

		// Clear filters
		this.wrapper.on('click', '.clear-btn', async function() {
			self.filters = { search: '', status: '', city: '', period: '', month: '', payment_method: '', week_no: null, year: null, week_start: null };
			self.pagination.page = 1;
			await self.load_data();
			self.render();
			self.bind_events();
		});

		// Add button — temporarily disabled
		// this.wrapper.on('click', '.add-btn', () => self.show_add_dialog());

		// Sorting
		this.wrapper.on('click', '.sortable', async function() {
			const field = $(this).data('field');
			self.sort.order = self.sort.field === field && self.sort.order === 'asc' ? 'desc' : 'asc';
			self.sort.field = field;
			await self.load_data();
			self.render();
			self.bind_events();
		});

		// Pagination
		this.wrapper.on('click', '.prev-btn', async function() {
			if (self.pagination.page > 1) {
				self.pagination.page--;
				await self.load_data();
				self.render();
				self.bind_events();
			}
		});
		this.wrapper.on('click', '.next-btn', async function() {
			if (self.pagination.page < self.pagination.total_pages) {
				self.pagination.page++;
				await self.load_data();
				self.render();
				self.bind_events();
			}
		});

		// View — clicking the View link OR anywhere on the row opens the Add Payout popup pre-filled
		this.wrapper.on('click', '.view-btn', function(e) {
			e.preventDefault();
			e.stopPropagation();
			self.show_add_dialog($(this).data('id'));
		});
		this.wrapper.on('click', '.payout-row', function(e) {
			// Only trigger if the user didn't click the view-btn itself (already handled above)
			if ($(e.target).hasClass('view-btn') || $(e.target).closest('.view-btn').length) return;
			self.show_add_dialog($(this).data('id'));
		});

		// Export
		this.wrapper.on('click', '.export-btn', () => self.export_csv());

		// Complete Week — manual trigger to complete all pending payouts for the current payout week
		this.wrapper.on('click', '.complete-week-btn', () => self.complete_week_payouts_manual());
	}

	async generate_draft_payouts() {
		const self = this;

		if (!this.is_current_week()) {
			frappe.show_alert({ message: __('Generate Payouts is only available for the current week'), indicator: 'orange' }, 4);
			return;
		}

		// Cash settlement lock precheck: block payout generation until every
		// rider wallet for the selected week is locked.
		const targetWeekNo = this.filters.week_no != null ? this.filters.week_no : this.current_week_no;
		const targetYear = this.filters.year != null ? this.filters.year : this.current_year;

		if (targetWeekNo == null || targetYear == null) {
			frappe.msgprint({
				title: __('Cannot Generate Payout'),
				indicator: 'orange',
				message: 'Payout cannot be generated until all cash settlements are locked. Please lock all cash settlements and try again.'
			});
			return;
		}

		try {
			const lockCheck = await frappe.call({
				method: 'sindhiapp.rider.cash_wallet_api.are_all_cash_wallets_locked_for_week',
				args: {
					week_no: targetWeekNo,
					year: targetYear,
				},
				freeze: false
			});

			if (!lockCheck.message) {
				throw new Error('No lock status response');
			}

			const lockPayload = JSON.parse(lockCheck.message);
			if (lockPayload.type !== 'success') {
				frappe.msgprint({
					title: __('Cannot Generate Payout'),
					indicator: 'orange',
					message: 'Payout cannot be generated until all cash settlements are locked. Please lock all cash settlements and try again.'
				});
				return;
			}

			const allLocked = !!(lockPayload.data && lockPayload.data.all_locked);
			if (!allLocked) {
				frappe.msgprint({
					title: __('Cannot Generate Payout'),
					indicator: 'orange',
					message: 'Payout cannot be generated until all cash settlements are locked. Please lock all cash settlements and try again.'
				});
				return;
			}
		} catch (_e) {
			frappe.msgprint({
				title: __('Cannot Generate Payout'),
				indicator: 'orange',
				message: 'Payout cannot be generated until all cash settlements are locked. Please lock all cash settlements and try again.'
			});
			return;
		}
		
		frappe.confirm(
			'This will scan all delivered orders and auto-generate Draft payout entries for riders. Continue?',
			async function() {
				try {
					frappe.show_alert({
						message: __('Generating Draft payouts...'),
						indicator: 'blue'
					}, 5);
					
					const response = await frappe.call({
						method: 'sindhiapp.sindhiapp.doctype.rider_payout.rider_payout.auto_generate_draft_payouts',
						freeze: true,
						freeze_message: 'Scanning deliveries and generating payouts...'
					});

					if (response.message) {
						const result = response.message;
						
						if (result.success) {
							// Show success message with details
							const riders_scanned  = result.data?.riders_scanned  || 0;
							const payouts_created = result.data?.payouts_created  || 0;
							const draft_count     = result.data?.draft_count      || 0;
							const records_updated = result.data?.records_updated  || 0;
							const current_period  = result.data?.current_period   || '';
							const current_month   = result.data?.current_month    || '';
							
							frappe.msgprint({
								title: __('Payouts Generated'),
								message: `
									<div style="font-size:14px;line-height:1.9;">
										<p>👥 <strong>${riders_scanned}</strong> Rider(s) Scanned</p>
										<p style="color:#28a745;">✓ <strong>${payouts_created}</strong> Payout(s) Generated (Created)</p>
										<p>📋 <strong>${draft_count}</strong> Draft Payout(s) Total</p>
										<p style="color:#6c757d;">🔄 <strong>${records_updated}</strong> Existing Record(s) Updated Only</p>
										${current_month ? '<p style="color:#6c757d;font-size:12px;margin-top:6px;border-top:1px solid #eee;padding-top:6px;">Showing: ' + current_period + ' · ' + current_month + '</p>' : ''}
									</div>
								`,
								indicator: 'green'
							});
							
							// Reload the list without changing existing filters
							// (do NOT auto-apply period/month so Next/Prev still navigate all records)
							self.pagination.page = 1;
							await self.load_data();
							self.render();
							self.bind_events();
						} else {
							frappe.msgprint({
								title: __('Error'),
								message: result.message || 'Failed to generate payouts',
								indicator: 'red'
							});
						}
					}
				} catch (err) {
					frappe.msgprint({
						title: __('Error'),
						message: 'Failed to generate payouts: ' + err.toString(),
						indicator: 'red'
					});
				}
			}
		);
	}

	async complete_week_payouts_manual() {
		const self = this;

		// Determine the week_end_date from current payout week info (loaded at page init)
		const week_end_date = this.current_week_end_date || null;
		if (!week_end_date) {
			frappe.msgprint({
				title: __('Cannot Complete Week'),
				message: 'Current payout week end date is not available. Please refresh the page.',
				indicator: 'orange'
			});
			return;
		}

		frappe.confirm(
			`This will mark all pending (non-Completed) payouts for the week ending <strong>${week_end_date}</strong> as Completed, zero out cash mismatch deductions, and recalculate net payouts.<br><br>Use this only when the scheduled auto-completion missed its window (e.g., Payout Schedule Settings were changed on or after the week-end day).<br><br>Continue?`,
			async function() {
				try {
					frappe.show_alert({ message: __('Completing week payouts…'), indicator: 'blue' }, 5);

					const response = await frappe.call({
						method: 'sindhiapp.rider.payout_api.complete_week_payouts_manual',
						args: { week_end_date: week_end_date },
						freeze: true,
						freeze_message: 'Completing payouts…'
					});

					const result = response.message || {};
					if (result.success) {
						frappe.msgprint({
							title: __('Week Payouts Completed'),
							message: `
								<div style="font-size:14px;line-height:1.9;">
									<p style="color:#28a745;">✓ <strong>${result.completed_count}</strong> payout(s) marked as Completed</p>
									<p style="color:#6c757d;font-size:12px;">Week ending: ${result.week_end_date}</p>
								</div>
							`,
							indicator: 'green'
						});
						// Reload table to reflect new Completed status
						self.pagination.page = 1;
						await self.load_data();
						self.render();
						self.bind_events();
					} else {
						frappe.msgprint({
							title: __('Error'),
							message: result.message || 'Failed to complete payouts',
							indicator: 'red'
						});
					}
				} catch (err) {
					frappe.msgprint({
						title: __('Error'),
						message: 'Failed to complete payouts: ' + err.toString(),
						indicator: 'red'
					});
				}
			}
		);
	}

	async show_add_dialog(prefill_id = null) {
		const self = this;
		
		// Fetch pay settings for default fixed pay
		let default_fixed_pay = 2250;
		let default_base_per_km = 4;
		try {
			const settings_res = await frappe.call({
				method: 'sindhiapp.rider.incentive_api.get_pay_settings'
			});
			if (settings_res.message) {
				const data = JSON.parse(settings_res.message);
				if (data.type === 'success' && data.data) {
					default_fixed_pay = data.data.fixed_weekly_pay || 2250;
					default_base_per_km = data.data.base_pay_per_km || 4;
				}
			}
		} catch (err) {
			console.log('Using default pay settings');
		}

		// Fetch payout data BEFORE creating the dialog when opened from the View button.
		// Supplying values as field `default`s avoids any post-creation set_value() calls
		// which would trigger Frappe's required-field validation and show spurious popups.
		let prefill_data = null;
		if (prefill_id) {
			try {
				const pf_resp = await frappe.call({
					method: 'sindhiapp.rider.payout_api.get_payout_details',
					args: { payout_id: prefill_id },
					freeze: false
				});
				if (pf_resp.message) {
					const pf_res = JSON.parse(pf_resp.message);
					if (pf_res.type === 'success' && pf_res.data) {
						prefill_data = pf_res.data;
					}
				}
			} catch (err) {
				console.error('Failed to fetch payout data for pre-fill:', err);
			}
		}

		// Fetch active section flags — determines which bonus/incentive fields to show
		let _sf = { ontime_enabled: 1, shift_enabled: 1, rating_enabled: 0,
		            milestones_enabled: 1, referral_enabled: 1, distance_enabled: 1 };
		try {
			const sf_resp = await frappe.call({
				method: 'sindhiapp.rider.payout_api.get_payout_section_flags',
				freeze: false
			});
			if (sf_resp.message) {
				const sf_res = JSON.parse(sf_resp.message);
				if (sf_res.type === 'success') Object.assign(_sf, sf_res.flags);
			}
		} catch (err) { console.warn('Section flags fetch failed, showing all fields:', err); }
		// Returns true when a flag is enabled (treat missing/undefined as enabled)
		const _sfOn = (key) => _sf[key] != 0;
		
		// Calculate totals function (defined early so it can be used in auto-fetch)
		const calc = (dialog) => {
			const v = dialog.get_values();
			
			// Check if values are available (dialog might not be fully initialized)
			if (!v) {
				console.log('Dialog values not ready yet');
				return;
			}
			
			const base = (parseFloat(v.fixed_pay) || 0) + (parseFloat(v.distance_earning) || 0);
			const inc = (parseFloat(v.weekly_incentive) || 0) + (parseFloat(v.referral_incentives) || 0);
			const bonus = (parseFloat(v.ontime_bonus) || 0) + (parseFloat(v.shift_bonus) || 0) + 
				(parseFloat(v.rating_bonus) || 0);
			const total = base + inc + bonus;
			const ded = parseFloat(v.store_deduction) || 0;
			const pending_ded = parseFloat(v.pending_amount) || 0;
			const leave_ded = parseFloat(v.leave_deduction) || 0;
			dialog.$wrapper.find('.total-val').text('₹' + total.toLocaleString('en-IN'));
			dialog.$wrapper.find('.net-val').text('₹' + (total - ded - pending_ded - leave_ded).toLocaleString('en-IN'));
		};
		
		// Auto-fetch function for dialog
		const trigger_auto_fetch_in_dialog = (dialog) => {
			const values = dialog.get_values();
			
			if (!values || !values.rider_id || !values.period || !values.payout_month) {
				console.log('⚠️ Missing fields for auto-fetch:', {
					rider_id: values?.rider_id || 'missing',
					period: values?.period || 'missing',
					payout_month: values?.payout_month || 'missing'
				});
				return;
			}
			
			console.log('✅ All fields set! Triggering auto-fetch...');
			console.log('Values:', values);
			
			// Extract week number from period (e.g., "Week 4" -> 4)
			const week_match = values.period.match(/Week\s+(\d+)/i);
			if (!week_match) {
				console.error('Could not extract week number from:', values.period);
				return;
			}
			const week_of_month = parseInt(week_match[1]);
			
			// Parse month (e.g., "Apr 2026" -> month="Apr", year="2026")
			const month_parts = values.payout_month.split(' ');
			const month = month_parts[0];
			const year = month_parts[1] || new Date().getFullYear().toString();
			
			console.log('🚀 Calling API with:', {
				rider_id: values.rider_id,
				week_of_month: week_of_month,
				month: month,
				year: year
			});
			
			// Call API to fetch earnings
			frappe.call({
				method: 'sindhiapp.sindhiapp.doctype.rider_payout.rider_payout.get_rider_earnings_by_month_week',
				args: {
					rider_id: values.rider_id,
					week_of_month: week_of_month,
					month: month,
					year: year
				},
				freeze: true,
				freeze_message: __('Fetching rider earnings...'),
				callback: function(r) {
					console.log('📦 API Response:', r);
					
					if (r.message && r.message.success) {
						const data = r.message.data;
						console.log('✅ Success! Auto-filling fields with:', data);
						
						// Auto-fill all earnings fields
						dialog.set_value('distance_earning', data.distance_earning || 0);
						dialog.set_value('ontime_bonus', data.ontime_bonus || 0);
						dialog.set_value('shift_bonus', data.shift_bonus || 0);
						dialog.set_value('rating_bonus', data.rating_bonus || 0);
						dialog.set_value('weekly_incentive', data.weekly_incentive || 0);
						dialog.set_value('referral_incentives', data.referral_incentive || 0);
						dialog.set_value('cash_settlement', data.cash_settlement || 0);
						dialog.set_value('fixed_pay', data.fixed_amount || default_fixed_pay);
						
						// Trigger calculation to update Total Earnings display
						setTimeout(() => {
							calc(dialog);
						}, 200);
						
						frappe.show_alert({
							message: __('✓ Auto-loaded: Week {0}, {1} deliveries, ₹{2}', 
								[data.week_info?.actual_week_number || week_of_month, 
								 data.total_deliveries || 0, 
								 data.distance_earning || 0]),
							indicator: 'green'
						}, 5);
					} else {
						console.warn('⚠️ No data found:', r.message);
						frappe.show_alert({
							message: __('No earnings data found for this week'),
							indicator: 'orange'
						}, 3);
					}
				},
				error: function(err) {
					console.error('❌ API Error:', err);
					frappe.msgprint({
						title: __('Error'),
						message: __('Failed to fetch earnings data'),
						indicator: 'red'
					});
				}
			});
		};
		
		const dialog = new frappe.ui.Dialog({
			title: 'Add Payout',
			size: 'large',
			fields: [
				{ fieldtype: 'Section Break', label: 'Rider Details' },
				{ fieldname: 'payout_id', fieldtype: 'Data', label: 'Pay Out ID', read_only: 1, default: prefill_data ? (prefill_data.name || 'Auto-generated') : 'Auto-generated' },
				{ fieldtype: 'Column Break' },
				{
					fieldname: 'rider_id', fieldtype: 'Link', label: 'Rider ID', options: 'Rider', reqd: 1,
					read_only: prefill_data ? 1 : 0,
					default: prefill_data ? (prefill_data.rider_id || '') : '',
					get_query: () => ({ filters: { status: 'Active' } }),
					onchange: function() {
						const rid = dialog.get_value('rider_id');
						if (rid) {
							// Fetch rider name
							frappe.call({
								method: 'frappe.client.get',
								args: { doctype: 'Rider', name: rid },
								callback: (r) => {
									if (r.message) {
										const fn = r.message.first_name || '';
										const ln = r.message.last_name || '';
										const full = (fn + ' ' + ln).trim() || r.message.full_name || '';
										dialog.set_value('rider_name', full);
									}
								}
							});

							// Fetch pending cash from Rider Cash Wallet
							frappe.call({
								method: 'sindhiapp.rider.payout_api.get_rider_pending_cash',
								args: { rider_id: rid },
								callback: function(pr) {
									if (pr.message && pr.message.success) {
										const pending = Math.abs(parseFloat(pr.message.pending) || 0);
										dialog.set_value('pending_amount', pending);
										setTimeout(() => calc(dialog), 50);
									}
								}
							});
							
							// Trigger auto-fetch if period and month are set
							trigger_auto_fetch_in_dialog(dialog);
						}
					}
				},
				{ fieldtype: 'Column Break' },
				{ fieldname: 'rider_name', fieldtype: 'Data', label: 'Rider Name', read_only: 1, default: prefill_data ? (prefill_data.rider_name || '') : '' },

				{ fieldtype: 'Section Break', label: 'Payout Details' },
				{ fieldname: 'period', fieldtype: 'Select', label: 'Period', options: 'Week 1\nWeek 2\nWeek 3\nWeek 4', reqd: 1, read_only: prefill_data ? 1 : 0,
					default: (() => {
						if (prefill_data) {
							const _pm = (prefill_data.period || '').match(/Week\s*\d+/i);
							return _pm ? _pm[0] : 'Week 1';
						}
						// Determine the week-of-month using the same logic as payout_week_calculator:
						// use week_start_day from Payout Schedule Settings (default Monday).
						const WEEKDAY_MAP = { Monday:1, Tuesday:2, Wednesday:3, Thursday:4, Friday:5, Saturday:6, Sunday:0 };
						const weekStartDay = WEEKDAY_MAP[self.schedule_settings.week_start_day] !== undefined
							? WEEKDAY_MAP[self.schedule_settings.week_start_day]
							: 1; // fallback Monday
						const today = new Date();
						// Roll back to the nearest week-start-day on or before today
						const todayDow = today.getDay(); // 0=Sun,1=Mon,...,6=Sat
						let daysBack = (todayDow - weekStartDay + 7) % 7;
						const currentWeekStart = new Date(today);
						currentWeekStart.setDate(today.getDate() - daysBack);
						// Find first occurrence of week_start_day in the current month
						const firstOfMonth = new Date(today.getFullYear(), today.getMonth(), 1);
						const firstOfMonthDow = firstOfMonth.getDay();
						let daysToFirst = (weekStartDay - firstOfMonthDow + 7) % 7;
						const firstWeekStart = new Date(firstOfMonth);
						firstWeekStart.setDate(1 + daysToFirst);
						// Week-of-month = weeks from firstWeekStart to currentWeekStart (1-based)
						const diffMs = currentWeekStart - firstWeekStart;
						const weekOfMonth = Math.max(1, Math.min(4,
							Math.floor(diffMs / (7 * 24 * 60 * 60 * 1000)) + 1
						));
						return `Week ${weekOfMonth}`;
					})(),
					onchange: function() {
						trigger_auto_fetch_in_dialog(dialog);
					}
				},
				{ fieldtype: 'Column Break' },
				{ fieldname: 'payout_month', fieldtype: 'Select', label: 'Month', reqd: 1, read_only: prefill_data ? 1 : 0,
					options: (() => {
						const months = [];
						const today = new Date();
						// Show current month and previous 3 months
						for (let i = 0; i < 4; i++) {
							const d = new Date(today.getFullYear(), today.getMonth() - i, 1);
							months.push(`${d.toLocaleString('default', { month: 'short' })} ${d.getFullYear()}`);
						}
						// Include prefill month if it falls outside the 4-month window
						if (prefill_data && prefill_data.month && !months.includes(prefill_data.month)) {
							months.push(prefill_data.month);
						}
						return months.join('\n');
					})(),
					default: (() => {
						if (prefill_data && prefill_data.month) return prefill_data.month;
						const today = new Date();
						return `${today.toLocaleString('default', { month: 'short' })} ${today.getFullYear()}`;
					})(),
					onchange: function() {
						trigger_auto_fetch_in_dialog(dialog);
					}
				},
				...(_sfOn('fixed_pay_enabled') ? [
					{ fieldtype: 'Column Break' },
					{ fieldname: 'fixed_pay', fieldtype: 'Currency', label: 'Fixed Pay', default: prefill_data ? (parseFloat(prefill_data.base_pay) || default_fixed_pay) : default_fixed_pay, reqd: 1, read_only: prefill_data ? 1 : 0 },
				] : []),
				...(_sfOn('distance_enabled') ? [
					{ fieldtype: 'Column Break' },
					{ fieldname: 'distance_earning', fieldtype: 'Currency', label: 'Distance Earning', default: prefill_data ? (parseFloat(prefill_data.distance_earning) || 0) : 0, read_only: 1 },
				] : []),

				// Bonus fields — only include active ones; build Column Breaks dynamically to avoid empty columns
				...(() => {
					const _ba = [];
					if (_sfOn('ontime_enabled'))  _ba.push({ fieldname: 'ontime_bonus',  label: 'On-Time Delivery Bonus', _val: prefill_data ? (parseFloat(prefill_data.ontime_bonus) || 0) : 0 });
					if (_sfOn('shift_enabled'))   _ba.push({ fieldname: 'shift_bonus',   label: 'Shift Bonus',   _val: prefill_data ? (parseFloat(prefill_data.shift_bonus) || 0) : 0 });
					// Rating Bonus is locked/inactive — never shown regardless of flag
					if (!_ba.length) return [];
					const _rows = [{ fieldtype: 'Section Break' }];
					_ba.forEach((f, i) => {
						if (i > 0) _rows.push({ fieldtype: 'Column Break' });
						_rows.push({ fieldname: f.fieldname, fieldtype: 'Currency', label: f.label, default: f._val, read_only: 1 });
					});
					return _rows;
				})(),

				// Incentive fields — weekly and referral are flag-gated; cash_settlement always shown
				...(() => {
					const _ia = [];
					if (_sfOn('milestones_enabled')) _ia.push({ fieldname: 'weekly_incentive',   label: 'Weekly Delivery Milestones', _val: prefill_data ? (parseFloat(prefill_data.weekly_incentive) || 0) : 0 });
					if (_sfOn('referral_enabled'))   _ia.push({ fieldname: 'referral_incentives', label: 'Referral Incentives', _val: prefill_data ? (parseFloat(prefill_data.referral_incentive) || 0) : 0 });
					_ia.push({ fieldname: 'cash_settlement', label: 'Cash Settlement', _val: prefill_data ? (parseFloat(prefill_data.cash_settlement) || 0) : 0 });
					const _rows = [{ fieldtype: 'Section Break' }];
					_ia.forEach((f, i) => {
						if (i > 0) _rows.push({ fieldtype: 'Column Break' });
						_rows.push({ fieldname: f.fieldname, fieldtype: 'Currency', label: f.label, default: f._val, read_only: 1 });
					});
					return _rows;
				})(),

				{ fieldtype: 'Section Break' },
				{ fieldtype: 'HTML', fieldname: 'total_html', options: '<div class="total-row"><span>Total Earning Before Deduction</span><span class="total-val">₹0</span></div>' },

				{ fieldtype: 'Section Break', label: 'Deduction' },
				{ fieldname: 'pending_amount', fieldtype: 'Currency', label: 'Pending Cash Settlement', default: prefill_data ? (parseFloat(prefill_data.cash_mismatch_deduction) || 0) : 0, read_only: 1 },
				{ fieldtype: 'Column Break' },
				{ fieldname: 'leave_deduction', fieldtype: 'Currency', label: 'Leave Deduction', default: prefill_data ? (parseFloat(prefill_data.leave_deduction) || 0) : 0, read_only: 1 },
				{ fieldtype: 'Column Break' },
				{ fieldname: 'store_deduction', fieldtype: 'Currency', label: 'Deduction by Store Manager', default: prefill_data ? (parseFloat(prefill_data.store_manager_deduction) || 0) : 0, read_only: (prefill_data && prefill_data.status === 'Completed') ? 1 : 0 },
				{ fieldtype: 'Column Break' },
				{ fieldname: 'deduction_reason', fieldtype: 'Small Text', label: 'Deduction Reason', default: prefill_data ? (prefill_data.deduction_reason || '') : '', read_only: (prefill_data && prefill_data.status === 'Completed') ? 1 : 0 },

				{ fieldtype: 'Section Break' },
				{ fieldname: 'status', fieldtype: 'Select', label: 'Status', options: 'Draft\nPending\nCompleted', default: prefill_data ? (prefill_data.status || 'Draft') : 'Draft', reqd: 1,
					onchange: function() {
						const newStatus = dialog.get_value('status');
						if (newStatus === 'Completed') {
							dialog.set_value('pending_amount', 0);
							setTimeout(() => calc(dialog), 50);
						}
						// For an existing payout (View mode): save status immediately via API
						if (prefill_data && prefill_data.name) {
							frappe.call({
								method: 'sindhiapp.rider.payout_api.update_payout_status',
								args: { payout_id: prefill_data.name, status: newStatus },
								freeze: true,
								freeze_message: __('Updating status...'),
								callback: function(r) {
									if (r.message) {
										const d = JSON.parse(r.message);
									if (d.type === 'success') {
											frappe.show_alert({ message: __('Status updated to {0}', [newStatus]), indicator: 'green' });
											self.load_data().then(() => { self.render(); self.bind_events(); });
										} else {
											frappe.msgprint({ title: __('Error'), indicator: 'red', message: d.message });
										}
									}
								}
							});
						}
					}
				},
				{ fieldtype: 'HTML', fieldname: 'net_html', options: '<div class="net-row"><span>Total Earning After Deduction</span><span class="net-val">₹0</span></div>' }
			],
			primary_action_label: 'Submit',
			async primary_action(values) {
				// Block save for past/non-current weeks
				if (!self.is_current_week()) {
					frappe.show_alert({ message: __('Cannot save payout for a past week'), indicator: 'red' }, 4);
					return;
				}

				// Ask for confirmation before proceeding
				const confirmed = await new Promise(resolve => {
					frappe.confirm(
						__('Are you sure you want to proceed? Once the deduction is added, the action cannot be undone and the rider\'s payout will be completed.'),
						() => resolve(true),
						() => resolve(false)
					);
				});
				if (!confirmed) return;
				const fixed_amount = parseFloat(values.fixed_pay) || 0;
				const distance_earning = parseFloat(values.distance_earning) || 0;
				const ontime_bonus = parseFloat(values.ontime_bonus) || 0;
				const shift_bonus = parseFloat(values.shift_bonus) || 0;
				const rating_bonus = parseFloat(values.rating_bonus) || 0;
				const weekly_incentive = parseFloat(values.weekly_incentive) || 0;
				const referral_incentive = parseFloat(values.referral_incentives) || 0;
				const cash_settlement = parseFloat(values.cash_settlement) || 0;
				const store_deduction = parseFloat(values.store_deduction) || 0;
				const pending_amount = parseFloat(values.pending_amount) || 0;
				
				// Extract week number from period (e.g., "Week 4" -> 4)
				const weekMatch = values.period.match(/Week\s*(\d+)/i);
				const week_number = weekMatch ? parseInt(weekMatch[1]) : 1;

				try {
					const res = await frappe.call({
						method: 'sindhiapp.rider.payout_api.create_payout',
						args: {
							rider_id: values.rider_id || dialog.get_value('rider_id'),
							rider_name: dialog.get_value('rider_name') || (prefill_data && prefill_data.rider_name) || '',
							period: values.period,  // Just "Week 4", not "Week 4, Apr 2026"
							month: values.payout_month,  // "Apr 2026" goes in month field
							week_number: week_number,
							status: 'Completed',
							// Fixed Amount
							fixed_amount: fixed_amount,
							// Distance (default values for now)
							distance_km: 0,
							rate_per_km: 4,
							distance_earning: distance_earning,
							// Bonuses
							ontime_bonus: ontime_bonus,
							shift_bonus: shift_bonus,
							rating_bonus: rating_bonus,
							// Incentives
							weekly_incentive: weekly_incentive,
							referral_incentive: referral_incentive,
							// Other
							cash_settlement: cash_settlement,
							// Deductions
							cash_mismatch_deduction: pending_amount,
							leave_deduction: parseFloat(values.leave_deduction) || 0,
							store_manager_deduction: store_deduction,
							deduction_reason: values.deduction_reason || ''
						},
						freeze: true, freeze_message: 'Creating payout...'
					});
					if (res.message) {
						const data = JSON.parse(res.message);
						if (data.type === 'success') {
							const isUpdate = data.message && data.message.includes('updated');
							frappe.show_alert({ message: isUpdate ? 'Payout updated' : 'Payout created', indicator: 'green' });
							dialog.hide();
							await self.load_data();
							self.render();
							self.bind_events();
						} else {
							frappe.msgprint({ title: 'Error', indicator: 'red', message: data.message });
						}
					}
				} catch (err) {
					frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to create payout' });
				}
			}
		});

		// Attach event listeners for auto-calculation
		// Skip read-only fields — they have no $input and would throw an error
		['fixed_pay', 'distance_earning', 'ontime_bonus', 'shift_bonus', 'rating_bonus', 
		 'weekly_incentive', 'referral_incentives', 'cash_settlement', 'leave_deduction', 'store_deduction'].forEach(f => {
			const field = dialog.fields_dict[f];
			if (field && field.$input) {
				field.$input.on('change keyup', () => calc(dialog));
			}
		});

		setTimeout(() => calc(dialog), 100);
		dialog.show();
		dialog.$wrapper.find('.modal-dialog').css('max-width', '800px');

		// Disable Submit for Completed payouts (read-only mode)
		if (prefill_data && prefill_data.status === 'Completed') {
			dialog.$wrapper.find('.modal-footer .btn-primary').prop('disabled', true)
				.css({ 'opacity': '0.5', 'cursor': 'not-allowed' })
				.attr('title', 'Payout is already Completed');
			dialog.$wrapper.find('.modal-body').prepend(
				'<div class="alert" style="background:#d4edda;border:1px solid #28a745;color:#155724;padding:8px 12px;border-radius:4px;margin-bottom:10px;font-size:13px;">'
				+ '<i class="fa fa-check-circle" style="margin-right:6px;"></i><strong>Completed</strong> — This payout has been finalised and is read-only.'
				+ '</div>'
			);
		}

		// Disable Submit for past weeks
		if (!self.is_current_week()) {
			dialog.$wrapper.find('.modal-footer .btn-primary').prop('disabled', true)
				.css({ 'opacity': '0.5', 'cursor': 'not-allowed' })
				.attr('title', 'Cannot save payout for a past week');
			dialog.$wrapper.find('.modal-body').prepend(
				'<div class="alert" style="background:#fff3cd;border:1px solid #ffc107;color:#856404;padding:8px 12px;border-radius:4px;margin-bottom:10px;font-size:13px;">'
				+ '<i class="fa fa-lock" style="margin-right:6px;"></i><strong>Read-only — past week:</strong> Save is disabled for weeks that are not the current week.'
				+ '</div>'
			);
		}
	}

	/* show_view_dialog — commented out; View button now opens the Add Payout dialog instead.
	async show_view_dialog(id) {
		// Fetch live/recalculated data from API instead of using cached list
		let p = this.payouts.find(x => x.payout_id === id) || {};
		try {
			const resp = await frappe.call({
				method: 'sindhiapp.rider.payout_api.get_payout_details',
				args: { payout_id: id },
				freeze: false
			});
			if (resp.message) {
				const d = JSON.parse(resp.message);
				if (d.type === 'success') {
					// map name->payout_id for consistency
					p = { ...p, ...d.data, payout_id: d.data.name || id };
				}
			}
		} catch(e) { } // fallback to cached p
		if (!p.payout_id && !p.rider_id) return frappe.msgprint('Payout not found');

		const self = this;
		const dialog = new frappe.ui.Dialog({
			title: `Payout - ${id}`,
			size: 'large',
			fields: [{
				fieldtype: 'HTML',
				options: `
					<div class="view-payout">
						<div class="section"><h5>RIDER INFO</h5>
							<div class="grid">
								<div><label>Rider ID</label><span>${p.rider_id || '-'}</span></div>
								<div><label>Name</label><span>${p.rider_name || '-'}</span></div>
								<div><label>Period</label><span>${p.period || '-'}</span></div>
							</div>
						</div>
						<div class="section"><h5>EARNINGS</h5>
							<div class="grid">
								<div><label>Base Pay</label><span>₹${this.fmt(p.base_pay)}</span></div>
								<div><label>Incentives</label><span>₹${this.fmt(p.incentives)}</span></div>
								<div><label>Bonuses</label><span>₹${this.fmt(p.bonuses)}</span></div>
								<div><label>Cash Settlement</label><span>₹${this.fmt(p.cash_settlement)}</span></div>
								<div><label>Orders</label><span>${p.total_orders || 0}</span></div>
							</div>
						</div>
						<div class="section"><h5>DEDUCTIONS</h5>
							<div class="grid">
								<div><label>Deductions</label><span class="text-danger">₹${this.fmt(p.deductions)}</span></div>
								<div><label>Store Deduction</label><span class="text-danger store-ded-display">₹${this.fmt(p.store_manager_deduction)}</span></div>
							</div>
						</div>
						<div class="section highlight">
							<div class="grid">
								<div class="large"><label>Net Payout</label><span class="text-primary net-payout-display">₹${this.fmt(p.net_payout)}</span></div>
								<div><label>Status</label>
									<select class="form-control status-dropdown" data-payout-id="${p.payout_id}" style="width: auto; display: inline-block; min-width: 130px;">
										<option value="Pending" ${p.status === 'Pending' ? 'selected' : ''}>Pending</option>
										<option value="Completed" ${p.status === 'Completed' ? 'selected' : ''}>Completed</option>
									</select>
								</div>
							</div>
						</div>
						<div class="section"><h5>PAYMENT</h5>
							<div class="grid">
								<div><label>Method</label><span>${p.payment_method || '-'}</span></div>
								<div><label>Account</label><span>${p.account_details || '-'}</span></div>
								<div><label>Scheduled</label><span>${p.scheduled_date || '-'}</span></div>
								<div><label>Processed</label><span>${p.processed_date || '-'}</span></div>
							</div>
						</div>
						${p.remarks ? `<div class="section"><h5>Remarks</h5><p>${p.remarks}</p></div>` : ''}
						
						<!-- Inline Add Deduction Section -->
						<div class="add-deduction-section">
							<div class="add-deduction-toggle">
								<a href="#" class="toggle-deduction-btn">Add Deduction</a>
							</div>
							<div class="add-deduction-form" style="display: none;">
								<div class="form-group">
									<label>Amount <span class="text-danger">*</span></label>
									<input type="number" class="form-control deduction-amount" placeholder="0" min="0">
								</div>
								<div class="form-group">
									<label>Reason</label>
									<textarea class="form-control deduction-reason" rows="3" placeholder="Enter reason for deduction..."></textarea>
								</div>
								<div class="form-actions">
									<button class="btn btn-primary btn-sm submit-deduction-btn">Add</button>
									<button class="btn btn-default btn-sm cancel-deduction-btn">Cancel</button>
								</div>
							</div>
						</div>
						
						<!-- Activity Logs Section -->
						<div class="section activity-logs-section">
							<div class="activity-logs-timeline" id="payout-activity-logs">
								<div class="activity-log-item empty-activity">
									<span class="activity-icon"><i class="fa fa-clock-o text-muted"></i></span>
									<span class="activity-text text-muted">Loading activity logs...</span>
								</div>
							</div>
						</div>
					</div>
				`
			}]
		});
		
		// Load activity logs
		this.loadPayoutActivityLogs(dialog.$wrapper, id);
		
		// Bind toggle for Add Deduction
		dialog.$wrapper.on('click', '.toggle-deduction-btn', function(e) {
			e.preventDefault();
			const form = dialog.$wrapper.find('.add-deduction-form');
			const toggle = dialog.$wrapper.find('.add-deduction-toggle');
			form.slideDown(200);
			toggle.hide();
		});
		
		// Cancel deduction
		dialog.$wrapper.on('click', '.cancel-deduction-btn', function() {
			const form = dialog.$wrapper.find('.add-deduction-form');
			const toggle = dialog.$wrapper.find('.add-deduction-toggle');
			form.slideUp(200);
			toggle.show();
			dialog.$wrapper.find('.deduction-amount').val('');
			dialog.$wrapper.find('.deduction-reason').val('');
		});
		
		// Submit deduction
		dialog.$wrapper.on('click', '.submit-deduction-btn', async function() {
			const amount = parseFloat(dialog.$wrapper.find('.deduction-amount').val()) || 0;
			const reason = dialog.$wrapper.find('.deduction-reason').val() || '';
			
			if (amount <= 0) {
				frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Please enter a valid amount' });
				return;
			}
			
			try {
				const res = await frappe.call({
					method: 'sindhiapp.rider.payout_api.add_store_manager_deduction',
					args: { payout_id: id, deduction_amount: amount, reason: reason },
					freeze: true, freeze_message: 'Adding deduction...'
				});
				
				if (res.message) {
					const data = JSON.parse(res.message);
					if (data.type === 'success') {
						frappe.show_alert({ message: data.message, indicator: 'green' });
						
						// Update the display values
						dialog.$wrapper.find('.store-ded-display').text('₹' + self.fmt(data.data.store_manager_deduction));
						dialog.$wrapper.find('.net-payout-display').text('₹' + self.fmt(data.data.net_payout));
						
						// Reset and hide form
						dialog.$wrapper.find('.add-deduction-form').slideUp(200);
						dialog.$wrapper.find('.add-deduction-toggle').show();
						dialog.$wrapper.find('.deduction-amount').val('');
						dialog.$wrapper.find('.deduction-reason').val('');
						
						// Refresh main table data
						await self.load_data();
						self.render();
						self.bind_events();
					} else {
						frappe.msgprint({ title: 'Error', indicator: 'red', message: data.message });
					}
				}
			} catch (err) {
				frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to add deduction' });
			}
		});
		
		// Status dropdown change handler
		dialog.$wrapper.on('change', '.status-dropdown', async function() {
			const newStatus = $(this).val();
			const payoutId = $(this).data('payout-id');
			
			try {
				const res = await frappe.call({
					method: 'sindhiapp.rider.payout_api.update_payout_status',
					args: { payout_id: payoutId, status: newStatus },
					freeze: true, freeze_message: 'Updating status...'
				});
				
				if (res.message) {
					const data = JSON.parse(res.message);
					if (data.type === 'success') {
						frappe.show_alert({ message: `Status updated to ${newStatus}`, indicator: 'green' });
						
						// Reload activity logs to show the status change
						await self.loadPayoutActivityLogs(dialog.$wrapper, payoutId);
						
						// Refresh main table data
						await self.load_data();
						self.render();
						self.bind_events();
					} else {
						frappe.msgprint({ title: 'Error', indicator: 'red', message: data.message });
						// Revert dropdown to original value
						$(this).val(p.status);
					}
				}
			} catch (err) {
				frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to update status' });
				// Revert dropdown to original value
				$(this).val(p.status);
			}
		});
		
		dialog.show();
	}
	*/

	show_deduction_dialog(id) {
		const self = this;
		const dialog = new frappe.ui.Dialog({
			title: 'Add Deduction',
			fields: [
				{ fieldname: 'amount', fieldtype: 'Currency', label: 'Amount', reqd: 1 },
				{ fieldname: 'reason', fieldtype: 'Small Text', label: 'Reason' }
			],
			primary_action_label: 'Add',
			async primary_action(v) {
				try {
					const res = await frappe.call({
						method: 'sindhiapp.rider.payout_api.add_store_manager_deduction',
						args: { payout_id: id, deduction_amount: v.amount, reason: v.reason },
						freeze: true
					});
					if (res.message) {
						const data = JSON.parse(res.message);
						if (data.type === 'success') {
							frappe.show_alert({ message: data.message, indicator: 'green' });
							dialog.hide();
							await self.load_data();
							self.render();
							self.bind_events();
						} else {
							frappe.msgprint({ title: 'Error', indicator: 'red', message: data.message });
						}
					}
				} catch (err) {
					frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed' });
				}
			}
		});
		dialog.show();
	}

	async loadPayoutActivityLogs($wrapper, payoutId) {
		try {
			const res = await frappe.call({
				method: 'sindhiapp.rider.payout_api.get_payout_activity_logs',
				args: { payout_id: payoutId }
			});

			if (res.message) {
				const data = JSON.parse(res.message);
				if (data.type === 'success' && data.data && data.data.activities) {
					const activities = data.data.activities;
					
					if (activities.length > 0) {
						const activityHtml = activities.map(a => {
							const iconColor = {
								'green': '#28a745',
								'blue': '#007bff',
								'orange': '#fd7e14',
								'red': '#dc3545',
								'gray': '#6c757d'
							}[a.color] || '#6c757d';
							
							return `
								<div class="activity-log-item">
									<span class="activity-icon" style="color: ${iconColor}">
										<i class="fa ${a.icon || 'fa-circle'}"></i>
									</span>
									<span class="activity-content">
										<span class="activity-message">${a.user} ${a.action} this ${a.time_ago}</span>
										${a.details ? `<span class="activity-details text-muted">${a.details}</span>` : ''}
									</span>
								</div>
							`;
						}).join('');
						$wrapper.find('#payout-activity-logs').html(activityHtml);
					} else {
						$wrapper.find('#payout-activity-logs').html(`
							<div class="activity-log-item empty-activity">
								<span class="activity-icon"><i class="fa fa-clock-o text-muted"></i></span>
								<span class="activity-text text-muted">No activity recorded yet</span>
							</div>
						`);
					}
				}
			}
		} catch (err) {
			console.error('Error loading activity logs:', err);
			$wrapper.find('#payout-activity-logs').html(`
				<div class="activity-log-item empty-activity">
					<span class="activity-icon"><i class="fa fa-clock-o text-muted"></i></span>
					<span class="activity-text text-muted">Could not load activity logs</span>
				</div>
			`);
		}
	}

	export_csv() {
		const headers = ['Payout ID', 'Rider ID', 'Name', 'City', 'Period', 'Base', 'Incentives', 'Bonuses', 'Cash Settlement',
			'Deductions', 'Leave Deduction', 'Store Ded', 'Net Payout', 'Orders', 'Status', 'Method', 'Account', 'Scheduled', 'Processed'];
		let csv = headers.join(',') + '\n';
		this.payouts.forEach(p => {
			csv += [p.payout_id, p.rider_id, `"${p.rider_name || ''}"`, p.city, `"${p.period || ''}"`,
				p.base_pay || 0, p.incentives || 0, p.bonuses || 0, p.cash_settlement || 0, p.deductions || 0, p.leave_deduction || 0, p.store_manager_deduction || 0,
				p.net_payout || 0, p.total_orders || 0, p.status, p.payment_method, p.account_details,
				p.scheduled_date, p.processed_date].join(',') + '\n';
		});
		const blob = new Blob([csv], { type: 'text/csv' });
		const a = document.createElement('a');
		a.href = URL.createObjectURL(blob);
		a.download = `payouts_${frappe.datetime.now_date()}.csv`;
		a.click();
		frappe.show_alert({ message: 'Exported', indicator: 'green' });
	}
}
