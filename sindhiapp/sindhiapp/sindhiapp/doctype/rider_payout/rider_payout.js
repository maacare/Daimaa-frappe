// Copyright (c) 2026, Sindhiapp and contributors
// For license information, please see license.txt

frappe.ui.form.on('Rider Payout', {
	refresh: function(frm) {
		console.log('=== FORM REFRESH ===');
		console.log('Rider:', frm.doc.rider_id);
		console.log('Period:', frm.doc.period);
		console.log('Month:', frm.doc.month);
		console.log('Is new:', frm.is_new());
		
		// Add custom buttons
		if (!frm.is_new()) {
			frm.add_custom_button(__('View Deliveries'), function() {
				show_week_deliveries(frm);
			});
		}
		
		// Add button to auto-populate from current week
		if (frm.is_new()) {
			frm.add_custom_button(__('Auto-Fill from Current Week'), function() {
				auto_fill_current_week(frm);
			}, __('Actions'));
		}
		
		// Add indicator for week info
		if (frm.doc.week_number && frm.doc.period) {
			frm.page.set_indicator(__('Week {0}', [frm.doc.week_number]), 'blue');
		}
		
		// NO AUTO-FETCH on refresh - user must select Month and Period manually
	},
	
	rider_id: function(frm) {
		console.log('=== RIDER ID CHANGED ===');
		console.log('Rider ID:', frm.doc.rider_id);
		
		if (!frm.doc.rider_id) {
			console.log('Rider ID cleared');
			return;
		}
		
		// Just log, don't auto-fetch
		// User will manually select Month and Period, then data will auto-fetch
		console.log('Rider selected. Please select Month and Period manually.');
		
		// If all three are set (rider + month + period), then fetch
		if (frm.doc.rider_id && frm.doc.month && frm.doc.period) {
			console.log('All fields set, triggering auto-fetch...');
			trigger_smart_week_fetch(frm);
		}
	},
	
	period: function(frm) {
		// When period changes, auto-fetch earnings based on month and week
		console.log('=== PERIOD CHANGED ===');
		console.log('Period:', frm.doc.period);
		console.log('Month:', frm.doc.month);
		console.log('Rider:', frm.doc.rider_id);
		
		if (frm.doc.rider_id && frm.doc.period && frm.doc.month) {
			console.log('✅ All fields set! Triggering auto-fetch...');
			trigger_smart_week_fetch(frm);
		} else {
			console.warn('⚠️ Missing required fields:', {
				rider_id: frm.doc.rider_id ? '✓' : '✗',
				period: frm.doc.period ? '✓' : '✗',
				month: frm.doc.month ? '✓' : '✗'
			});
		}
	},
	
	month: function(frm) {
		// When month changes, also trigger fetch if period and rider are set
		console.log('=== MONTH CHANGED ===');
		console.log('Month:', frm.doc.month);
		console.log('Period:', frm.doc.period);
		console.log('Rider:', frm.doc.rider_id);
		
		if (frm.doc.rider_id && frm.doc.period && frm.doc.month) {
			console.log('✅ All fields set! Triggering auto-fetch...');
			trigger_smart_week_fetch(frm);
		}
	},
	
	week_number: function(frm) {
		console.log('Week number changed:', frm.doc.week_number);
		
		// When week number changes, update period
		if (frm.doc.week_number && frm.doc.week_start_date) {
			const year = new Date(frm.doc.week_start_date).getFullYear();
			frm.set_value('period', `Week ${frm.doc.week_number} - ${year}`);
		}
		
		// Also trigger fetch if rider and period are set
		if (frm.doc.rider_id && frm.doc.period) {
			console.log('Triggering earnings fetch from week_number change');
			fetch_rider_week_earnings(frm);
		}
	}
});


function trigger_smart_week_fetch(frm) {
	/**
	 * Smart function that extracts week number from Period field
	 * and fetches earnings data automatically
	 */
	console.log('=== TRIGGER SMART WEEK FETCH ===');
	console.log('Available fields:', Object.keys(frm.doc));
	
	if (!frm.doc.period) {
		console.error('Missing period field');
		return;
	}
	
	// Extract week number from period (e.g., "Week 4" -> 4)
	const week_match = frm.doc.period.match(/Week\s+(\d+)/i);
	if (!week_match) {
		console.error('Could not extract week number from period:', frm.doc.period);
		frappe.msgprint({
			title: __('Invalid Period Format'),
			message: __('Period should be in format "Week X" (e.g., "Week 4")'),
			indicator: 'orange'
		});
		return;
	}
	
	const week_of_month = parseInt(week_match[1]);
	console.log('Extracted week_of_month:', week_of_month);
	
	// Try to get month/year from various sources
	let month, year;
	
	// Option 1: From 'month' field if it exists
	if (frm.doc.month) {
		console.log('Using month field:', frm.doc.month);
		const month_parts = frm.doc.month.split(' ');
		month = month_parts[0];
		year = month_parts[1] || new Date().getFullYear().toString();
	}
	// Option 2: From week_start_date if available
	else if (frm.doc.week_start_date) {
		console.log('Using week_start_date:', frm.doc.week_start_date);
		const date = new Date(frm.doc.week_start_date);
		month = date.toLocaleString('default', { month: 'short' });
		year = date.getFullYear().toString();
	}
	// Option 3: Use current date
	else {
		console.log('Using current date');
		const now = new Date();
		month = now.toLocaleString('default', { month: 'short' });
		year = now.getFullYear().toString();
	}
	
	console.log('Parsed month:', month, 'year:', year);
	console.log('Calling API with:', {
		rider_id: frm.doc.rider_id,
		week_of_month: week_of_month,
		month: month,
		year: year
	});
	
	// Call the smart API
	frappe.call({
		method: 'sindhiapp.sindhiapp.doctype.rider_payout.rider_payout.get_rider_earnings_by_month_week',
		args: {
			rider_id: frm.doc.rider_id,
			week_of_month: week_of_month,
			month: month,
			year: year
		},
		freeze: true,
		freeze_message: __('Calculating week and fetching earnings...'),
		callback: function(r) {
			console.log('=== API RESPONSE ===', r);
			
			if (r.message && r.message.success) {
				const data = r.message.data;
				console.log('Success! Data received:', data);
				
				// Update week info with calculated values
				if (data.week_info) {
					console.log('Setting week info:', data.week_info);
					frm.set_value('week_number', data.week_info.actual_week_number);
					frm.set_value('week_start_date', data.week_info.week_start_date);
					frm.set_value('week_end_date', data.week_info.week_end_date);
					// Don't overwrite period as it might trigger another fetch
					// frm.set_value('period', data.week_info.period);
				}
				
				// Auto-fill earnings fields
				console.log('Setting earnings fields...');
				frm.set_value('distance_earning', data.distance_earning);
				frm.set_value('ontime_bonus', data.ontime_bonus);
				frm.set_value('shift_bonus', data.shift_bonus);
				frm.set_value('rating_bonus', data.rating_bonus);
				frm.set_value('weekly_incentive', data.weekly_incentive);
				frm.set_value('referral_incentive', data.referral_incentive);
				
				// Also set delivery stats
				frm.set_value('total_orders', data.total_deliveries);
				frm.set_value('distance_km', data.total_distance_km);
				frm.set_value('total_distance_km', data.total_distance_km);
				frm.set_value('fixed_amount', data.fixed_amount);
				
				console.log('All fields set successfully!');
				
				frappe.show_alert({
					message: __('✓ Loaded Week {0}: {1} deliveries, {2} km, ₹{3}', 
						[data.week_info.actual_week_number, data.total_deliveries, 
						 data.total_distance_km.toFixed(2), data.distance_earning.toFixed(2)]),
					indicator: 'green'
				}, 5);
			} else {
				console.error('API returned success=false:', r.message);
				frappe.msgprint({
					title: __('Error'),
					message: r.message?.message || __('Failed to fetch earnings data'),
					indicator: 'red'
				});
			}
		},
		error: function(err) {
			console.error('=== API ERROR ===', err);
			frappe.msgprint({
				title: __('API Call Failed'),
				message: __('Could not connect to server. Check console for details.'),
				indicator: 'red'
			});
		}
	});
}


function auto_fill_current_week(frm) {
	if (!frm.doc.rider_id) {
		frappe.msgprint({
			title: __('Rider Required'),
			message: __('Please select a rider first'),
			indicator: 'red'
		});
		return;
	}
	
	frappe.call({
		method: 'sindhiapp.sindhiapp.utils.payout_week_calculator.get_current_payout_week',
		callback: function(r) {
			if (r.message) {
				const week_info = r.message;
				
				// Ask user to confirm
				frappe.confirm(
					__('Auto-fill payout data for {0} ({1} to {2})?', [
						week_info.period,
						frappe.datetime.str_to_user(week_info.week_start_date),
						frappe.datetime.str_to_user(week_info.week_end_date)
					]),
					function() {
						// Confirmed - fetch and populate data
						frappe.call({
							method: 'sindhiapp.sindhiapp.doctype.rider_payout.rider_payout.auto_populate_payout_from_week',
							args: {
								rider_id: frm.doc.rider_id,
								week_number: week_info.week_number,
								year: week_info.year
							},
							freeze: true,
							freeze_message: __('Fetching week data...'),
							callback: function(res) {
								if (res.message && res.message.success) {
									const data = res.message.payout_data;
									
									// Set all fields
									frm.set_value('week_number', data.week_number);
									frm.set_value('period', data.period);
									frm.set_value('week_start_date', data.week_start_date);
									frm.set_value('week_end_date', data.week_end_date);
									frm.set_value('total_orders', data.total_orders);
									frm.set_value('total_distance_km', data.total_distance_km);
									frm.set_value('distance_km', data.distance_km);
									frm.set_value('distance_earning', data.distance_earning);
									frm.set_value('fixed_amount', data.fixed_amount);
									frm.set_value('rate_per_km', data.rate_per_km);
									frm.set_value('base_pay', data.base_pay);
									frm.set_value('ontime_deliveries', data.ontime_deliveries);
									
									frappe.show_alert({
										message: __('Payout data auto-filled for {0} deliveries', [data.total_orders]),
										indicator: 'green'
									}, 5);
								} else {
									frappe.msgprint({
										title: __('Error'),
										message: res.message?.message || __('Failed to fetch week data'),
										indicator: 'red'
									});
								}
							}
						});
					}
				);
			}
		}
	});
}


function fetch_rider_week_earnings(frm) {
	/**
	 * Fetch rider's week-wise earnings from Rider Earnings table
	 * Auto-populates: distance_earning, ontime_bonus, shift_bonus, rating_bonus, 
	 * weekly_incentive, referral_incentive
	 */
	if (!frm.doc.rider_id || !frm.doc.period) {
		console.log('Missing rider_id or period:', frm.doc.rider_id, frm.doc.period);
		return;
	}
	
	console.log('Fetching earnings for rider:', frm.doc.rider_id, 'Period:', frm.doc.period);
	
	// Get period and parse it
	const period = frm.doc.period;  // e.g., "Week 3" or "Week 3 - 2026"
	
	// Determine month/year
	let month_field = '';
	
	// Try to extract from period if it has year (e.g., "Week 3 - 2026")
	if (period.includes(' - ')) {
		const year_match = period.match(/(\d{4})/);
		if (year_match) {
			const year = year_match[1];
			// Use current month if not specified
			const current_date = new Date();
			const month_name = current_date.toLocaleString('default', { month: 'short' });
			month_field = `${month_name} ${year}`;
		}
	}
	
	// If week_start_date is set, use that to determine month
	if (frm.doc.week_start_date) {
		const date = new Date(frm.doc.week_start_date);
		const month_name = date.toLocaleString('default', { month: 'short' });
		const year = date.getFullYear();
		month_field = `${month_name} ${year}`;
	}
	
	// Fallback: use current date
	if (!month_field) {
		const current_date = new Date();
		const month_name = current_date.toLocaleString('default', { month: 'short' });
		const year = current_date.getFullYear();
		month_field = `${month_name} ${year}`;
	}
	
	console.log('Calling API with:', {
		rider_id: frm.doc.rider_id,
		period: period,
		month: month_field
	});
	
	frappe.call({
		method: 'sindhiapp.sindhiapp.doctype.rider_payout.rider_payout.get_rider_week_earnings',
		args: {
			rider_id: frm.doc.rider_id,
			period: period,
			month: month_field
		},
		freeze: true,
		freeze_message: __('Fetching earnings data...'),
		callback: function(r) {
			console.log('API Response:', r);
			
			if (r.message && r.message.success) {
				const data = r.message.data;
				console.log('Earnings data received:', data);
				
				// Auto-fill earnings fields
				frm.set_value('distance_earning', data.distance_earning);
				frm.set_value('ontime_bonus', data.ontime_bonus);
				frm.set_value('shift_bonus', data.shift_bonus);
				frm.set_value('rating_bonus', data.rating_bonus);
				frm.set_value('weekly_incentive', data.weekly_incentive);
				frm.set_value('referral_incentive', data.referral_incentive);
				
				// Also set delivery stats
				frm.set_value('total_orders', data.total_deliveries);
				frm.set_value('distance_km', data.total_distance_km);
				frm.set_value('total_distance_km', data.total_distance_km);
				frm.set_value('fixed_amount', data.fixed_amount);
				
				// Update week info if available
				if (data.week_info) {
					frm.set_value('week_start_date', data.week_info.week_start_date);
					frm.set_value('week_end_date', data.week_info.week_end_date);
					frm.set_value('week_number', data.week_info.week_number);
				}
				
				frappe.show_alert({
					message: __('Earnings data loaded for {0} deliveries', [data.total_deliveries]),
					indicator: 'green'
				}, 3);
			} else {
				console.error('Failed to fetch earnings:', r.message);
				frappe.msgprint({
					title: __('Error Fetching Earnings'),
					message: r.message?.message || __('Failed to fetch earnings data. Please check console for details.'),
					indicator: 'red'
				});
			}
		},
		error: function(err) {
			console.error('API call error:', err);
			frappe.msgprint({
				title: __('API Error'),
				message: __('Failed to call earnings API. Please check console for details.'),
				indicator: 'red'
			});
		}
	});
}


function show_week_deliveries(frm) {
	if (!frm.doc.rider_id || !frm.doc.week_number || !frm.doc.week_start_date) {
		frappe.msgprint({
			title: __('Missing Information'),
			message: __('Rider ID, Week Number, and Week Start Date are required'),
			indicator: 'red'
		});
		return;
	}
	
	const year = new Date(frm.doc.week_start_date).getFullYear();
	
	frappe.call({
		method: 'sindhiapp.sindhiapp.doctype.rider_payout.rider_payout.get_week_deliveries',
		args: {
			rider_id: frm.doc.rider_id,
			week_number: frm.doc.week_number,
			year: year
		},
		freeze: true,
		freeze_message: __('Loading deliveries...'),
		callback: function(r) {
			if (r.message && r.message.success) {
				const data = r.message;
				
				// Build HTML table
				let html = `
					<div style="margin-bottom: 15px;">
						<h4>${data.week_info.period}</h4>
						<p class="text-muted">
							${frappe.datetime.str_to_user(data.week_info.week_start_date)} to 
							${frappe.datetime.str_to_user(data.week_info.week_end_date)}
						</p>
					</div>
					
					<table class="table table-bordered table-hover">
						<thead>
							<tr style="background-color: #f8f9fa;">
								<th>Delivery ID</th>
								<th>Order ID</th>
								<th>Pickup</th>
								<th>Delivery To</th>
								<th class="text-right">Distance (km)</th>
								<th>Date & Time</th>
								<th class="text-center">On-time</th>
								<th class="text-right">Km Earning</th>
							</tr>
						</thead>
						<tbody>
				`;
				
				if (data.deliveries.length === 0) {
					html += '<tr><td colspan="8" class="text-center text-muted">No deliveries found</td></tr>';
				} else {
					data.deliveries.forEach(function(d) {
						html += `
							<tr>
								<td><a href="/app/delivery-history/${d.delivery_id}">${d.delivery_id}</a></td>
								<td>${d.order_id || '-'}</td>
								<td>${d.pickup_location || '-'}</td>
								<td>${d.delivery_location || '-'}</td>
								<td class="text-right">${(d.distance_km || 0).toFixed(2)}</td>
								<td>${frappe.datetime.str_to_user(d.delivery_datetime)}</td>
								<td class="text-center">${d.is_ontime ? '<span class="text-success">✓</span>' : '<span class="text-danger">✗</span>'}</td>
								<td class="text-right">₹${(d.km_earning || 0).toFixed(2)}</td>
							</tr>
						`;
					});
				}
				
				html += `
						</tbody>
						<tfoot style="background-color: #f8f9fa; font-weight: bold;">
							<tr>
								<td colspan="4" class="text-right">Total:</td>
								<td class="text-right">${data.summary.total_distance_km.toFixed(2)} km</td>
								<td colspan="2" class="text-right">On-time: ${data.summary.ontime_deliveries}/${data.summary.total_deliveries}</td>
								<td class="text-right">₹${data.summary.total_km_earning.toFixed(2)}</td>
							</tr>
							<tr>
								<td colspan="7" class="text-right">Fixed Weekly Pay:</td>
								<td class="text-right">₹${data.summary.fixed_weekly_pay.toFixed(2)}</td>
							</tr>
							<tr>
								<td colspan="7" class="text-right">Total Base Pay:</td>
								<td class="text-right">₹${(data.summary.fixed_weekly_pay + data.summary.total_km_earning).toFixed(2)}</td>
							</tr>
						</tfoot>
					</table>
				`;
				
				// Show dialog
				frappe.msgprint({
					title: __('Week {0} Deliveries - {1}', [data.week_info.week_number, frm.doc.rider_name]),
					message: html,
					wide: true
				});
			} else {
				frappe.msgprint({
					title: __('Error'),
					message: __('Failed to load deliveries'),
					indicator: 'red'
				});
			}
		}
	});
}
