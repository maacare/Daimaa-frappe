frappe.ui.form.on('User Location', {
    refresh: function(frm) {
        // Add a button to view location on map
        if (frm.doc.latitude && frm.doc.longitude) {
            frm.add_custom_button(__('View on Map'), function() {
                const lat = frm.doc.latitude;
                const lng = frm.doc.longitude;
                const url = `https://www.google.com/maps?q=${lat},${lng}`;
                window.open(url, '_blank');
            });
        }
    }
});
