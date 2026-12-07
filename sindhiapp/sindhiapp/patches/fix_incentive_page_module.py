"""
Fix incentive-management page module from 'Rider' to 'Sindhiapp'

This patch fixes the KeyError: 'rider' issue that occurs when trying to load
the incentive-management page because the page was registered with an invalid
module name 'Rider' instead of 'Sindhiapp'.

Run with: bench --site <sitename> execute sindhiapp.patches.fix_incentive_page_module.execute
"""
import frappe

def execute():
    """Fix the incentive-management page module to Sindhiapp"""
    try:
        # Check if the page exists
        if frappe.db.exists("Page", "incentive-management"):
            current_module = frappe.db.get_value("Page", "incentive-management", "module")
            print(f"Current module: {current_module}")
            
            if current_module != "Sindhiapp":
                frappe.db.sql("""
                    UPDATE `tabPage` 
                    SET module='Sindhiapp' 
                    WHERE name='incentive-management'
                """)
                frappe.db.commit()
                print("✅ Fixed: incentive-management page module changed to 'Sindhiapp'")
            else:
                print("✓ Page module is already correct ('Sindhiapp')")
        else:
            print("⚠ Page 'incentive-management' does not exist")
            
    except Exception as e:
        frappe.db.rollback()
        print(f"❌ Error: {str(e)}")
        raise
