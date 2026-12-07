frappe.pages['incentive-management'].on_page_load = function(wrapper) {
	var page = frappe.ui.make_app_page({
		parent: wrapper,
		title: 'Incentive & Variable Management',
		single_column: false
	});

	// Add custom CSS
	frappe.require('assets/sindhiapp/css/incentive_management.css');

	// Initialize the page
	new IncentiveManagement(page);
}

class IncentiveManagement {
	constructor(page) {
		this.page = page;
		this.wrapper = $(page.body);
		this.pay_settings = {};
		this.milestones = [];
		this.ontime_bonus = {};
		this.rating_bonus = {};
		this.shift_bonuses = [];
		this.shift_bonus_enabled = 1;
		this.referral_bonus = {};
		this.referral_bonus_enabled = 1;
		this.festival_bonus = {};
		this.festival_bonus_enabled = 1;
		this.deduction_rules = [];
		this.deduction_settings = {};
		this.deduction_policy_enabled = 1;
		this.custom_incentives = [];
		this.next_week_saved = false;  // true once next-week rate card has been generated

		// Week filter state
		this.current_week_info = {}; // { week_number, year, week_start_date, week_end_date }
		this.next_week_info = {};    // { week_number, year, week_start_date } for next payout week
		this.selected_week = null;   // null = current week; { week_number, year } = historical
		this.available_weeks = [];   // list from get_available_weeks API
		
		this.init();
	}

	async init() {
		this.render_skeleton();
		await this.load_week_info();
		await this.load_data();
		this.render();
		this.bind_events();
		this.loadRateCardActivityLogs();
	}

	async load_week_info() {
		try {
			const [week_resp, avail_resp, next_resp] = await Promise.all([
				frappe.call({ method: 'sindhiapp.rider.incentive_api.get_current_week_info', freeze: false }),
				frappe.call({ method: 'sindhiapp.rider.incentive_api.get_available_weeks', freeze: false }),
				frappe.call({ method: 'sindhiapp.rider.incentive_api.get_next_week_info', freeze: false })
			]);
			if (week_resp.message) {
				const d = JSON.parse(week_resp.message);
				if (d.type === 'success') this.current_week_info = d.data || {};
			}
			if (avail_resp.message) {
				const d = JSON.parse(avail_resp.message);
				if (d.type === 'success') this.available_weeks = d.data || [];
			}
			if (next_resp.message) {
				const d = JSON.parse(next_resp.message);
				if (d.type === 'success') this.next_week_info = d.data || {};
			}
			// Derive whether next-week rate card has already been saved
			// available_weeks includes an entry for the next week when a draft exists
			const _nwn = this.next_week_info.week_number;
			const _nyr = this.next_week_info.year;
			this.next_week_saved = !!(_nwn && _nyr &&
				this.available_weeks.some(
					w => parseInt(w.week_number) === parseInt(_nwn) && parseInt(w.year) === parseInt(_nyr)
				)
			);
		} catch (e) {
			console.error('Failed to load week info', e);
		}
	}

	render_skeleton() {
		this.wrapper.html(`
			<div class="incentive-management-container">
				<div class="loading-indicator">
					<span class="text-muted">Loading...</span>
				</div>
			</div>
		`);
	}

	async load_data() {
		// Historical week — load everything from the week snapshot in one call
		if (this.selected_week) {
			try {
				const resp = await frappe.call({
					method: 'sindhiapp.rider.incentive_api.get_rate_card_for_week',
					args: { week_number: this.selected_week.week_number, year: this.selected_week.year },
					freeze: false
				});
				if (resp.message) {
					const d = JSON.parse(resp.message);
					if (d.type === 'success') {
						const rc = d.data;
						this.pay_settings      = rc.pay_settings      || {};
						this.milestones        = rc.milestones        || [];
						this.ontime_bonus      = rc.ontime_bonus      || {};
						this.rating_bonus      = rc.rating_bonus      || {};
						this.shift_bonuses     = rc.shift_bonuses     || [];
						this.referral_bonus    = rc.referral_bonus    || {};
						this.festival_bonus    = rc.festival_bonus    || {};
						this.deduction_rules   = rc.deduction_rules   || [];
						this.deduction_settings = rc.deduction_settings || {};
						this.custom_incentives = [];
					}
				}
			} catch (err) {
				console.error('Error loading historical week data:', err);
			}
			return;
		}

		try {
			// Load Pay Settings
			const pay_response = await frappe.call({
				method: 'sindhiapp.rider.incentive_api.get_pay_settings',
				freeze: false
			});
			
			if (pay_response.message) {
				const data = JSON.parse(pay_response.message);
				if (data.type === 'success') {
					this.pay_settings = data.data;
				}
			}

			// Load Milestones
			const milestone_response = await frappe.call({
				method: 'sindhiapp.rider.incentive_api.get_milestones',
				freeze: false
			});
			
			if (milestone_response.message) {
				const data = JSON.parse(milestone_response.message);
				if (data.type === 'success') {
					this.milestones = data.data || [];
				}
			}

			// Load On-Time Delivery Bonus Settings
			const ontime_response = await frappe.call({
				method: 'sindhiapp.rider.incentive_api.get_ontime_bonus_settings',
				freeze: false
			});
			
			if (ontime_response.message) {
				const data = JSON.parse(ontime_response.message);
				if (data.type === 'success') {
					this.ontime_bonus = data.data;
				}
			}

			// Load Customer Rating Bonus Settings
			const rating_response = await frappe.call({
				method: 'sindhiapp.rider.incentive_api.get_rating_bonus_settings',
				freeze: false
			});
			
			if (rating_response.message) {
				const data = JSON.parse(rating_response.message);
				if (data.type === 'success') {
					this.rating_bonus = data.data;
				}
			}

			// Load Shift Bonuses
			const shift_response = await frappe.call({
				method: 'sindhiapp.rider.incentive_api.get_shift_bonuses',
				freeze: false
			});
			
			if (shift_response.message) {
				const data = JSON.parse(shift_response.message);
				if (data.type === 'success') {
					this.shift_bonuses = data.data || [];
					this.shift_bonus_enabled = data.is_enabled !== undefined ? data.is_enabled : 1;
				}
			}

			// Load Referral Bonus Settings
			const referral_response = await frappe.call({
				method: 'sindhiapp.rider.incentive_api.get_referral_bonus_settings',
				freeze: false
			});
			
			if (referral_response.message) {
				const data = JSON.parse(referral_response.message);
				if (data.type === 'success') {
					this.referral_bonus = data.data;
					this.referral_bonus_enabled = data.data.is_enabled !== undefined ? data.data.is_enabled : 1;
				}
			}

			// Load Festival Bonus Settings
			const festival_response = await frappe.call({
				method: 'sindhiapp.rider.incentive_api.get_festival_bonus_settings',
				freeze: false
			});
			
			if (festival_response.message) {
				const data = JSON.parse(festival_response.message);
				if (data.type === 'success') {
					this.festival_bonus = data.data;
					this.festival_bonus_enabled = data.data.is_enabled !== undefined ? data.data.is_enabled : 1;
				}
			}

			// Load Deduction Rules
			const deduction_rules_response = await frappe.call({
				method: 'sindhiapp.rider.incentive_api.get_deduction_rules',
				freeze: false
			});
			
			if (deduction_rules_response.message) {
				const data = JSON.parse(deduction_rules_response.message);
				if (data.type === 'success') {
					this.deduction_rules = data.data || [];
				}
			}

			// Load Deduction Settings
			const deduction_settings_response = await frappe.call({
				method: 'sindhiapp.rider.incentive_api.get_deduction_settings',
				freeze: false
			});
			
			if (deduction_settings_response.message) {
				const data = JSON.parse(deduction_settings_response.message);
				if (data.type === 'success') {
					this.deduction_settings = data.data;
					this.deduction_policy_enabled = data.data.is_enabled !== undefined ? data.data.is_enabled : 1;
				}
			}

			// Load Custom Incentives
			const custom_incentives_response = await frappe.call({
				method: 'sindhiapp.rider.incentive_api.get_custom_incentives',
				freeze: false
			});
			
			if (custom_incentives_response.message) {
				const data = JSON.parse(custom_incentives_response.message);
				if (data.type === 'success') {
					this.custom_incentives = data.data || [];
				}
			}
		} catch (err) {
			console.error('Error loading data:', err);
			frappe.msgprint({
				title: __('Error'),
				indicator: 'red',
				message: __('Failed to load incentive data')
			});
		}
	}

	render() {
		const isNextWeek = !!this.selected_week &&
			this.next_week_info.week_number == (this.selected_week || {}).week_number &&
			this.next_week_info.year == (this.selected_week || {}).year;
		const isHistorical = !!this.selected_week;
		const cwn  = this.current_week_info.week_number || '—';
		const cyr  = this.current_week_info.year || '';
		const cws  = this.current_week_info.week_start_date || '';
		const cwe  = this.current_week_info.week_end_date || '';
		const nwn  = this.next_week_info.week_number || '';
		const nyr  = this.next_week_info.year || '';
		const weekBadge = (label) => `<span class="badge badge-light border ml-2" style="font-size:0.72rem;font-weight:500;color:#6c757d;">Wk ${label}</span>`;
		const wLabel = isHistorical
			? `${this.selected_week.week_number} · ${this.selected_week.year}`
			: `${cwn} · ${cyr}`;

		// Build week-filter dropdown options
		const weekOptions = this.available_weeks
			.filter(w => !(w.week_number == cwn && w.year == cyr))
			.map(w => {
				const sel = isHistorical && this.selected_week.week_number == w.week_number && this.selected_week.year == w.year ? 'selected' : '';
				let label;
				if (w.is_draft) {
					label = `Next Week — Wk ${w.week_number} · ${w.year}${w.week_start_date ? '  (from ' + w.week_start_date + ')' : ''}`;
				} else {
					label = w.week_start_date
						? `Week ${w.week_number} · ${w.year}  (from ${w.week_start_date})`
						: `Week ${w.week_number} · ${w.year}`;
				}
				return `<option value="${w.week_number}|${w.year}" ${sel}>${frappe.utils.escape_html(label)}</option>`;
			}).join('');

		this.wrapper.html(`
			<div class="incentive-management-container">

				<!-- ===== WEEK FILTER BAR ===== -->
				<div class="week-filter-bar d-flex align-items-center flex-wrap mb-4 p-3 border rounded bg-white">
					<span class="font-weight-bold mr-3" style="white-space:nowrap;">Rate Card Period:</span>
					<select class="form-control mr-3 week-selector" style="max-width:300px;">
						<option value="">Current Week — Week ${cwn} · ${cyr}${cws ? '  (from ' + cws + ')' : ''}</option>
						${weekOptions}
					</select>
					${isNextWeek
						? `<span class="badge badge-primary px-3 py-2" style="font-size:0.8rem;">&#8680; Next Week Rate Card</span>
						   <button class="btn btn-sm btn-outline-primary generate-next-week-btn ml-2" style="font-size:0.8rem;"><i class="fa fa-pencil mr-1"></i>Edit Wk ${nwn} &middot; ${nyr} Rate Card</button>`
						: isHistorical
						? `<span class="badge badge-warning px-3 py-2" style="font-size:0.8rem;">&#128274; Historical &mdash; Read Only</span>`
						: `<span class="badge badge-success px-3 py-2" style="font-size:0.8rem;">&#9679; Current Week</span>
						   ${nwn ? (this.next_week_saved
							? '<button class="btn btn-sm btn-outline-secondary generate-next-week-btn ml-2" style="font-size:0.8rem;"><i class="fa fa-pencil mr-1"></i>Modify Wk ' + nwn + ' &middot; ' + nyr + ' Rate Card</button>'
							: '<button class="btn btn-sm btn-outline-primary generate-next-week-btn ml-2" style="font-size:0.8rem;"><i class="fa fa-calendar-plus-o mr-1"></i>Generate Wk ' + nwn + ' &middot; ' + nyr + ' Rate Card</button>'
						   ) : ''}`
					}
				</div>

				<!-- Page Title -->
				<h3 class="page-title mb-4">Incentive & Variable Management</h3>

				<!-- Two Column Layout -->
				<div class="row">
					<!-- Left Column - Settings -->
					<div class="col-lg-8">
						<!-- Fixed Weekly Pay & Base Pay Section -->
						<div class="card pay-settings-card mb-4">
							<div class="card-header d-flex justify-content-between align-items-center">
								<h5 class="mb-0">Fixed Weekly Pay & Base Pay ${weekBadge(wLabel)}</h5>
								${isNextWeek ? `<button class="btn btn-link edit-pay-btn"><i class="fa fa-pencil"></i> Edit</button>` : ''}
							</div>
							<div class="card-body">
								<div class="row">
									${[
										{
											flag: 'fixed_pay_active',
											label: 'Fixed Weekly Pay',
											value: '₹' + (this.pay_settings.fixed_weekly_pay || 0),
											active: this.pay_settings.fixed_pay_active !== 0
										},
										{
											flag: 'base_pay_forward_active',
											label: 'Base Pay per KM (Forward)',
											value: '₹' + (this.pay_settings.base_pay_per_km || 0),
											active: this.pay_settings.base_pay_forward_active !== 0
										},
										{
											flag: 'base_pay_return_active',
											label: 'Base Pay per KM (Return)',
											value: '₹' + (this.pay_settings.return_pay_per_km || 0),
											active: this.pay_settings.base_pay_return_active !== 0
										}
									].map(f => `
										<div class="col-md-4">
											<div class="pay-item p-2 rounded border ${f.active ? '' : 'border-danger bg-danger-light'}" style="${!f.active ? 'background:#fff5f5;' : ''}">
												<div class="d-flex justify-content-between align-items-center mb-1">
													<label class="text-muted mb-0" style="font-size:0.8rem;">${f.label}</label>
													<div class="custom-control custom-switch ml-2" title="${f.active ? 'Click to deactivate' : 'Click to activate'}" style="min-width:42px;">
														<input type="checkbox" class="custom-control-input pay-field-toggle"
															id="pay-flag-${f.flag}"
															data-flag="${f.flag}"
															data-label="${f.label}"
															data-settings-name="${this.pay_settings.name || ''}"
															${f.active ? 'checked' : ''}
															disabled>
														<label class="custom-control-label" for="pay-flag-${f.flag}"></label>
													</div>
												</div>
												<div class="pay-value ${f.active ? '' : 'text-danger'}" style="font-size:1.1rem;font-weight:600;">${f.value}</div>
												${!f.active ? `<small class="text-danger">Inactive this week</small>` : ''}
											</div>
										</div>
									`).join('')}
									<div class="col-md-4">
										<div class="pay-item">
											<label class="text-muted">Distance Source</label>
											<div class="pay-value">${this.pay_settings.distance_source || 'Google Maps API'}</div>
										</div>
									</div>
								</div>
							</div>
						</div>

						<!-- Weekly Delivery Milestones Section -->
						<div class="card milestones-card mb-4">
							<div class="card-header d-flex justify-content-between align-items-center">
								<div class="d-flex align-items-center">
									<h5 class="mb-0 mr-2">Weekly Delivery Milestones ${weekBadge(wLabel)}</h5>
									${(() => {
										const anyMilestone = this.milestones && this.milestones.length > 0;
										const allActive = anyMilestone && this.milestones.every(m => m.is_active !== 0);
										if (!isHistorical) {
											return `<div class="custom-control custom-switch d-inline-flex align-items-center ml-2">
												<input type="checkbox" class="custom-control-input milestones-week-toggle"
													id="milestones-universal-toggle"
													${allActive ? 'checked' : ''} disabled>
												<label class="custom-control-label" for="milestones-universal-toggle">
													<span class="badge ml-1 ${allActive ? 'badge-success' : 'badge-secondary'}">${allActive ? 'Active' : 'Inactive'}</span>
												</label>
											</div>`;
										} else {
											const allActiveHist = anyMilestone && this.milestones.every(m => m.is_active !== 0);
											return `<span class="badge ml-2 ${allActiveHist ? 'badge-success' : 'badge-secondary'}">${allActiveHist ? 'Active' : 'Inactive'}</span>`;
										}
									})()}
								</div>
								${isNextWeek ? `<button class="btn btn-primary add-milestone-btn"><i class="fa fa-plus"></i> Add Milestone</button>` : ''}
							</div>
							<div class="card-body">
								<div class="milestones-list">
									${this.render_milestones(!isNextWeek)}
								</div>
							</div>
						</div>

						<!-- On-Time Delivery Bonus Section -->
						<div class="card ontime-bonus-card mb-4">
					<div class="card-header d-flex justify-content-between align-items-center">
						<h5 class="mb-0">On-Time Delivery Bonus ${weekBadge(wLabel)}</h5>
						${!isHistorical ? `
						<div class="custom-control custom-switch d-inline-flex align-items-center">
							<input type="checkbox" class="custom-control-input ontime-bonus-toggle"
								id="ontime-toggle"
								${this.ontime_bonus.is_enabled ? 'checked' : ''} disabled>
							<label class="custom-control-label" for="ontime-toggle">
								<span class="badge ml-2 ${this.ontime_bonus.is_enabled ? 'badge-success' : 'badge-secondary'}">${this.ontime_bonus.is_enabled ? 'Enabled' : 'Disabled'}</span>
							</label>
						</div>` : `
						<span class="badge ${this.ontime_bonus.is_enabled ? 'badge-success' : 'badge-secondary'}">${this.ontime_bonus.is_enabled ? 'Enabled' : 'Disabled'}</span>`}
					</div>
					<div class="card-body">
						<div class="row">
							<div class="col-md-4">
								<div class="bonus-item">
									<label class="text-muted">Bonus per Delivery</label>
									<div class="bonus-value">₹${this.ontime_bonus.bonus_per_delivery || 5}</div>
								</div>
							</div>
							<div class="col-md-4">
								<div class="bonus-item">
									<label class="text-muted">Time Limit</label>
									<div class="bonus-value">Within ${this.ontime_bonus.time_limit_minutes || 30} mins</div>
								</div>
							</div>
							<div class="col-md-4">
								<div class="bonus-item">
									<label class="text-muted">Max Distance</label>
									<div class="bonus-value">Within ${this.ontime_bonus.max_distance_km || 10} KM</div>
								</div>
							</div>
						</div>
						${!isHistorical ? `<div class="mt-3"><button class="btn btn-link p-0 edit-ontime-btn">Edit</button></div>` : ''}
					</div>
				</div>

				<!-- Shift Bonus Section -->
				<div class="card shift-bonus-card mb-4">
					<div class="card-header d-flex justify-content-between align-items-center">
						<div class="d-flex align-items-center">
							<h5 class="mb-0 mr-2">Shift Bonus ${weekBadge(wLabel)}</h5>
							${!isHistorical ? `
							<div class="custom-control custom-switch d-inline-flex align-items-center ml-2">
								<input type="checkbox" class="custom-control-input shift-bonus-toggle"
									id="shift-bonus-toggle"
									${this.shift_bonus_enabled ? 'checked' : ''} disabled>
								<label class="custom-control-label" for="shift-bonus-toggle">
									<span class="badge ml-1 ${this.shift_bonus_enabled ? 'badge-success' : 'badge-secondary'}">${this.shift_bonus_enabled ? 'Active' : 'Inactive'}</span>
								</label>
							</div>` : `
							<span class="badge ml-2 ${this.shift_bonus_enabled ? 'badge-success' : 'badge-secondary'}">${this.shift_bonus_enabled ? 'Active' : 'Inactive'}</span>`}
						</div>
						${isNextWeek ? `<button class="btn btn-primary add-shift-btn"><i class="fa fa-plus"></i> Add Shift</button>` : ''}
					</div>
					<div class="card-body">
						<div class="shift-list d-flex flex-wrap gap-3">
							${this.render_shifts(!isNextWeek)}
						</div>
					</div>
				</div>

				<!-- Festival Bonus Section -->
				<div class="card festival-bonus-card mb-4">
					<div class="card-header d-flex justify-content-between align-items-center">
						<div class="d-flex align-items-center">
							<h5 class="mb-0 mr-2">Festival Bonus ${weekBadge(wLabel)}</h5>
							${!isHistorical ? `
							<div class="custom-control custom-switch d-inline-flex align-items-center ml-2">
								<input type="checkbox" class="custom-control-input festival-bonus-toggle"
									id="festival-bonus-toggle"
									${this.festival_bonus_enabled ? 'checked' : ''} disabled>
								<label class="custom-control-label" for="festival-bonus-toggle">
									<span class="badge ml-1 ${this.festival_bonus_enabled ? 'badge-success' : 'badge-secondary'}">${this.festival_bonus_enabled ? 'Active' : 'Inactive'}</span>
								</label>
							</div>` : `
							<span class="badge ml-2 ${this.festival_bonus_enabled ? 'badge-success' : 'badge-secondary'}">${this.festival_bonus_enabled ? 'Active' : 'Inactive'}</span>`}
						</div>
						${isNextWeek ? `<button class="btn btn-primary add-festival-btn"><i class="fa fa-plus"></i> Day</button>` : ''}
					</div>
					<div class="card-body">
						${this.render_festivals(!isNextWeek)}
					</div>
				</div>

				<!-- Deduction Policy Section -->
				<div class="card deduction-policy-card mb-4">
					<div class="card-header d-flex justify-content-between align-items-center">
						<div class="d-flex align-items-center">
							<h5 class="mb-0 mr-2">Deduction Policy ${weekBadge(wLabel)}</h5>
							${!isHistorical ? `
							<div class="custom-control custom-switch d-inline-flex align-items-center ml-2">
								<input type="checkbox" class="custom-control-input deduction-policy-toggle"
									id="deduction-policy-toggle"
									${this.deduction_policy_enabled ? 'checked' : ''} disabled>
								<label class="custom-control-label" for="deduction-policy-toggle">
									<span class="badge ml-1 ${this.deduction_policy_enabled ? 'badge-success' : 'badge-secondary'}">${this.deduction_policy_enabled ? 'Active' : 'Inactive'}</span>
								</label>
							</div>` : `
							<span class="badge ml-2 ${this.deduction_policy_enabled ? 'badge-success' : 'badge-secondary'}">${this.deduction_policy_enabled ? 'Active' : 'Inactive'}</span>`}
						</div>
						${isNextWeek ? `<button class="btn btn-primary add-deduction-rule-btn"><i class="fa fa-plus"></i> Add Rule</button>` : ''}
					</div>
					<div class="card-body">
						<div class="deduction-rules-list">
							${this.render_deduction_rules(!isNextWeek)}
						</div>
						<div class="cash-leakage-section mt-4 pt-3 border-top">
							<label class="text-muted d-block mb-2">Cash Leakage Rule</label>
							<div class="cash-leakage-input d-flex align-items-center">
								<input type="text" class="form-control cash-leakage-rule-input" value="${this.deduction_settings.cash_leakage_rule || '100% deduction on cash mismatch'}" placeholder="Enter cash leakage rule" style="max-width: 400px;" ${isHistorical ? 'disabled' : ''}>
								${!isHistorical ? `<button class="btn btn-primary btn-sm ml-2 save-cash-leakage-btn">Save</button>` : ''}
							</div>
						</div>
					</div>
				</div>

				<!-- Coming Soon Section -->
				<div class="coming-soon-label mt-2 mb-3">
					<strong style="font-size: 1rem; color: #6c757d; letter-spacing: 0.02em;">
						<i class="fa fa-lock mr-2"></i> Feature coming soon.
					</strong>
				</div>

				<!-- Referral Bonus - Coming Soon (Locked) -->
				<div class="card mb-4" style="opacity: 0.5; filter: grayscale(1); pointer-events: none; background: #f5f5f5; border-color: #d0d0d0;">
					<div class="card-header d-flex justify-content-between align-items-center" style="background: #e0e0e0;">
						<div class="d-flex align-items-center">
							<h5 class="mb-0 mr-2" style="color: #888;">Referral Bonus</h5>
							<span class="badge badge-secondary ml-2">Locked</span>
						</div>
					</div>
					<div class="card-body" style="background: #f5f5f5;">
						<div class="row">
							<div class="col-md-6">
								<div class="bonus-item">
									<label class="text-muted">Bonus Amount</label>
									<div class="bonus-value" style="color: #aaa;">₹${this.referral_bonus.bonus_amount || 1000}</div>
								</div>
							</div>
							<div class="col-md-6">
								<div class="bonus-item">
									<label class="text-muted">Condition</label>
									<div class="bonus-value" style="color: #aaa;">${this.referral_bonus.condition || 'After 2 months active'}</div>
								</div>
							</div>
						</div>
					</div>
				</div>

				<!-- Customer Rating Bonus - Coming Soon (Locked) -->
				<div class="card mb-4" style="opacity: 0.5; filter: grayscale(1); pointer-events: none; background: #f5f5f5; border-color: #d0d0d0;">
					<div class="card-header d-flex justify-content-between align-items-center" style="background: #e0e0e0;">
						<div class="d-flex align-items-center">
							<h5 class="mb-0 mr-2" style="color: #888;">Customer Rating Bonus</h5>
							<span class="badge badge-secondary ml-2">Locked</span>
						</div>
					</div>
					<div class="card-body" style="background: #f5f5f5;">
						<div class="row">
							<div class="col-md-4">
								<div class="bonus-item">
									<label class="text-muted">Minimum Rating</label>
									<div class="bonus-value" style="color: #aaa;">Rating > ${this.rating_bonus.minimum_rating || 4}</div>
								</div>
							</div>
							<div class="col-md-4">
								<div class="bonus-item">
									<label class="text-muted">Bonus Amount</label>
									<div class="bonus-value" style="color: #aaa; font-size: 1.5rem; font-weight: 600;">₹${this.rating_bonus.bonus_multiplier || 250}</div>
								</div>
							</div>
						</div>
						<div class="formula-section mt-3 p-3 rounded" style="background: #ececec;">
							<label class="text-muted d-block mb-1">Formula</label>
							<div class="formula-value" style="color: #aaa;">${this.rating_bonus.bonus_formula || 'Overall Rating × Number of Reviews'}</div>
						</div>
					</div>
				</div>

				<!-- Custom Incentives Section - Hidden -->
				<div class="card custom-incentives-card mb-4" style="display: none;">
					<div class="card-header d-flex justify-content-between align-items-center">
						<h5 class="mb-0">Custom Incentives</h5>
						<button class="btn btn-primary add-custom-incentive-btn">
							<i class="fa fa-plus"></i> Add Incentive
						</button>
					</div>
					<div class="card-body">
						<div class="custom-incentives-list">
							${this.render_custom_incentives()}
						</div>
					</div>
				</div>

				<!-- Activity Log Section -->
				<div class="card mb-4">
					<div class="card-header">
						<h5 class="mb-0"><i class="fa fa-history mr-2"></i>Recent Changes</h5>
					</div>
					<div class="card-body p-2">
						<div class="activity-logs-timeline" id="rate-card-activity-logs">
							<div class="activity-log-item">
								<span class="activity-icon"><i class="fa fa-spinner fa-spin text-muted"></i></span>
								<span class="activity-text text-muted">Loading activity...</span>
							</div>
						</div>
					</div>
				</div>

			</div>
			<!-- End Left Column -->

						<!-- Right Column - Rate Card Preview -->
						<div class="col-lg-4">
							<div class="rate-card-preview" style="top:110px;">
							<div class="rate-card-header">
								<span>Rider Rate Card Preview ${weekBadge(wLabel)}</span>
								<button class="btn btn-sm btn-link toggle-preview-btn p-0">
									<i class="fa fa-eye-slash"></i>
								</button>
							</div>
							<div class="rate-card-body">
								<!-- Fixed Weekly Pay -->
								<div class="rate-card-section rate-card-pay">
									<div class="rate-card-label">Fixed Weekly Pay</div>
									<div class="rate-card-value-large">₹${this.pay_settings.fixed_weekly_pay || 0}</div>
									<div class="rate-card-sublabel">+ ₹${this.pay_settings.base_pay_per_km || 0} per KM</div>
								</div>

								<!-- Weekly Milestones -->
								<div class="rate-card-section">
									<div class="rate-card-section-title">Weekly Milestones</div>
									${this.render_rate_card_milestones()}
								</div>

								<!-- On-Time Bonus -->
								<div class="rate-card-section rate-card-ontime">
									<div class="rate-card-section-title">On-Time Bonus</div>
									<div class="rate-card-bonus-value">₹${this.ontime_bonus.bonus_per_delivery || 5}</div>
									<div class="rate-card-bonus-condition">Within ${this.ontime_bonus.time_limit_minutes || 30} mins & ${this.ontime_bonus.max_distance_km || 10} KM</div>
								</div>

								<!-- Rating Bonus -->
								<div class="rate-card-section rate-card-rating">
									<div class="rate-card-section-title">Rating Bonus</div>
									<div class="rate-card-bonus-value">Rating > ${this.rating_bonus.minimum_rating || 4}</div>
									<div class="rate-card-bonus-condition">${this.rating_bonus.bonus_formula || 'Overall Rating × Number of Reviews'}</div>
								</div>

								<!-- Shift Bonuses -->
								${this.shift_bonuses && this.shift_bonuses.length > 0 ? `
								<div class="rate-card-section rate-card-shift">
									<div class="rate-card-section-title">Shift Bonuses</div>
									${this.render_rate_card_shifts()}
								</div>
								` : ''}

								<!-- Referral Bonus -->
								<div class="rate-card-section rate-card-referral">
									<div class="rate-card-section-title">Referral Bonus</div>
									<div class="rate-card-bonus-value">₹${this.referral_bonus.bonus_amount || 1000}</div>
									<div class="rate-card-bonus-condition">${this.referral_bonus.condition || 'After 2 months active'}</div>
								</div>
							</div>
						</div>
					</div>
					<!-- End Right Column -->
				</div>
				<!-- End Row -->
			</div>
		`);
	}

	render_rate_card_milestones() {
		if (!this.milestones || this.milestones.length === 0) {
			return '<div class="rate-card-empty">No milestones</div>';
		}
		return this.milestones.map(m => `
			<div class="rate-card-milestone-item">
				<span class="milestone-orders">${m.delivery_count} orders</span>
				<span class="milestone-reward">+₹${m.incentive_amount}</span>
			</div>
		`).join('');
	}

	render_rate_card_shifts() {
		if (!this.shift_bonuses || this.shift_bonuses.length === 0) {
			return '';
		}
		return this.shift_bonuses.map(s => `
			<div class="rate-card-shift-item">
				<div class="shift-info">
					<span class="shift-name">${s.shift_name}</span>
					<span class="shift-time">${s.start_time} - ${s.end_time}</span>
				</div>
				<span class="shift-bonus">+₹${s.bonus_per_hour}/hr</span>
			</div>
		`).join('');
	}

	render_milestones(isHistorical) {
		if (!this.milestones || this.milestones.length === 0) {
			return `<div class="text-muted text-center py-4">No milestones configured</div>`;
		}

		return this.milestones.map(m => {
			const isActive = m.is_active !== 0;
			return `
			<div class="milestone-item d-flex justify-content-between align-items-center" data-name="${m.name}">
				<div class="milestone-info" style="${!isActive ? 'opacity:0.5' : ''}">
					<div class="milestone-deliveries">
						<i class="fa fa-truck text-muted"></i>
						<strong>${m.delivery_count} Deliveries</strong>
					</div>
					<div class="milestone-incentive ${!isActive ? 'text-danger' : 'text-muted'}">
						Earn ₹${m.incentive_amount} Incentive${!isActive ? ' <span class="badge badge-secondary ml-1">Inactive</span>' : ''}
					</div>
				</div>
				<div class="milestone-actions d-flex align-items-center">
					${!isHistorical ? `
					<button class="btn btn-sm btn-link edit-milestone-btn" data-name="${m.name}">
						<i class="fa fa-pencil"></i>
					</button>
					<button class="btn btn-sm btn-link text-danger delete-milestone-btn" data-name="${m.name}">
						<i class="fa fa-trash"></i>
					</button>` : ''}
				</div>
			</div>
			`;
		}).join('');
	}

	render_shifts(isHistorical) {
		if (!this.shift_bonuses || this.shift_bonuses.length === 0) {
			return `<div class="text-muted text-center py-4 w-100">No shift bonuses configured</div>`;
		}

		return this.shift_bonuses.map(s => `
			<div class="shift-card p-3 border rounded mr-3 mb-3" data-name="${s.name}" style="min-width: 200px;">
				<div class="d-flex justify-content-between align-items-start mb-2">
					<strong>${s.shift_name}</strong>
					${!isHistorical ? `
					<div class="shift-actions">
						<button class="btn btn-sm btn-link p-0 edit-shift-btn" data-name="${s.name}">
							<i class="fa fa-pencil"></i>
						</button>
						<button class="btn btn-sm btn-link p-0 text-danger delete-shift-btn ml-2" data-name="${s.name}">
							<i class="fa fa-trash"></i>
						</button>
					</div>` : ''}
				</div>
				<div class="text-muted small">${s.start_time} - ${s.end_time}</div>
				<div class="text-primary font-weight-bold mt-1">₹${s.bonus_per_hour}/hr</div>
			</div>
		`).join('');
	}

	render_festivals(isReadOnly = false) {
		const festivals_data = this.festival_bonus.festivals_data || [];
		const selected = this.festival_bonus.selected_festivals || [];

		if (festivals_data.length === 0) {
			return `<div class="text-muted text-center py-4">No festival days added yet. Click <strong>+ Day</strong> to add one.</div>`;
		}

		const rows = festivals_data.map(f => {
			const isActive = selected.includes(f.name);
			return `
				<tr>
					<td>${frappe.utils.escape_html(f.name)}</td>
					<td>${frappe.utils.escape_html(f.date || '')}</td>
					<td>₹${parseFloat(f.base_pay_forward || 0).toFixed(2)}/km</td>
					<td>₹${parseFloat(f.base_pay_return || 0).toFixed(2)}/km</td>
					<td class="text-center">
						<div class="custom-control custom-switch">
							<input type="checkbox" class="custom-control-input festival-toggle"
								id="ftoggle-${frappe.utils.escape_html(f.name)}"
								data-festival="${frappe.utils.escape_html(f.name)}"
								${isActive ? 'checked' : ''}
								${isReadOnly ? 'disabled' : ''}>
							<label class="custom-control-label" for="ftoggle-${frappe.utils.escape_html(f.name)}"></label>
						</div>
					</td>
				</tr>`;
		}).join('');

		return `
			<table class="table table-bordered table-sm festival-table mb-0">
				<thead class="thead-light">
					<tr>
						<th>Festival Name</th>
						<th>Date</th>
						<th>Forward (₹/km)</th>
						<th>Backward (₹/km)</th>
						<th class="text-center" style="width:80px;">Active</th>
					</tr>
				</thead>
				<tbody>
					${rows}
				</tbody>
			</table>`;
	}

	render_deduction_rules(isHistorical) {
		if (!this.deduction_rules || this.deduction_rules.length === 0) {
			return `<div class="text-muted text-center py-4">No deduction rules configured</div>`;
		}

		return this.deduction_rules.map(r => `
			<div class="deduction-rule-item d-flex align-items-center mb-3 p-2 border rounded" data-name="${r.name}">
				<div class="rule-inputs d-flex align-items-center flex-grow-1">
					<input type="number" step="0.5" class="form-control rule-leaves-input mr-2" value="${r.leaves_count}" style="width: 80px;" readonly>
					<span class="text-muted mr-2">leaves</span>
					<span class="mr-2">→</span>
					<input type="number" class="form-control rule-percentage-input mr-2" value="${r.deduction_percentage}" style="width: 80px;" readonly>
					<span class="text-muted">% deduction</span>
				</div>
				${!isHistorical ? `
				<div class="rule-actions ml-2">
					<button class="btn btn-sm btn-link text-danger delete-deduction-rule-btn" data-name="${r.name}">
						<i class="fa fa-trash"></i>
					</button>
				</div>` : ''}
			</div>
		`).join('');
	}

	render_custom_incentives() {
		if (!this.custom_incentives || this.custom_incentives.length === 0) {
			return `<div class="text-muted text-center py-4">No custom incentives configured</div>`;
		}

		return this.custom_incentives.map(i => `
			<div class="custom-incentive-item d-flex justify-content-between align-items-center mb-3 p-3 border rounded" data-name="${i.name}">
				<div class="incentive-info">
					<div class="incentive-name font-weight-bold">${i.incentive_name}</div>
					<div class="incentive-details text-muted small">
						${i.incentive_type} - ₹${i.amount}
						${i.description ? ` | ${i.description}` : ''}
					</div>
				</div>
				<div class="incentive-actions">
					<button class="btn btn-sm btn-link edit-custom-incentive-btn" data-name="${i.name}">
						<i class="fa fa-pencil"></i>
					</button>
					<button class="btn btn-sm btn-link text-danger delete-custom-incentive-btn" data-name="${i.name}">
						<i class="fa fa-trash"></i>
					</button>
				</div>
			</div>
		`).join('');
	}

	bind_events() {
		const self = this;

		// Unbind all previous event handlers to prevent duplicates
		this.wrapper.off('change', '.week-selector');
		this.wrapper.off('change', '.pay-field-toggle');
		this.wrapper.off('change', '.ontime-bonus-toggle');
		this.wrapper.off('change', '.rating-bonus-toggle');
		this.wrapper.off('click', '.toggle-preview-btn');
		this.wrapper.off('click', '.edit-pay-btn');
		this.wrapper.off('click', '.add-milestone-btn');
		this.wrapper.off('change', '.milestones-week-toggle');
		this.wrapper.off('click', '.edit-milestone-btn');
		this.wrapper.off('click', '.delete-milestone-btn');
		this.wrapper.off('click', '.edit-ontime-btn');
		this.wrapper.off('click', '.edit-rating-btn');
		this.wrapper.off('click', '.add-shift-btn');
		this.wrapper.off('change', '.shift-bonus-toggle');
		this.wrapper.off('click', '.edit-shift-btn');
		this.wrapper.off('click', '.delete-shift-btn');
		this.wrapper.off('click', '.edit-referral-btn');
		this.wrapper.off('change', '.referral-bonus-toggle');
		this.wrapper.off('click', '.add-festival-btn');
		this.wrapper.off('change', '.festival-bonus-toggle');
		this.wrapper.off('change', '.festival-toggle');
		this.wrapper.off('click', '.add-deduction-rule-btn');
		this.wrapper.off('change', '.deduction-policy-toggle');
		this.wrapper.off('click', '.delete-deduction-rule-btn');
		this.wrapper.off('click', '.save-cash-leakage-btn');
		this.wrapper.off('click', '.add-custom-incentive-btn');
		this.wrapper.off('click', '.edit-custom-incentive-btn');
		this.wrapper.off('click', '.delete-custom-incentive-btn');
		this.wrapper.off('click', '.generate-next-week-btn');

		// ── Week filter ──────────────────────────────────────────────────────────
		this.wrapper.on('change', '.week-selector', async function() {
			const val = $(this).val();
			if (!val) {
				self.selected_week = null;
			} else {
				const parts = val.split('|');
				self.selected_week = { week_number: parseInt(parts[0], 10), year: parseInt(parts[1], 10) };
			}
			await self.load_data();
			self.render();
			self.bind_events();
		});

		// ── Pay field active/inactive toggles ────────────────────────────────────
		this.wrapper.on('change', '.pay-field-toggle', function(e) {
			// prevent the default browser toggle — we control state via API response
			e.preventDefault();
			const $chk = $(this);
			const flag    = $chk.data('flag');
			const label   = $chk.data('label');
			const settingsName = $chk.data('settings-name');
			const newActive = $chk.prop('checked') ? 1 : 0;
			const actionWord = newActive ? 'activate' : 'deactivate';

			// revert the visual change until confirmed
			$chk.prop('checked', !newActive);

			frappe.confirm(
				`Are you sure you want to <strong>${actionWord}</strong> "<strong>${label}</strong>" for this week?`,
				async function() {
					try {
						const resp = await frappe.call({
							method: 'sindhiapp.rider.incentive_api.toggle_pay_settings_field',
							args: { name: settingsName, field_name: flag, is_active: newActive },
							freeze: true,
							freeze_message: 'Saving...'
						});
						if (resp.message) {
							const d = JSON.parse(resp.message);
							if (d.type === 'success') {
								frappe.show_alert({ message: `"${label}" ${newActive ? 'activated' : 'deactivated'}`, indicator: newActive ? 'green' : 'orange' }, 3);
								// update local state and re-render
								self.pay_settings[flag] = newActive;
								self.render();
								self.bind_events();
							} else {
								frappe.msgprint({ title: 'Error', indicator: 'red', message: d.message });
							}
						}
					} catch (err) {
						frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to update field status' });
					}
				}
			);
		});

		// Toggle Rate Card Preview visibility
		this.wrapper.on('click', '.toggle-preview-btn', function() {
			const $body = self.wrapper.find('.rate-card-body');
			const $icon = $(this).find('i');
			$body.slideToggle(200);
			$icon.toggleClass('fa-eye-slash fa-eye');
		});

		// Edit Pay Settings
		this.wrapper.on('click', '.edit-pay-btn', function() {
			self.show_pay_settings_dialog();
		});

		// Add Milestone
		this.wrapper.on('click', '.add-milestone-btn', function() {
			self.show_milestone_dialog();
		});

		// Edit Milestone
		this.wrapper.on('click', '.edit-milestone-btn', function() {
			const name = $(this).data('name');
			const milestone = self.milestones.find(m => m.name === name);
			if (milestone) {
				self.show_milestone_dialog(milestone);
			}
		});

		// Delete Milestone
		this.wrapper.on('click', '.delete-milestone-btn', function() {
			const name = $(this).data('name');
			self.delete_milestone(name);
		});

		// Toggle ALL Milestones active/inactive (universal card header toggle)
		this.wrapper.on('change', '.milestones-week-toggle', function(e) {
			e.preventDefault();
			const $chk = $(this);
			const newActive  = $chk.prop('checked') ? 1 : 0;
			const actionWord = newActive ? 'activate' : 'deactivate';

			// revert visual until confirmed
			$chk.prop('checked', !newActive);

			const wn  = self.selected_week ? self.selected_week.week_number : (self.current_week_info.week_number || null);
			const yr  = self.selected_week ? self.selected_week.year : (self.current_week_info.year || null);

			frappe.confirm(
				`Are you sure you want to <strong>${actionWord}</strong> <strong>all</strong> Weekly Delivery Milestones for this week?`,
				async function() {
					try {
						const resp = await frappe.call({
							method: 'sindhiapp.rider.incentive_api.toggle_all_milestones',
							args: { is_active: newActive, week_number: wn, year: yr },
							freeze: true,
							freeze_message: 'Saving...'
						});
						if (resp.message) {
							const d = JSON.parse(resp.message);
							if (d.type === 'success') {
								frappe.show_alert({
									message: `All milestones ${newActive ? 'activated' : 'deactivated'}`,
									indicator: newActive ? 'green' : 'orange'
								}, 3);
								// update local state for every milestone
								(self.milestones || []).forEach(m => { m.is_active = newActive; });
								self.render();
								self.bind_events();
							} else {
								frappe.msgprint({ title: 'Error', indicator: 'red', message: d.message });
							}
						}
					} catch (err) {
						frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to update milestones' });
					}
				}
			);
		});

		// Edit On-Time Delivery Bonus
		this.wrapper.on('click', '.edit-ontime-btn', function() {
			self.show_ontime_bonus_dialog();
		});

		// Toggle On-Time Delivery Bonus enabled/disabled
		this.wrapper.on('change', '.ontime-bonus-toggle', function(e) {
			e.preventDefault();
			const $chk = $(this);
			const newEnabled = $chk.prop('checked') ? 1 : 0;
			const actionWord = newEnabled ? 'enable' : 'disable';
			$chk.prop('checked', !newEnabled);
			frappe.confirm(
				`Are you sure you want to <strong>${actionWord}</strong> <strong>On-Time Delivery Bonus</strong> for this week?`,
				async function() {
					try {
						const resp = await frappe.call({
							method: 'sindhiapp.rider.incentive_api.toggle_ontime_bonus',
							args: { is_enabled: newEnabled },
							freeze: true, freeze_message: 'Saving...'
						});
						if (resp.message) {
							const d = JSON.parse(resp.message);
							if (d.type === 'success') {
								frappe.show_alert({ message: `On-Time Bonus ${newEnabled ? 'enabled' : 'disabled'}`, indicator: newEnabled ? 'green' : 'orange' }, 3);
								self.ontime_bonus.is_enabled = newEnabled;
								self.render(); self.bind_events();
							} else {
								frappe.msgprint({ title: 'Error', indicator: 'red', message: d.message });
							}
						}
					} catch(err) {
						frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to update On-Time Bonus status' });
					}
				}
			);
		});

		// Edit Customer Rating Bonus
		this.wrapper.on('click', '.edit-rating-btn', function() {
			self.show_rating_bonus_dialog();
		});

		// Toggle Customer Rating Bonus enabled/disabled
		this.wrapper.on('change', '.rating-bonus-toggle', function(e) {
			e.preventDefault();
			const $chk = $(this);
			const newEnabled = $chk.prop('checked') ? 1 : 0;
			const actionWord = newEnabled ? 'enable' : 'disable';
			$chk.prop('checked', !newEnabled);
			frappe.confirm(
				`Are you sure you want to <strong>${actionWord}</strong> <strong>Customer Rating Bonus</strong> for this week?`,
				async function() {
					try {
						const resp = await frappe.call({
							method: 'sindhiapp.rider.incentive_api.toggle_rating_bonus',
							args: { is_enabled: newEnabled },
							freeze: true, freeze_message: 'Saving...'
						});
						if (resp.message) {
							const d = JSON.parse(resp.message);
							if (d.type === 'success') {
								frappe.show_alert({ message: `Customer Rating Bonus ${newEnabled ? 'enabled' : 'disabled'}`, indicator: newEnabled ? 'green' : 'orange' }, 3);
								self.rating_bonus.is_enabled = newEnabled;
								self.render(); self.bind_events();
							} else {
								frappe.msgprint({ title: 'Error', indicator: 'red', message: d.message });
							}
						}
					} catch(err) {
						frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to update Customer Rating Bonus status' });
					}
				}
			);
		});

		// Add Shift
		this.wrapper.on('click', '.add-shift-btn', function() {
			self.show_shift_dialog();
		});

		// Edit Shift
		this.wrapper.on('click', '.edit-shift-btn', function() {
			const name = $(this).data('name');
			const shift = self.shift_bonuses.find(s => s.name === name);
			if (shift) {
				self.show_shift_dialog(shift);
			}
		});

		// Delete Shift
		this.wrapper.on('click', '.delete-shift-btn', function() {
			const name = $(this).data('name');
			self.delete_shift(name);
		});

		// Edit Referral Bonus
		this.wrapper.on('click', '.edit-referral-btn', function() {
			self.show_referral_bonus_dialog();
		});

		// Toggle Shift Bonus card (universal)
		this.wrapper.on('change', '.shift-bonus-toggle', function(e) {
			e.preventDefault();
			const $chk = $(this);
			const newEnabled = $chk.prop('checked') ? 1 : 0;
			$chk.prop('checked', !newEnabled);
			const actionWord = newEnabled ? 'activate' : 'deactivate';
			frappe.confirm(
				`Are you sure you want to <strong>${actionWord}</strong> the <strong>Shift Bonus</strong> card?`,
				async function() {
					try {
						const resp = await frappe.call({
							method: 'sindhiapp.rider.incentive_api.toggle_shift_bonus_card',
							args: { is_enabled: newEnabled },
							freeze: true, freeze_message: 'Saving...'
						});
						if (resp.message) {
							const d = JSON.parse(resp.message);
							if (d.type === 'success') {
								frappe.show_alert({ message: `Shift Bonus ${newEnabled ? 'activated' : 'deactivated'}`, indicator: newEnabled ? 'green' : 'orange' }, 3);
								self.shift_bonus_enabled = newEnabled;
								self.render(); self.bind_events();
							} else { frappe.msgprint({ title: 'Error', indicator: 'red', message: d.message }); }
						}
					} catch(err) { frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to update Shift Bonus' }); }
				}
			);
		});

		// Toggle Referral Bonus card (universal)
		this.wrapper.on('change', '.referral-bonus-toggle', function(e) {
			e.preventDefault();
			const $chk = $(this);
			const newEnabled = $chk.prop('checked') ? 1 : 0;
			$chk.prop('checked', !newEnabled);
			const actionWord = newEnabled ? 'activate' : 'deactivate';
			frappe.confirm(
				`Are you sure you want to <strong>${actionWord}</strong> the <strong>Referral Bonus</strong> card?`,
				async function() {
					try {
						const resp = await frappe.call({
							method: 'sindhiapp.rider.incentive_api.toggle_referral_bonus_card',
							args: { is_enabled: newEnabled },
							freeze: true, freeze_message: 'Saving...'
						});
						if (resp.message) {
							const d = JSON.parse(resp.message);
							if (d.type === 'success') {
								frappe.show_alert({ message: `Referral Bonus ${newEnabled ? 'activated' : 'deactivated'}`, indicator: newEnabled ? 'green' : 'orange' }, 3);
								self.referral_bonus_enabled = newEnabled;
								self.render(); self.bind_events();
							} else { frappe.msgprint({ title: 'Error', indicator: 'red', message: d.message }); }
						}
					} catch(err) { frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to update Referral Bonus' }); }
				}
			);
		});

		// Add Festival Day
		this.wrapper.on('click', '.add-festival-btn', function() {
			self.show_add_festival_dialog();
		});

		// Toggle Festival Bonus card (universal)
		this.wrapper.on('change', '.festival-bonus-toggle', function(e) {
			e.preventDefault();
			const $chk = $(this);
			const newEnabled = $chk.prop('checked') ? 1 : 0;
			$chk.prop('checked', !newEnabled);
			const actionWord = newEnabled ? 'activate' : 'deactivate';
			frappe.confirm(
				`Are you sure you want to <strong>${actionWord}</strong> the <strong>Festival Bonus</strong> card?`,
				async function() {
					try {
						const resp = await frappe.call({
							method: 'sindhiapp.rider.incentive_api.toggle_festival_bonus_card',
							args: { is_enabled: newEnabled },
							freeze: true, freeze_message: 'Saving...'
						});
						if (resp.message) {
							const d = JSON.parse(resp.message);
							if (d.type === 'success') {
								frappe.show_alert({ message: `Festival Bonus ${newEnabled ? 'activated' : 'deactivated'}`, indicator: newEnabled ? 'green' : 'orange' }, 3);
								self.festival_bonus_enabled = newEnabled;
								self.render(); self.bind_events();
							} else { frappe.msgprint({ title: 'Error', indicator: 'red', message: d.message }); }
						}
					} catch(err) { frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to update Festival Bonus' }); }
				}
			);
		});

		// Toggle individual festival active state
		this.wrapper.on('change', '.festival-toggle', async function() {
			const festivalName = $(this).data('festival');
			const isActive = $(this).is(':checked') ? 1 : 0;
			try {
				const response = await frappe.call({
					method: 'sindhiapp.rider.incentive_api.toggle_festival_day',
					args: { festival_name: festivalName, is_active: isActive },
					freeze: true,
					freeze_message: 'Updating...'
				});
				if (response.message) {
					const data = JSON.parse(response.message);
					if (data.type === 'success') {
						frappe.show_alert({ message: `Festival ${isActive ? 'enabled' : 'disabled'}`, indicator: isActive ? 'green' : 'orange' });
						await self.load_data();
						self.render();
						self.bind_events();
					} else {
						frappe.msgprint({ title: 'Error', indicator: 'red', message: data.message });
						// Revert toggle visually
						$(this).prop('checked', !$(this).is(':checked'));
					}
				}
			} catch (err) {
				frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to update festival status' });
				$(this).prop('checked', !$(this).is(':checked'));
			}
		});

		// Add Deduction Rule
		this.wrapper.on('click', '.add-deduction-rule-btn', function() {
			self.show_deduction_rule_dialog();
		});

		// Toggle Deduction Policy card (universal)
		this.wrapper.on('change', '.deduction-policy-toggle', function(e) {
			e.preventDefault();
			const $chk = $(this);
			const newEnabled = $chk.prop('checked') ? 1 : 0;
			$chk.prop('checked', !newEnabled);
			const actionWord = newEnabled ? 'activate' : 'deactivate';
			frappe.confirm(
				`Are you sure you want to <strong>${actionWord}</strong> the <strong>Deduction Policy</strong> card?`,
				async function() {
					try {
						const resp = await frappe.call({
							method: 'sindhiapp.rider.incentive_api.toggle_deduction_policy_card',
							args: { is_enabled: newEnabled },
							freeze: true, freeze_message: 'Saving...'
						});
						if (resp.message) {
							const d = JSON.parse(resp.message);
							if (d.type === 'success') {
								frappe.show_alert({ message: `Deduction Policy ${newEnabled ? 'activated' : 'deactivated'}`, indicator: newEnabled ? 'green' : 'orange' }, 3);
								self.deduction_policy_enabled = newEnabled;
								self.render(); self.bind_events();
							} else { frappe.msgprint({ title: 'Error', indicator: 'red', message: d.message }); }
						}
					} catch(err) { frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to update Deduction Policy' }); }
				}
			);
		});

		// Delete Deduction Rule
		this.wrapper.on('click', '.delete-deduction-rule-btn', function() {
			const name = $(this).data('name');
			self.delete_deduction_rule(name);
		});

		// Save Cash Leakage Rule (direct save, no popup)
		this.wrapper.on('click', '.save-cash-leakage-btn', async function() {
			const rule = self.wrapper.find('.cash-leakage-rule-input').val().trim();
			if (rule) {
				await self.save_cash_leakage_rule_direct(rule);
			} else {
				frappe.show_alert({
					message: 'Please enter a cash leakage rule',
					indicator: 'orange'
				}, 3);
			}
		});

		// Add Custom Incentive
		this.wrapper.on('click', '.add-custom-incentive-btn', function() {
			self.show_custom_incentive_dialog();
		});

		// Edit Custom Incentive
		this.wrapper.on('click', '.edit-custom-incentive-btn', function() {
			const name = $(this).data('name');
			const incentive = self.custom_incentives.find(i => i.name === name);
			if (incentive) {
				self.show_custom_incentive_dialog(incentive);
			}
		});

		// Delete Custom Incentive
		this.wrapper.on('click', '.delete-custom-incentive-btn', function() {
			const name = $(this).data('name');
			self.delete_custom_incentive(name);
		});

		// Generate Next Week Rate Card
		this.wrapper.on('click', '.generate-next-week-btn', function() {
			self.show_next_week_dialog();
		});
	}

	show_pay_settings_dialog() {
		const self = this;
		const dialog = new frappe.ui.Dialog({
			title: 'Edit Pay Settings',
			fields: [
				{
					fieldname: 'fixed_weekly_pay',
					label: 'Fixed Weekly Pay (₹)',
					fieldtype: 'Currency',
					default: this.pay_settings.fixed_weekly_pay || 2250,
					reqd: 1
				},
				{
					fieldname: 'base_pay_per_km',
					label: 'Base Pay per KM - Forward Ride (₹)',
					fieldtype: 'Currency',
					default: this.pay_settings.base_pay_per_km || 4,
					reqd: 1
				},
				{
					fieldname: 'return_pay_per_km',
					label: 'Base Pay per KM - Return/Backward Ride (₹)',
					fieldtype: 'Currency',
					default: this.pay_settings.return_pay_per_km || 2,
					reqd: 0,
					description: 'Rate per KM for the return leg of a delivery'
				},
				{
					fieldname: 'distance_source',
					label: 'Distance Source',
					fieldtype: 'Select',
					options: 'Google Maps API\nManual Entry\nGPS Tracking',
					default: this.pay_settings.distance_source || 'Google Maps API'
				}
			],
			primary_action_label: 'Save',
			primary_action: async function(values) {
				try {
					const response = await frappe.call({
						method: 'sindhiapp.rider.incentive_api.update_pay_settings',
						args: {
							settings_id: self.pay_settings.name,
							...values
						},
						freeze: true,
						freeze_message: 'Saving...'
					});

					if (response.message) {
						const data = JSON.parse(response.message);
						if (data.type === 'success') {
							frappe.show_alert({
								message: 'Pay settings updated successfully',
								indicator: 'green'
							});
							dialog.hide();
							await self.load_data();
							self.render();
							self.bind_events();
						} else {
							frappe.msgprint({
								title: 'Error',
								indicator: 'red',
								message: data.message
							});
						}
					}
				} catch (err) {
					frappe.msgprint({
						title: 'Error',
						indicator: 'red',
						message: 'Failed to update pay settings'
					});
				}
			}
		});
		dialog.show();
	}

	show_milestone_dialog(milestone = null) {
		const self = this;
		const is_edit = milestone !== null;

		const dialog = new frappe.ui.Dialog({
			title: is_edit ? 'Edit Milestone' : 'Add Milestone',
			fields: [
				{
					fieldname: 'delivery_count',
					label: 'Delivery Count',
					fieldtype: 'Int',
					default: milestone ? milestone.delivery_count : '',
					reqd: 1,
					description: 'Number of deliveries to achieve this milestone'
				},
				{
					fieldname: 'incentive_amount',
					label: 'Incentive Amount (₹)',
					fieldtype: 'Currency',
					default: milestone ? milestone.incentive_amount : '',
					reqd: 1,
					description: 'Bonus amount for achieving this milestone'
				}
			],
			primary_action_label: is_edit ? 'Update' : 'Add',
			primary_action: async function(values) {
				try {
					let method, args;
					
					if (is_edit) {
						method = 'sindhiapp.rider.incentive_api.update_milestone';
						args = {
							milestone_id: milestone.name,
							delivery_count: values.delivery_count,
							incentive_amount: values.incentive_amount
						};
					} else {
						method = 'sindhiapp.rider.incentive_api.add_milestone';
						args = values;
					}

					const response = await frappe.call({
						method: method,
						args: args,
						freeze: true,
						freeze_message: 'Saving...'
					});

					if (response.message) {
						const data = JSON.parse(response.message);
						if (data.type === 'success') {
							frappe.show_alert({
								message: is_edit ? 'Milestone updated' : 'Milestone added',
								indicator: 'green'
							});
							dialog.hide();
							await self.load_data();
							self.render();
							self.bind_events();
						} else {
							frappe.msgprint({
								title: 'Error',
								indicator: 'red',
								message: data.message
							});
						}
					}
				} catch (err) {
					frappe.msgprint({
						title: 'Error',
						indicator: 'red',
						message: 'Failed to save milestone'
					});
				}
			}
		});
		dialog.show();
	}

	async delete_milestone(name) {
		const self = this;
		
		frappe.confirm(
			'Are you sure you want to delete this milestone?',
			async function() {
				try {
					const response = await frappe.call({
						method: 'sindhiapp.rider.incentive_api.delete_milestone',
						args: { milestone_id: name },
						freeze: true,
						freeze_message: 'Deleting...'
					});

					if (response.message) {
						const data = JSON.parse(response.message);
						if (data.type === 'success') {
							frappe.show_alert({
								message: 'Milestone deleted',
								indicator: 'green'
							});
							await self.load_data();
							self.render();
							self.bind_events();
						} else {
							frappe.msgprint({
								title: 'Error',
								indicator: 'red',
								message: data.message
							});
						}
					}
				} catch (err) {
					frappe.msgprint({
						title: 'Error',
						indicator: 'red',
						message: 'Failed to delete milestone'
					});
				}
			}
		);
	}

	show_ontime_bonus_dialog() {
		const self = this;
		const dialog = new frappe.ui.Dialog({
			title: 'Edit On-Time Delivery Bonus',
			fields: [
				{
					fieldname: 'is_enabled',
					label: 'Enable On-Time Bonus',
					fieldtype: 'Check',
					default: this.ontime_bonus.is_enabled || 0
				},
				{
					fieldname: 'bonus_per_delivery',
					label: 'Bonus per Delivery (₹)',
					fieldtype: 'Currency',
					default: this.ontime_bonus.bonus_per_delivery || 5,
					reqd: 1
				},
				{
					fieldname: 'time_limit_minutes',
					label: 'Time Limit (minutes)',
					fieldtype: 'Int',
					default: this.ontime_bonus.time_limit_minutes || 30,
					reqd: 1,
					description: 'Delivery must be completed within this time'
				},
				{
					fieldname: 'max_distance_km',
					label: 'Max Distance (KM)',
					fieldtype: 'Float',
					default: this.ontime_bonus.max_distance_km || 10,
					reqd: 1,
					description: 'Only applicable for deliveries within this distance'
				}
			],
			primary_action_label: 'Save',
			primary_action: async function(values) {
				try {
					const response = await frappe.call({
						method: 'sindhiapp.rider.incentive_api.update_ontime_bonus_settings',
						args: values,
						freeze: true,
						freeze_message: 'Saving...'
					});

					if (response.message) {
						const data = JSON.parse(response.message);
						if (data.type === 'success') {
							frappe.show_alert({
								message: 'On-Time bonus settings updated',
								indicator: 'green'
							});
							dialog.hide();
							await self.load_data();
							self.render();
							self.bind_events();
						} else {
							frappe.msgprint({
								title: 'Error',
								indicator: 'red',
								message: data.message
							});
						}
					}
				} catch (err) {
					frappe.msgprint({
						title: 'Error',
						indicator: 'red',
						message: 'Failed to update on-time bonus settings'
					});
				}
			}
		});
		dialog.show();
	}

	show_rating_bonus_dialog() {
		const self = this;
		const dialog = new frappe.ui.Dialog({
			title: 'Edit Customer Rating Bonus',
			fields: [
				{
					fieldname: 'minimum_rating',
					label: 'Minimum Rating',
					fieldtype: 'Float',
					default: this.rating_bonus.minimum_rating || 4,
					reqd: 1,
					description: 'Minimum rating required to earn bonus'
				},
				{
					fieldname: 'bonus_formula',
					label: 'Bonus Formula',
					fieldtype: 'Select',
					options: 'Overall Rating × Number of Reviews\nFixed Amount per Review\nPercentage of Delivery Pay',
					default: this.rating_bonus.bonus_formula || 'Overall Rating × Number of Reviews'
				},
				{
					fieldname: 'bonus_multiplier',
					label: 'Bonus Multiplier (₹)',
					fieldtype: 'Currency',
					default: this.rating_bonus.bonus_multiplier || 10,
					description: 'Multiplier used in the formula calculation'
				}
			],
			primary_action_label: 'Save',
			primary_action: async function(values) {
				try {
					const response = await frappe.call({
						method: 'sindhiapp.rider.incentive_api.update_rating_bonus_settings',
						args: values,
						freeze: true,
						freeze_message: 'Saving...'
					});

					if (response.message) {
						const data = JSON.parse(response.message);
						if (data.type === 'success') {
							frappe.show_alert({
								message: 'Rating bonus settings updated',
								indicator: 'green'
							});
							dialog.hide();
							await self.load_data();
							self.render();
							self.bind_events();
						} else {
							frappe.msgprint({
								title: 'Error',
								indicator: 'red',
								message: data.message
							});
						}
					}
				} catch (err) {
					frappe.msgprint({
						title: 'Error',
						indicator: 'red',
						message: 'Failed to update rating bonus settings'
					});
				}
			}
		});
		dialog.show();
	}

	show_shift_dialog(shift = null) {
		const self = this;
		const is_edit = shift !== null;

		// Parse existing time values if editing
		let start_hour = '', start_minute = '', end_hour = '', end_minute = '';
		if (shift) {
			if (shift.start_time) {
				const start_parts = shift.start_time.split(':');
				start_hour = start_parts[0] || '';
				start_minute = start_parts[1] || '00';
			}
			if (shift.end_time) {
				const end_parts = shift.end_time.split(':');
				end_hour = end_parts[0] || '';
				end_minute = end_parts[1] || '00';
			}
		}

		// Generate hour options (00-23)
		const hour_options = Array.from({length: 24}, (_, i) => String(i).padStart(2, '0')).join('\n');
		// Generate minute options (00, 15, 30, 45)
		const minute_options = ['00', '15', '30', '45'].join('\n');

		const dialog = new frappe.ui.Dialog({
			title: is_edit ? 'Edit Shift Bonus' : 'Add Shift Bonus',
			fields: [
				{
					fieldname: 'shift_name',
					label: 'Shift Name',
					fieldtype: 'Data',
					default: shift ? shift.shift_name : '',
					reqd: 1,
					description: 'E.g., Morning Shift, Night Shift'
				},
				{
					fieldname: 'start_time_section',
					fieldtype: 'Section Break',
					label: 'Start Time'
				},
				{
					fieldname: 'start_hour',
					label: 'Hour',
					fieldtype: 'Select',
					options: hour_options,
					default: start_hour || '09',
					reqd: 1
				},
				{
					fieldname: 'start_minute',
					label: 'Minute',
					fieldtype: 'Select',
					options: minute_options,
					default: start_minute || '00',
					reqd: 1
				},
				{
					fieldname: 'end_time_section',
					fieldtype: 'Section Break',
					label: 'End Time'
				},
				{
					fieldname: 'end_hour',
					label: 'Hour',
					fieldtype: 'Select',
					options: hour_options,
					default: end_hour || '18',
					reqd: 1
				},
				{
					fieldname: 'end_minute',
					label: 'Minute',
					fieldtype: 'Select',
					options: minute_options,
					default: end_minute || '00',
					reqd: 1
				},
				{
					fieldname: 'bonus_section',
					fieldtype: 'Section Break',
					label: 'Bonus'
				},
				{
					fieldname: 'bonus_per_hour',
					label: 'Bonus per Hour (₹)',
					fieldtype: 'Currency',
					default: shift ? shift.bonus_per_hour : '',
					reqd: 1
				}
			],
			primary_action_label: is_edit ? 'Update' : 'Add',
			primary_action: async function(values) {
				try {
					let method, args;
					
					// Combine hour and minute into time format
					const start_time = `${values.start_hour}:${values.start_minute}`;
					const end_time = `${values.end_hour}:${values.end_minute}`;
					
					if (is_edit) {
						method = 'sindhiapp.rider.incentive_api.update_shift_bonus';
						args = {
							shift_id: shift.name,
							shift_name: values.shift_name,
							start_time: start_time,
							end_time: end_time,
							bonus_per_hour: values.bonus_per_hour
						};
					} else {
						method = 'sindhiapp.rider.incentive_api.add_shift_bonus';
						args = {
							shift_name: values.shift_name,
							start_time: start_time,
							end_time: end_time,
							bonus_per_hour: values.bonus_per_hour
						};
					}

					const response = await frappe.call({
						method: method,
						args: args,
						freeze: true,
						freeze_message: 'Saving...'
					});

					if (response.message) {
						const data = JSON.parse(response.message);
						if (data.type === 'success') {
							frappe.show_alert({
								message: is_edit ? 'Shift bonus updated' : 'Shift bonus added',
								indicator: 'green'
							});
							dialog.hide();
							await self.load_data();
							self.render();
							self.bind_events();
						} else {
							frappe.msgprint({
								title: 'Error',
								indicator: 'red',
								message: data.message
							});
						}
					}
				} catch (err) {
					frappe.msgprint({
						title: 'Error',
						indicator: 'red',
						message: 'Failed to save shift bonus'
					});
				}
			}
		});
		dialog.show();
	}

	async delete_shift(name) {
		const self = this;
		
		frappe.confirm(
			'Are you sure you want to delete this shift bonus?',
			async function() {
				try {
					const response = await frappe.call({
						method: 'sindhiapp.rider.incentive_api.delete_shift_bonus',
						args: { shift_id: name },
						freeze: true,
						freeze_message: 'Deleting...'
					});

					if (response.message) {
						const data = JSON.parse(response.message);
						if (data.type === 'success') {
							frappe.show_alert({
								message: 'Shift bonus deleted',
								indicator: 'green'
							});
							await self.load_data();
							self.render();
							self.bind_events();
						} else {
							frappe.msgprint({
								title: 'Error',
								indicator: 'red',
								message: data.message
							});
						}
					}
				} catch (err) {
					frappe.msgprint({
						title: 'Error',
						indicator: 'red',
						message: 'Failed to delete shift bonus'
					});
				}
			}
		);
	}

	show_referral_bonus_dialog() {
		const self = this;
		const dialog = new frappe.ui.Dialog({
			title: 'Edit Referral Bonus',
			fields: [
				{
					fieldname: 'bonus_amount',
					label: 'Bonus Amount (₹)',
					fieldtype: 'Currency',
					default: this.referral_bonus.bonus_amount || 1000,
					reqd: 1
				},
				{
					fieldname: 'condition',
					label: 'Condition',
					fieldtype: 'Data',
					default: this.referral_bonus.condition || 'After 2 months active',
					reqd: 1,
					description: 'Condition to receive referral bonus'
				},
				{
					fieldname: 'min_active_days',
					label: 'Minimum Active Days',
					fieldtype: 'Int',
					default: this.referral_bonus.min_active_days || 60,
					description: 'Number of days the referred rider must be active'
				}
			],
			primary_action_label: 'Save',
			primary_action: async function(values) {
				try {
					const response = await frappe.call({
						method: 'sindhiapp.rider.incentive_api.update_referral_bonus_settings',
						args: values,
						freeze: true,
						freeze_message: 'Saving...'
					});

					if (response.message) {
						const data = JSON.parse(response.message);
						if (data.type === 'success') {
							frappe.show_alert({
								message: 'Referral bonus settings updated',
								indicator: 'green'
							});
							dialog.hide();
							await self.load_data();
							self.render();
							self.bind_events();
						} else {
							frappe.msgprint({
								title: 'Error',
								indicator: 'red',
								message: data.message
							});
						}
					}
				} catch (err) {
					frappe.msgprint({
						title: 'Error',
						indicator: 'red',
						message: 'Failed to update referral bonus settings'
					});
				}
			}
		});
		dialog.show();
	}

	show_add_festival_dialog() {
		const self = this;

		const dialog = new frappe.ui.Dialog({
			title: 'Add Festival Day',
			fields: [
				{
					fieldname: 'festival_name',
					label: 'Festival Name',
					fieldtype: 'Data',
					reqd: 1
				},
				{
					fieldname: 'festival_date_html',
					fieldtype: 'HTML',
					options: `<div class="frappe-control" style="margin-bottom:12px;">
						<label class="control-label" style="font-size:11px;color:#8d99a6;font-weight:500;margin-bottom:4px;display:block;">
							Select Date <span style="color:#e74c3c;">*</span>
						</label>
						<div style="display:flex;align-items:center;gap:8px;">
							<button type="button" id="fest_prev_month" style="border:1px solid #d1d8dd;background:#fff;border-radius:4px;padding:5px 10px;cursor:pointer;font-size:14px;line-height:1;">&#8249;</button>
							<span id="fest_month_label" style="font-weight:600;font-size:13px;min-width:110px;text-align:center;"></span>
							<button type="button" id="fest_next_month" style="border:1px solid #d1d8dd;background:#fff;border-radius:4px;padding:5px 10px;cursor:pointer;font-size:14px;line-height:1;">&#8250;</button>
						</div>
						<input type="date" id="festival_date_native"
							class="form-control"
							style="width:100%;height:34px;padding:4px 10px;border:1px solid #d1d8dd;border-radius:4px;font-size:13px;margin-top:8px;">
					</div>`
				},
				{
					fieldname: 'base_pay_forward',
					label: 'Base Pay per KM - Forward Ride (₹)',
					fieldtype: 'Float',
					default: 0
				},
				{
					fieldname: 'base_pay_return',
					label: 'Base Pay per KM - Return/Backward Ride (₹)',
					fieldtype: 'Float',
					default: 0
				}
			],
			primary_action_label: 'Add',
			primary_action: async function(values) {
				const festival_date = dialog.$wrapper.find('#festival_date_native').val();
				if (!values.festival_name) {
					frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Please enter a festival name' });
					return;
				}
				if (!festival_date) {
					frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Please select a date' });
					return;
				}
				try {
					const response = await frappe.call({
						method: 'sindhiapp.rider.incentive_api.add_festival_day',
						args: {
							festival_name: values.festival_name,
							festival_date: festival_date,
							bonus_multiplier: 0,
							base_pay_forward: values.base_pay_forward || 0,
							base_pay_return: values.base_pay_return || 0
						},
						freeze: true,
						freeze_message: 'Saving...'
					});

					if (response.message) {
						const data = JSON.parse(response.message);
						if (data.type === 'success') {
							frappe.show_alert({ message: 'Festival day added', indicator: 'green' });
							dialog.hide();
							await self.load_data();
							self.render();
							self.bind_events();
						} else {
							frappe.msgprint({ title: 'Error', indicator: 'red', message: data.message });
						}
					}
				} catch (err) {
					frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to add festival day' });
				}
			}
		});

		dialog.show();

		// Setup month navigation controls
		setTimeout(function() {
			const MONTHS = ['January','February','March','April','May','June',
				'July','August','September','October','November','December'];
			const $input = dialog.$wrapper.find('#festival_date_native');
			const $label = dialog.$wrapper.find('#fest_month_label');
			const $prev  = dialog.$wrapper.find('#fest_prev_month');
			const $next  = dialog.$wrapper.find('#fest_next_month');

			// Track the currently viewed month/year (default to today)
			const today = new Date();
			let viewYear  = today.getFullYear();
			let viewMonth = today.getMonth(); // 0-based

			function _update_label() {
				$label.text(MONTHS[viewMonth] + ' ' + viewYear);
			}

			function _set_month_on_input() {
				// Set the input's value to the 1st of the viewed month so it
				// opens on that month; clear if no date was actually picked
				const cur = $input.val();
				if (!cur) {
					// Just update label — don't force a value
				} else {
					const d = new Date(cur + 'T00:00:00');
					viewYear  = d.getFullYear();
					viewMonth = d.getMonth();
				}
				_update_label();
			}

			_update_label();

			$prev.on('click', function() {
				viewMonth--;
				if (viewMonth < 0) { viewMonth = 11; viewYear--; }
				_update_label();
				// Move the native input's min so it opens on that month
				const firstDay = viewYear + '-' + String(viewMonth + 1).padStart(2,'0') + '-01';
				$input[0].valueAsDate = null;
				// Temporarily set value to trigger month jump, then clear
				const tmp = viewYear + '-' + String(viewMonth + 1).padStart(2,'0') + '-01';
				$input.val(tmp);
				// Notify change so user sees the month label change but keep input clearable
			});

			$next.on('click', function() {
				viewMonth++;
				if (viewMonth > 11) { viewMonth = 0; viewYear++; }
				_update_label();
				const tmp = viewYear + '-' + String(viewMonth + 1).padStart(2,'0') + '-01';
				$input.val(tmp);
			});

			$input.on('change', function() {
				const val = $input.val();
				if (val) {
					const d = new Date(val + 'T00:00:00');
					viewYear  = d.getFullYear();
					viewMonth = d.getMonth();
					_update_label();
				}
			});
		}, 150);
	}

	async save_festival_settings() {
		const self = this;
		const selected_festivals = [];
		this.wrapper.find('.festival-check:checked').each(function() {
			selected_festivals.push($(this).val());
		});
		const double_incentives = this.wrapper.find('.double-incentives-check').is(':checked');

		try {
			const response = await frappe.call({
				method: 'sindhiapp.rider.incentive_api.update_festival_bonus_settings',
				args: {
					selected_festivals: JSON.stringify(selected_festivals),
					double_incentives: double_incentives ? 1 : 0
				},
				freeze: true,
				freeze_message: 'Saving...'
			});

			if (response.message) {
				const data = JSON.parse(response.message);
				if (data.type === 'success') {
					frappe.show_alert({
						message: 'Festival settings saved',
						indicator: 'green'
					});
					await self.load_data();
					self.render();
					self.bind_events();
				} else {
					frappe.msgprint({
						title: 'Error',
						indicator: 'red',
						message: data.message
					});
				}
			}
		} catch (err) {
			frappe.msgprint({
				title: 'Error',
				indicator: 'red',
				message: 'Failed to save festival settings'
			});
		}
	}

	// Deduction Policy Methods
	show_deduction_rule_dialog(rule = null) {
		const self = this;
		const isEdit = rule !== null;
		
		const dialog = new frappe.ui.Dialog({
			title: isEdit ? 'Edit Deduction Rule' : 'Add Deduction Rule',
			fields: [
				{
					fieldname: 'leaves_count',
					label: 'Number of Leaves (per month)',
					fieldtype: 'Int',
					reqd: 1,
					default: rule ? rule.leaves_count : 1,
					description: 'After this many leaves, deduction applies'
				},
				{
					fieldname: 'deduction_percentage',
					label: 'Deduction Percentage (%)',
					fieldtype: 'Percent',
					reqd: 1,
					default: rule ? rule.deduction_percentage : 5,
					description: 'Percentage of weekly incentive to deduct'
				}
			],
			primary_action_label: isEdit ? 'Update' : 'Add',
			async primary_action(values) {
				try {
					const response = await frappe.call({
						method: 'sindhiapp.rider.incentive_api.add_deduction_rule',
						args: {
							leaves_count: values.leaves_count,
							deduction_percentage: values.deduction_percentage
						},
						freeze: true,
						freeze_message: 'Saving...'
					});

					if (response.message) {
						const data = JSON.parse(response.message);
						if (data.type === 'success') {
							frappe.show_alert({
								message: isEdit ? 'Rule updated' : 'Rule added',
								indicator: 'green'
							});
							dialog.hide();
							await self.load_data();
							self.render();
							self.bind_events();
						} else {
							frappe.msgprint({
								title: 'Error',
								indicator: 'red',
								message: data.message
							});
						}
					}
				} catch (err) {
					frappe.msgprint({
						title: 'Error',
						indicator: 'red',
						message: 'Failed to save deduction rule'
					});
				}
			}
		});
		dialog.show();
	}

	async delete_deduction_rule(name) {
		const self = this;
		
		frappe.confirm(
			'Are you sure you want to delete this deduction rule?',
			async function() {
				try {
					const response = await frappe.call({
						method: 'sindhiapp.rider.incentive_api.delete_deduction_rule',
						args: { name: name },
						freeze: true,
						freeze_message: 'Deleting...'
					});

					if (response.message) {
						const data = JSON.parse(response.message);
						if (data.type === 'success') {
							frappe.show_alert({
								message: 'Rule deleted',
								indicator: 'green'
							});
							await self.load_data();
							self.render();
							self.bind_events();
						} else {
							frappe.msgprint({
								title: 'Error',
								indicator: 'red',
								message: data.message
							});
						}
					}
				} catch (err) {
					frappe.msgprint({
						title: 'Error',
						indicator: 'red',
						message: 'Failed to delete rule'
					});
				}
			}
		);
	}

async save_cash_leakage_rule_direct(rule) {
		const self = this;
		
		try {
			const response = await frappe.call({
				method: 'sindhiapp.rider.incentive_api.update_deduction_settings',
				args: {
					cash_leakage_rule: rule,
					cash_leakage_percentage: this.deduction_settings.cash_leakage_percentage || 100
				},
				freeze: false
			});

			if (response.message) {
				const data = JSON.parse(response.message);
				if (data.type === 'success') {
					frappe.show_alert({
						message: 'Cash leakage rule saved',
						indicator: 'green'
					}, 2);
					this.deduction_settings.cash_leakage_rule = rule;
				} else {
					frappe.show_alert({
						message: 'Failed to save: ' + data.message,
						indicator: 'red'
					}, 3);
				}
			}
		} catch (err) {
			frappe.show_alert({
				message: 'Error saving cash leakage rule',
				indicator: 'red'
			}, 3);
		}
	}

	// Custom Incentives Methods
	show_custom_incentive_dialog(incentive = null) {
		const self = this;
		const isEdit = incentive !== null;
		
		const dialog = new frappe.ui.Dialog({
			title: isEdit ? 'Edit Custom Incentive' : 'Add Custom Incentive',
			fields: [
				{
					fieldname: 'name_field',
					label: 'Document Name',
					fieldtype: 'Data',
					default: incentive ? incentive.name : '',
					hidden: !isEdit,
					read_only: 1
				},
				{
					fieldname: 'incentive_name',
					label: 'Incentive Name',
					fieldtype: 'Data',
					reqd: 1,
					default: incentive ? incentive.incentive_name : ''
				},
				{
					fieldname: 'incentive_type',
					label: 'Incentive Type',
					fieldtype: 'Select',
					options: 'Fixed Amount\nPercentage of Earnings\nPer Delivery',
					reqd: 1,
					default: incentive ? incentive.incentive_type : 'Fixed Amount'
				},
				{
					fieldname: 'amount',
					label: 'Amount/Percentage',
					fieldtype: 'Float',
					reqd: 1,
					default: incentive ? incentive.amount : 0,
					description: 'Enter amount (₹) or percentage based on type'
				},
				{
					fieldname: 'description',
					label: 'Description',
					fieldtype: 'Small Text',
					default: incentive ? incentive.description : ''
				}
			],
			primary_action_label: isEdit ? 'Update' : 'Add',
			async primary_action(values) {
				try {
					let method, args;
					
					if (isEdit) {
						method = 'sindhiapp.rider.incentive_api.update_custom_incentive';
						args = {
							name: values.name_field,
							incentive_name: values.incentive_name,
							incentive_type: values.incentive_type,
							amount: values.amount,
							description: values.description || ''
						};
					} else {
						method = 'sindhiapp.rider.incentive_api.add_custom_incentive';
						args = {
							incentive_name: values.incentive_name,
							incentive_type: values.incentive_type,
							amount: values.amount,
							description: values.description || ''
						};
					}

					const response = await frappe.call({
						method: method,
						args: args,
						freeze: true,
						freeze_message: 'Saving...'
					});

					if (response.message) {
						const data = JSON.parse(response.message);
						if (data.type === 'success') {
							frappe.show_alert({
								message: isEdit ? 'Incentive updated' : 'Incentive added',
								indicator: 'green'
							});
							dialog.hide();
							await self.load_data();
							self.render();
							self.bind_events();
						} else {
							frappe.msgprint({
								title: 'Error',
								indicator: 'red',
								message: data.message
							});
						}
					}
				} catch (err) {
					frappe.msgprint({
						title: 'Error',
						indicator: 'red',
						message: 'Failed to save custom incentive'
					});
				}
			}
		});
		dialog.show();
	}

	async delete_custom_incentive(name) {
		const self = this;
		
		frappe.confirm(
			'Are you sure you want to delete this custom incentive?',
			async function() {
				try {
					const response = await frappe.call({
						method: 'sindhiapp.rider.incentive_api.delete_custom_incentive',
						args: { name: name },
						freeze: true,
						freeze_message: 'Deleting...'
					});

					if (response.message) {
						const data = JSON.parse(response.message);
						if (data.type === 'success') {
							frappe.show_alert({
								message: 'Incentive deleted',
								indicator: 'green'
							});
							await self.load_data();
							self.render();
							self.bind_events();
						} else {
							frappe.msgprint({
								title: 'Error',
								indicator: 'red',
								message: data.message
							});
						}
					}
				} catch (err) {
					frappe.msgprint({
						title: 'Error',
						indicator: 'red',
						message: 'Failed to delete incentive'
					});
				}
			}
		);
	}

	// ─────────────────────────────────────────────────────────────────────────
	// GENERATE NEXT WEEK RATE CARD DIALOG
	// ─────────────────────────────────────────────────────────────────────────
	async show_next_week_dialog() {
		const self = this;
		const nwn = this.next_week_info.week_number || '';
		const nyr = this.next_week_info.year || '';
		if (!nwn || !nyr) return;

		// Remove any stale modal
		$('#nw-rate-card-modal').remove();

		// Load source data: prefer saved draft for next week, fall back to current week
		let src_pay        = this.pay_settings       || {};
		let src_milestones = this.milestones          || [];
		let src_shifts     = this.shift_bonuses       || [];
		let src_ontime     = this.ontime_bonus        || {};
		let src_festival   = this.festival_bonus      || {};
		let src_ds         = this.deduction_settings  || {};
		let src_rules      = this.deduction_rules     || [];
		let is_draft_loaded = false;
		let saved_section_flags = null;
		try {
			const _dr = await frappe.call({
				method: 'sindhiapp.rider.incentive_api.get_rate_card_for_week',
				args: { week_number: nwn, year: nyr },
				freeze: false
			});
			if (_dr.message) {
				const _drd = JSON.parse(_dr.message);
				if (_drd.type === 'success' && _drd.data) {
					const rc = _drd.data;
					const _nwni = parseInt(nwn);
					if (rc.pay_settings && parseInt(rc.pay_settings.week_number) === _nwni) {
						src_pay = rc.pay_settings; is_draft_loaded = true;
					}
					if (rc.milestones     && rc.milestones.length     && parseInt(rc.milestones[0].week_number)     === _nwni) { src_milestones = rc.milestones; is_draft_loaded = true; }
					if (rc.ontime_bonus   && parseInt(rc.ontime_bonus.week_number)   === _nwni) { src_ontime   = rc.ontime_bonus;   is_draft_loaded = true; }
					if (rc.shift_bonuses  && rc.shift_bonuses.length  && parseInt(rc.shift_bonuses[0].week_number)  === _nwni) { src_shifts   = rc.shift_bonuses;  is_draft_loaded = true; }
					if (rc.festival_bonus && parseInt(rc.festival_bonus.week_number) === _nwni) { src_festival = rc.festival_bonus; is_draft_loaded = true; }
					if (rc.deduction_settings && parseInt(rc.deduction_settings.week_number) === _nwni) { src_ds = rc.deduction_settings; is_draft_loaded = true; }
					if (rc.deduction_rules && rc.deduction_rules.length && parseInt(rc.deduction_rules[0].week_number) === _nwni) { src_rules = rc.deduction_rules; is_draft_loaded = true; }
					// Capture saved per-week section flags (non-empty only)
					if (rc.section_flags && Object.keys(rc.section_flags).length) {
						saved_section_flags = rc.section_flags;
					}
				}
			}
		} catch(_e) { /* fall back to current week data */ }

		// Working copies of multi-record sections (editable in-modal)
		const nw_milestones = src_milestones.map(m => ({
			delivery_count: m.delivery_count || 0,
			incentive_amount: m.incentive_amount || 0
		}));
		const nw_shifts = src_shifts.map(s => ({
			shift_name: s.shift_name || '',
			start_time: String(s.start_time || '').substring(0, 5),
			end_time: String(s.end_time || '').substring(0, 5),
			bonus_per_hour: parseFloat(s.bonus_per_hour || s.bonus_amount || 0)
		}));
		const nw_rules = src_rules.map(r => ({
			leaves_count: r.leaves_count || 0,
			deduction_percentage: r.deduction_percentage || 0
		}));

		const renderMilestoneRows = () => nw_milestones.map((m, i) => `
			<div class="d-flex align-items-center mb-2 nw-milestone-row" data-idx="${i}">
				<input type="number" class="form-control form-control-sm mr-2 nw-m-count" value="${m.delivery_count}" placeholder="Deliveries" style="width:110px;">
				<span class="mr-2 text-muted">→ ₹</span>
				<input type="number" class="form-control form-control-sm mr-2 nw-m-amount" value="${m.incentive_amount}" placeholder="Amount" style="width:100px;">
				<button class="btn btn-sm btn-outline-danger nw-remove-milestone" data-idx="${i}"><i class="fa fa-trash"></i></button>
			</div>`).join('');

		const renderShiftRows = () => nw_shifts.map((s, i) => `
			<div class="d-flex align-items-center mb-2 flex-wrap nw-shift-row" data-idx="${i}">
				<input type="text" class="form-control form-control-sm mr-2 mb-1 nw-s-name" value="${frappe.utils.escape_html(s.shift_name)}" placeholder="Shift Name" style="width:130px;">
				<input type="time" class="form-control form-control-sm mr-2 mb-1 nw-s-start" value="${s.start_time}" style="width:115px;">
				<span class="mr-2 mb-1 text-muted">–</span>
				<input type="time" class="form-control form-control-sm mr-2 mb-1 nw-s-end" value="${s.end_time}" style="width:115px;">
				<span class="mr-2 mb-1 text-muted">₹/hr</span>
				<input type="number" class="form-control form-control-sm mr-2 mb-1 nw-s-bonus" value="${s.bonus_per_hour}" placeholder="Bonus/hr" style="width:90px;">
				<button class="btn btn-sm btn-outline-danger nw-remove-shift mb-1" data-idx="${i}"><i class="fa fa-trash"></i></button>
			</div>`).join('');

		const renderRuleRows = () => nw_rules.map((r, i) => `
			<div class="d-flex align-items-center mb-2 nw-rule-row" data-idx="${i}">
				<input type="number" class="form-control form-control-sm mr-2 nw-r-leaves" value="${r.leaves_count}" placeholder="Leaves" style="width:90px;">
				<span class="mr-2 text-muted">leaves →</span>
				<input type="number" class="form-control form-control-sm mr-2 nw-r-pct" value="${r.deduction_percentage}" placeholder="%" style="width:90px;">
				<span class="mr-2 text-muted">% deduction</span>
				<button class="btn btn-sm btn-outline-danger nw-remove-rule" data-idx="${i}"><i class="fa fa-trash"></i></button>
			</div>`).join('');

		const pay    = src_pay;
		const ontime = src_ontime;
		const ds     = src_ds;

		// Parse festival days from source data
		// festivals_data is a parsed array when loaded from get_festival_bonus_settings,
		// but a raw JSON string when loaded from get_rate_card_for_week (draft).
		let _festival_days_src = [];
		const _raw_fd = src_festival.festivals_data;
		if (Array.isArray(_raw_fd)) {
			_festival_days_src = _raw_fd;
		} else {
			try { _festival_days_src = JSON.parse(_raw_fd || '[]'); } catch(_e) {}
		}
		const nw_festivals = _festival_days_src.map(f => ({
			festival_name:    f.name || f.festival_name || '',
			date:             f.date || '',
			base_pay_forward: parseFloat(f.base_pay_forward || 0),
			base_pay_return:  parseFloat(f.base_pay_return  || 0),
			is_active:        f.is_active !== undefined ? (f.is_active ? 1 : 0) : 1
		}));
		const renderFestivalRows = () => nw_festivals.length
			? nw_festivals.map((f, i) => `
				<div class="d-flex align-items-center mb-2 flex-wrap nw-festival-row" data-idx="${i}">
					<input type="text" class="form-control form-control-sm mr-2 mb-1 nw-f-name" value="${frappe.utils.escape_html(f.festival_name)}" placeholder="Festival Name" style="width:130px;">
					<input type="date" class="form-control form-control-sm mr-2 mb-1 nw-f-date" value="${f.date}" style="width:135px;">
					<span class="mr-1 mb-1 text-muted small">Fwd</span>
					<input type="number" class="form-control form-control-sm mr-2 mb-1 nw-f-fwd" value="${f.base_pay_forward}" step="0.1" min="0" style="width:80px;">
					<span class="mr-1 mb-1 text-muted small">Ret</span>
					<input type="number" class="form-control form-control-sm mr-2 mb-1 nw-f-ret" value="${f.base_pay_return}" step="0.1" min="0" style="width:80px;">
					<button class="btn btn-sm btn-outline-danger nw-remove-festival mb-1" data-idx="${i}"><i class="fa fa-trash"></i></button>
				</div>`).join('')
			: '<div class="text-muted small">No festival days added. Click + Day to add.</div>';

		// Section active/inactive flags — prefer saved next-week flags, fall back to current week
		const _sf = saved_section_flags || {};
		const nw_flags = {
			milestones: _sf.milestones !== undefined ? _sf.milestones : 1,
			ontime:     _sf.ontime     !== undefined ? _sf.ontime     : ((ontime.is_enabled !== undefined) ? (parseInt(ontime.is_enabled) ? 1 : 0) : 1),
			festival:   _sf.festival   !== undefined ? _sf.festival   : (parseInt(self.festival_bonus_enabled) ? 1 : 0),
			shift:      _sf.shift      !== undefined ? _sf.shift      : (parseInt(self.shift_bonus_enabled) ? 1 : 0),
			deduction:  _sf.deduction  !== undefined ? _sf.deduction  : (parseInt(self.deduction_policy_enabled) ? 1 : 0),
		};
		const nwToggle = (section) => `
			<div class="custom-control custom-switch mr-2" style="min-height:auto;">
				<input type="checkbox" class="custom-control-input nw-section-toggle" id="nw-toggle-${section}" data-section="${section}" ${nw_flags[section] ? 'checked' : ''}>
				<label class="custom-control-label" for="nw-toggle-${section}"></label>
			</div>
			<span class="badge ml-1 nw-flag-badge-${section} ${nw_flags[section] ? 'badge-success' : 'badge-secondary'}" style="font-size:0.62rem;">${nw_flags[section] ? 'Active' : 'Inactive'}</span>`;

		// Per-field Active/Inactive flags for Fixed Weekly Pay section
		const nw_pay_flags = {
			fixed_pay_active:        (pay.fixed_pay_active !== 0 && pay.fixed_pay_active !== '0') ? 1 : 0,
			base_pay_forward_active: (pay.base_pay_forward_active !== 0 && pay.base_pay_forward_active !== '0') ? 1 : 0,
			base_pay_return_active:  (pay.base_pay_return_active !== 0 && pay.base_pay_return_active !== '0') ? 1 : 0,
		};
		const nwPayToggle = (flag) => `
			<div class="custom-control custom-switch ml-2 flex-shrink-0" style="min-height:auto;">
				<input type="checkbox" class="custom-control-input nw-pay-field-toggle" id="nw-pay-${flag}" data-flag="${flag}" ${nw_pay_flags[flag] ? 'checked' : ''}>
				<label class="custom-control-label" for="nw-pay-${flag}"></label>
			</div>`;

		const modal_html = `
<div class="modal fade" id="nw-rate-card-modal" tabindex="-1" role="dialog" aria-labelledby="nwModalLabel" aria-hidden="true">
  <div class="modal-dialog modal-lg" role="document">
    <div class="modal-content">
      <div class="modal-header" style="background:#f0f4ff;border-bottom:2px solid #4c6ef5;">
        <h5 class="modal-title font-weight-bold" id="nwModalLabel">
          <i class="fa fa-calendar-plus-o mr-2 text-primary"></i>
          ${self.next_week_saved ? 'Modify' : 'Generate'} Rate Card — Week ${nwn} &middot; ${nyr}
          ${is_draft_loaded ? '<span class="badge badge-info ml-2" style="font-size:0.6rem;font-weight:normal;">Editing Saved</span>' : '<span class="badge badge-secondary ml-2" style="font-size:0.6rem;font-weight:normal;">New (from current week)</span>'}
        </h5>
        <button type="button" class="close" data-dismiss="modal" aria-label="Close">
          <span aria-hidden="true">&times;</span>
        </button>
      </div>
      <div class="modal-body" style="max-height:72vh;overflow-y:auto;padding:1.25rem 1.5rem;">

        <!-- ── Section 1: Pay Settings ───────────────────────── -->
        <div class="card mb-3">
          <div class="card-header py-2 font-weight-bold" style="background:#e9ecef;">
            <i class="fa fa-money mr-1"></i> Fixed Weekly Pay &amp; Base Pay
          </div>
          <div class="card-body py-3">
            <div class="row">
              <div class="col-md-4 mb-2">
                <div class="d-flex justify-content-between align-items-center" style="margin-bottom:10px;">
                  <span class="small text-muted">Fixed Weekly Pay (₹)</span>
                  ${nwPayToggle('fixed_pay_active')}
                </div>
                <input type="number" id="nw-fixed-pay" class="form-control form-control-sm" value="${pay.fixed_weekly_pay || 0}">
                ${nw_pay_flags.fixed_pay_active ? '' : '<small class="text-danger nw-pay-inactive-note d-block mt-1">Inactive next week</small>'}
              </div>
              <div class="col-md-4 mb-2">
                <div class="d-flex justify-content-between align-items-center" style="margin-bottom:10px;">
                  <span class="small text-muted">Base Pay/KM (Forward) (₹)</span>
                  ${nwPayToggle('base_pay_forward_active')}
                </div>
                <input type="number" id="nw-base-pay-fwd" class="form-control form-control-sm" step="0.1" value="${pay.base_pay_per_km || 0}">
                ${nw_pay_flags.base_pay_forward_active ? '' : '<small class="text-danger nw-pay-inactive-note d-block mt-1">Inactive next week</small>'}
              </div>
              <div class="col-md-4 mb-2">
                <div class="d-flex justify-content-between align-items-center" style="margin-bottom:10px;">
                  <span class="small text-muted">Base Pay/KM (Return) (₹)</span>
                  ${nwPayToggle('base_pay_return_active')}
                </div>
                <input type="number" id="nw-base-pay-ret" class="form-control form-control-sm" step="0.1" value="${pay.return_pay_per_km || 0}">
                ${nw_pay_flags.base_pay_return_active ? '' : '<small class="text-danger nw-pay-inactive-note d-block mt-1">Inactive next week</small>'}
              </div>
            </div>
          </div>
        </div>

        <!-- ── Section 2: Milestones ─────────────────────────── -->
        <div class="card mb-3" id="nw-card-milestones">
          <div class="card-header py-2 d-flex justify-content-between align-items-center" style="background:#e9ecef;">
            <div class="d-flex align-items-center">${nwToggle('milestones')}<span class="font-weight-bold ml-2"><i class="fa fa-trophy mr-1"></i> Weekly Delivery Milestones</span></div>
            <button class="btn btn-sm btn-outline-primary py-0 nw-add-milestone-btn">+ Add</button>
          </div>
          <div class="card-body py-3">
            <div class="small text-muted mb-2">Deliveries &nbsp;&rarr;&nbsp; Bonus (₹)</div>
            <div id="nw-milestones-list">${renderMilestoneRows()}</div>
          </div>
        </div>

        <!-- ── Section 3: On-Time Bonus ──────────────────────── -->
        <div class="card mb-3" id="nw-card-ontime">
          <div class="card-header py-2 d-flex align-items-center" style="background:#e9ecef;">
            ${nwToggle('ontime')}<span class="font-weight-bold ml-2"><i class="fa fa-clock-o mr-1"></i> On-Time Delivery Bonus</span>
          </div>
          <div class="card-body py-3">
            <div class="row">
              <div class="col-md-4 mb-2">
                <label class="small text-muted mb-1">Bonus per Delivery (₹)</label>
                <input type="number" id="nw-ontime-bonus" class="form-control form-control-sm" value="${ontime.bonus_per_delivery || 5}">
              </div>
              <div class="col-md-4 mb-2">
                <label class="small text-muted mb-1">Time Limit (mins)</label>
                <input type="number" id="nw-ontime-time" class="form-control form-control-sm" value="${ontime.time_limit_minutes || 30}">
              </div>
              <div class="col-md-4 mb-2">
                <label class="small text-muted mb-1">Max Distance (KM)</label>
                <input type="number" id="nw-ontime-dist" class="form-control form-control-sm" step="0.1" value="${ontime.max_distance_km || 10}">
              </div>
            </div>
          </div>
        </div>

        <!-- ── Section 4: Shift Bonuses ──────────────────────── -->
        <div class="card mb-3" id="nw-card-shift">
          <div class="card-header py-2 d-flex justify-content-between align-items-center" style="background:#e9ecef;">
            <div class="d-flex align-items-center">${nwToggle('shift')}<span class="font-weight-bold ml-2"><i class="fa fa-sun-o mr-1"></i> Shift Bonuses</span></div>
            <button class="btn btn-sm btn-outline-primary py-0 nw-add-shift-btn">+ Add</button>
          </div>
          <div class="card-body py-3">
            <div class="small text-muted mb-2">Name &nbsp;|&nbsp; Start &nbsp;–&nbsp; End &nbsp;|&nbsp; ₹/hr</div>
            <div id="nw-shifts-list">${renderShiftRows()}</div>
          </div>
        </div>

        <!-- ── Section 6: Festival Bonus ────────────────────── -->
        <div class="card mb-3" id="nw-card-festival">
          <div class="card-header py-2 d-flex justify-content-between align-items-center" style="background:#e9ecef;">
            <div class="d-flex align-items-center">${nwToggle('festival')}<span class="font-weight-bold ml-2"><i class="fa fa-star mr-1"></i> Festival Bonus</span></div>
            <button class="btn btn-sm btn-outline-primary py-0 nw-add-festival-btn">+ Day</button>
          </div>
          <div class="card-body py-3">
            <div class="small text-muted mb-2" style="font-size:0.75rem;">Name &nbsp;|&nbsp; Date &nbsp;|&nbsp; Fwd ₹/km &nbsp;|&nbsp; Return ₹/km</div>
            <div id="nw-festivals-list">${renderFestivalRows()}</div>
          </div>
        </div>

        <!-- ── Section 7: Deduction Policy ───────────────────── -->
        <div class="card mb-3" id="nw-card-deduction">
          <div class="card-header py-2 d-flex justify-content-between align-items-center" style="background:#e9ecef;">
            <div class="d-flex align-items-center">${nwToggle('deduction')}<span class="font-weight-bold ml-2"><i class="fa fa-minus-circle mr-1"></i> Deduction Policy</span></div>
            <button class="btn btn-sm btn-outline-primary py-0 nw-add-rule-btn">+ Add Rule</button>
          </div>
          <div class="card-body py-3">
            <div class="small text-muted mb-2">Leaves &nbsp;&rarr;&nbsp; Deduction %</div>
            <div id="nw-rules-list">${renderRuleRows()}</div>
            <div class="mt-3">
              <label class="small text-muted mb-1">Cash Leakage Rule</label>
              <input type="text" id="nw-cash-leakage" class="form-control form-control-sm" value="${frappe.utils.escape_html(ds.cash_leakage_rule || '100% deduction on cash mismatch')}">
            </div>
          </div>
        </div>

      </div><!-- /.modal-body -->
      <div class="modal-footer" style="background:#f8f9fa;">
        <small class="text-muted mr-auto"><i class="fa fa-info-circle"></i> Rate card for Week ${nwn} will apply automatically when that week starts.</small>
        <button type="button" class="btn btn-secondary" data-dismiss="modal">Cancel</button>
        <button type="button" class="btn btn-primary nw-save-btn">
          <i class="fa fa-save mr-1"></i> Save for Week ${nwn} &middot; ${nyr}
        </button>
      </div>
    </div>
  </div>
</div>`;

		$('body').append(modal_html);
		const $modal = $('#nw-rate-card-modal');

		// ── In-modal event bindings ─────────────────────────────────────────────

		// Sync milestone row field changes to working array
		$modal.on('input', '.nw-milestone-row input', function() {
			const idx = $(this).closest('.nw-milestone-row').data('idx');
			if ($(this).hasClass('nw-m-count')) nw_milestones[idx].delivery_count = parseFloat($(this).val()) || 0;
			if ($(this).hasClass('nw-m-amount')) nw_milestones[idx].incentive_amount = parseFloat($(this).val()) || 0;
		});
		$modal.on('click', '.nw-remove-milestone', function() {
			const idx = parseInt($(this).data('idx'), 10);
			nw_milestones.splice(idx, 1);
			$('#nw-milestones-list').html(renderMilestoneRows());
		});
		$modal.on('click', '.nw-add-milestone-btn', function() {
			nw_milestones.push({ delivery_count: 0, incentive_amount: 0 });
			$('#nw-milestones-list').html(renderMilestoneRows());
		});

		// Sync shift row field changes
		$modal.on('input change', '.nw-shift-row input', function() {
			const idx = $(this).closest('.nw-shift-row').data('idx');
			if ($(this).hasClass('nw-s-name'))  nw_shifts[idx].shift_name = $(this).val();
			if ($(this).hasClass('nw-s-start'))  nw_shifts[idx].start_time = $(this).val();
			if ($(this).hasClass('nw-s-end'))    nw_shifts[idx].end_time = $(this).val();
			if ($(this).hasClass('nw-s-bonus'))  nw_shifts[idx].bonus_per_hour = parseFloat($(this).val()) || 0;
		});
		$modal.on('click', '.nw-remove-shift', function() {
			const idx = parseInt($(this).data('idx'), 10);
			nw_shifts.splice(idx, 1);
			$('#nw-shifts-list').html(renderShiftRows());
		});
		$modal.on('click', '.nw-add-shift-btn', function() {
			nw_shifts.push({ shift_name: '', start_time: '', end_time: '', bonus_per_hour: 0 });
			$('#nw-shifts-list').html(renderShiftRows());
		});

		// Sync festival row field changes to working array
		$modal.on('input', '.nw-festival-row input', function() {
			const idx = $(this).closest('.nw-festival-row').data('idx');
			if ($(this).hasClass('nw-f-name')) nw_festivals[idx].festival_name    = $(this).val();
			if ($(this).hasClass('nw-f-date')) nw_festivals[idx].date             = $(this).val();
			if ($(this).hasClass('nw-f-fwd'))  nw_festivals[idx].base_pay_forward = parseFloat($(this).val()) || 0;
			if ($(this).hasClass('nw-f-ret'))  nw_festivals[idx].base_pay_return  = parseFloat($(this).val()) || 0;
		});
		$modal.on('click', '.nw-remove-festival', function() {
			const idx = parseInt($(this).data('idx'), 10);
			nw_festivals.splice(idx, 1);
			$('#nw-festivals-list').html(renderFestivalRows());
		});
		$modal.on('click', '.nw-add-festival-btn', function() {
			nw_festivals.push({ festival_name: '', date: '', base_pay_forward: 0, base_pay_return: 0, is_active: 1 });
			$('#nw-festivals-list').html(renderFestivalRows());
		});

		// Sync deduction rule row field changes
		$modal.on('input', '.nw-rule-row input', function() {
			const idx = $(this).closest('.nw-rule-row').data('idx');
			if ($(this).hasClass('nw-r-leaves')) nw_rules[idx].leaves_count = parseFloat($(this).val()) || 0;
			if ($(this).hasClass('nw-r-pct'))    nw_rules[idx].deduction_percentage = parseFloat($(this).val()) || 0;
		});
		$modal.on('click', '.nw-remove-rule', function() {
			const idx = parseInt($(this).data('idx'), 10);
			nw_rules.splice(idx, 1);
			$('#nw-rules-list').html(renderRuleRows());
		});
		$modal.on('click', '.nw-add-rule-btn', function() {
			nw_rules.push({ leaves_count: 0, deduction_percentage: 0 });
			$('#nw-rules-list').html(renderRuleRows());
		});

		// Pay field toggle: update flag, border, background and inactive note
		$modal.on('change', '.nw-pay-field-toggle', function() {
			const flag = $(this).data('flag');
			nw_pay_flags[flag] = $(this).prop('checked') ? 1 : 0;
			const on = !!nw_pay_flags[flag];
			const $col = $(this).closest('.col-md-4');
			if (!on) {
				if (!$col.find('.nw-pay-inactive-note').length) {
					$col.append('<small class="text-danger nw-pay-inactive-note d-block mt-1">Inactive next week</small>');
				}
			} else {
				$col.find('.nw-pay-inactive-note').remove();
			}
		});

		// Section toggle: update flag + badge + dim card body
		$modal.on('change', '.nw-section-toggle', function() {
			const section = $(this).data('section');
			nw_flags[section] = $(this).prop('checked') ? 1 : 0;
			const on = !!nw_flags[section];
			$modal.find(`.nw-flag-badge-${section}`)
				.text(on ? 'Active' : 'Inactive')
				.toggleClass('badge-success', on)
				.toggleClass('badge-secondary', !on);
			$(`#nw-card-${section}`).find('.card-body').css('opacity', on ? 1 : 0.4);
		});

		// Save button
		$modal.on('click', '.nw-save-btn', async function() {
			const $btn = $(this).prop('disabled', true).text('Saving...');
			try {
				const payload = {
					pay: {
						fixed_weekly_pay: parseFloat($('#nw-fixed-pay').val()) || 0,
						base_pay_per_km:  parseFloat($('#nw-base-pay-fwd').val()) || 0,
						return_pay_per_km: parseFloat($('#nw-base-pay-ret').val()) || 0,
						distance_source: pay.distance_source || 'Google Maps API',
						fixed_pay_active:        nw_pay_flags.fixed_pay_active,
						base_pay_forward_active: nw_pay_flags.base_pay_forward_active,
						base_pay_return_active:  nw_pay_flags.base_pay_return_active,
					},
					milestones: nw_milestones,
					ontime: {
						bonus_per_delivery: parseFloat($('#nw-ontime-bonus').val()) || 5,
						time_limit_minutes: parseFloat($('#nw-ontime-time').val()) || 30,
						max_distance_km:    parseFloat($('#nw-ontime-dist').val()) || 10
					},
					festival_days: nw_festivals,
					shifts: nw_shifts,
					deduction_rules: nw_rules,
					cash_leakage_rule: $('#nw-cash-leakage').val(),
					section_flags: {
						milestones: nw_flags.milestones,
						ontime:     nw_flags.ontime,
						festival:   nw_flags.festival,
						shift:      nw_flags.shift,
						deduction:  nw_flags.deduction,
					}
				};

				const resp = await frappe.call({
					method: 'sindhiapp.rider.incentive_api.save_next_week_rate_card',
					args: { rate_card_data: JSON.stringify(payload) },
					freeze: true,
					freeze_message: `Saving Week ${nwn} · ${nyr} draft…`
				});

				if (resp.message) {
					const d = JSON.parse(resp.message);
					if (d.type === 'success') {
						$modal.modal('hide');
						frappe.show_alert({ message: d.message, indicator: 'green' }, 6);
						// Reload available weeks so Week N+1 appears in the dropdown
						await self.load_week_info();
						self.render();
						self.bind_events();
					} else {
						frappe.msgprint({ title: 'Error', indicator: 'red', message: d.message });
						$btn.prop('disabled', false).html('<i class="fa fa-save mr-1"></i> Save for Week ' + nwn + ' &middot; ' + nyr);
					}
				}
			} catch (err) {
				frappe.msgprint({ title: 'Error', indicator: 'red', message: 'Failed to save rate card: ' + (err.message || err) });
				$btn.prop('disabled', false).html('<i class="fa fa-save mr-1"></i> Save for Week ' + nwn + ' &middot; ' + nyr);
			}
		});

		// Clean up modal from DOM when hidden
		$modal.on('hidden.bs.modal', function() {
			$modal.remove();
		});

		// Apply initial card body opacity for sections that start as Inactive
		['milestones', 'ontime', 'shift', 'festival', 'deduction'].forEach(function(section) {
			if (!nw_flags[section]) {
				$(`#nw-card-${section}`).find('.card-body').css('opacity', 0.4);
			}
		});

		$modal.modal('show');
	}

	async loadRateCardActivityLogs() {
		const $container = this.wrapper.find('#rate-card-activity-logs');
		if (!$container.length) return;
		try {
			const res = await frappe.call({
				method: 'sindhiapp.rider.incentive_api.get_rate_card_activity_logs',
				freeze: false
			});
			if (res && res.message) {
				const data = JSON.parse(res.message);
				if (data.type === 'success' && data.data && data.data.activities && data.data.activities.length > 0) {
					const html = data.data.activities.map(a => {
						const iconColor = { blue: '#007bff', orange: '#fd7e14', green: '#28a745' }[a.color] || '#6c757d';
						return `<div class="activity-log-item" style="display:flex;align-items:flex-start;gap:8px;padding:6px 8px;border-bottom:1px solid #f0f0f0;">
							<span class="activity-icon" style="color:${iconColor};min-width:18px;text-align:center;margin-top:2px;"><i class="fa ${a.icon || 'fa-circle'}"></i></span>
							<span class="activity-content" style="display:flex;flex-direction:column;font-size:12px;flex:1;">
								<span class="activity-message" style="color:#333;">${frappe.utils.escape_html(a.user)} ${a.action} · ${a.time_ago}</span>
								${a.details ? `<span class="activity-details" style="color:#666;margin-top:2px;">${frappe.utils.escape_html(a.details)}</span>` : ''}
							</span>
						</div>`;
					}).join('');
					$container.html(html);
				} else {
					$container.html('<div style="padding:10px 8px;font-size:12px;color:#999;"><i class="fa fa-clock-o mr-1"></i>No activity recorded yet</div>');
				}
			}
		} catch (err) {
			console.error('Error loading rate card activity logs:', err);
			$container.html('<div style="padding:10px 8px;font-size:12px;color:#999;">Could not load activity</div>');
		}
	}
}
