// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on('Rider Earnings', {
	refresh: function(frm) {
		// Load delivery table filtered to this record's week_no
		if (!frm.is_new() && frm.doc.rider_id) {
			load_delivery_table(frm, null, null, frm.doc.week_no || null);
			populate_week_filter(frm);
		}
		
		// Add custom buttons
		if (!frm.is_new()) {
			// Refresh earnings button
			frm.add_custom_button(__('Refresh Earnings'), function() {
				frappe.call({
					method: 'sindhiapp.rider.rider_earnings_api.refresh_rider_earnings',
					args: {
						rider_id: frm.doc.rider_id
					},
					callback: function(r) {
						if (r.message) {
							frm.reload_doc();
							frappe.show_alert({
								message: __('Earnings refreshed successfully'),
								indicator: 'green'
							});
						}
					}
				});
			});
			
			// View Detailed Breakdown button
			frm.add_custom_button(__('View Detailed Breakdown'), function() {
				show_rider_earnings_detail(frm.doc.rider_id);
			});
			
			// Update deliveries button
			frm.add_custom_button(__('Update Deliveries'), function() {
				frappe.call({
					method: 'update_delivery_counts',
					doc: frm.doc,
					callback: function(r) {
						frm.reload_doc();
						frappe.show_alert({
							message: __('Delivery counts updated'),
							indicator: 'green'
						});
					}
				});
			});
		}
		
		// Make rider_id clickable to show details
		make_rider_id_clickable(frm);
		
		// Set field colors based on values
		set_field_indicators(frm);
	},
	
	rider_id: function(frm) {
		if (frm.doc.rider_id) {
			// Auto-fetch rider name
			frappe.db.get_value('Rider', frm.doc.rider_id, 'full_name', function(r) {
				if (r && r.full_name) {
					frm.set_value('name_field', r.full_name);
				}
			});
			
			// Auto-fetch and calculate earnings
			frm.trigger('fetch_and_calculate');
		}
	},
	
	fetch_and_calculate: function(frm) {
		if (frm.doc.rider_id) {
			// Fetch active pay settings
			frappe.db.get_value('Rider Pay Settings', 
				{'is_active': 1}, 
				['fixed_weekly_pay', 'base_pay_per_km'], 
				function(r) {
					if (r && r.fixed_weekly_pay) {
						frm.set_value('fixed_amount', r.fixed_weekly_pay);
						frappe.show_alert({
							message: __('Fixed amount fetched from pay settings'),
							indicator: 'blue'
						});
					}
				}
			);
		}
	},
	
	week_filter: function(frm) {
		// When week selection changes, reload all earnings fields + delivery table
		const selected_label = frm.doc.week_filter;
		const week_options = frm._week_options || [];
		const selected = (!selected_label || selected_label === __('All Weeks'))
			? null
			: week_options.find(w => w.label === selected_label);

		const week_start = selected ? selected.week_start_date : null;
		const week_end   = selected ? selected.week_end_date   : null;

		// 1. Reload the delivery table (bottom section)
		load_delivery_table(frm, week_start, week_end);

		// 2. Reload all earnings summary fields from the server
		refresh_earnings_fields_for_week(frm, week_start, week_end);
	},

	before_save: function(frm) {
		// Calculate totals before saving
		calculate_totals(frm);
	}
});

function populate_week_filter(frm) {
	frappe.call({
		method: 'sindhiapp.sindhiapp.doctype.rider_earnings.rider_earnings.get_available_weeks',
		args: { rider_id: frm.doc.rider_id },
		callback: function(r) {
			if (r.message && r.message.success) {
				const weeks = r.message.weeks || [];
				// Store for later lookup on change
				frm._week_options = weeks;

				// Build options list: blank + "All Weeks" + each week
				const options = [
					'',
					__('All Weeks')
				].concat(weeks.map(w => w.label));

				frm.set_df_property('week_filter', 'options', options.join('\n'));
				frm.refresh_field('week_filter');

				// Auto-select the week matching this record's week_no
				if (frm.doc.week_no) {
					const matchingWeek = weeks.find(w => w.week_number === frm.doc.week_no);
					if (matchingWeek && frm.doc.week_filter !== matchingWeek.label) {
						// Update display only — do NOT use set_value() as it marks form dirty
						frm.doc.week_filter = matchingWeek.label;
						frm.refresh_field('week_filter');
					}
				}
			function refresh_earnings_fields_for_week(frm, week_start, week_end) {
				// Show a subtle loading indicator on the earnings section
				frm.get_field('total_earnings').$wrapper.css('opacity', '0.5');

				frappe.call({
					method: 'sindhiapp.sindhiapp.doctype.rider_earnings.rider_earnings.get_rider_week_earnings_summary',
					args: {
						rider_id:   frm.doc.rider_id,
						week_start: week_start || null,
						week_end:   week_end   || null
					},
					callback: function(r) {
						frm.get_field('total_earnings').$wrapper.css('opacity', '1');
						if (!r.message || !r.message.success) {
							frappe.show_alert({ message: r.message?.message || __('Failed to load week summary'), indicator: 'orange' });
							return;
						}
						const d = r.message.data;
						// Update all earnings fields without triggering a save
						const field_map = {
							fixed_amount:         d.fixed_amount,
							incentives:           d.incentives,
							distance_earnings:    d.distance_earnings,
							ontime_bonus:         d.ontime_bonus,
							shift_bonus:          d.shift_bonus,
							rating_bonus:         d.rating_bonus,
							refer_earn:           d.refer_earn,
							deductions:           d.deductions,
							total_deliveries:     d.total_deliveries,
							today_deliveries:     d.today_deliveries,
							this_week_deliveries: d.this_week_deliveries,
							total_earnings:       d.total_earnings,
							net_payable:          d.net_payable
						};
						Object.entries(field_map).forEach(function([field, val]) {
							// Use set_value only if the field is not read_only (it will silently ignore otherwise)
							// For read_only fields, directly update the displayed value
							try {
								frm.set_value(field, val);
							} catch(e) {
								// Fallback: update display text for truly read-only rendered fields
								const $wrap = frm.fields_dict[field] && frm.fields_dict[field].$wrapper;
								if ($wrap) $wrap.find('.control-value, .like-disabled-input').text(
									frappe.format(val, { fieldtype: (typeof val === 'number' ? 'Float' : 'Data') })
								);
							}
						});
						frm.refresh_fields();
						set_field_indicators(frm);

						// Show week context label under the week filter
						const week_label = week_start
							? __('Showing data for: {0} – {1}', [week_start, week_end])
							: __('Showing all-time data');
						frappe.show_alert({ message: week_label, indicator: 'blue' });
					}
				});
			}

			}
		}
	});
}

function make_rider_id_clickable(frm) {
	// rider_id is read_only so Frappe renders it without $input — use $wrapper
	if (!frm.doc.rider_id) return;
	var $el = frm.fields_dict.rider_id.$wrapper.find('.control-value, .like-disabled-input');
	if (!$el.length) return;
	$el.css({
		'cursor': 'pointer',
		'color': '#2490ef',
		'text-decoration': 'underline'
	});
	$el.off('click.rider_id').on('click.rider_id', function(e) {
		e.preventDefault();
		show_rider_earnings_detail(frm.doc.rider_id);
	});
}

function show_rider_earnings_detail(rider_id) {
	// Show detailed earnings breakdown in a dialog
	frappe.call({
		method: 'sindhiapp.rider.rider_earnings_api.get_rider_earnings_detail',
		args: {
			rider_id: rider_id
		},
		callback: function(r) {
			if (r.message && r.message.type === 'success') {
				const data = r.message.data;
				show_earnings_dialog(data);
			} else {
				frappe.msgprint({
					title: __('Error'),
					message: r.message?.message || 'Failed to fetch rider earnings details',
					indicator: 'red'
				});
			}
		}
	});
}

function show_earnings_dialog(data) {
	// Create detailed dialog
	const d = new frappe.ui.Dialog({
		title: `${data.rider_info.full_name} (${data.rider_info.name}) - Earnings Breakdown`,
		size: 'large',
		fields: [
			{
				fieldtype: 'HTML',
				fieldname: 'earnings_detail'
			}
		]
	});
	
	// Build HTML content
	const html = `
		<div style="font-family: Arial, sans-serif;">
			<!-- Rider Info Section -->
			<div style="background: #f8f9fa; padding: 15px; border-radius: 5px; margin-bottom: 20px;">
				<h4 style="margin-top: 0; color: #2490ef;">Rider Information</h4>
				<table style="width: 100%; border-collapse: collapse;">
					<tr>
						<td style="padding: 5px; width: 30%;"><strong>Rider ID:</strong></td>
						<td style="padding: 5px;">${data.rider_info.name}</td>
						<td style="padding: 5px; width: 30%;"><strong>Status:</strong></td>
						<td style="padding: 5px;"><span style="color: green; font-weight: bold;">${data.rider_info.status}</span></td>
					</tr>
					<tr>
						<td style="padding: 5px;"><strong>Name:</strong></td>
						<td style="padding: 5px;">${data.rider_info.full_name}</td>
						<td style="padding: 5px;"><strong>City:</strong></td>
						<td style="padding: 5px;">${data.rider_info.city || 'N/A'}</td>
					</tr>
				</table>
			</div>
			
			<!-- Pay Settings Section -->
			<div style="background: #fff3cd; padding: 15px; border-radius: 5px; margin-bottom: 20px;">
				<h4 style="margin-top: 0; color: #856404;">Pay Settings (${data.pay_settings.settings_name})</h4>
				<table style="width: 100%; border-collapse: collapse;">
					<tr>
						<td style="padding: 5px; width: 50%;"><strong>Fixed Weekly Pay:</strong></td>
						<td style="padding: 5px; font-size: 16px; font-weight: bold; color: #28a745;">₹${data.pay_settings.fixed_weekly_pay.toFixed(2)}</td>
					</tr>
					<tr>
						<td style="padding: 5px;"><strong>Base Pay per KM:</strong></td>
						<td style="padding: 5px; font-size: 16px; font-weight: bold; color: #28a745;">₹${data.pay_settings.base_pay_per_km.toFixed(2)}</td>
					</tr>
				</table>
			</div>
			
			<!-- Delivery Statistics Section -->
			<div style="background: #d4edda; padding: 15px; border-radius: 5px; margin-bottom: 20px;">
				<h4 style="margin-top: 0; color: #155724;">Delivery Statistics</h4>
				<table style="width: 100%; border-collapse: collapse; text-align: center;">
					<thead>
						<tr style="background: #c3e6cb;">
							<th style="padding: 10px; border: 1px solid #b1dfbb;">Period</th>
							<th style="padding: 10px; border: 1px solid #b1dfbb;">Deliveries</th>
							<th style="padding: 10px; border: 1px solid #b1dfbb;">Distance (km)</th>
							<th style="padding: 10px; border: 1px solid #b1dfbb;">Earnings</th>
						</tr>
					</thead>
					<tbody>
						<tr>
							<td style="padding: 10px; border: 1px solid #b1dfbb;"><strong>Total</strong></td>
							<td style="padding: 10px; border: 1px solid #b1dfbb;">${data.deliveries.total.count}</td>
							<td style="padding: 10px; border: 1px solid #b1dfbb;">${data.deliveries.total.distance_km.toFixed(2)}</td>
							<td style="padding: 10px; border: 1px solid #b1dfbb; font-weight: bold; color: #28a745;">₹${data.deliveries.total.earnings.toFixed(2)}</td>
						</tr>
						<tr>
							<td style="padding: 10px; border: 1px solid #b1dfbb;"><strong>Today</strong></td>
							<td style="padding: 10px; border: 1px solid #b1dfbb;">${data.deliveries.today.count}</td>
							<td style="padding: 10px; border: 1px solid #b1dfbb;">${data.deliveries.today.distance_km.toFixed(2)}</td>
							<td style="padding: 10px; border: 1px solid #b1dfbb; font-weight: bold; color: #007bff;">₹${data.deliveries.today.earnings.toFixed(2)}</td>
						</tr>
						<tr>
							<td style="padding: 10px; border: 1px solid #b1dfbb;"><strong>This Week</strong></td>
							<td style="padding: 10px; border: 1px solid #b1dfbb;">${data.deliveries.this_week.count}</td>
							<td style="padding: 10px; border: 1px solid #b1dfbb;">${data.deliveries.this_week.distance_km.toFixed(2)}</td>
							<td style="padding: 10px; border: 1px solid #b1dfbb; font-weight: bold; color: #17a2b8;">₹${data.deliveries.this_week.earnings.toFixed(2)}</td>
						</tr>
					</tbody>
				</table>
			</div>
			
			<!-- Calculation Formula Section -->
			<div style="background: #d1ecf1; padding: 15px; border-radius: 5px; margin-bottom: 20px;">
				<h4 style="margin-top: 0; color: #0c5460;">Calculation Formula</h4>
				<div style="padding: 10px; background: white; border-radius: 3px; font-family: monospace;">
					<div style="margin-bottom: 10px;"><strong>Total:</strong> ${data.calculations.formula}</div>
					<div style="margin-bottom: 10px;"><strong>Today:</strong> ${data.calculations.today_formula}</div>
					<div><strong>This Week:</strong> ${data.calculations.week_formula}</div>
				</div>
			</div>
			
			<!-- Earnings Breakdown Section -->
			<div style="background: #cfe2ff; padding: 15px; border-radius: 5px; margin-bottom: 20px;">
				<h4 style="margin-top: 0; color: #084298;">Complete Earnings Breakdown</h4>
				<table style="width: 100%; border-collapse: collapse;">
					<tr>
						<td style="padding: 8px; border-bottom: 1px solid #b6d4fe;">Fixed Amount</td>
						<td style="padding: 8px; border-bottom: 1px solid #b6d4fe; text-align: right; font-weight: bold;">₹${data.earnings_breakdown.fixed_amount.toFixed(2)}</td>
					</tr>
					<tr>
						<td style="padding: 8px; border-bottom: 1px solid #b6d4fe;">Distance Earnings</td>
						<td style="padding: 8px; border-bottom: 1px solid #b6d4fe; text-align: right; font-weight: bold;">₹${data.earnings_breakdown.distance_earnings.toFixed(2)}</td>
					</tr>
					<tr>
						<td style="padding: 8px; border-bottom: 1px solid #b6d4fe;">Incentives</td>
						<td style="padding: 8px; border-bottom: 1px solid #b6d4fe; text-align: right; font-weight: bold;">₹${data.earnings_breakdown.incentives.toFixed(2)}</td>
					</tr>
					<tr>
						<td style="padding: 8px; border-bottom: 1px solid #b6d4fe;">On-time Bonus</td>
						<td style="padding: 8px; border-bottom: 1px solid #b6d4fe; text-align: right; font-weight: bold;">₹${data.earnings_breakdown.ontime_bonus.toFixed(2)}</td>
					</tr>
					<tr>
						<td style="padding: 8px; border-bottom: 1px solid #b6d4fe;">Shift Bonus</td>
						<td style="padding: 8px; border-bottom: 1px solid #b6d4fe; text-align: right; font-weight: bold;">₹${data.earnings_breakdown.shift_bonus.toFixed(2)}</td>
					</tr>
					<tr>
						<td style="padding: 8px; border-bottom: 1px solid #b6d4fe;">Rating Bonus</td>
						<td style="padding: 8px; border-bottom: 1px solid #b6d4fe; text-align: right; font-weight: bold;">₹${data.earnings_breakdown.rating_bonus.toFixed(2)}</td>
					</tr>
					<tr>
						<td style="padding: 8px; border-bottom: 1px solid #b6d4fe;">Refer & Earn</td>
						<td style="padding: 8px; border-bottom: 1px solid #b6d4fe; text-align: right; font-weight: bold;">₹${data.earnings_breakdown.refer_earn.toFixed(2)}</td>
					</tr>
					<tr style="background: #f8d7da;">
						<td style="padding: 8px; border-bottom: 1px solid #f5c2c7; color: #842029;">Deductions</td>
						<td style="padding: 8px; border-bottom: 1px solid #f5c2c7; text-align: right; font-weight: bold; color: #842029;">-₹${data.earnings_breakdown.deductions.toFixed(2)}</td>
					</tr>
					<tr style="background: #d1e7dd; font-size: 16px;">
						<td style="padding: 12px; font-weight: bold; color: #0f5132;">Total Earnings</td>
						<td style="padding: 12px; text-align: right; font-weight: bold; color: #0f5132;">₹${data.earnings_breakdown.total_earnings.toFixed(2)}</td>
					</tr>
					<tr style="background: #badbcc; font-size: 18px;">
						<td style="padding: 15px; font-weight: bold; color: #0a3622;">NET PAYABLE</td>
						<td style="padding: 15px; text-align: right; font-weight: bold; color: #0a3622;">₹${data.earnings_breakdown.net_payable.toFixed(2)}</td>
					</tr>
				</table>
			</div>
			
			<!-- Payout Info -->
			${data.payout_info.last_payout_date ? `
			<div style="background: #e2e3e5; padding: 15px; border-radius: 5px;">
				<h4 style="margin-top: 0; color: #41464b;">Last Payout</h4>
				<table style="width: 100%; border-collapse: collapse;">
					<tr>
						<td style="padding: 5px; width: 40%;"><strong>Date:</strong></td>
						<td style="padding: 5px;">${data.payout_info.last_payout_date}</td>
					</tr>
					<tr>
						<td style="padding: 5px;"><strong>Amount:</strong></td>
						<td style="padding: 5px; font-weight: bold; color: #28a745;">₹${data.payout_info.last_payout_amount.toFixed(2)}</td>
					</tr>
				</table>
			</div>
			` : ''}
		</div>
	`;
	
	d.fields_dict.earnings_detail.$wrapper.html(html);
	d.show();
}

function calculate_totals(frm) {
	// Calculate total earnings
	let total = 0;
	total += (frm.doc.fixed_amount || 0);
	total += (frm.doc.incentives || 0);
	total += (frm.doc.distance_earnings || 0);
	total += (frm.doc.ontime_bonus || 0);
	total += (frm.doc.shift_bonus || 0);
	total += (frm.doc.rating_bonus || 0);
	total += (frm.doc.refer_earn || 0);
	
	frm.set_value('total_earnings', total);
	
	// Calculate net payable
	let net = total - (frm.doc.deductions || 0);
	frm.set_value('net_payable', net);
}

function set_field_indicators(frm) {
	// Highlight positive earnings in green
	if (frm.doc.total_earnings > 0) {
		frm.get_field('total_earnings').$wrapper.find('.control-value').css('color', 'green');
	}
	
	// Highlight deductions in red
	if (frm.doc.deductions > 0) {
		frm.get_field('deductions').$wrapper.find('.control-value').css('color', 'red');
	}
	
	// Highlight net payable based on value
	if (frm.doc.net_payable > 0) {
		frm.get_field('net_payable').$wrapper.find('.control-value').css('color', 'green');
		frm.get_field('net_payable').$wrapper.find('.control-value').css('font-weight', 'bold');
	}
}

function load_delivery_table(frm, week_start, week_end, week_no) {
	// Fetch delivery details from tabDelivery_History
	const args = { rider_id: frm.doc.rider_id };
	if (week_start) args.week_start = week_start;
	if (week_end) args.week_end = week_end;
	// week_no filter: show only this payout week's deliveries (takes priority)
	if (week_no) args.week_no = week_no;

	frappe.call({
		method: 'sindhiapp.sindhiapp.doctype.rider_earnings.rider_earnings.get_rider_delivery_details',
		args: args,
		callback: function(r) {
			if (r.message && r.message.success) {
				const data = r.message.data;
				const deliveries = data.deliveries;
				const summary = data.summary;
				
				// Section flags from summary
				const _sf    = summary.section_flags || {};
				const _fwdOn = _sf.forward_active    !== 0;
				const _retOn = _sf.return_active     !== 0;
				const _otOn  = _sf.ontime_enabled    !== 0;
				const _shOn  = _sf.shift_enabled     !== 0;
				const _rtOn  = false; // Rating Bonus hidden until feature is ready
				const _msOn  = _sf.milestones_enabled !== 0;

				// Build tabbed interface HTML
				let html = `
					<div style="font-family: Arial, sans-serif;">
						<!-- Tab Navigation -->
						<ul class="nav nav-tabs" id="delivery-tabs" role="tablist" style="margin-bottom: 20px;">
							<li class="nav-item">
								<a class="nav-link active delivery-tab-link" data-tab="earning-km" href="javascript:void(0)">
									Earning KM
								</a>
							</li>
							${_msOn ? `<li class="nav-item">
								<a class="nav-link delivery-tab-link" data-tab="weekly-milestones" href="javascript:void(0)">
									Weekly Delivery Milestones
								</a>
							</li>` : ''}
							${_otOn ? `<li class="nav-item">
								<a class="nav-link delivery-tab-link" data-tab="ontime-bonus" href="javascript:void(0)">
									On Time Bonus
								</a>
							</li>` : ''}
							${_shOn ? `<li class="nav-item">
								<a class="nav-link delivery-tab-link" data-tab="shift-bonus" href="javascript:void(0)">
									Shift Bonus
								</a>
							</li>` : ''}
							${_rtOn ? `<li class="nav-item">
								<a class="nav-link delivery-tab-link" data-tab="rating-bonus" href="javascript:void(0)">
									Rating Bonus
								</a>
							</li>` : ''}
							<li class="nav-item ml-auto">
								<button class="btn btn-sm btn-secondary" style="margin-top: 5px;">
									<i class="fa fa-filter"></i> Filters
								</button>
							</li>
						</ul>
						
						<!-- Tab Content -->
						<div class="tab-content" id="delivery-tabs-content">
							<!-- Earning KM Tab -->
							<div class="tab-pane fade show active" id="earning-km" role="tabpanel">
								${render_earning_km_table(deliveries, summary)}
							</div>
							
							${_msOn ? `<div class="tab-pane fade" id="weekly-milestones" role="tabpanel">
								${render_weekly_milestones_table(summary, frm.doc.rider_id)}
							</div>` : ''}
							
							${_otOn ? `<div class="tab-pane fade" id="ontime-bonus" role="tabpanel">
								${render_ontime_bonus_table(deliveries, summary)}
							</div>` : ''}
							
							${_shOn ? `<div class="tab-pane fade" id="shift-bonus" role="tabpanel">
								${render_shift_bonus_table(deliveries, summary)}
							</div>` : ''}
							
							${_rtOn ? `<div class="tab-pane fade" id="rating-bonus" role="tabpanel">
								${render_rating_bonus_table(deliveries, summary)}
							</div>` : ''}
						</div>
					</div>
				`;
				
				// Update the HTML field
				frm.get_field('delivery_table_html').$wrapper.html(html);
				
				// Bind tab click events
				frm.get_field('delivery_table_html').$wrapper.find('.delivery-tab-link').on('click', function(e) {
					e.preventDefault();
					const tab_id = $(this).data('tab');
					
					// Remove active class from all tabs
					frm.get_field('delivery_table_html').$wrapper.find('.delivery-tab-link').removeClass('active');
					frm.get_field('delivery_table_html').$wrapper.find('.tab-pane').removeClass('show active');
					
					// Add active class to clicked tab
					$(this).addClass('active');
					frm.get_field('delivery_table_html').$wrapper.find('#' + tab_id).addClass('show active');
				});

				frm.get_field('delivery_table_html').$wrapper.find('.weekly-milestone-view').on('click', function(e) {
					e.preventDefault();
					const delivery_count = $(this).data('delivery-count');
					show_weekly_milestone_deliveries(frm.doc.rider_id, delivery_count);
				});
			} else {
				frm.get_field('delivery_table_html').$wrapper.html(`
					<div style="padding: 20px; text-align: center; color: #dc3545;">
						<p>Failed to load delivery details</p>
						<p style="font-size: 12px;">${r.message?.message || 'Unknown error'}</p>
					</div>
				`);
			}
		},
		error: function(err) {
			frm.get_field('delivery_table_html').$wrapper.html(`
				<div style="padding: 20px; text-align: center; color: #dc3545;">
					<p>Error loading delivery details</p>
					<p style="font-size: 12px;">${err.toString()}</p>
				</div>
			`);
		}
	});
}

function render_earning_km_table(deliveries, summary) {
	const _sf    = (summary && summary.section_flags) || {};
	const _fwdOn = _sf.forward_active !== 0;
	const _retOn = _sf.return_active  !== 0;
	let table_html = `
		<div class="table-responsive">
			<table class="table table-bordered table-striped table-hover" style="font-size: 13px;">
				<thead style="background-color: #e9ecef;">
					<tr>
						<th style="padding: 12px;">Delivery ID</th>
						<th style="padding: 12px;">Week No</th>
						<th style="padding: 12px;">Ride Type</th>
						<th style="padding: 12px;">KM Base Pay</th>
						<th style="padding: 12px;">Distance</th>
						<th style="padding: 12px;">Pay</th>
						<th style="padding: 12px;">Ride Date & Time</th>
					</tr>
				</thead>
				<tbody>
	`;
	
	let rendered_fwd_km = 0;
	let rendered_bwd_km = 0;
	let rendered_total_pay = 0;
	
	if (deliveries && deliveries.length > 0) {
		deliveries.forEach(function(delivery) {
			if (delivery.status === 'Delivered') {
				const fwd_km = parseFloat(delivery.forward_distance != null ? delivery.forward_distance : (delivery.actual_forward_distance || 0));
				const bwd_km = parseFloat(delivery.backward_distance != null ? delivery.backward_distance : (delivery.actual_backward_distance || 0));
				const fwd_rate = parseFloat(delivery.base_pay_per_km || summary.base_pay_per_km || 4);
				const bwd_rate = parseFloat(delivery.return_pay_per_km || summary.return_pay_per_km || 2);
				const fwd_pay = parseFloat(delivery.forward_earning != null ? delivery.forward_earning : fwd_km * fwd_rate);
				const bwd_pay = parseFloat(delivery.backward_earning != null ? delivery.backward_earning : bwd_km * bwd_rate);

				const week_cell = delivery.week_no != null
					? `<span style="font-weight:500;color:#2490ef;">Wk ${delivery.week_no}</span>`
					: '<span style="color:#adb5bd;">—</span>';
				const date_time = `${delivery.formatted_date || 'N/A'} : ${delivery.formatted_time || ''}`;

				// ── Forward row (only when forward pay is active) ─────────────────
				if (_fwdOn) {
					rendered_fwd_km    += fwd_km;
					rendered_total_pay += fwd_pay;
					const fwd_dist_label = `${fwd_km.toFixed(2)} km`;
					const fwd_pay_label  = `<span style="font-weight:bold;color:#28a745;">₹${fwd_pay.toFixed(2)}</span>`;
					table_html += `
						<tr>
							<td style="padding: 10px;">#${delivery.delivery_code || delivery.delivery_id}</td>
							<td style="padding: 10px;">${week_cell}</td>
							<td style="padding: 10px;"><span style="background:#e8f4fd;color:#1565c0;border-radius:4px;padding:2px 7px;font-size:11px;font-weight:600;">Forward</span></td>
							<td style="padding: 10px;">₹${fwd_rate.toFixed(2)}/KM</td>
							<td style="padding: 10px;">${fwd_dist_label}</td>
							<td style="padding: 10px;">${fwd_pay_label}</td>
							<td style="padding: 10px;">${date_time}</td>
						</tr>
					`;
				}

				// ── Backward row (only when return pay is active) ─────────────────
				if (_retOn) {
					rendered_bwd_km    += bwd_km;
					rendered_total_pay += bwd_pay;
					const bwd_pay_label = `<span style="font-weight:bold;color:#28a745;">₹${bwd_pay.toFixed(2)}</span>`;
					table_html += `
						<tr style="background:#fafff4;">
							<td style="padding: 6px 10px; color:#adb5bd; font-size:11px;">&nbsp;</td>
							<td style="padding: 6px 10px;">${week_cell}</td>
							<td style="padding: 6px 10px;"><span style="background:#fff3e0;color:#e65100;border-radius:4px;padding:2px 7px;font-size:11px;font-weight:600;">Backward</span></td>
							<td style="padding: 6px 10px;">₹${bwd_rate.toFixed(2)}/KM</td>
							<td style="padding: 6px 10px;">${bwd_km.toFixed(2)} km</td>
							<td style="padding: 6px 10px;">${bwd_pay_label}</td>
							<td style="padding: 6px 10px; color:#adb5bd; font-size:11px;">—</td>
						</tr>
					`;
				}
			}
		});
	} else {
		table_html += `
			<tr>
				<td colspan="7" style="padding: 30px; text-align: center; color: #6c757d;">
					No deliveries found
				</td>
			</tr>
		`;
	}
	
const _colClass = (_fwdOn && _retOn) ? 'col-md-4' : (_fwdOn || _retOn) ? 'col-md-6' : 'col-md-12';

	table_html += `
			</tbody>
		</table>
	</div>
	<div style="margin-top: 20px; padding: 15px; background: #f8f9fa; border-radius: 5px;">
		<div class="row">
			${_fwdOn ? `<div class="${_colClass}">
				<h5 style="margin: 0; color: #495057;">Actual Forward Distance</h5>
				<h3 style="margin: 5px 0; color: #2c3e50;">${rendered_fwd_km.toFixed(2)} KM</h3>
			</div>` : ''}
			${_retOn ? `<div class="${_colClass}">
				<h5 style="margin: 0; color: #e65100;">Actual Backward Distance</h5>
				<h3 style="margin: 5px 0; color: #e65100;">${rendered_bwd_km.toFixed(2)} KM</h3>
			</div>` : ''}
			<div class="${_colClass} text-right">
					<h5 style="margin: 0; color: #495057;">Total Earnings</h5>
					<h3 style="margin: 5px 0; color: #28a745;">₹${rendered_total_pay.toFixed(2)}</h3>
				</div>
			</div>
		</div>
	`;
	
	return table_html;
}

function render_ontime_bonus_table(deliveries, summary) {
	const ontime_settings = summary.ontime_bonus_settings || {};
	const bonus_per_delivery = ontime_settings.bonus_per_delivery || 5;
	const time_limit = ontime_settings.time_limit_minutes || 30;
	const max_distance = ontime_settings.max_distance_km || 10;
	
	let table_html = `
		<div class="alert alert-info" style="margin-bottom: 20px;">
			<strong>On-Time Bonus Criteria:</strong> 
			Delivery completed within <strong>${time_limit} minutes</strong> and 
			distance ≤ <strong>${max_distance} km</strong> earns <strong>₹${bonus_per_delivery}</strong>
		</div>
		<div class="table-responsive">
			<table class="table table-bordered table-striped table-hover" style="font-size: 13px;">
				<thead style="background-color: #e9ecef;">
					<tr>
						<th style="padding: 12px;">Delivery ID</th>
						<th style="padding: 12px;">Order ID</th>
						<th style="padding: 12px;">Week No</th>
						<th style="padding: 12px;">Actual Time (min)</th>
						<th style="padding: 12px;">Distance</th>
						<th style="padding: 12px;">On-time</th>
						<th style="padding: 12px;">On-time Earning</th>
					</tr>
				</thead>
				<tbody>
	`;
	
	if (deliveries && deliveries.length > 0) {
		deliveries.forEach(function(delivery) {
			if (delivery.status === 'Delivered') {
				// Dynamically qualify using actual_forward_time from DB
				const actual_time = parseFloat(delivery.actual_forward_time || 0);
				const eff_dist = parseFloat(delivery.effective_distance_km || delivery.actual_forward_distance || delivery.distance_km || 0);
				const is_ontime = delivery.is_ontime_qualified;
				const ontime_icon = is_ontime
					? '<span style="color: green; font-size: 18px;">✓</span>'
					: '<span style="color: #dc3545;">✗</span>';
				const ontime_earning = delivery.ontime_earning > 0 ? `₹${delivery.ontime_earning.toFixed(2)}` : '₹0.00';
				const earning_color = delivery.ontime_earning > 0 ? '#28a745' : '#6c757d';
				const time_display = actual_time > 0
					? `${actual_time} min`
					: '<span style="color:#adb5bd;">—</span>';
				const dist_display = eff_dist > 0 ? `${eff_dist.toFixed(2)} km` : '<span style="color:#adb5bd;">—</span>';
				
				table_html += `
					<tr>
						<td style="padding: 10px;">#${delivery.delivery_code || delivery.delivery_id}</td>
						<td style="padding: 10px;">${delivery.order_id || 'N/A'}</td>
						<td style="padding: 10px;">${delivery.week_no != null ? `<span style="font-weight:500;color:#2490ef;">Wk ${delivery.week_no}</span>` : '<span style="color:#adb5bd;">—</span>'}</td>
						<td style="padding: 10px;">${time_display}</td>
						<td style="padding: 10px;">${dist_display}</td>
						<td style="padding: 10px; text-align: center;">${ontime_icon}</td>
						<td style="padding: 10px; font-weight: bold; color: ${earning_color};">${ontime_earning}</td>
					</tr>
				`;
			}
		});
	} else {
		table_html += `
			<tr>
				<td colspan="7" style="padding: 30px; text-align: center; color: #6c757d;">
					No deliveries found
				</td>
			</tr>
		`;
	}
	
	table_html += `
				</tbody>
			</table>
		</div>
		<div style="margin-top: 20px; padding: 15px; background: #f8f9fa; border-radius: 5px;">
			<div class="row">
				<div class="col-md-6">
					<h5 style="margin: 0; color: #495057;">On-time Qualified Deliveries</h5>
					<h3 style="margin: 5px 0; color: #2c3e50;">${summary.ontime_qualified_count || 0}</h3>
				</div>
				<div class="col-md-6 text-right">
					<h5 style="margin: 0; color: #495057;">Total On-time Earnings</h5>
					<h3 style="margin: 5px 0; color: #28a745;">₹${(summary.total_ontime_earnings || 0).toFixed(2)}</h3>
				</div>
			</div>
		</div>
	`;
	
	return table_html;
}

function render_weekly_milestones_table(summary, rider_id) {
	const milestone_data = summary.weekly_milestones || {};
	const milestones = milestone_data.milestones || [];
	const achieved_count = milestone_data.achieved_count || 0;
	const total_milestone_earning = parseFloat(milestone_data.total_milestone_earning || 0);
	const week_info = milestone_data.week_info || {};
	const weekly_delivery_count = milestone_data.weekly_delivery_count || 0;

	// Build human-readable week label
	let week_label = '';
	if (week_info.week_label) {
		week_label = week_info.week_label;
	} else if (week_info.week_start_date && week_info.week_end_date) {
		week_label = `${week_info.week_start_date} – ${week_info.week_end_date}`;
	}
	if (week_info.week_number) {
		week_label = `Week ${week_info.week_number} (${week_label})`;
	}

	if (!milestones.length) {
		return `
			<div class="alert alert-secondary" style="margin: 20px 0; text-align: center;">
				<h5>Weekly Delivery Milestones</h5>
				<p class="text-muted">No weekly milestones are configured.</p>
			</div>
		`;
	}

	let rows = '';
	milestones.forEach(function(milestone) {
		const status = milestone.is_achieved
			? '<span style="font-weight: 500; color: #2e7d32;">Achieved</span>'
			: '<span style="color: #6c757d;">---</span>';
		rows += `
			<tr>
				<td style="padding: 14px 12px; color: #344054;">${escape_html(milestone.progress_label || `0/${milestone.delivery_count}`)}</td>
				<td style="padding: 14px 12px; color: #344054;">${status}</td>
				<td style="padding: 14px 12px; color: #344054;">${format_currency_value(milestone.incentive_amount)}</td>
				<td style="padding: 10px 12px; text-align: center;">
					<button class="btn btn-xs btn-default weekly-milestone-view" data-delivery-count="${milestone.delivery_count}" title="View Deliveries" aria-label="View Deliveries">
						<i class="fa fa-eye"></i>
					</button>
				</td>
			</tr>
		`;
	});

	return `
		<div class="weekly-milestone-panel" data-rider-id="${escape_html(rider_id || '')}">
			${week_label ? `
			<div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:12px; padding:10px 14px; background:#f0f4ff; border-radius:6px; border-left:4px solid #2490ef;">
				<div>
					<span style="font-size:13px; font-weight:600; color:#2490ef;">${escape_html(week_label)}</span>
				</div>
				<div style="text-align:right;">
					<span style="font-size:12px; color:#667085;">Deliveries this week</span><br>
					<span style="font-size:22px; font-weight:700; color:#344054;">${weekly_delivery_count}</span>
				</div>
			</div>` : ''}
			<div class="table-responsive">
				<table class="table" style="font-size: 13px; margin-bottom: 0; border-collapse: collapse;">
					<thead style="background-color: #e7e7e7;">
						<tr>
							<th style="padding: 14px 12px; color: #344054; font-weight: 600; border: 0;">Weekly Delivery<br>Mile Stone</th>
							<th style="padding: 14px 12px; color: #344054; font-weight: 600; border: 0;">Milestone<br>Achieve</th>
							<th style="padding: 14px 12px; color: #344054; font-weight: 600; border: 0;">Milestone<br>Earning</th>
							<th style="padding: 14px 12px; color: #344054; font-weight: 600; border: 0; text-align: center;">Action</th>
						</tr>
					</thead>
					<tbody>${rows}</tbody>
				</table>
			</div>
			<div style="border-top: 1px solid #222; padding-top: 8px; margin-top: 0;">
				<div class="row" style="align-items: center; margin: 0;">
					<div class="col-xs-8" style="padding-left: 0; font-size: 15px; color: #111;">Weekly Milestone Achive</div>
					<div class="col-xs-4 text-right" style="padding-right: 0; font-size: 26px; font-weight: 700; color: #111;">${achieved_count}</div>
				</div>
				<div class="row" style="align-items: center; margin: 4px 0 0;">
					<div class="col-xs-8" style="padding-left: 0; font-size: 15px; color: #111;">Total Earnings</div>
					<div class="col-xs-4 text-right" style="padding-right: 0; font-size: 26px; font-weight: 700; color: #111;">${format_currency_value(total_milestone_earning)}</div>
				</div>
			</div>
		</div>
	`;
}

function show_weekly_milestone_deliveries(rider_id, delivery_count) {
	// Resolve the active week filter from the form if available
	let week_start, week_end;
	// Try to find the currently active frm from Frappe's form stack
	try {
		const active_frm = cur_frm;
		if (active_frm && active_frm._week_options) {
			const selected_label = active_frm.doc.week_filter;
			if (selected_label && selected_label !== __('All Weeks')) {
				const match = (active_frm._week_options || []).find(w => w.label === selected_label);
				if (match) {
					week_start = match.week_start_date;
					week_end   = match.week_end_date;
				}
			}
		}
	} catch(e) {}

	frappe.call({
		method: 'sindhiapp.sindhiapp.doctype.rider_earnings.rider_earnings.get_rider_weekly_milestone_deliveries',
		args: {
			rider_id: rider_id,
			delivery_count: delivery_count,
			week_start: week_start || null,
			week_end:   week_end   || null
		},
		freeze: true,
		freeze_message: __('Loading milestone deliveries...'),
		callback: function(r) {
			if (r.message && r.message.success) {
				show_weekly_milestone_deliveries_dialog(r.message.data);
			} else {
				frappe.msgprint({
					title: __('Error'),
					message: r.message?.message || __('Failed to fetch milestone deliveries'),
					indicator: 'red'
				});
			}
		}
	});
}

function show_weekly_milestone_deliveries_dialog(data) {
	const deliveries = data.deliveries || [];
	const milestone_count = data.milestone_delivery_count || 0;
	const week_info = data.week_info || {};
	const dialog = new frappe.ui.Dialog({
		title: __('Weekly Delivery Milestones Achived'),
		size: 'extra-large',
		fields: [{ fieldtype: 'HTML', fieldname: 'milestone_deliveries_html' }]
	});

	let rows = '';
	if (deliveries.length) {
		deliveries.forEach(function(delivery) {
			rows += `
				<tr>
					<td style="padding: 12px; border-bottom: 1px solid #edf0f2;">${escape_html(delivery.delivery_code || delivery.delivery_id || '')}</td>
					<td style="padding: 12px; border-bottom: 1px solid #edf0f2;">${escape_html(delivery.order_id || '')}</td>
					<td style="padding: 12px; border-bottom: 1px solid #edf0f2;">${escape_html(delivery.customer_id || '')}</td>
					<td style="padding: 12px; border-bottom: 1px solid #edf0f2;">${escape_html(delivery.delivery_display || '')}</td>
					<td style="padding: 12px; border-bottom: 1px solid #edf0f2;">${escape_html(delivery.formatted_ride_datetime || '')}</td>
					<td style="padding: 12px; border-bottom: 1px solid #edf0f2;">${escape_html(delivery.progress_label || '')}</td>
				</tr>
			`;
		});
	} else {
		rows = `
			<tr>
				<td colspan="6" style="padding: 28px; text-align: center; color: #6c757d;">No deliveries found for this milestone.</td>
			</tr>
		`;
	}

	// Build week label for dialog header
	let week_label = '';
	if (week_info.week_label) {
		week_label = week_info.week_label;
	} else if (week_info.week_start_date && week_info.week_end_date) {
		week_label = `${week_info.week_start_date} – ${week_info.week_end_date}`;
	}
	if (week_info.week_number && !week_label.startsWith('Week')) {
		week_label = `Week ${week_info.week_number} (${week_label})`;
	}

	const html = `
		<div style="font-family: Arial, sans-serif;">
		${week_label ? `
			<div style="padding:10px 14px; background:#f0f4ff; border-left:4px solid #2490ef; border-radius:6px; margin-bottom:14px; font-size:13px;">
				<span style="font-weight:600; color:#2490ef;">${escape_html(week_label)}</span>
				<span style="color:#667085; margin-left:16px;">Milestone: top <strong>${milestone_count}</strong> deliveries</span>
			</div>` : ''}
			<div class="table-responsive">
				<table class="table" style="font-size: 12px; margin-bottom: 0; border-collapse: collapse;">
					<thead style="background-color: #f5f6f7;">
						<tr>
							<th style="padding: 12px; color: #344054;">Delivery ID</th>
							<th style="padding: 12px; color: #344054;">Order ID</th>
							<th style="padding: 12px; color: #344054;">Customer</th>
							<th style="padding: 12px; color: #344054;">Delivery</th>
							<th style="padding: 12px; color: #344054;">Ride date & Time</th>
							<th style="padding: 12px; color: #344054;">Progress</th>
						</tr>
					</thead>
					<tbody>${rows}</tbody>
				</table>
			</div>
		</div>
	`;

	dialog.fields_dict.milestone_deliveries_html.$wrapper.html(html);
	dialog.show();
}

function format_currency_value(value) {
	const amount = parseFloat(value || 0);
	return frappe.format(amount, { fieldtype: 'Currency' });
}

function escape_html(value) {
	return $('<div>').text(value == null ? '' : value).html();
}

function render_shift_bonus_table(deliveries, summary) {
	const shift_details = summary.shift_bonus_details || {};
	const shifts = shift_details.shifts || [];
	const total_shift_earnings = parseFloat(shift_details.total_shift_earnings || 0);
	const shift_qualified_count = shift_details.shift_qualified_count || 0;

	if (!shifts.length) {
		return `
			<div class="alert alert-secondary" style="margin: 20px 0; text-align: center;">
				<h5>Shift Bonus Details</h5>
				<p class="text-muted">No active shift bonus schedules are configured.</p>
			</div>
		`;
	}

	// Build criteria bar
	let criteria_lines = shifts.map(function(sh) {
		return `<strong>${escape_html(sh.shift_name)}</strong> (${sh.start_time.slice(0,5)} – ${sh.end_time.slice(0,5)}): ₹${parseFloat(sh.bonus_per_hour || 0).toFixed(2)}/hr`;
	}).join(' &nbsp;|&nbsp; ');

	let table_html = `
		<div class="alert alert-info" style="margin-bottom: 20px;">
			<strong>Shift Bonus Criteria:</strong> ${criteria_lines}
		</div>
		<div class="table-responsive">
			<table class="table table-bordered table-striped table-hover" style="font-size: 13px;">
				<thead style="background-color: #e9ecef;">
					<tr>
						<th style="padding: 12px;">Delivery ID</th>
						<th style="padding: 12px;">Order ID</th>
						<th style="padding: 12px;">Week No</th>
						<th style="padding: 12px;">Date & Time</th>
						<th style="padding: 12px;">Shift</th>
						<th style="padding: 12px;">Forward Time (min)</th>
						<th style="padding: 12px;">Shift Earning</th>
					</tr>
				</thead>
				<tbody>
	`;

	if (deliveries && deliveries.length > 0) {
		deliveries.forEach(function(delivery) {
			if (delivery.status === 'Delivered') {
				const shift_name = delivery.shift_name
					? `<span style="font-weight:500; color:#2490ef;">${escape_html(delivery.shift_name)}</span>`
					: '<span style="color:#adb5bd;">—</span>';
				const earn = parseFloat(delivery.shift_earn || 0);
				const earn_label = earn > 0
					? `<span style="font-weight:bold; color:#28a745;">₹${earn.toFixed(2)}</span>`
					: '<span style="color:#6c757d;">₹0.00</span>';
				const fwd_time = parseFloat(delivery.actual_forward_time || 0);
				const time_display = fwd_time > 0
					? `${fwd_time} min`
					: '<span style="color:#adb5bd;">—</span>';
				const date_time = `${delivery.formatted_date || 'N/A'} ${delivery.formatted_time || ''}`;

				table_html += `
					<tr>
						<td style="padding: 10px;">#${escape_html(delivery.delivery_code || delivery.delivery_id)}</td>
						<td style="padding: 10px;">${escape_html(delivery.order_id || 'N/A')}</td>
						<td style="padding: 10px;">${delivery.week_no != null ? `<span style="font-weight:500;color:#2490ef;">Wk ${delivery.week_no}</span>` : '<span style="color:#adb5bd;">—</span>'}</td>
						<td style="padding: 10px;">${escape_html(date_time)}</td>
						<td style="padding: 10px;">${shift_name}</td>
						<td style="padding: 10px;">${time_display}</td>
						<td style="padding: 10px;">${earn_label}</td>
					</tr>
				`;
			}
		});
	} else {
		table_html += `
			<tr>
				<td colspan="7" style="padding: 30px; text-align: center; color: #6c757d;">
					No deliveries found
				</td>
			</tr>
		`;
	}

	table_html += `
				</tbody>
			</table>
		</div>
		<div style="margin-top: 20px; padding: 15px; background: #f8f9fa; border-radius: 5px;">
			<div class="row">
				<div class="col-md-6">
					<h5 style="margin: 0; color: #495057;">Shift Qualified Deliveries</h5>
					<h3 style="margin: 5px 0; color: #2c3e50;">${shift_qualified_count}</h3>
				</div>
				<div class="col-md-6 text-right">
					<h5 style="margin: 0; color: #495057;">Total Shift Earnings</h5>
					<h3 style="margin: 5px 0; color: #28a745;">₹${total_shift_earnings.toFixed(2)}</h3>
				</div>
			</div>
		</div>
	`;

	return table_html;
}

function render_rating_bonus_table(deliveries, summary) {
	return `
		<div class="alert alert-secondary" style="margin: 20px 0; text-align: center;">
			<h5>Rating Bonus Details</h5>
			<p>This section will display customer rating based bonuses</p>
			<p class="text-muted">Coming soon...</p>
		</div>
	`;
}

// ─── List View: Week Filter (FINAL FIXED VERSION) ─────────────────────────────
(function () {
	"use strict";

	var _data = null;          // cached API response
	var _fetching = false;     // API in-flight
	var _lv = null;            // current listview instance
	var _watcher = null;       // retry interval

	// ── Detect correct list page ─────────────────────────────────────────────
	function _isRiderEarningsPage() {
		var route = frappe.get_route ? frappe.get_route() : [];
		return route &&
			route[0] === "List" &&
			route[1] === "Rider Earnings";
	}

	// ── Get live ListView instance ──────────────────────────────────────────
	function _resolveLV(lv) {
		if (lv && lv.doctype === "Rider Earnings") {
			_lv = lv;
			return;
		}

		if (
			typeof cur_list !== "undefined" &&
			cur_list &&
			cur_list.doctype === "Rider Earnings"
		) {
			_lv = cur_list;
		}
	}

	// ── Get page-form DOM ───────────────────────────────────────────────────
	function _getPageForm() {
		if (_lv && _lv.page && _lv.page.wrapper) {
			var $pf = $(_lv.page.wrapper).find(".page-form");
			if ($pf.length) return $pf;
		}

		var $fallback = $(".page-head .page-form").first();
		if ($fallback.length) return $fallback;

		return $();
	}

	// ── Apply filter ────────────────────────────────────────────────────────
	function _applyFilter(weekNo) {
		if (!_lv || !_lv.filter_area) return;

		try {
			var existing = _lv.get_filters_for_args() || [];

			var others = existing.filter(function (f) {
				return f[1] !== "week_no";
			});

			_lv.filter_area.clear();

			if (weekNo !== "" && weekNo != null) {
				others.push([
					"Rider Earnings",
					"week_no",
					"=",
					parseInt(weekNo)
				]);
			}

			if (others.length) {
				_lv.filter_area.add(others);
			}

			_lv.refresh();
		} catch (e) {
			console.log("Week filter apply failed:", e);
		}
	}

	// ── Inject dropdown ─────────────────────────────────────────────────────
	function _inject() {
		if (!_isRiderEarningsPage()) return false;
		if (!_data) return false;

		// Already exists
		if ($(".custom-week-filter").length) return true;

		var $pf = _getPageForm();

		// page-form not ready yet
		if (!$pf.length) return false;

		var weeks = _data.weeks || [];

		var optionsHTML =
			'<option value="">— All Weeks —</option>';

		weeks.forEach(function (w, i) {
			optionsHTML +=
				'<option value="' + w.week_no + '"' +
				(i === 0 ? " selected" : "") +
				">" +
				w.label +
				"</option>";
		});

		var $wrap = $(
			'<div class="custom-week-filter" ' +
			'style="display:inline-flex;align-items:center;gap:8px;' +
			'margin-left:10px;margin-bottom:8px;">' +

			'<label style="font-size:12px;font-weight:600;' +
			'color:var(--text-muted);white-space:nowrap;">WEEK</label>' +

			'<select id="re_week_filter_select" ' +
			'style="height:28px;padding:0 8px;border:1px solid var(--border-color);' +
			'border-radius:4px;font-size:13px;min-width:300px;cursor:pointer;">' +
			optionsHTML +
			"</select></div>"
		);

		$pf.append($wrap).show().removeClass("hide");

		// dropdown change
		$wrap.find("#re_week_filter_select").on("change", function () {
			_applyFilter($(this).val());
		});

		// sync clear filters
		$(document).off("click.riderweek").on(
			"click.riderweek",
			".filter-tag .btn-remove, .clear-filters",
			function () {
				setTimeout(function () {
					$("#re_week_filter_select").val("");
				}, 300);
			}
		);

		// auto current week
		setTimeout(function () {
			if (_data.current_week_no != null) {
				$("#re_week_filter_select").val(_data.current_week_no);
				_applyFilter(_data.current_week_no);
			}
		}, 300);

		return true;
	}

	// ── Retry until page-form exists ────────────────────────────────────────
	function _startWatcher() {
		_stopWatcher();

		var tries = 0;

		_watcher = setInterval(function () {
			tries++;

			if (!_isRiderEarningsPage()) {
				_stopWatcher();
				return;
			}

			if (_inject()) {
				_stopWatcher();
				return;
			}

			if (tries > 30) {
				_stopWatcher();
			}
		}, 400);
	}

	function _stopWatcher() {
		if (_watcher) {
			clearInterval(_watcher);
			_watcher = null;
		}
	}

	// ── Fetch API ───────────────────────────────────────────────────────────
	function _loadData() {
		if (_data || _fetching) {
			_startWatcher();
			return;
		}

		_fetching = true;

		frappe.call({
			method:
				"sindhiapp.sindhiapp.doctype.rider_earnings.rider_earnings.get_payout_weeks_for_listview",
			args: { count: 20 },

			callback: function (r) {
				_fetching = false;

				if (!r.message || !r.message.success) return;

				_data = r.message;

				_startWatcher();
			},

			error: function () {
				_fetching = false;
			}
		});
	}

	// ── Main runner ─────────────────────────────────────────────────────────
	function _run(lv) {
		if (!_isRiderEarningsPage()) return;

		_resolveLV(lv);
		_loadData();
	}

	// ── Frappe hooks ────────────────────────────────────────────────────────
	frappe.listview_settings["Rider Earnings"] = {
		onload: function (lv) {
			_run(lv);
		},

		refresh: function (lv) {
			_run(lv);
		}
	};

	// ── Route changes ───────────────────────────────────────────────────────
	$(document).on("page-change", function () {
		setTimeout(function () {
			_run(null);
		}, 300);
	});

	// ── First browser refresh load ──────────────────────────────────────────
	setTimeout(function () {
		_run(null);
	}, 500);

})();