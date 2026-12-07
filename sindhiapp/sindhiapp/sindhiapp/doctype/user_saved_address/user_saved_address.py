# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class UserSavedAddress(Document):
    """
    User Saved Address Doctype
    
    This doctype stores saved addresses for users, similar to how
    e-commerce apps like Amazon, Flipkart, or Zomato save delivery addresses.
    
    Fields:
        user: The user who owns this address
        address_label: Label like Home, Office, Other
        formatted_address: Full formatted address from Google Maps
        house_building_flat_no: House/Building/Flat number (required)
        block_gali_tower: Block/Gali/Tower details
        landmark: Nearby landmark
        locality: Locality/Area name
        city: City name (required)
        state: State name
        postal_code: Postal/ZIP code
        country: Country name
        latitude: GPS latitude coordinate
        longitude: GPS longitude coordinate
        place_id: Google Place ID for reference
        is_default: Whether this is the default address
    """
    
    def validate(self):
        """Validate address data before saving"""
        # Validate coordinates if provided
        if self.latitude:
            if not (-90 <= float(self.latitude) <= 90):
                frappe.throw("Latitude must be between -90 and 90")
        
        if self.longitude:
            if not (-180 <= float(self.longitude) <= 180):
                frappe.throw("Longitude must be between -180 and 180")
        
        # Handle default address logic
        if self.is_default:
            self.clear_other_defaults()
    
    def clear_other_defaults(self):
        """
        Clear is_default flag from other addresses of the same user.
        Only one address should be default at a time.
        """
        if self.user:
            # Get all other addresses for this user that are marked as default
            other_defaults = frappe.get_all(
                "User Saved Address",
                filters={
                    "user": self.user,
                    "is_default": 1,
                    "name": ["!=", self.name or ""]
                },
                fields=["name"]
            )
            
            # Clear the default flag from other addresses
            for addr in other_defaults:
                frappe.db.set_value(
                    "User Saved Address",
                    addr.name,
                    "is_default",
                    0,
                    update_modified=False
                )
    
    def before_insert(self):
        """
        Before inserting a new address:
        - If this is the first address for the user, make it default
        """
        if not self.is_default:
            # Check if user has any existing addresses
            existing_count = frappe.db.count(
                "User Saved Address",
                {"user": self.user}
            )
            if existing_count == 0:
                self.is_default = 1
