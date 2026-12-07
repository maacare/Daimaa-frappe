let _rlt_instance = null;

frappe.pages["rider-live-tracking"].on_page_load = function (wrapper) {
	frappe.ui.make_app_page({
		parent: wrapper,
		title: "Rider Live Tracking",
		single_column: true,
	});

	new RiderLiveTracking(wrapper);
};

class RiderLiveTracking {
	constructor(wrapper) {
		this.wrapper = wrapper;
		this.map = null;
		this.markers = {};        // rider_id → rider (motorcycle) marker
		this.info_windows = {};   // rider_id → info window
		this.store_markers = {};  // rider_id → store/pickup pin marker
		this.dest_markers = {};   // rider_id → destination/drop pin marker
		this.routes = {};         // rider_id → DirectionsRenderer (polyline)
		this.route_cache = {};    // rider_id → "pickup|drop" string (avoid re-fetching same route)
		this.animation_frames = {}; // rider_id → requestAnimationFrame id (cancel on new update)
		this.rider_paths = {};      // rider_id → array of {lat, lng} points (forward trail)
		this.rider_path_lines = {}; // rider_id → google.maps.Polyline (yellow forward trail)
		this.bwd_paths = {};        // rider_id → array of {lat, lng} points (backward trail)
		this.bwd_path_lines = {};   // rider_id → google.maps.Polyline (orange backward trail)
		this.last_ride_status = {};  // rider_id → last known ride_status
		this.route_bounds = {};      // rider_id → google.maps.LatLngBounds (full route extent for auto-fit)
		this.bike_icon_bwd = null;   // precomputed horizontally-flipped motorcycle icon
		this.directions_service = null;
		this.google_maps_key = "";
		this.selected_rider = null;  // null = show all; rider_id = show only that rider

		_rlt_instance = this;
		this.init();
	}

	init() {
		this.render_layout();
		this.load_google_maps();
		this.subscribe_realtime();
	}

	render_layout() {
		$(this.wrapper).find(".page-content").html(`
			<div id="rlt-container" style="display:flex; gap:16px; height:calc(100vh - 120px);">

				<!-- Left: Map -->
				<div style="flex:1; border-radius:8px; overflow:hidden; box-shadow:0 1px 6px rgba(0,0,0,0.15);">
					<div id="rlt-map" style="width:100%; height:100%;"></div>
				</div>

				<!-- Right: Active riders panel -->
				<div id="rlt-panel" style="width:320px; background:#fff; border-radius:8px;
					box-shadow:0 1px 6px rgba(0,0,0,0.15); overflow-y:auto; padding:16px;">
					<h5 style="margin:0 0 12px 0; font-weight:600;">Active Riders</h5>				<button id="rlt-show-all-btn" onclick="rlt_show_all_riders()"
					style="display:none; width:100%; margin-bottom:12px; padding:6px 10px;
						border:1px solid #1A73E8; background:#e8f0fe; color:#1A73E8;
						border-radius:4px; cursor:pointer; font-size:12px;">
					← Show All Riders
				</button>					<div id="rlt-rider-list">
						<p style="color:#888; font-size:13px;">Waiting for location updates...</p>
					</div>
				</div>

			</div>
		`);
	}

	load_google_maps() {
		// Fetch API key from backend then load Maps script
		frappe.call({
			method: "sindhiapp.rider.rider_order_assignment.get_maps_api_key",
			callback: (r) => {
				const key = r.message || "";
				this.google_maps_key = key;
				if (!key) {
					frappe.msgprint("Google Maps API key not configured.");
					return;
				}
				const script = document.createElement("script");
				script.src = `https://maps.googleapis.com/maps/api/js?key=${key}&callback=rlt_maps_ready`;
				script.async = true;
				script.defer = true;
				document.head.appendChild(script);

				window.rlt_maps_ready = () => this.init_map();
			}
		});
	}

	init_map() {
		// Default center: India
		this.map = new google.maps.Map(document.getElementById("rlt-map"), {
			center: { lat: 28.4595, lng: 77.0266 },
			zoom: 13,
			mapTypeControl: false,
			streetViewControl: false,
		});
		// Init Directions service once map is ready
		this.directions_service = new google.maps.DirectionsService();
		// Pre-generate flipped motorcycle icon for backward ride
		this.init_bike_icons();
	}

	init_bike_icons() {
		const img = new Image();
		img.crossOrigin = "anonymous";
		img.onload = () => {
			try {
				const c = document.createElement("canvas");
				c.width = 40; c.height = 40;
				const ctx = c.getContext("2d");
				ctx.translate(40, 0);
				ctx.scale(-1, 1);
				ctx.drawImage(img, 0, 0, 40, 40);
				this.bike_icon_bwd = { url: c.toDataURL(), scaledSize: new google.maps.Size(40, 40) };
			} catch (_e) {
				// CORS blocked — backward ride will use same icon as forward
			}
		};
		img.src = "https://maps.google.com/mapfiles/ms/icons/motorcycling.png";
	}

	_bike_icon(ride_status) {
		if (ride_status === "backward_ride" && this.bike_icon_bwd) {
			return this.bike_icon_bwd;
		}
		return {
			url: "https://maps.google.com/mapfiles/ms/icons/motorcycling.png",
			scaledSize: new google.maps.Size(40, 40)
		};
	}

	subscribe_realtime() {
		// Join the rider_tracking room
		frappe.realtime.on("rider_location_update", (data) => {
			this.handle_location_update(data);
		});
	}

	handle_location_update(data) {
		if (!this.map) return;

		const { rider_id, order_id, lat, lng, ride_status, distance_from_last,
			pickup_address, drop_address,
			store_lat, store_lng, drop_lat, drop_lng,
			timestamp } = data;

		const position = { lat: parseFloat(lat), lng: parseFloat(lng) };
		const status_label = ride_status === "forward_ride" ? "🟢 To Customer" : "🔵 Returning";
		const dist_label = distance_from_last ? `${distance_from_last} from last point` : "";

		if (this.markers[rider_id]) {
			// Smoothly animate marker to new position
			this.animate_marker(rider_id, position);
			// Update icon if ride_status changed (e.g. Delivered → back_to_store)
			if (this.last_ride_status[rider_id] !== ride_status) {
				this.markers[rider_id].setIcon(this._bike_icon(ride_status));
			}
		} else {
			// Create new marker with correct icon for current ride_status
			const _mk_visible = !this.selected_rider || this.selected_rider === rider_id;
			this.markers[rider_id] = new google.maps.Marker({
				position,
				map: _mk_visible ? this.map : null,
				title: rider_id,
				icon: this._bike_icon(ride_status)
			});

			// Info window
			this.info_windows[rider_id] = new google.maps.InfoWindow();
			this.markers[rider_id].addListener("click", () => {
				this.info_windows[rider_id].open(this.map, this.markers[rider_id]);
			});
		}

		// ✅ Append to rider's actual path trail
		this.update_rider_trail(rider_id, position, ride_status);

		// Update info window content
		const content = `
			<div style="min-width:220px; font-size:13px; line-height:1.6;">
				<b style="font-size:14px;">${rider_id}</b><br>
				<span style="color:#555;">Order: ${order_id}</span><br>
				<span>${status_label}</span><br>
				${dist_label ? `<span style="color:#888;">${dist_label}</span><br>` : ""}
				<hr style="margin:6px 0;">
				<span style="color:#555;">📦 ${pickup_address || "—"}</span><br>
				<span style="color:#555;">📍 ${drop_address || "—"}</span><br>
				<span style="color:#aaa; font-size:11px;">${timestamp || ""}</span>
			</div>
		`;
		this.info_windows[rider_id].setContent(content);

		// Pan map to latest updated rider (only when no filter or this is the selected rider)
		if (!this.selected_rider || this.selected_rider === rider_id) {
			this.map.panTo(position);
		}

		// ✅ Route: forward = store→customer; backward = first-ping-position→store
		//   Both use Google Directions (same solid blue line) — drawn once, cached.
		if (ride_status === "backward_ride" && store_lat && store_lng) {
			// On transition into backward: clear the forward Directions route and cached bounds
			if (this.last_ride_status[rider_id] !== "backward_ride") {
				if (this.routes[rider_id]) { this.routes[rider_id].setMap(null); delete this.routes[rider_id]; }
				delete this.route_cache[rider_id];
				delete this.route_bounds[rider_id];
			}
			// Draw ONCE using the first lat/lng the app sends as origin, store as destination
			const bwd_route_key = `bwd|${rider_id}|${order_id}`;
			if (!this.route_cache[rider_id] || this.route_cache[rider_id] !== bwd_route_key) {
				this.route_cache[rider_id] = bwd_route_key;
				const bwd_origin      = { lat: parseFloat(lat),       lng: parseFloat(lng) };
				const bwd_destination = { lat: parseFloat(store_lat), lng: parseFloat(store_lng) };
				this.draw_route(rider_id, bwd_origin, bwd_destination, "", "");
			}
		} else if (ride_status === "forward_ride" && pickup_address && drop_address) {
			const route_key = `${pickup_address}|${drop_address}`;
			if (!this.route_cache[rider_id] || this.route_cache[rider_id] !== route_key) {
				this.route_cache[rider_id] = route_key;
				const origin = (store_lat && store_lng)
					? { lat: parseFloat(store_lat), lng: parseFloat(store_lng) }
					: pickup_address;
				const destination = (drop_lat && drop_lng)
					? { lat: parseFloat(drop_lat), lng: parseFloat(drop_lng) }
					: drop_address;
				this.draw_route(rider_id, origin, destination, pickup_address, drop_address);
			}
		}

		// Track ride_status for transition detection on next update
		this.last_ride_status[rider_id] = ride_status;

		// Update side panel card
		this.update_rider_card(rider_id, order_id, lat, lng, status_label, dist_label, timestamp);
	}

	update_rider_trail(rider_id, position, ride_status) {
		const _visible = !this.selected_rider || this.selected_rider === rider_id;

		if (ride_status === "backward_ride") {
			// --- Orange backward trail (separate polyline, yellow forward trail stays frozen) ---
			if (!this.bwd_paths[rider_id]) this.bwd_paths[rider_id] = [];
			this.bwd_paths[rider_id].push(position);

			if (!this.bwd_path_lines[rider_id]) {
				this.bwd_path_lines[rider_id] = new google.maps.Polyline({
					path: this.bwd_paths[rider_id],
					strokeColor: "#FF6D00",
					strokeWeight: 4,
					strokeOpacity: 0.9,
					map: _visible ? this.map : null,
					zIndex: 5
				});
			} else {
				this.bwd_path_lines[rider_id].setPath(this.bwd_paths[rider_id]);
			}
		} else {
			// --- Yellow forward trail ---
			if (!this.rider_paths[rider_id]) this.rider_paths[rider_id] = [];
			this.rider_paths[rider_id].push(position);

			if (!this.rider_path_lines[rider_id]) {
				this.rider_path_lines[rider_id] = new google.maps.Polyline({
					path: this.rider_paths[rider_id],
					strokeColor: "#FFC107",
					strokeWeight: 4,
					strokeOpacity: 0.9,
					map: _visible ? this.map : null,
					zIndex: 5
				});
			} else {
				this.rider_path_lines[rider_id].setPath(this.rider_paths[rider_id]);
			}
		}
	}

	animate_marker(rider_id, target_position) {
		const marker = this.markers[rider_id];
		if (!marker) return;

		// Cancel any ongoing animation for this rider
		if (this.animation_frames[rider_id]) {
			cancelAnimationFrame(this.animation_frames[rider_id]);
		}

		const start = marker.getPosition();
		const start_lat = start.lat();
		const start_lng = start.lng();
		const end_lat = target_position.lat;
		const end_lng = target_position.lng;

		// Duration matches API call interval (5s) so motion is continuous
		const duration = 4500;
		const start_time = performance.now();

		const step = (now) => {
			const elapsed = now - start_time;
			const t = Math.min(elapsed / duration, 1);

			// Ease-in-out for natural feel
			const ease = t < 0.5 ? 2 * t * t : -1 + (4 - 2 * t) * t;

			marker.setPosition({
				lat: start_lat + (end_lat - start_lat) * ease,
				lng: start_lng + (end_lng - start_lng) * ease
			});

			if (t < 1) {
				this.animation_frames[rider_id] = requestAnimationFrame(step);
			}
		};

		this.animation_frames[rider_id] = requestAnimationFrame(step);
	}

	draw_route(rider_id, origin, destination, pickup_address, drop_address) {
		if (!this.directions_service || !this.map) return;

		// Clear old route for this rider
		if (this.routes[rider_id]) {
			this.routes[rider_id].setMap(null);
		}
		// Clear old store/dest pins
		if (this.store_markers[rider_id]) {
			this.store_markers[rider_id].setMap(null);
		}
		if (this.dest_markers[rider_id]) {
			this.dest_markers[rider_id].setMap(null);
		}

		// Create route renderer (suppress default A/B markers — we draw our own)
		this.routes[rider_id] = new google.maps.DirectionsRenderer({
			suppressMarkers: true,
			polylineOptions: {
				strokeColor: "#1A73E8",
				strokeWeight: 5,
				strokeOpacity: 0.85
			}
		});
		const _route_visible = !this.selected_rider || this.selected_rider === rider_id;
		this.routes[rider_id].setMap(_route_visible ? this.map : null);

		// origin & destination are either {lat, lng} objects (exact) or address strings (fallback)
		this.directions_service.route(
			{
				origin: origin,
				destination: destination,
				travelMode: google.maps.TravelMode.DRIVING
			},
			(result, status) => {
				if (status !== "OK") return;

				this.routes[rider_id].setDirections(result);

				// Cache full route bounds and auto-fit if this rider is currently selected
				const _route_bounds = result.routes[0].bounds;
				this.route_bounds[rider_id] = _route_bounds;
				if (this.selected_rider === rider_id) {
					this.map.fitBounds(_route_bounds, { top: 60, right: 40, bottom: 40, left: 40 });
				}

				// Extract start (store) and end (customer) coords from route result
				const legs = result.routes[0].legs[0];
				const store_pos = legs.start_location;
				const dest_pos = legs.end_location;

				// Store / pickup marker — green pin
				const _pin_visible = !this.selected_rider || this.selected_rider === rider_id;
				this.store_markers[rider_id] = new google.maps.Marker({
					position: store_pos,
					map: _pin_visible ? this.map : null,
					title: `Store: ${pickup_address}`,
					icon: {
						url: "https://maps.google.com/mapfiles/ms/icons/green-dot.png",
						scaledSize: new google.maps.Size(36, 36)
					},
					zIndex: 10
				});

				// Destination / drop marker — red pin
				this.dest_markers[rider_id] = new google.maps.Marker({
					position: dest_pos,
					map: _pin_visible ? this.map : null,
					title: `Deliver To: ${drop_address}`,
					icon: {
						url: "https://maps.google.com/mapfiles/ms/icons/red-dot.png",
						scaledSize: new google.maps.Size(36, 36)
					},
					zIndex: 10
				});
			}
		);
	}

	show_only_rider(rider_id) {
		this.selected_rider = rider_id;

		// Show/hide every rider's map elements based on selection
		Object.keys(this.markers).forEach(rid => {
			const on = rid === rider_id ? this.map : null;
			if (this.markers[rid])          this.markers[rid].setMap(on);
			if (this.rider_path_lines[rid]) this.rider_path_lines[rid].setMap(on);
			if (this.bwd_path_lines[rid])   this.bwd_path_lines[rid].setMap(on);
			if (this.routes[rid])           this.routes[rid].setMap(on);
			if (this.store_markers[rid])    this.store_markers[rid].setMap(on);
			if (this.dest_markers[rid])     this.dest_markers[rid].setMap(on);
		});

		// Fit map to full route (pickup → drop polyline); fall back to rider position
		if (this.route_bounds[rider_id]) {
			this.map.fitBounds(this.route_bounds[rider_id], { top: 60, right: 40, bottom: 40, left: 40 });
		} else if (this.markers[rider_id]) {
			this.map.panTo(this.markers[rider_id].getPosition());
			this.map.setZoom(16);
		}
		if (this.markers[rider_id]) {
			this.info_windows[rider_id].open(this.map, this.markers[rider_id]);
		}

		// Show "Show All" button and refresh card highlights
		const btn = document.getElementById("rlt-show-all-btn");
		if (btn) btn.style.display = "block";
		this._refresh_card_styles();
	}

	show_all_riders() {
		this.selected_rider = null;

		// Restore all riders' map elements
		Object.keys(this.markers).forEach(rid => {
			if (this.markers[rid])          this.markers[rid].setMap(this.map);
			if (this.rider_path_lines[rid]) this.rider_path_lines[rid].setMap(this.map);
			if (this.bwd_path_lines[rid])   this.bwd_path_lines[rid].setMap(this.map);
			if (this.routes[rid])           this.routes[rid].setMap(this.map);
			if (this.store_markers[rid])    this.store_markers[rid].setMap(this.map);
			if (this.dest_markers[rid])     this.dest_markers[rid].setMap(this.map);
		});

		// Hide "Show All" button and refresh card highlights
		const btn = document.getElementById("rlt-show-all-btn");
		if (btn) btn.style.display = "none";
		this._refresh_card_styles();
	}

	_refresh_card_styles() {
		// Update card borders/backgrounds to reflect current selected_rider
		document.querySelectorAll("#rlt-rider-list [data-rider-id]").forEach(card => {
			const rid = card.getAttribute("data-rider-id");
			const sel = this.selected_rider === rid;
			card.style.border = sel ? "2px solid #1A73E8" : "1px solid #e0e0e0";
			card.style.background = sel ? "#e8f0fe" : "";
			const badge_id = `rlt-badge-${rid.replace(/[^a-z0-9]/gi, "_")}`;
			let badge = document.getElementById(badge_id);
			if (sel && !badge) {
				const title_div = card.querySelector("div");
				if (title_div) {
					badge = document.createElement("span");
					badge.id = badge_id;
					badge.style.cssText = "float:right;font-size:10px;color:#1A73E8;font-weight:600;";
					badge.textContent = "VIEWING";
					title_div.prepend(badge);
				}
			} else if (!sel && badge) {
				badge.remove();
			}
		});
	}

	update_rider_card(rider_id, order_id, lat, lng, status_label, dist_label, timestamp) {
		const card_id = `rlt-card-${rider_id.replace(/[^a-z0-9]/gi, "_")}`;
		const is_selected = this.selected_rider === rider_id;
		const border = is_selected ? "2px solid #1A73E8" : "1px solid #e0e0e0";
		const bg = is_selected ? "background:#e8f0fe;" : "";
		const badge = is_selected ? `<span style="float:right;font-size:10px;color:#1A73E8;font-weight:600;">VIEWING</span>` : "";
		const card_html = `
			<div id="${card_id}" data-rider-id="${rider_id}" style="border:${border}; border-radius:6px;
				padding:10px 12px; margin-bottom:10px; cursor:pointer; ${bg}"
				onclick="rlt_focus_rider('${rider_id}')">
				<div style="font-weight:600; font-size:13px;">${badge}${rider_id}</div>
				<div style="font-size:12px; color:#555;">Order: ${order_id}</div>
				<div style="font-size:12px;">${status_label}</div>
				${dist_label ? `<div style="font-size:11px; color:#888;">${dist_label}</div>` : ""}
				<div style="font-size:11px; color:#aaa;">${timestamp || ""}</div>
			</div>
		`;

		const existing = document.getElementById(card_id);
		if (existing) {
			existing.outerHTML = card_html;
		} else {
			const list = document.getElementById("rlt-rider-list");
			// Remove placeholder text
			list.querySelectorAll("p").forEach(p => p.remove());
			list.insertAdjacentHTML("beforeend", card_html);
		}
	}
}

// Global helpers so onclick works
window.rlt_focus_rider = function (rider_id) {
	if (!_rlt_instance) return;
	// Toggle: click the already-selected rider → deselect (show all)
	if (_rlt_instance.selected_rider === rider_id) {
		_rlt_instance.show_all_riders();
	} else {
		_rlt_instance.show_only_rider(rider_id);
	}
};

window.rlt_show_all_riders = function () {
	if (_rlt_instance) _rlt_instance.show_all_riders();
};
