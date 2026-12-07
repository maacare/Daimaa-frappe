frappe.pages['cash-wallet'].on_page_load = function(wrapper) {
	var page = frappe.ui.make_app_page({
		parent: wrapper,
		title: 'Cash Wallet',
		single_column: true
	});

	frappe.require('assets/sindhiapp/css/cash_wallet.css');
	new CashWalletManagement(page);
}

class CashWalletManagement {
	constructor(page) {
		this.page = page;
		this.wrapper = $(page.body);
		this.wallets = [];
		this.riders = [];
		this.pagination = { page: 1, page_size: 20, total: 0, total_pages: 0 };
		this.filters = { search: '', status: '', city: '', week_no: null, year: null };
		this.filter_options = { cities: [], statuses: [] };
		this.sort = { field: 'creation', order: 'desc' };
		this.show_filters = false;
		// week picker state
		this.weeks = [];
		this.week_lock_summary = { all_locked: false };
		this.init();
	}

	async init() {
		this.render_skeleton();
		await this.load_weeks();
		await this.load_data();
		this.render();
		this.bind_events();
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
				// Default to current week
				if (res.message.current_week_no != null) {
					this.filters.week_no = res.message.current_week_no;
					this.filters.year    = res.message.current_year || null;
				}
			}
		} catch (err) {
			console.error('Error loading payout weeks:', err);
		}
	}

	render_skeleton() {
		this.wrapper.html(`<div class="cash-wallet-container"><div class="loading-indicator text-muted">Loading cash wallets...</div></div>`);
	}

	async load_data() {
		try {
			const response = await frappe.call({
				method: 'sindhiapp.rider.cash_wallet_api.get_cash_wallets',
				args: {
					page: this.pagination.page, page_size: this.pagination.page_size,
					search: this.filters.search || null, status: this.filters.status || null,
					city: this.filters.city || null,
					week_no: this.filters.week_no != null ? this.filters.week_no : null,
					year: this.filters.year != null ? this.filters.year : null,
					sort_field: this.sort.field, sort_order: this.sort.order
				},
				freeze: false
			});
			if (response.message) {
				const data = JSON.parse(response.message);
				if (data.type === 'success') {
					this.wallets = data.data.wallets || [];
					this.pagination = data.data.pagination;
					this.filter_options = data.data.filters;
					// Keep global lock checkbox accurate across all riders for the week,
					// not only the currently visible page rows.
					this.week_lock_summary = { all_locked: false };
					if (this.filters.week_no != null && this.filters.year != null) {
						try {
							const lockResp = await frappe.call({
								method: 'sindhiapp.rider.cash_wallet_api.are_all_cash_wallets_locked_for_week',
								args: {
									week_no: this.filters.week_no,
									year: this.filters.year,
								},
								freeze: false,
							});
							if (lockResp.message) {
								const lockData = JSON.parse(lockResp.message);
								if (lockData.type === 'success' && lockData.data) {
									this.week_lock_summary = lockData.data;
								}
							}
						} catch (_lockErr) {
							this.week_lock_summary = { all_locked: false };
						}
					}
				}
			}
		} catch (err) {
			console.error('Error loading cash wallets:', err);
		}
	}

	render() {
		const hasWeekFilter = this.filters.week_no != null && this.filters.year != null;
		const allVisibleLocked = hasWeekFilter && !!(this.week_lock_summary && this.week_lock_summary.all_locked);
		const bulkLockDisabled = !hasWeekFilter || this.wallets.length === 0;
		this.wrapper.html(`
			<div class="cash-wallet-container">
				<!-- Header -->
				<div class="cash-wallet-header">
					<div class="header-left">
						<h3>Cash Wallet</h3>
						<p class="text-muted">Track and manage rider cash collections</p>
					</div>
					<div class="header-right">
						<button class="btn btn-default filters-btn">
							<i class="fa fa-filter"></i> Filters
						</button>
						<button class="btn btn-default export-btn">
							<i class="fa fa-download"></i> Export CSV
						</button>
					</div>
				</div>

				<!-- Week Filter -->
				<div class="cash-wallet-week-filter" style="display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:12px;padding:8px 0;border-bottom:1px solid var(--border-color);flex-wrap:wrap;">
					<div style="display:flex;align-items:center;gap:10px;">
						<label style="font-size:12px;font-weight:600;color:var(--text-muted);white-space:nowrap;text-transform:uppercase;letter-spacing:0.5px;margin:0;">WEEK</label>
						<select class="form-control week-select" style="height:30px;padding:0 10px;border:1px solid var(--border-color);border-radius:4px;font-size:13px;max-width:360px;">
						<option value="">— All Weeks —</option>
						${this.weeks.map(w =>
							`<option value="${w.week_no}" data-year="${w.year}" ${(this.filters.week_no == w.week_no && this.filters.year == w.year) ? 'selected' : ''}>${w.label}</option>`
						).join('')}
						</select>
					</div>
					<label style="display:inline-flex;align-items:center;gap:8px;border:1px solid var(--border-color);padding:6px 10px;border-radius:6px;margin:0;cursor:${bulkLockDisabled ? 'not-allowed' : 'pointer'};opacity:${bulkLockDisabled ? '0.6' : '1'};">
						<input type="checkbox" class="global-wallet-lock-checkbox" ${allVisibleLocked ? 'checked' : ''} ${bulkLockDisabled ? 'disabled' : ''}>
						<span style="font-size:13px;font-weight:600;color:#374151;">Lock All Cash Wallets</span>
					</label>
				</div>

				<!-- Search -->
				<div class="search-section">
					<div class="search-box">
						<i class="fa fa-search"></i>
						<input type="text" class="form-control search-input" 
							placeholder="Search by rider name or ID..." 
							value="${this.filters.search || ''}">
					</div>
				</div>

				<!-- Filters (Hidden by default) -->
				<div class="filters-section" style="display: ${this.show_filters ? 'flex' : 'none'};">
					<select class="form-control filter-status">
						<option value="">All Status</option>
						${this.filter_options.statuses.map(s => `<option value="${s}" ${this.filters.status === s ? 'selected' : ''}>${s}</option>`).join('')}
					</select>
					<select class="form-control filter-city">
						<option value="">All Cities</option>
						${this.filter_options.cities.map(c => `<option value="${c}" ${this.filters.city === c ? 'selected' : ''}>${c}</option>`).join('')}
					</select>
					<button class="btn btn-link clear-btn"><i class="fa fa-times"></i> Clear</button>
				</div>

				<!-- Table -->
				<div class="table-container">
					<table class="cash-wallet-table">
						<thead>
							<tr>
								<th class="sortable" data-field="rider_id">Rider ID ${this.sort_icon('rider_id')}</th>
								<th class="sortable" data-field="rider_name">Name ${this.sort_icon('rider_name')}</th>
								<th>Period</th>
								<th class="sortable text-right" data-field="cod_collected">COD Collected ${this.sort_icon('cod_collected')}</th>
								<th class="sortable text-right" data-field="submitted">Submitted ${this.sort_icon('submitted')}</th>
								<th class="sortable text-right" data-field="pending">Pending ${this.sort_icon('pending')}</th>
								<th class="sortable text-center" data-field="total_orders">Total Orders ${this.sort_icon('total_orders')}</th>
								<th class="sortable text-center" data-field="cod_orders">COD Orders ${this.sort_icon('cod_orders')}</th>
								<th class="sortable" data-field="last_submission_date">Last Submission ${this.sort_icon('last_submission_date')}</th>
								<th class="sortable" data-field="status">Status ${this.sort_icon('status')}</th>
								<th>Verified By</th>
								<th class="sortable text-center" data-field="total_submissions">Submissions ${this.sort_icon('total_submissions')}</th>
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
						${Math.min(this.pagination.page * this.pagination.page_size, this.pagination.total)} of ${this.pagination.total} results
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

	sort_icon(field) {
		if (this.sort.field !== field) return '<i class="fa fa-sort text-muted"></i>';
		return this.sort.order === 'asc' ? '<i class="fa fa-sort-up"></i>' : '<i class="fa fa-sort-down"></i>';
	}

	render_rows() {
		if (!this.wallets.length) {
			return '<tr><td colspan="13" class="text-center text-muted py-4">No cash wallets found</td></tr>';
		}
		return this.wallets.map(w => `
			<tr>
				<td>${w.rider_id || '-'}</td>
				<td>${w.rider_name || '-'}</td>
				<td><small class="text-muted">${w.period || (w.week_no ? `Week ${w.week_no}` : '-')}</small></td>
				<td class="text-right text-primary font-weight-bold">₹${this.fmt(w.cod_collected)}</td>
				<td class="text-right text-success">₹${this.fmt(w.submitted)}</td>
				<td class="text-right ${parseFloat(w.pending) > 0 ? 'text-danger' : ''}">₹${this.fmt(w.pending)}</td>
				<td class="text-center">${w.total_orders || 0}</td>
				<td class="text-center">${w.cod_orders || 0}</td>
				<td>${w.last_submission_date || '-'}</td>
				<td>${this.status_badge(w.status)}</td>
				<td>${w.verified_by || '-'}</td>
				<td class="text-center">${w.total_submissions || 0}</td>
				<td><a href="#" class="view-btn text-primary" data-rider="${w.rider_id}" data-week="${w.week_no || ''}" data-year="${w.year || ''}">View</a></td>
			</tr>
		`).join('');
	}

	status_badge(status) {
		const colors = {
			'Pending': '#fff3cd;color:#856404', 
			'Submitted': '#cce5ff;color:#004085',
			'Verified': '#d4edda;color:#155724', 
			'Settled': '#d1ecf1;color:#0c5460'
		};
		return `<span class="status-badge" style="background:${colors[status] || '#e9ecef;color:#495057'}">${status || 'Pending'}</span>`;
	}

	fmt(val) {
		return val ? parseFloat(val).toLocaleString('en-IN', { maximumFractionDigits: 0 }) : '0';
	}

	bind_events() {
		const self = this;

		// Unbind all previous event handlers to prevent duplicates
		this.wrapper.off('click', '.filters-btn');
		this.wrapper.off('input', '.search-input');
		this.wrapper.off('change', '.filter-status');
		this.wrapper.off('change', '.filter-city');
		this.wrapper.off('change', '.week-select');
		this.wrapper.off('change', '.global-wallet-lock-checkbox');
		this.wrapper.off('click', '.clear-btn');
		this.wrapper.off('click', '.add-btn');
		this.wrapper.off('click', '.sortable');
		this.wrapper.off('click', '.prev-btn');
		this.wrapper.off('click', '.next-btn');
		this.wrapper.off('click', '.view-btn');
		this.wrapper.off('click', '.export-btn');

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
		['status', 'city'].forEach(f => {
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
				const selectedYear = $(this).find(':selected').data('year');
				self.filters.year = selectedYear != null ? parseInt(selectedYear) : null;
			} else {
				self.filters.week_no = null;
				self.filters.year    = null;
			}
			self.pagination.page = 1;
			await self.load_data();
			self.render();
			self.bind_events();
		});

		// Universal week lock checkbox
		this.wrapper.on('change', '.global-wallet-lock-checkbox', async function() {
			// Capture checkbox reference immediately — $(this) becomes unreliable
			// inside frappe.confirm async callbacks after dialog renders.
			const $cb = $(this);
			const isChecked = $cb.is(':checked');

			if (!self.filters.week_no || !self.filters.year) {
				frappe.msgprint({
					title: 'Week Required',
					indicator: 'orange',
					message: 'Please select a week first.'
				});
				$cb.prop('checked', false);
				return;
			}

			// Bug fix: when user tries to uncheck (wallet already locked),
			// show correct "already locked / cannot unlock" message instead of
			// the old confusing "are you sure you want to lock?" message.
			if (!isChecked) {
				frappe.msgprint({
					title: 'Already Locked',
					indicator: 'orange',
					message: 'All cash wallets for this week are already locked. Unlocking is not supported from this screen.'
				});
				$cb.prop('checked', true);
				return;
			}

			frappe.confirm(
				'Are you sure you want to lock all cash wallets for this week? This action cannot be undone.',
				async () => {
					try {
						const res = await frappe.call({
							method: 'sindhiapp.rider.cash_wallet_api.lock_all_cash_wallets_for_week',
							args: {
								week_no: self.filters.week_no,
								year: self.filters.year,
								is_complete: 1,
							},
							freeze: true,
							freeze_message: 'Locking all cash wallets...'
						});

						if (!res.message) {
							throw new Error('No response from server');
						}
						const payload = JSON.parse(res.message);
						if (payload.type !== 'success') {
							frappe.msgprint({ title: 'Error', indicator: 'red', message: payload.message || 'Failed to lock all cash wallets' });
							$cb.prop('checked', false);
							return;
						}

						frappe.show_alert({
							message: payload.message || 'All cash wallets locked for this week',
							indicator: 'green'
						});
						self.pagination.page = 1;
						await self.load_data();

						// Root-cause fix: after a fully successful lock (no failed_count),
						// the backend check (are_all_cash_wallets_locked_for_week) can still
						// transiently return all_locked=false if newly-created wallet rows for
						// COD-only riders haven't propagated into the count query yet.
						// Override week_lock_summary here so render() draws the checkbox checked.
						const noFailures = !payload.data || !(payload.data.failed_count > 0);
						if (noFailures) {
							self.week_lock_summary = { all_locked: true };
						}

						self.render();
						self.bind_events();
					} catch (err) {
						frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to lock all cash wallets' });
						$cb.prop('checked', false);
					}
				},
				() => {
					// User cancelled — restore checkbox to unchecked state
					$cb.prop('checked', false);
				}
			);
		});

		// Clear filters
		this.wrapper.on('click', '.clear-btn', async function() {
			self.filters = { search: '', status: '', city: '', week_no: null, year: null };
			self.pagination.page = 1;
			await self.load_data();
			self.render();
			self.bind_events();
		});

		// Add button intentionally hidden on list page.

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

		// View
		this.wrapper.on('click', '.view-btn', function(e) {
			e.preventDefault();
			self.show_view_dialog($(this).data('rider'), $(this).data('week') || null, $(this).data('year') || null);
		});

		// Export
		this.wrapper.on('click', '.export-btn', () => self.export_csv());
	}

	async show_add_dialog(opts = {}) {
		// opts: { prefill_rider_id, prefill_week_no, prefill_year } — used when opened from View button
		const self = this;
		
		// Get riders list for dropdown
		let ridersList = [];
		try {
			const ridersRes = await frappe.call({
				method: 'sindhiapp.rider.cash_wallet_api.get_riders_for_cash_settlement',
				freeze: false
			});
			if (ridersRes.message) {
				const data = JSON.parse(ridersRes.message);
				if (data.type === 'success') {
					ridersList = data.data || [];
				}
			}
		} catch (err) {
			console.error('Error loading riders:', err);
		}

		// Build datalist options for free-type + pick
		const riderIdDatalist = ridersList.map(r => `<option value="${r.rider_id}">`).join('');
		const riderNameDatalist = ridersList.map(r => `<option value="${r.rider_name}" data-id="${r.rider_id}">`).join('');
		// Build a quick lookup map
		const riderById   = {};
		const riderByName = {};
		ridersList.forEach(r => {
			riderById[r.rider_id]     = r;
			riderByName[r.rider_name] = r;
		});

		const dialog = new frappe.ui.Dialog({
			title: 'Cash Settlement',
			size: 'extra-large',
			fields: [{
				fieldtype: 'HTML',
				fieldname: 'cash_settlement_page',
				options: `
					<div class="cash-settlement-page">
						<!-- Rider Details Section -->
						<div class="section rider-details-section">
							<h4>Rider details</h4>
							<div class="rider-filters">
								<div class="filter-group">
									<label>Pay Date *</label>
									<input type="date" class="form-control pay-date-input" value="${frappe.datetime.get_today()}">
								</div>
								<div class="filter-group">
									<label>Rider ID *</label>
								<input type="text" class="form-control rider-id-input" placeholder="Type or choose Rider ID" list="rider-id-datalist" autocomplete="off">
								<datalist id="rider-id-datalist">${riderIdDatalist}</datalist>
							</div>
							<div class="filter-group">
								<label>Rider Name *</label>
								<input type="text" class="form-control rider-name-input" placeholder="Type or choose Rider Name" list="rider-name-datalist" autocomplete="off">
								<datalist id="rider-name-datalist">${riderNameDatalist}</datalist>
								</div>
							</div>
								<!-- Week Selector + Wallet Lock -->
								<div class="dialog-week-row">
									<div class="dialog-week-left">
										<label class="dialog-week-label">WEEK</label>
										<select class="form-control dialog-week-select" style="height:30px;padding:0 10px;max-width:360px;font-size:13px;">
											${this.weeks.map((w, i) =>
												`<option value="${w.week_no}" data-year="${w.year}" ${i === 0 ? 'selected' : ''}>${w.label}</option>`
											).join('')}
										</select>
										<small class="dialog-week-period text-muted" style="font-size:12px;"></small>
									</div>
									<div class="wallet-lock-wrap">
										<label class="wallet-lock-label">
											<input type="checkbox" class="wallet-lock-checkbox">
											<span>Lock Cash Wallet</span>
										</label>
										<small class="wallet-lock-status text-muted">Unlocked</small>
									</div>
								</div>
						</div>

						<!-- Cash Details Section -->
						<div class="section cash-details-section">
							<div class="section-header">
								<h4>Cash Details</h4>
								<div class="date-picker-wrapper">
									<i class="fa fa-calendar"></i>
									<span>Choose date</span>
								</div>
							</div>
							<div class="cash-orders-table-wrapper">
								<table class="cash-orders-table">
									<thead>
										<tr>
											<th>Delivery ID <i class="fa fa-sort"></i></th>
											<th>Order ID <i class="fa fa-sort"></i></th>
											<th>Pickup</th>
											<th>Delivery</th>
											<th>Distance <i class="fa fa-sort"></i></th>
											<th>Date & Time <i class="fa fa-sort"></i></th>
											<th>Order Value <i class="fa fa-sort"></i></th>
											<th>COD Collected</th>
											<th>Submitted <i class="fa fa-sort"></i></th>
											<th>Remaining <i class="fa fa-sort"></i></th>
											<th>Status <i class="fa fa-sort"></i></th>
										</tr>
									</thead>
									<tbody class="cash-orders-body">
										<tr><td colspan="11" class="text-center text-muted py-4">Select a rider to view COD orders</td></tr>
									</tbody>
								</table>
							</div>
							
							<!-- Totals Row -->
							<div class="totals-row">
								<div class="total-item">
									<span class="total-label">Required Collect</span>
									<span class="total-value required-collect">₹0</span>
								</div>
								<div class="total-item">
									<span class="total-label">Total Collect</span>
									<span class="total-value total-collect text-success">₹0</span>
								</div>
								<div class="total-item">
									<span class="total-label">Remaining Collection</span>
									<span class="total-value remaining-collect text-primary">₹0</span>
								</div>
							</div>
						</div>

						<!-- Cash Settlement Input Section -->
						<div class="section settlement-input-section">
							<h4>Cash Settlement</h4>
							<div class="settlement-inputs">
								<div class="input-group">
									<label>Remaining Amount</label>
									<input type="number" class="form-control remaining-amount-input" value="0" readonly>
								</div>
								<div class="input-group">
									<label>Customer Amount</label>
									<input type="number" class="form-control customer-amount-input" value="" placeholder="Enter amount">
								</div>
								<button class="btn btn-primary submit-settlement-btn">
									<i class="fa fa-save"></i> Submit
								</button>
							</div>
						</div>

						<!-- Cash Settlement History -->
						<div class="section history-section">
							<h4>Cash Settlement History</h4>
							<div class="history-list">
								<div class="history-item empty-history">No settlement history yet</div>
							</div>
						</div>

						<!-- Activity Logs Section -->
						<div class="section activity-logs-section">
							<div class="activity-logs-timeline">
								<div class="activity-log-item empty-activity">
									<span class="activity-icon"><i class="fa fa-clock-o text-muted"></i></span>
									<span class="activity-text text-muted">Select a rider to view activity logs</span>
								</div>
							</div>
						</div>
					</div>
				`
			}]
		});

		dialog.show();
		dialog.$wrapper.find('.modal-dialog').css('max-width', '1200px');

		// Store dialog reference
		const $dialog = dialog.$wrapper;

		// Helper: get selected week_no + year from the dialog week dropdown
		const getDialogWeek = function() {
			const $sel  = $dialog.find('.dialog-week-select');
			const wno   = $sel.val()   ? parseInt($sel.val())                             : null;
			const yr    = $sel.find(':selected').data('year') || null;
			return { week_no: wno, year: yr };
		};

		const applyWalletLockState = function(isLocked) {
			const locked = Number(isLocked) === 1;
			$dialog.find('.wallet-lock-checkbox').prop('checked', locked);
			$dialog.find('.wallet-lock-status')
				.text(locked ? 'Locked: new entries disabled' : 'Unlocked')
				.toggleClass('text-danger', locked)
				.toggleClass('text-muted', !locked);
			$dialog.find('.customer-amount-input').prop('disabled', locked);
			$dialog.find('.submit-settlement-btn').prop('disabled', locked);
			$dialog.find('.settlement-input-section').toggleClass('wallet-locked', locked);
		};

		const syncWalletLockState = async function(riderId) {
			if (!riderId) {
				applyWalletLockState(0);
				return;
			}
			const { week_no, year } = getDialogWeek();
			try {
				const res = await frappe.call({
					method: 'sindhiapp.rider.cash_wallet_api.get_cash_wallet_details',
					args: {
						rider_id: riderId,
						week_no: week_no != null ? week_no : null,
						year: year != null ? year : null,
					},
					freeze: false,
				});
				if (!res.message) {
					applyWalletLockState(0);
					return;
				}
				const payload = JSON.parse(res.message);
				if (payload.type === 'success' && payload.data) {
					applyWalletLockState(payload.data.is_complete || 0);
				} else {
					applyWalletLockState(0);
				}
			} catch (_err) {
				applyWalletLockState(0);
			}
		};

		// Helper: resolve rider from typed ID or name, then load data
		const resolveAndLoad = async function(riderId) {
			if (!riderId) return;
			const { week_no, year } = getDialogWeek();
			await self.loadCashSettlementData($dialog, riderId, week_no, year);
			await syncWalletLockState(riderId);
			await self.loadActivityLogs($dialog, riderId);
		};

		// Rider ID input — type freely or pick from datalist
		let riderIdTimer;
		$dialog.on('input', '.rider-id-input', function() {
			clearTimeout(riderIdTimer);
			const val = $(this).val().trim();
			riderIdTimer = setTimeout(async function() {
				const rider = riderById[val];
				if (rider) {
					$dialog.find('.rider-name-input').val(rider.rider_name);
					await resolveAndLoad(rider.rider_id);
				} else if (val.length >= 3) {
					// Allow loading even if typed manually (not in list)
					await resolveAndLoad(val);
				}
			}, 500);
		});

		// Rider Name input — type freely or pick from datalist
		let riderNameTimer;
		$dialog.on('input', '.rider-name-input', function() {
			clearTimeout(riderNameTimer);
			const val = $(this).val().trim();
			riderNameTimer = setTimeout(async function() {
				const rider = riderByName[val];
				if (rider) {
					$dialog.find('.rider-id-input').val(rider.rider_id);
					await resolveAndLoad(rider.rider_id);
				}
			}, 500);
		});

		// Week dropdown change — reload data for the selected week
		$dialog.on('change', '.dialog-week-select', async function() {
			const riderId = $dialog.find('.rider-id-input').val().trim();
			if (riderId) {
				const wno = $(this).val() ? parseInt($(this).val()) : null;
				const yr  = $(this).find(':selected').data('year') || null;
				await self.loadCashSettlementData($dialog, riderId, wno, yr);
				await syncWalletLockState(riderId);
			}
		});

		// Date change
		$dialog.on('change', '.pay-date-input', async function() {
			const riderId = $dialog.find('.rider-id-input').val().trim();
			if (riderId) {
				const { week_no, year } = getDialogWeek();
				await self.loadCashSettlementData($dialog, riderId, week_no, year);
				await syncWalletLockState(riderId);
			}
		});

		$dialog.on('change', '.wallet-lock-checkbox', async function() {
			const riderId = $dialog.find('.rider-id-input').val().trim();
			const nextChecked = $(this).is(':checked');
			if (!riderId) {
				frappe.msgprint({
					title: 'Rider Required',
					indicator: 'orange',
					message: 'Please select Rider ID before changing lock status.'
				});
				$(this).prop('checked', false);
				return;
			}

			const { week_no, year } = getDialogWeek();
			if (week_no == null || year == null) {
				frappe.msgprint({
					title: 'Week Required',
					indicator: 'orange',
					message: 'Please select a valid week before changing lock status.'
				});
				$(this).prop('checked', false);
				return;
			}

			const performToggle = async (targetValue) => {
				try {
					const lockRes = await frappe.call({
						method: 'sindhiapp.rider.cash_wallet_api.toggle_cash_wallet_complete',
						args: {
							rider_id: riderId,
							week_no,
							year,
							is_complete: targetValue,
						},
						freeze: true,
						freeze_message: targetValue === 1 ? 'Locking cash wallet...' : 'Unlocking cash wallet...'
					});
					if (!lockRes.message) {
						throw new Error('No response from server');
					}
					const lockData = JSON.parse(lockRes.message);
					if (lockData.type !== 'success') {
						frappe.msgprint({ title: 'Error', indicator: 'red', message: lockData.message || 'Failed to update lock status' });
						$(this).prop('checked', targetValue !== 1);
						await syncWalletLockState(riderId);
						return;
					}
					applyWalletLockState(targetValue);
					frappe.show_alert({
						message: targetValue === 1 ? 'Cash wallet locked successfully' : 'Cash wallet unlocked successfully',
						indicator: 'green'
					});
					await self.load_data();
					self.render();
					self.bind_events();
				} catch (err) {
					frappe.msgprint({
						title: 'Error',
						indicator: 'red',
						message: 'Failed to update lock status'
					});
					$(this).prop('checked', targetValue !== 1);
					await syncWalletLockState(riderId);
				}
			};

			if (nextChecked) {
				frappe.confirm(
					'Are you sure you want to lock the cash wallet(s)? This action cannot be undone for the current week.',
					async () => { await performToggle(1); },
					() => {
						$(this).prop('checked', false);
						applyWalletLockState(0);
					}
				);
			} else {
				frappe.msgprint({
					title: 'Action Not Allowed',
					indicator: 'orange',
					message: 'Are you sure you want to lock the cash wallet(s)? This action cannot be undone for the current week.'
				});
				$(this).prop('checked', true);
				applyWalletLockState(1);
			}
		});

		// ── Prefill rider + week when opened from View button ───────────────────
		if (opts.prefill_rider_id) {
			const prefillRider = riderById[opts.prefill_rider_id];
			$dialog.find('.rider-id-input').val(opts.prefill_rider_id);
			if (prefillRider) {
				$dialog.find('.rider-name-input').val(prefillRider.rider_name);
			}
			// Select the correct week in the dropdown if week_no + year are provided
			if (opts.prefill_week_no) {
				const $opts = $dialog.find('.dialog-week-select option');
				$opts.each(function() {
					if (String($(this).val()) === String(opts.prefill_week_no) &&
					    String($(this).data('year')) === String(opts.prefill_year)) {
						$dialog.find('.dialog-week-select').val($(this).val());
						return false;
					}
				});
			}
			const { week_no, year } = getDialogWeek();
			await self.loadCashSettlementData($dialog, opts.prefill_rider_id, week_no, year);
			await syncWalletLockState(opts.prefill_rider_id);
			await self.loadActivityLogs($dialog, opts.prefill_rider_id);
		}

		// Submit settlement
		$dialog.on('click', '.submit-settlement-btn', async function() {
			const riderId = $dialog.find('.rider-id-input').val().trim();
			const customerAmount = parseFloat($dialog.find('.customer-amount-input').val()) || 0;
			const isLocked = $dialog.find('.wallet-lock-checkbox').is(':checked');
			
			if (!riderId) {
				frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Please select a rider' });
				return;
			}

			if (isLocked) {
				frappe.msgprint({
					title: 'Cash Wallet Locked',
					indicator: 'orange',
					message: 'This rider cash wallet is locked for this week. Please unlock it first.'
				});
				return;
			}
			
			if (customerAmount <= 0) {
				frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Please enter a valid amount' });
				return;
			}

			// Retrieve week context stored by loadCashSettlementData
			const weekInfo = $dialog.data('week_info') || {};
			const requiredCollect = parseFloat($dialog.data('required_collect') || 0);

			try {
				const res = await frappe.call({
					method: 'sindhiapp.rider.cash_wallet_api.submit_cash',
					args: {
						rider_id: riderId,
						amount: customerAmount,
						period: weekInfo.period || null,
						total_this_week: requiredCollect,
						week_start: weekInfo.week_start || null,
						week_end: weekInfo.week_end || null,
						verified_by: frappe.session.user_fullname || 'Store Manager'
					},
					freeze: true,
					freeze_message: 'Submitting cash settlement...'
				});
				
				if (res.message) {
					const data = JSON.parse(res.message);
					if (data.type === 'success') {
						frappe.show_alert({ message: 'Cash settlement submitted successfully', indicator: 'green' });
						const { week_no, year } = getDialogWeek();
						await self.loadCashSettlementData($dialog, riderId, week_no, year);
						await syncWalletLockState(riderId);
						$dialog.find('.customer-amount-input').val('');
						await self.load_data();
						self.render();
						self.bind_events();
					} else {
						frappe.msgprint({ title: 'Error', indicator: 'red', message: data.message });
					}
				}
			} catch (err) {
				frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to submit settlement' });
			}
		});
	}

	async loadCashSettlementData($dialog, riderId, week_no, year) {
		if (!riderId) return;

		const payDate = $dialog.find('.pay-date-input').val();
		
		try {
			const res = await frappe.call({
				method: 'sindhiapp.rider.cash_wallet_api.get_rider_cod_orders',
				args: {
					rider_id: riderId,
					pay_date: payDate || null,
					week_no: week_no != null ? week_no : null,
					year: year != null ? year : null,
				},
				freeze: true,
				freeze_message: 'Loading COD orders...'
			});

			if (res.message) {
				const data = JSON.parse(res.message);
				if (data.type !== 'success') {
					frappe.msgprint({ title: 'Error loading COD orders', indicator: 'red', message: data.message || 'Unknown error from server' });
					return;
				}
				if (data.type === 'success' && data.data) {
					const { orders, totals, history, week_info } = data.data;

					// Store week context on the dialog for use in submit
					$dialog.data('week_info', week_info || {});
					$dialog.data('required_collect', totals ? totals.required_collect : 0);

					// Update period label next to the week dropdown
					if (week_info && week_info.period) {
						$dialog.find('.dialog-week-period').text(week_info.period);
					}
					
					// Update orders table
					if (orders && orders.length > 0) {
						const rows = orders.map(o => `
							<tr>
								<td>${o.delivery_id || o.delivery_code || '-'}</td>
								<td>${o.order_id || '-'}</td>
								<td>${this.truncateText(o.pickup || 'Store', 12)}</td>
								<td>${this.truncateText(o.delivery_address || '-', 20)}</td>
								<td>${o.distance_km ? parseFloat(o.distance_km).toFixed(2) : 0} km</td>
								<td>${o.delivery_date || '-'} ${o.delivery_time || ''}</td>
								<td>₹${this.fmt(o.order_value)}</td>
								<td class="text-primary">₹${this.fmt(o.cod_collected)}</td>
								<td class="text-success">₹${this.fmt(o.submitted || 0)}</td>
								<td class="${parseFloat(o.remaining || 0) > 0 ? 'text-danger' : 'text-success'}">₹${this.fmt(o.remaining || 0)}</td>
								<td>${this.getOrderStatusBadge(o.order_status)}</td>
							</tr>
						`).join('');
						$dialog.find('.cash-orders-body').html(rows);
					} else {
						$dialog.find('.cash-orders-body').html('<tr><td colspan="11" class="text-center text-muted py-4">No COD orders found for this week</td></tr>');
					}
					
					// Update totals
					$dialog.find('.required-collect').text(`₹${this.fmt(totals.required_collect)}`);
					$dialog.find('.total-collect').text(`₹${this.fmt(totals.total_submitted)}`);
					$dialog.find('.remaining-collect').text(`₹${this.fmt(totals.remaining_collection)}`);
					$dialog.find('.remaining-amount-input').val((totals.remaining_collection || 0).toFixed(2));
					
					// Update history — render as table matching the View dialog
					if (history && history.length > 0) {
						const historyRows = history.map(h => `
							<tr>
								<td>${h.submission_date || '-'}</td>
								<td>₹${this.fmt(h.total_this_week)}</td>
								<td>₹${this.fmt(h.amount_submitted)}</td>
								<td>₹${this.fmt(h.remaining_amount)}</td>
								<td>${h.submission_date || '-'} | ${h.submission_time || ''}</td>
								<td>${h.verified_by || '-'}</td>
							</tr>
						`).join('');
						$dialog.find('.history-list').html(`
							<table class="table table-bordered" style="width:100%;font-size:13px;margin:0;">
								<thead style="background:var(--bg-light-gray,#f8f9fa);">
									<tr>
										<th>Date</th>
										<th>Total This Week</th>
										<th>Amount</th>
										<th>Remaining</th>
										<th>Submission Date &amp; Time</th>
										<th>Verified By</th>
									</tr>
								</thead>
								<tbody>${historyRows}</tbody>
							</table>
						`);
					} else {
						$dialog.find('.history-list').html('<div class="history-item empty-history" style="padding:10px;color:var(--text-muted);">No settlement history yet</div>');
					}
				}
			}
		} catch (err) {
			console.error('Error loading settlement data:', err);
			frappe.show_alert({ message: 'Failed to load COD orders', indicator: 'orange' });
		}
	}

	async loadActivityLogs($dialog, riderId) {
		if (!riderId) return;
		
		// Show loading state
		$dialog.find('.activity-logs-timeline').html(`
			<div class="activity-log-item">
				<span class="activity-icon"><i class="fa fa-spinner fa-spin text-muted"></i></span>
				<span class="activity-text text-muted">Loading activity logs...</span>
			</div>
		`);
		
		try {
			const res = await frappe.call({
				method: 'sindhiapp.rider.cash_wallet_api.get_cash_wallet_activity_logs',
				args: { rider_id: riderId }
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
										${a.message ? `<span class="activity-details text-muted">${a.message}</span>` : ''}
									</span>
								</div>
							`;
						}).join('');
						$dialog.find('.activity-logs-timeline').html(activityHtml);
					} else {
						$dialog.find('.activity-logs-timeline').html(`
							<div class="activity-log-item empty-activity">
								<span class="activity-icon"><i class="fa fa-clock-o text-muted"></i></span>
								<span class="activity-text text-muted">No activity recorded yet</span>
							</div>
						`);
					}
				} else {
					$dialog.find('.activity-logs-timeline').html(`
						<div class="activity-log-item empty-activity">
							<span class="activity-icon"><i class="fa fa-clock-o text-muted"></i></span>
							<span class="activity-text text-muted">No activity recorded yet</span>
						</div>
					`);
				}
			}
		} catch (err) {
			console.error('Error loading activity logs:', err);
			$dialog.find('.activity-logs-timeline').html(`
				<div class="activity-log-item empty-activity">
					<span class="activity-icon"><i class="fa fa-exclamation-circle text-warning"></i></span>
					<span class="activity-text text-muted">Could not load activity logs</span>
				</div>
			`);
		}
	}

	truncateText(text, maxLen) {
		if (!text) return '-';
		return text.length > maxLen ? text.substring(0, maxLen) + '...' : text;
	}

	getStatusBadge(status) {
		const colors = {
			'Settled':              'background:#d4edda;color:#155724',
			'Submitted':            'background:#cce5ff;color:#004085',
			'Partially Submitted':  'background:#fff3cd;color:#856404',
			'Partially-Settled':    'background:#fff3cd;color:#856404',
			'Pending':              'background:#f8d7da;color:#721c24'
		};
		return `<span class="status-badge" style="${colors[status] || 'background:#e9ecef;color:#495057'};padding:4px 8px;border-radius:4px;font-size:11px;">${status || 'Pending'}</span>`;
	}

	getOrderStatusBadge(status) {
		const colors = {
			'Submitted':           'background:#d4edda;color:#155724',
			'Partially Submitted': 'background:#fff3cd;color:#856404',
			'Pending':             'background:#f8d7da;color:#721c24',
		};
		const label = status || 'Pending';
		return `<span class="status-badge" style="${colors[label] || 'background:#e9ecef;color:#495057'};padding:4px 8px;border-radius:4px;font-size:11px;">${label}</span>`;
	}

	async show_view_dialog(riderId, weekNo, year) {
		// Delegate to the Add dialog with rider pre-filled so both View and Add share the same popup
		await this.show_add_dialog({
			prefill_rider_id: riderId,
			prefill_week_no: weekNo || this.filters.week_no,
			prefill_year: year || this.filters.year
		});
	}

	/* --- OLD show_view_dialog (kept for reference) ---
	async show_view_dialog_OLD(riderId, weekNo, year) {
		const self = this;

		// First try to find wallet from cached data for this specific week
		let cachedWallet = this.wallets.find(w =>
			(w.rider_id === riderId || w.rider_id === String(riderId)) &&
			(weekNo == null || String(w.week_no) === String(weekNo))
		);

		// Get wallet details from API (for submission history)
		let walletData = null;
		try {
			const apiArgs = { rider_id: String(riderId) };
			if (weekNo) apiArgs.week_no = weekNo;
			const res = await frappe.call({
				method: 'sindhiapp.rider.cash_wallet_api.get_cash_wallet_details',
				args: apiArgs,
				freeze: true,
				freeze_message: 'Loading wallet details...'
			});
			if (res.message) {
				const data = JSON.parse(res.message);
				if (data.type === 'success') {
					walletData = data.data;
				}
			}
		} catch (err) {
			console.error('Error loading wallet details:', err);
		}

		// Use cached data if API fails, merge with API data if available
		if (!walletData && cachedWallet) {
			walletData = {...cachedWallet, submissions: []};
		} else if (walletData && cachedWallet) {
			walletData = {...cachedWallet, ...walletData};
		}

		if (!walletData) {
			frappe.msgprint({
				title: 'Error',
				indicator: 'red',
				message: `Cash wallet not found for rider ${riderId}`
			});
			return;
		}

		const w = walletData;

		// Build submission history table
		let historyRows = '';
		if (w.submissions && w.submissions.length > 0) {
			historyRows = w.submissions.map(s => `
				<tr>
					<td>${s.submission_date || '-'}</td>
					<td>₹${this.fmt(s.total_this_week)}</td>
					<td>₹${this.fmt(s.amount_submitted)}</td>
					<td>₹${this.fmt(s.remaining_amount)}</td>
					<td>${s.submission_date} | ${s.submission_time || ''}</td>
					<td>${s.verified_by || '-'}</td>
				</tr>
			`).join('');
		} else {
			historyRows = '<tr><td colspan="6" class="text-center text-muted">No submissions found</td></tr>';
		}

		const dialog = new frappe.ui.Dialog({
			title: `Cash Wallet - ${riderId}`,
			size: 'large',
			fields: [{
				fieldtype: 'HTML',
				options: `
					<div class="view-cash-wallet">
						<div class="section"><h5>RIDER INFO</h5>
							<div class="grid">
								<div><label>Rider ID</label><span>${w.rider_id || '-'}</span></div>
								<div><label>Name</label><span>${w.rider_name || '-'}</span></div>
								<div><label>Status</label>
									<select class="form-control status-dropdown" data-rider-id="${w.rider_id}" style="width: auto; display: inline-block; min-width: 130px;">
										<option value="Pending" ${w.status === 'Pending' ? 'selected' : ''}>Pending</option>
										<option value="Submitted" ${w.status === 'Submitted' ? 'selected' : ''}>Submitted</option>
										<option value="Verified" ${w.status === 'Verified' ? 'selected' : ''}>Verified</option>
										<option value="Settled" ${w.status === 'Settled' ? 'selected' : ''}>Settled</option>
									</select>
								</div>
							</div>
						</div>
						<div class="section"><h5>CASH DETAILS</h5>
							<div class="grid">
								<div><label>COD Collected</label><span class="text-primary font-weight-bold">₹${this.fmt(w.cod_collected)}</span></div>
								<div><label>Submitted</label><span class="text-success">₹${this.fmt(w.submitted)}</span></div>
								<div><label>Pending</label><span class="text-danger">₹${this.fmt(w.pending)}</span></div>
								<div><label>Today</label><span>₹${this.fmt(w.today_collection)}</span></div>
							</div>
						</div>
						<div class="section"><h5>ORDER DETAILS</h5>
							<div class="grid">
								<div><label>Total Orders</label><span>${w.total_orders || 0}</span></div>
								<div><label>COD Orders</label><span>${w.cod_orders || 0}</span></div>
								<div><label>Last Submission</label><span>${w.last_submission_date || '-'}</span></div>
								<div><label>Total Submissions</label><span>${w.total_submissions || 0}</span></div>
							</div>
						</div>
						<div class="section"><h5>SUBMISSION HISTORY</h5>
							<table class="submission-history table table-bordered">
								<thead>
									<tr>
										<th>Date</th>
										<th>Total This Week</th>
										<th>Amount</th>
										<th>Remaining</th>
										<th>Submission Date & Time</th>
										<th>Verified By</th>
									</tr>
								</thead>
								<tbody>${historyRows}</tbody>
							</table>
						</div>
					</div>
				`
			}]
		});
		
		// Status dropdown change handler
		dialog.$wrapper.on('change', '.status-dropdown', async function() {
			const newStatus = $(this).val();
			const rId = $(this).data('rider-id');
			
			try {
				const res = await frappe.call({
					method: 'sindhiapp.rider.cash_wallet_api.update_wallet_status',
					args: { rider_id: rId, status: newStatus, verified_by: frappe.session.user_fullname || 'Store Manager' },
					freeze: true, freeze_message: 'Updating status...'
				});
				
				if (res.message) {
					const data = JSON.parse(res.message);
					if (data.type === 'success') {
						frappe.show_alert({ message: `Status updated to ${newStatus}`, indicator: 'green' });
						await self.load_data();
						self.render();
						self.bind_events();
					} else {
						frappe.msgprint({ title: 'Error', indicator: 'red', message: data.message });
						$(this).val(w.status);
					}
				}
			} catch (err) {
				frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to update status' });
				$(this).val(w.status);
			}
		});
		
		dialog.show();
		dialog.$wrapper.find('.modal-dialog').css('max-width', '900px');
	}
	--- END OLD show_view_dialog --- */

	export_csv() {
		const headers = ['Rider ID', 'Name', 'City', 'COD Collected', 'Submitted', 'Pending',
			'Today', 'This Week', 'Total Orders', 'COD Orders', 'Last Submission', 'Status', 
			'Verified By', 'Submissions'];
		let csv = headers.join(',') + '\n';
		this.wallets.forEach(w => {
			csv += [w.rider_id, `"${w.rider_name || ''}"`, w.city,
				w.cod_collected || 0, w.submitted || 0, w.pending || 0,
				w.today_collection || 0, w.this_week_collection || 0,
				w.total_orders || 0, w.cod_orders || 0,
				w.last_submission_date, w.status, w.verified_by,
				w.total_submissions || 0].join(',') + '\n';
		});
		const blob = new Blob([csv], { type: 'text/csv' });
		const a = document.createElement('a');
		a.href = URL.createObjectURL(blob);
		a.download = `cash_wallets_${frappe.datetime.now_date()}.csv`;
		a.click();
		frappe.show_alert({ message: 'Exported', indicator: 'green' });
	}
}
