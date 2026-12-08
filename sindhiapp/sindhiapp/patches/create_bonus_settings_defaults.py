# -*- coding: utf-8 -*-
# Copyright (c) 2026, Akshat Sharma and contributors
# Patch to create default records for all bonus settings

from __future__ import unicode_literals
import frappe
import json

def execute():
    """Create default bonus settings records if they don't exist"""
    
    # Create default Rider Ontime Bonus Settings
    if frappe.db.exists("DocType", "Rider Ontime Bonus Settings"):
        if not frappe.db.exists("Rider Ontime Bonus Settings", {"is_active": 1}):
            try:
                doc = frappe.new_doc("Rider Ontime Bonus Settings")
                doc.bonus_per_delivery = 5
                doc.time_limit_minutes = 30
                doc.max_distance_km = 10
                doc.is_enabled = 1
                doc.is_active = 1
                doc.insert(ignore_permissions=True)
                frappe.db.commit()
                print("Created default Rider Ontime Bonus Settings")
            except Exception as e:
                print(f"Error creating Rider Ontime Bonus Settings: {str(e)}")
    
    # Create default Rider Rating Bonus Settings
    if frappe.db.exists("DocType", "Rider Rating Bonus Settings"):
        if not frappe.db.exists("Rider Rating Bonus Settings", {"is_active": 1}):
            try:
                doc = frappe.new_doc("Rider Rating Bonus Settings")
                doc.minimum_rating = 4
                doc.bonus_formula = "Overall Rating × Number of Reviews"
                doc.bonus_multiplier = 10
                doc.is_active = 1
                doc.insert(ignore_permissions=True)
                frappe.db.commit()
                print("Created default Rider Rating Bonus Settings")
            except Exception as e:
                print(f"Error creating Rider Rating Bonus Settings: {str(e)}")
    
    # Create default Rider Shift Bonuses
    if frappe.db.exists("DocType", "Rider Shift Bonus"):
        if frappe.db.count("Rider Shift Bonus") == 0:
            try:
                # Morning Shift
                morning = frappe.new_doc("Rider Shift Bonus")
                morning.shift_name = "Morning Shift"
                morning.start_time = "07:00:00"
                morning.end_time = "09:00:00"
                morning.bonus_per_hour = 50
                morning.is_active = 1
                morning.insert(ignore_permissions=True)
                
                # Night Shift
                night = frappe.new_doc("Rider Shift Bonus")
                night.shift_name = "Night Shift"
                night.start_time = "22:00:00"
                night.end_time = "02:00:00"
                night.bonus_per_hour = 50
                night.is_active = 1
                night.insert(ignore_permissions=True)
                
                frappe.db.commit()
                print("Created default Rider Shift Bonuses")
            except Exception as e:
                print(f"Error creating Rider Shift Bonuses: {str(e)}")
    
    # Create default Rider Referral Bonus Settings
    if frappe.db.exists("DocType", "Rider Referral Bonus Settings"):
        if not frappe.db.exists("Rider Referral Bonus Settings", {"is_active": 1}):
            try:
                doc = frappe.new_doc("Rider Referral Bonus Settings")
                doc.bonus_amount = 1000
                doc.condition = "After 2 months active"
                doc.min_active_days = 60
                doc.is_active = 1
                doc.insert(ignore_permissions=True)
                frappe.db.commit()
                print("Created default Rider Referral Bonus Settings")
            except Exception as e:
                print(f"Error creating Rider Referral Bonus Settings: {str(e)}")
    
    # Create default Rider Festival Bonus Settings
    if frappe.db.exists("DocType", "Rider Festival Bonus Settings"):
        if not frappe.db.exists("Rider Festival Bonus Settings", {"is_active": 1}):
            try:
                doc = frappe.new_doc("Rider Festival Bonus Settings")
                festivals = ["Diwali", "Holi", "Rainy Day", "New Year", "Christmas"]
                doc.selected_festivals = json.dumps(festivals)
                doc.festivals_list = json.dumps(festivals)
                doc.double_incentives = 1
                doc.is_active = 1
                doc.insert(ignore_permissions=True)
                frappe.db.commit()
                print("Created default Rider Festival Bonus Settings")
            except Exception as e:
                print(f"Error creating Rider Festival Bonus Settings: {str(e)}")
