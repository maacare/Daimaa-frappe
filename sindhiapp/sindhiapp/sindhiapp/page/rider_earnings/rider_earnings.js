frappe.pages['rider-earnings'].on_page_load = function(wrapper) {
	var page = frappe.ui.make_app_page({
		parent: wrapper,
		title: 'Rider Earnings',
		single_column: true
	});

	new RiderEarnings(page);
}

class RiderEarnings {
	constructor(page) {
		this.page = page;
		this.wrapper = $(page.body);
		this.earnings = [];
		this.pagination = { page: 1, page_size: 20, total: 0, total_pages: 0 };
		this.filters = { search: '', city: '', period: '' };
		this.filter_options = { cities: [], periods: [] };
		this.sort = { field: 'creation', order: 'desc' };
		this.init();
	}

	async init() {
		this.render_skeleton();
		await this.load_data();
		this.render();
		this.bind_events();
	}

	render_skeleton() {
		this.wrapper.html(`
			<div class="earnings-container">
				<div class="loading-indicator text-muted">Loading earnings data...</div>
			</div>
		`);
	}

	async load_data() {
		try {
			const response = await frappe.call({
				method: 'sindhiapp.rider.rider_earnings_api.get_rider_earnings',
				args: {
					page: this.pagination.page,
					page_size: this.pagination.page_size,
					search: this.filters.search || null,
					city: this.filters.city || null,
					period: this.filters.period || null,
					sort_field: this.sort.field,
					sort_order: this.sort.order
				},
				freeze: false
			});

			if (response.message) {
				const data = JSON.parse(response.message);
				if (data.type === 'success') {
					this.earnings = data.data.earnings || [];
					this.pagination = data.data.pagination;
					this.filter_options = data.data.filters;
				} else {
					frappe.msgprint({
						title: 'Error',
						indicator: 'red',
						message: data.message || 'Failed to load earnings data'
					});
				}
			}
		} catch (err) {
			console.error('Error loading earnings:', err);
			frappe.msgprint({
				title: 'Error',
				indicator: 'red',
				message: 'Failed to load earnings data. Please try again.'
			});
		}
	}

	render() {
		this.wrapper.html(`
			<style>
				.earnings-container {
					padding: 20px;
					background: #f8f9fa;
					min-height: calc(100vh - 120px);
				}
				.earnings-header {
					background: white;
					padding: 20px;
					border-radius: 8px;
					margin-bottom: 15px;
					box-shadow: 0 1px 3px rgba(0,0,0,0.1);
					display: flex;
					justify-content: space-between;
					align-items: center;
				}
				.earnings-header h3 {
					margin: 0;
					color: #2c3e50;
					font-size: 20px;
				}
				.search-section {
					background: white;
					padding: 15px 20px;
					border-radius: 8px;
					margin-bottom: 15px;
					box-shadow: 0 1px 3px rgba(0,0,0,0.1);
					display: flex;
					gap: 15px;
					align-items: center;
				}
				.search-box {
					flex: 1;
					position: relative;
				}
				.search-box input {
					padding-left: 35px;
				}
				.search-box i {
					position: absolute;
					left: 12px;
					top: 50%;
					transform: translateY(-50%);
					color: #999;
				}
				.filters-section {
					background: white;
					padding: 15px 20px;
					border-radius: 8px;
					margin-bottom: 15px;
					box-shadow: 0 1px 3px rgba(0,0,0,0.1);
					display: flex;
					gap: 15px;
					flex-wrap: wrap;
				}
				.filters-section select {
					min-width: 150px;
				}
				.table-section {
					background: white;
					border-radius: 8px;
					box-shadow: 0 1px 3px rgba(0,0,0,0.1);
					overflow: hidden;
				}
				.earnings-table {
					width: 100%;
					border-collapse: collapse;
				}
				.earnings-table thead {
					background: #f8f9fa;
					border-bottom: 2px solid #dee2e6;
				}
				.earnings-table th {
					padding: 12px 15px;
					text-align: left;
					font-weight: 600;
					font-size: 13px;
					color: #495057;
					white-space: nowrap;
				}
				.earnings-table td {
					padding: 12px 15px;
					border-bottom: 1px solid #dee2e6;
					font-size: 13px;
				}
				.earnings-table tbody tr:hover {
					background-color: #f8f9fa;
				}
				.rider-id {
					color: #007bff;
					font-weight: 500;
					font-family: monospace;
				}
				.currency {
					font-family: monospace;
					font-weight: 500;
				}
				.text-success {
					color: #28a745;
				}
				.text-danger {
					color: #dc3545;
				}
				.pagination-section {
					padding: 15px 20px;
					display: flex;
					justify-content: space-between;
					align-items: center;
					border-top: 1px solid #dee2e6;
				}
				.pagination-info {
					color: #666;
					font-size: 14px;
				}
				.pagination-controls button {
					margin-left: 5px;
				}
				.empty-state {
					text-align: center;
					padding: 60px 20px;
					color: #999;
				}
				.empty-state i {
					font-size: 48px;
					margin-bottom: 15px;
					opacity: 0.3;
				}
			</style>

			<div class="earnings-container">
				<!-- Header -->
				<div class="earnings-header">
					<div>
						<h3>🏍️ Rider Earnings</h3>
						<p class="text-muted" style="margin: 5px 0 0 0; font-size: 13px;">
							Track and monitor rider earnings and payouts
						</p>
					</div>
					<div>
						<button class="btn btn-primary btn-sm export-btn">
							<i class="fa fa-download"></i> Export CSV
						</button>
					</div>
				</div>

				<!-- Search -->
				<div class="search-section">
					<div class="search-box">
						<i class="fa fa-search"></i>
						<input type="text" class="form-control search-input" 
							placeholder="Search by rider name or ID..." 
							value="${this.filters.search || ''}">
					</div>
					<button class="btn btn-default btn-sm filters-toggle-btn">
						<i class="fa fa-filter"></i> Filters
					</button>
				</div>

				<!-- Filters -->
				<div class="filters-section" style="display: none;">
					<select class="form-control filter-city">
						<option value="">All Cities</option>
						${this.filter_options.cities.map(c => 
							`<option value="${c}" ${this.filters.city === c ? 'selected' : ''}>${c}</option>`
						).join('')}
					</select>
					<select class="form-control filter-period">
						<option value="">All Periods</option>
						${this.filter_options.periods.map(p => 
							`<option value="${p}" ${this.filters.period === p ? 'selected' : ''}>${p}</option>`
						).join('')}
					</select>
					<select class="form-control sort-field">
						<option value="creation" ${this.sort.field === 'creation' ? 'selected' : ''}>Latest</option>
						<option value="rider_name" ${this.sort.field === 'rider_name' ? 'selected' : ''}>Rider Name</option>
						<option value="net_payout" ${this.sort.field === 'net_payout' ? 'selected' : ''}>Net Payout</option>
						<option value="deliveries_completed" ${this.sort.field === 'deliveries_completed' ? 'selected' : ''}>Deliveries</option>
					</select>
					<button class="btn btn-default btn-sm reset-filters-btn">
						<i class="fa fa-refresh"></i> Reset
					</button>
				</div>

				<!-- Table -->
				<div class="table-section">
					<div style="overflow-x: auto;">
						<table class="earnings-table">
							<thead>
								<tr>
									<th>Rider ID</th>
									<th>Name</th>
									<th>Time Period</th>
									<th>Fixed Amount</th>
									<th>Incentives</th>
									<th>On-Time</th>
									<th>Shift Bonus</th>
									<th>Rating Bonus</th>
									<th>Refer & Earn</th>
									<th>Deductions</th>
									<th>Deliveries</th>
									<th>Today</th>
									<th>This Week</th>
									<th>Last Payout</th>
									<th>Actions</th>
								</tr>
							</thead>
							<tbody>
								${this.render_table_body()}
							</tbody>
						</table>
					</div>

					<!-- Pagination -->
					<div class="pagination-section">
						<div class="pagination-info">
							Showing ${this.get_pagination_info()}
						</div>
						<div class="pagination-controls">
							<button class="btn btn-default btn-sm prev-btn" 
								${this.pagination.page <= 1 ? 'disabled' : ''}>
								<i class="fa fa-chevron-left"></i> Previous
							</button>
							<button class="btn btn-default btn-sm next-btn" 
								${this.pagination.page >= this.pagination.total_pages ? 'disabled' : ''}>
								Next <i class="fa fa-chevron-right"></i>
							</button>
						</div>
					</div>
				</div>
			</div>
		`);
	}

	render_table_body() {
		if (!this.earnings || this.earnings.length === 0) {
			return `
				<tr>
					<td colspan="15" class="empty-state">
						<i class="fa fa-inbox"></i>
						<h4>No earnings found</h4>
						<p>Try adjusting your filters</p>
					</td>
				</tr>
			`;
		}

		return this.earnings.map(earning => `
			<tr>
				<td><span class="rider-id">${earning.rider_id || '-'}</span></td>
				<td>${earning.rider_name || '-'}</td>
				<td>${earning.period || '-'}</td>
				<td class="currency">${this.format_currency(earning.fixed_amount)}</td>
				<td class="currency text-success">${this.format_currency(earning.incentives)}</td>
				<td class="currency text-success">${this.format_currency(earning.ontime_bonus)}</td>
				<td class="currency text-success">${this.format_currency(earning.shift_bonus)}</td>
				<td class="currency text-success">${this.format_currency(earning.rating_bonus)}</td>
				<td class="currency text-success">${this.format_currency(earning.referral_incentive)}</td>
				<td class="currency text-danger">${this.format_currency(earning.deductions)}</td>
				<td>${earning.deliveries || 0}</td>
				<td class="currency">${this.format_currency(earning.today_earnings)}</td>
				<td class="currency">${this.format_currency(earning.week_earnings)}</td>
				<td>${this.format_date(earning.last_payout)}</td>
				<td>
					<button class="btn btn-xs btn-primary view-btn" data-payout-id="${earning.payout_id}">
						<i class="fa fa-eye"></i> View
					</button>
				</td>
			</tr>
		`).join('');
	}

	get_pagination_info() {
		if (this.pagination.total === 0) return '0 results';
		const start = (this.pagination.page - 1) * this.pagination.page_size + 1;
		const end = Math.min(this.pagination.page * this.pagination.page_size, this.pagination.total);
		return `${start}-${end} of ${this.pagination.total} results`;
	}

	format_currency(amount) {
		return '₹' + parseFloat(amount || 0).toFixed(2).replace(/\d(?=(\d{3})+\.)/g, '$&,');
	}

	format_date(dateString) {
		if (!dateString) return '-';
		const date = new Date(dateString);
		return date.toLocaleDateString('en-IN', { year: 'numeric', month: '2-digit', day: '2-digit' });
	}

	bind_events() {
		const self = this;

		// Unbind all previous event handlers to prevent duplicates
		this.wrapper.find('.search-input').off('input');
		this.wrapper.find('.filters-toggle-btn').off('click');
		this.wrapper.find('.filter-city').off('change');
		this.wrapper.find('.filter-period').off('change');
		this.wrapper.find('.sort-field').off('change');
		this.wrapper.find('.reset-filters-btn').off('click');
		this.wrapper.find('.prev-btn').off('click');
		this.wrapper.find('.next-btn').off('click');
		this.wrapper.find('.view-btn').off('click');
		this.wrapper.find('.export-btn').off('click');

		// Search
		let searchTimeout;
		this.wrapper.find('.search-input').on('input', function() {
			clearTimeout(searchTimeout);
			searchTimeout = setTimeout(() => {
				self.filters.search = $(this).val();
				self.pagination.page = 1;
				self.reload();
			}, 500);
		});

		// Toggle filters
		this.wrapper.find('.filters-toggle-btn').on('click', function() {
			self.wrapper.find('.filters-section').slideToggle();
		});

		// City filter
		this.wrapper.find('.filter-city').on('change', function() {
			self.filters.city = $(this).val();
			self.pagination.page = 1;
			self.reload();
		});

		// Period filter
		this.wrapper.find('.filter-period').on('change', function() {
			self.filters.period = $(this).val();
			self.pagination.page = 1;
			self.reload();
		});

		// Sort field
		this.wrapper.find('.sort-field').on('change', function() {
			self.sort.field = $(this).val();
			self.pagination.page = 1;
			self.reload();
		});

		// Reset filters
		this.wrapper.find('.reset-filters-btn').on('click', function() {
			self.filters = { search: '', city: '', period: '' };
			self.sort = { field: 'creation', order: 'desc' };
			self.pagination.page = 1;
			self.reload();
		});

		// Pagination
		this.wrapper.find('.prev-btn').on('click', function() {
			if (self.pagination.page > 1) {
				self.pagination.page--;
				self.reload();
			}
		});

		this.wrapper.find('.next-btn').on('click', function() {
			if (self.pagination.page < self.pagination.total_pages) {
				self.pagination.page++;
				self.reload();
			}
		});

		// View details
		this.wrapper.find('.view-btn').on('click', function() {
			const payoutId = $(this).data('payout-id');
			frappe.set_route('Form', 'Rider Payout', payoutId);
		});

		// Export CSV
		this.wrapper.find('.export-btn').on('click', function() {
			self.export_csv();
		});
	}

	async reload() {
		this.render_skeleton();
		await this.load_data();
		this.render();
		this.bind_events();
	}

	async export_csv() {
		try {
			frappe.show_alert({
				message: 'Preparing CSV export...',
				indicator: 'blue'
			});

			const response = await frappe.call({
				method: 'sindhiapp.rider.rider_earnings_api.export_earnings_csv',
				args: {
					search: this.filters.search || null,
					city: this.filters.city || null,
					period: this.filters.period || null
				}
			});

			if (response.message) {
				const data = JSON.parse(response.message);
				if (data.type === 'success') {
					frappe.show_alert({
						message: 'CSV exported successfully',
						indicator: 'green'
					});
					// The download should be handled by Frappe's download mechanism
				} else {
					frappe.msgprint({
						title: 'Error',
						indicator: 'red',
						message: data.message || 'Failed to export CSV'
					});
				}
			}
		} catch (err) {
			console.error('Error exporting CSV:', err);
			frappe.msgprint({
				title: 'Error',
				indicator: 'red',
				message: 'Failed to export CSV. Please try again.'
			});
		}
	}
}
