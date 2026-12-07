# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class UserLocation(Document):
    """
    User Location Doctype for Real-time Location Tracking
    
    This doctype stores user location updates for real-time tracking
    similar to Uber/Zomato delivery tracking.
    
    Fields:
        user: The user being tracked (customer, driver, delivery person)
        latitude: GPS latitude coordinate
        longitude: GPS longitude coordinate
        speed: Speed in km/h (optional)
        heading: Direction of movement in degrees (optional)
        accuracy: GPS accuracy in meters (optional)
        tracking_type: Type of tracking - delivery, customer, driver
    """
    
    def validate(self):
        """Validate coordinates are within valid range"""
        if self.latitude:
            if not (-90 <= float(self.latitude) <= 90):
                from frappe import throw
                throw("Latitude must be between -90 and 90")
        
        if self.longitude:
            if not (-180 <= float(self.longitude) <= 180):
                from frappe import throw
                throw("Longitude must be between -180 and 180")
        
        if self.heading:
            if not (0 <= float(self.heading) <= 360):
                from frappe import throw
                throw("Heading must be between 0 and 360 degrees")
