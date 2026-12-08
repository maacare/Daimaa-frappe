# Copyright (c) 2026, Sindhiapp and contributors
# For license information, please see license.txt
#
# Child Customer Management APIs
#
# Endpoints:
#   GET  /api/method/sindhiapp.customer_api.resolve_customer_id?customer_id=
#   POST /api/method/sindhiapp.customer_api.add_child_customer
#   GET  /api/method/sindhiapp.customer_api.get_child_customers
#   POST /api/method/sindhiapp.customer_api.save_child_customer_address
#   GET  /api/method/sindhiapp.customer_api.get_child_customer_address?child_customer_id=
#   PUT  /api/method/sindhiapp.customer_api.update_child_customer_address
#   POST /api/method/sindhiapp.customer_api.delete_child_customer
#   POST /api/method/sindhiapp.customer_api.delete_child_customer

import frappe
from datetime import date


# ---------------------------------------------------------------------------
# API 0 — Resolve Customer ID (child → parent)
# ---------------------------------------------------------------------------

@frappe.whitelist()
def resolve_customer_id(customer_id):
    """
    Resolves any profile ID to the correct parent customer_id for use in
    all existing cart / order / payment APIs.

    GET /api/method/sindhiapp.customer_api.resolve_customer_id?customer_id=CHILD-2026-05-04-001

    - If customer_id starts with "CHILD-"  → looks up parent_customer_id from ChildCustomer table
    - If customer_id starts with "CUST-"   → returns it as-is
    - Otherwise treats it as a mobile number → looks up Customer table

    Returns:
        {
            "parent_customer_id": "CUST-04-05-26-001",
            "child_customer_id": "CHILD-2026-05-04-001",  # null if not a child profile
            "profile_type": "child" | "parent"
        }
    """
    if not customer_id or not str(customer_id).strip():
        frappe.throw("customer_id is required.", frappe.MandatoryError)

    customer_id = str(customer_id).strip()

    # --- Child profile ---
    if customer_id.upper().startswith("CHILD-"):
        if not frappe.db.exists("Child Customer", customer_id):
            frappe.throw(
                "Child customer '{}' does not exist.".format(customer_id),
                frappe.DoesNotExistError,
            )
        parent_id = frappe.db.get_value("Child Customer", customer_id, "parent_customer_id")
        return {
            "parent_customer_id": parent_id,
            "child_customer_id": customer_id,
            "profile_type": "child",
        }

    # --- Parent customer ID ---
    if customer_id.upper().startswith("CUST-"):
        if not frappe.db.exists("Customer", customer_id):
            frappe.throw(
                "Customer '{}' does not exist.".format(customer_id),
                frappe.DoesNotExistError,
            )
        return {
            "parent_customer_id": customer_id,
            "child_customer_id": None,
            "profile_type": "parent",
        }

    # --- Mobile number fallback ---
    parent_id = frappe.db.get_value("Customer", {"mobile_number": customer_id}, "name")
    if not parent_id:
        frappe.throw(
            "No customer found for '{}'.".format(customer_id),
            frappe.DoesNotExistError,
        )
    return {
        "parent_customer_id": parent_id,
        "child_customer_id": None,
        "profile_type": "parent",
    }


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _calculate_age(dob):
    """Return integer age from a date / date-string."""
    if not dob:
        return None
    if isinstance(dob, str):
        try:
            dob = date.fromisoformat(dob)
        except ValueError:
            return None
    today = date.today()
    return (
        today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    )


# ---------------------------------------------------------------------------
# API 1 — Add Child Customer
# ---------------------------------------------------------------------------

@frappe.whitelist()
def add_child_customer(
    parent_customer_id,
    first_name,
    last_name,
    relation,
    date_of_birth,
    phone_number="",
    gender="",
):
    """
    Add a new child customer linked to a parent customer.

    POST /api/method/sindhiapp.customer_api.add_child_customer

    Required fields: parent_customer_id, first_name, last_name, relation, date_of_birth
    Optional fields: phone_number, gender

    Returns:
        {"child_customer_id": "CHILD-2026-05-04-001"}
    """
    # --- Validate required fields ---
    missing = []
    for field, value in [
        ("parent_customer_id", parent_customer_id),
        ("first_name", first_name),
        ("last_name", last_name),
        ("relation", relation),
        ("date_of_birth", date_of_birth),
    ]:
        if not value or not str(value).strip():
            missing.append(field)

    if missing:
        frappe.throw(
            "Required fields missing: {}".format(", ".join(missing)),
            frappe.MandatoryError,
        )

    # --- Validate parent customer exists ---
    if not frappe.db.exists("Customer", parent_customer_id):
        frappe.throw(
            "Parent customer '{}' does not exist.".format(parent_customer_id),
            frappe.DoesNotExistError,
        )

    # --- Validate gender value if provided ---
    allowed_genders = {"", "Male", "Female", "Other"}
    if gender and gender not in allowed_genders:
        frappe.throw(
            "Invalid gender '{}'. Allowed values: Male, Female, Other.".format(gender)
        )

    # --- Create the record ---
    doc = frappe.new_doc("Child Customer")
    doc.parent_customer_id = parent_customer_id
    doc.first_name = first_name.strip()
    doc.last_name = last_name.strip()
    doc.phone_number = phone_number or ""
    doc.relation = relation.strip()
    doc.date_of_birth = date_of_birth
    doc.gender = gender or ""
    doc.insert(ignore_permissions=True)
    frappe.db.commit()

    return {
        "child_customer_id": doc.name,
        "parent_customer_id": doc.parent_customer_id,
        "first_name": doc.first_name,
        "last_name": doc.last_name,
        "phone_number": doc.phone_number,
        "relation": doc.relation,
        "date_of_birth": str(doc.date_of_birth) if doc.date_of_birth else "",
        "gender": doc.gender,
        "age": _calculate_age(doc.date_of_birth),
    }


# ---------------------------------------------------------------------------
# API 2 — Get All Child Customers
# ---------------------------------------------------------------------------

@frappe.whitelist()
def get_child_customers(parent_customer_id):
    """
    Fetch all child customers linked to a parent customer.

    GET /api/method/sindhiapp.customer_api.get_child_customers?parent_customer_id=CUST-xxx

    Returns a list of:
        child_customer_id, name (first+last), age, gender, relation
    """
    if not parent_customer_id or not str(parent_customer_id).strip():
        frappe.throw("parent_customer_id is required.", frappe.MandatoryError)

    children = frappe.get_all(
        "Child Customer",
        filters={"parent_customer_id": parent_customer_id},
        fields=[
            "name",
            "first_name",
            "last_name",
            "date_of_birth",
            "gender",
            "relation",
            "phone_number",
            "formatted_address",
            "house_building_flat_no",
            "block_gali_tower",
            "landmark",
            "city",
            "state",
            "locality",
            "postal_code",
            "lat",
            "lng",
            "mobile_no",
            "address_type",
            "is_default",
        ],
        order_by="creation asc",
    )

    result = []
    for child in children:
        result.append(
            {
                "child_customer_id": child.name,
                "name": "{} {}".format(child.first_name or "", child.last_name or "").strip(),
                "first_name": child.first_name or "",
                "last_name": child.last_name or "",
                "age": _calculate_age(child.date_of_birth),
                "date_of_birth": str(child.date_of_birth) if child.date_of_birth else "",
                "gender": child.gender or "",
                "relation": child.relation or "",
                "phone_number": child.phone_number or "",
                "formatted_address": child.formatted_address or "",
                "house_building_flat_no": child.house_building_flat_no or "",
                "block_gali_tower": child.block_gali_tower or "",
                "landmark": child.landmark or "",
                "city": child.city or "",
                "state": child.state or "",
                "locality": child.locality or "",
                "postal_code": child.postal_code or "",
                "lat": child.lat,
                "lng": child.lng,
                "mobile_no": child.mobile_no or "",
                "address_type": child.address_type or "",
                "is_default": child.is_default or 0,
            }
        )

    return result


# ---------------------------------------------------------------------------
# API 3 — Save Address for Child Customer
# ---------------------------------------------------------------------------

@frappe.whitelist()
def save_child_customer_address(
    child_customer_id,
    formatted_address="",
    house_building_flat_no="",
    block_gali_tower="",
    landmark="",
    city="",
    state="",
    locality="",
    postal_code="",
    lat=None,
    lng=None,
    mobile_no="",
    address_type="Billing",
    is_default=0,
):
    """
    Save a new address for a child customer.

    Mirrors the normal customer address flow exactly:
    - Creates an Address record in the same `tabAddress` table
    - Auto-names it as  CHILD-2026-05-04-001-Billing-1  (address_title + address_type + count)
    - Creates a Dynamic Link row linking the Address to the Child Customer doctype
    - Stores default_address on the ChildCustomer record if is_default=1
    - Also keeps the address fields on the ChildCustomer record in sync

    POST /api/method/sindhiapp.customer_api.save_child_customer_address

    Returns:
        {
            "status": "success",
            "address_id": "CHILD-2026-05-04-001-Billing-1",
            "child_customer_id": "CHILD-2026-05-04-001",
            ...all address fields...
        }
    """
    if not child_customer_id or not str(child_customer_id).strip():
        frappe.throw("child_customer_id is required.", frappe.MandatoryError)

    if not frappe.db.exists("Child Customer", child_customer_id):
        frappe.throw(
            "Child customer '{}' does not exist.".format(child_customer_id),
            frappe.DoesNotExistError,
        )

    doc = frappe.get_doc("Child Customer", child_customer_id)

    # --- Normalise inputs ---
    is_default_int = 1 if str(is_default) == "1" else 0

    valid_types = [
        "Shipping", "Billing", "Office", "Personal",
        "Plant", "Postal", "Shop", "Subsidiary",
        "Warehouse", "Current", "Permanent", "Other",
    ]
    if address_type not in valid_types:
        address_type = "Billing"

    # First address for this child → auto-set as default
    existing_count = frappe.db.sql(
        """
        SELECT COUNT(addr.name)
        FROM   `tabAddress` addr
        INNER JOIN `tabDynamic Link` dl ON dl.parent = addr.name
        WHERE  dl.link_doctype = 'Child Customer'
        AND    dl.link_name    = %s
        """,
        (child_customer_id,),
    )[0][0]
    if existing_count == 0:
        is_default_int = 1

    # --- Cast lat / lng ---
    lat_val = None
    lng_val = None
    try:
        lat_val = float(lat) if lat not in (None, "", "null") else None
    except (ValueError, TypeError):
        pass
    try:
        lng_val = float(lng) if lng not in (None, "", "null") else None
    except (ValueError, TypeError):
        pass

    # ---------------------------------------------------------------
    # 1. Create Address record (same as normal customer save flow)
    # ---------------------------------------------------------------
    addr_doc = frappe.new_doc("Address")
    addr_doc.address_title = child_customer_id          # → CHILD-2026-05-04-001-Billing-1
    addr_doc.address_type  = address_type
    addr_doc.address_line1 = (formatted_address or "").strip()
    addr_doc.address_line2 = (landmark or "").strip()
    addr_doc.flat_number   = str(house_building_flat_no or "").strip()
    addr_doc.lane_number   = (block_gali_tower or "").strip()
    addr_doc.city          = (city or "").strip()
    addr_doc.state         = (state or "").strip()
    addr_doc.country       = "India"
    addr_doc.pincode       = (postal_code or "").strip()

    if mobile_no:
        addr_doc.mobile_no = str(mobile_no).strip()
    if lat_val is not None:
        addr_doc.latitude  = lat_val
    if lng_val is not None:
        addr_doc.longitude = lng_val
    if is_default_int == 1:
        addr_doc.is_primary_address = 1

    addr_doc.insert(ignore_permissions=True)
    address_id = addr_doc.name          # e.g. "CHILD-2026-05-04-001-Billing-1"

    # ---------------------------------------------------------------
    # 2. Create Dynamic Link  (Address → Child Customer)
    # ---------------------------------------------------------------
    link_doc = frappe.new_doc("Dynamic Link")
    link_doc.link_doctype  = "Child Customer"
    link_doc.link_name     = child_customer_id
    link_doc.parent        = address_id
    link_doc.parenttype    = "Address"
    link_doc.parentfield   = "links"
    link_doc.link_title    = child_customer_id
    link_doc.insert(ignore_permissions=True)

    # ---------------------------------------------------------------
    # 3. Handle default address
    # ---------------------------------------------------------------
    if is_default_int == 1:
        # Reset is_primary_address on all other Address records for this child
        frappe.db.sql(
            """
            UPDATE `tabAddress` addr
            INNER JOIN `tabDynamic Link` dl ON dl.parent = addr.name
            SET    addr.is_primary_address = 0
            WHERE  dl.link_doctype = 'Child Customer'
            AND    dl.link_name    = %s
            AND    addr.name       != %s
            """,
            (child_customer_id, address_id),
        )
        # Store default_address on ChildCustomer record
        doc.default_address = address_id

    # ---------------------------------------------------------------
    # 4. Keep ChildCustomer address fields in sync (backward compat)
    # ---------------------------------------------------------------
    doc.formatted_address      = (formatted_address or "")
    doc.house_building_flat_no = (house_building_flat_no or "")
    doc.block_gali_tower       = (block_gali_tower or "")
    doc.landmark               = (landmark or "")
    doc.city                   = (city or "")
    doc.state                  = (state or "")
    doc.locality               = (locality or "")
    doc.postal_code            = (postal_code or "")
    doc.mobile_no              = (mobile_no or "")
    doc.address_type           = address_type
    doc.is_default             = is_default_int
    doc.lat                    = lat_val
    doc.lng                    = lng_val

    # Also reset is_default on sibling ChildCustomer rows if this is default
    if is_default_int == 1:
        frappe.db.sql(
            """
            UPDATE `tabChild Customer`
            SET    `is_default` = 0
            WHERE  `parent_customer_id` = %s
            AND    `name` != %s
            """,
            (doc.parent_customer_id, child_customer_id),
        )

    doc.save(ignore_permissions=True)
    frappe.db.commit()

    return {
        "status": "success",
        "address_id": address_id,
        "child_customer_id": child_customer_id,
        "parent_customer_id": doc.parent_customer_id,
        "address_type": addr_doc.address_type,
        "address_title": addr_doc.address_title,
        "address_line1": addr_doc.address_line1,
        "address_line2": addr_doc.address_line2,
        "flat_number": addr_doc.flat_number,
        "lane_number": addr_doc.lane_number,
        "city": addr_doc.city,
        "state": addr_doc.state,
        "country": addr_doc.country,
        "pincode": addr_doc.pincode,
        "mobile_no": addr_doc.mobile_no or "",
        "latitude": addr_doc.latitude,
        "longitude": addr_doc.longitude,
        "is_default": is_default_int,
        "created_at": str(addr_doc.creation),
    }


# ---------------------------------------------------------------------------
# API 4 — Get Address of a Single Child Customer
# ---------------------------------------------------------------------------

@frappe.whitelist()
def get_child_customer_address(child_customer_id):
    """
    Get all saved addresses for a child customer (from tabAddress),
    plus the default_address_id stored on the ChildCustomer record.

    GET /api/method/sindhiapp.customer_api.get_child_customer_address?child_customer_id=CHILD-xxx

    Returns:
        {
            "child_customer_id": ...,
            "default_address_id": "CHILD-2026-05-04-001-Billing-1",
            "addresses": [
                {
                    "address_id": "CHILD-2026-05-04-001-Billing-1",
                    "address_type": "Billing",
                    "address_line1": ...,
                    ...
                    "is_default": 1
                },
                ...
            ]
        }
    """
    if not child_customer_id or not str(child_customer_id).strip():
        frappe.throw("child_customer_id is required.", frappe.MandatoryError)

    if not frappe.db.exists("Child Customer", child_customer_id):
        frappe.throw(
            "Child customer '{}' does not exist.".format(child_customer_id),
            frappe.DoesNotExistError,
        )

    doc = frappe.get_doc("Child Customer", child_customer_id)

    # Fetch all Address records linked to this child customer via Dynamic Link
    address_rows = frappe.db.sql(
        """
        SELECT addr.name,
               addr.address_type,
               addr.address_line1,
               addr.address_line2,
               addr.flat_number,
               addr.lane_number,
               addr.city,
               addr.state,
               addr.country,
               addr.pincode,
               addr.mobile_no,
               addr.latitude,
               addr.longitude,
               addr.is_primary_address,
               addr.creation
        FROM   `tabAddress` addr
        INNER JOIN `tabDynamic Link` dl ON dl.parent = addr.name
        WHERE  dl.link_doctype = 'Child Customer'
        AND    dl.link_name    = %s
        ORDER BY addr.creation ASC
        """,
        (child_customer_id,),
        as_dict=True,
    )

    default_address_id = doc.default_address or ""

    addresses = []
    for row in address_rows:
        addresses.append({
            "address_id":     row.name,
            "address_type":   row.address_type or "",
            "address_line1":  row.address_line1 or "",
            "address_line2":  row.address_line2 or "",
            "flat_number":    row.flat_number or "",
            "lane_number":    row.lane_number or "",
            "city":           row.city or "",
            "state":          row.state or "",
            "country":        row.country or "India",
            "pincode":        row.pincode or "",
            "mobile_no":      row.mobile_no or "",
            "latitude":       row.latitude,
            "longitude":      row.longitude,
            "is_default":     1 if (row.name == default_address_id or row.is_primary_address) else 0,
            "created_at":     str(row.creation),
        })

    return {
        "child_customer_id":  doc.name,
        "parent_customer_id": doc.parent_customer_id,
        "name": "{} {}".format(doc.first_name or "", doc.last_name or "").strip(),
        "first_name":         doc.first_name or "",
        "last_name":          doc.last_name or "",
        "default_address_id": default_address_id,
        "addresses":          addresses,
    }


# ---------------------------------------------------------------------------
# API 5 — Update Address of a Child Customer
# ---------------------------------------------------------------------------

@frappe.whitelist()
def update_child_customer_address(
    child_customer_id,
    address_id=None,
    first_name=None,
    last_name=None,
    formatted_address=None,
    house_building_flat_no=None,
    block_gali_tower=None,
    landmark=None,
    city=None,
    state=None,
    locality=None,
    postal_code=None,
    lat=None,
    lng=None,
    mobile_no=None,
    address_type=None,
    is_default=None,
):
    """
    Edit / update profile and address fields for a child customer.

    POST /api/method/sindhiapp.customer_api.update_child_customer_address

    Required: child_customer_id
    Optional: address_id — if provided, updates that specific Address record in tabAddress
              (same table as normal customers). If omitted, updates ChildCustomer fields only.
    All other fields are optional — send only the ones you want to change.

    Returns the full updated record (profile + address + address_id).
    """
    if not child_customer_id or not str(child_customer_id).strip():
        frappe.throw("child_customer_id is required.", frappe.MandatoryError)

    if not frappe.db.exists("Child Customer", child_customer_id):
        frappe.throw(
            "Child customer '{}' does not exist.".format(child_customer_id),
            frappe.DoesNotExistError,
        )

    doc = frappe.get_doc("Child Customer", child_customer_id)

    # ---------------------------------------------------------------
    # 1. Update the Address record in tabAddress (if address_id given)
    # ---------------------------------------------------------------
    effective_address_id = None
    if address_id and str(address_id).strip():
        address_id = str(address_id).strip()
        if not frappe.db.exists("Address", address_id):
            frappe.throw(
                "Address '{}' does not exist.".format(address_id),
                frappe.DoesNotExistError,
            )
        addr_doc = frappe.get_doc("Address", address_id)

        if formatted_address is not None:
            addr_doc.address_line1 = formatted_address
        if landmark is not None:
            addr_doc.address_line2 = landmark
        if house_building_flat_no is not None:
            addr_doc.flat_number = str(house_building_flat_no).strip()
        if block_gali_tower is not None:
            addr_doc.lane_number = block_gali_tower
        if city is not None:
            addr_doc.city = city
        if state is not None:
            addr_doc.state = state
        if postal_code is not None:
            addr_doc.pincode = postal_code
        if mobile_no is not None:
            addr_doc.mobile_no = str(mobile_no).strip()
        if address_type is not None:
            addr_doc.address_type = address_type
        if lat is not None:
            try:
                addr_doc.latitude = float(lat) if str(lat) not in ("", "null") else None
            except (ValueError, TypeError):
                addr_doc.latitude = None
        if lng is not None:
            try:
                addr_doc.longitude = float(lng) if str(lng) not in ("", "null") else None
            except (ValueError, TypeError):
                addr_doc.longitude = None

        if is_default is not None and str(is_default) == "1":
            addr_doc.is_primary_address = 1
            # Reset other addresses for this child
            frappe.db.sql(
                """
                UPDATE `tabAddress` addr
                INNER JOIN `tabDynamic Link` dl ON dl.parent = addr.name
                SET    addr.is_primary_address = 0
                WHERE  dl.link_doctype = 'Child Customer'
                AND    dl.link_name    = %s
                AND    addr.name       != %s
                """,
                (child_customer_id, address_id),
            )
            doc.default_address = address_id

        addr_doc.save(ignore_permissions=True)
        effective_address_id = address_id
    else:
        effective_address_id = doc.default_address or ""

    # ---------------------------------------------------------------
    # 2. Update profile fields on ChildCustomer
    # ---------------------------------------------------------------
    if first_name is not None:
        doc.first_name = str(first_name).strip()
    if last_name is not None:
        doc.last_name = str(last_name).strip()

    # --- Keep ChildCustomer address fields in sync ---
    if formatted_address is not None:
        doc.formatted_address = formatted_address
    if house_building_flat_no is not None:
        doc.house_building_flat_no = house_building_flat_no
    if block_gali_tower is not None:
        doc.block_gali_tower = block_gali_tower
    if landmark is not None:
        doc.landmark = landmark
    if city is not None:
        doc.city = city
    if state is not None:
        doc.state = state
    if locality is not None:
        doc.locality = locality
    if postal_code is not None:
        doc.postal_code = postal_code
    if mobile_no is not None:
        doc.mobile_no = mobile_no
    if address_type is not None:
        doc.address_type = address_type

    if lat is not None:
        try:
            doc.lat = float(lat) if str(lat) not in ("", "null") else None
        except (ValueError, TypeError):
            doc.lat = None

    if lng is not None:
        try:
            doc.lng = float(lng) if str(lng) not in ("", "null") else None
        except (ValueError, TypeError):
            doc.lng = None

    if is_default is not None:
        doc.is_default = 1 if str(is_default) == "1" else 0

    doc.save(ignore_permissions=True)

    # --- If set as default, reset sibling ChildCustomer rows ---
    if doc.is_default == 1:
        frappe.db.sql(
            """
            UPDATE `tabChild Customer`
            SET    `is_default` = 0
            WHERE  `parent_customer_id` = %s
            AND    `name` != %s
            """,
            (doc.parent_customer_id, child_customer_id),
        )

    frappe.db.commit()

    return {
        "status": "success",
        "address_id": effective_address_id,
        "child_customer_id": doc.name,
        "parent_customer_id": doc.parent_customer_id,
        "name": "{} {}".format(doc.first_name or "", doc.last_name or "").strip(),
        "first_name": doc.first_name or "",
        "last_name": doc.last_name or "",
        "formatted_address": doc.formatted_address or "",
        "house_building_flat_no": doc.house_building_flat_no or "",
        "block_gali_tower": doc.block_gali_tower or "",
        "landmark": doc.landmark or "",
        "city": doc.city or "",
        "state": doc.state or "",
        "locality": doc.locality or "",
        "postal_code": doc.postal_code or "",
        "lat": doc.lat,
        "lng": doc.lng,
        "mobile_no": doc.mobile_no or "",
        "address_type": doc.address_type or "",
        "is_default": doc.is_default or 0,
    }


# ---------------------------------------------------------------------------
# API 6 — Update Child Customer Profile
# ---------------------------------------------------------------------------

@frappe.whitelist()
def update_child_customer_profile(
    child_customer_id,
    first_name=None,
    last_name=None,
    phone_number=None,
    relation=None,
    date_of_birth=None,
    gender=None,
):
    """
    Update the personal profile fields of a child customer.
    Maps exactly to the User Profile form shown in the app.

    POST /api/method/sindhiapp.customer_api.update_child_customer_profile

    Required: child_customer_id
    Optional (send only what changed):
        first_name, last_name, phone_number, relation, date_of_birth, gender

    Returns:
        {
            "status": "success",
            "child_customer_id": "CHILD-2026-05-05-003",
            "parent_customer_id": "CUST-23-02-26-011",
            "first_name": "Himanshu",
            "last_name": "Rathore",
            "phone_number": "9986598365",
            "relation": "Son",
            "date_of_birth": "2000-01-01",
            "gender": "Male",
            "age": 26
        }
    """
    if not child_customer_id or not str(child_customer_id).strip():
        frappe.throw("child_customer_id is required.", frappe.MandatoryError)

    if not frappe.db.exists("Child Customer", child_customer_id):
        frappe.throw(
            "Child customer '{}' does not exist.".format(child_customer_id),
            frappe.DoesNotExistError,
        )

    # Validate gender if provided
    allowed_genders = {"Male", "Female", "Other"}
    if gender is not None and gender != "" and gender not in allowed_genders:
        frappe.throw(
            "Invalid gender '{}'. Allowed values: Male, Female, Other.".format(gender)
        )

    doc = frappe.get_doc("Child Customer", child_customer_id)

    # Apply only the fields that were actually sent
    if first_name is not None:
        doc.first_name = str(first_name).strip()
    if last_name is not None:
        doc.last_name = str(last_name).strip()
    if phone_number is not None:
        doc.phone_number = str(phone_number).strip()
    if relation is not None:
        doc.relation = str(relation).strip()
    if date_of_birth is not None:
        doc.date_of_birth = date_of_birth
    if gender is not None:
        doc.gender = gender

    doc.save(ignore_permissions=True)
    frappe.db.commit()

    return {
        "status": "success",
        "child_customer_id": doc.name,
        "parent_customer_id": doc.parent_customer_id or "",
        "first_name": doc.first_name or "",
        "last_name": doc.last_name or "",
        "phone_number": doc.phone_number or "",
        "relation": doc.relation or "",
        "date_of_birth": str(doc.date_of_birth) if doc.date_of_birth else "",
        "gender": doc.gender or "",
        "age": _calculate_age(doc.date_of_birth),
    }


# ---------------------------------------------------------------------------
# API 7 — Delete Child Customer
# ---------------------------------------------------------------------------

@frappe.whitelist()
def delete_child_customer(child_customer_id, parent_customer_id):
    """
    Delete a child customer. Only the linked parent can delete their own child.

    POST /api/method/sindhiapp.customer_api.delete_child_customer

    Body:
        child_customer_id  — CHILD-xxx to delete
        parent_customer_id — must match the child's parent_customer_id (ownership check)

    Returns:
        {"status": "success", "message": "Child customer deleted"}
    """
    if not child_customer_id or not str(child_customer_id).strip():
        frappe.throw("child_customer_id is required.", frappe.MandatoryError)
    if not parent_customer_id or not str(parent_customer_id).strip():
        frappe.throw("parent_customer_id is required.", frappe.MandatoryError)

    child_customer_id = str(child_customer_id).strip()
    parent_customer_id = str(parent_customer_id).strip()

    # Verify child exists
    if not frappe.db.exists("Child Customer", child_customer_id):
        frappe.throw(
            "Child customer '{}' does not exist.".format(child_customer_id),
            frappe.DoesNotExistError,
        )

    # Ownership check — only the correct parent can delete
    actual_parent = frappe.db.get_value("Child Customer", child_customer_id, "parent_customer_id")
    if actual_parent != parent_customer_id:
        frappe.throw(
            "Not authorised: '{}' is not the parent of '{}'.".format(
                parent_customer_id, child_customer_id
            ),
            frappe.PermissionError,
        )

    # Delete linked Active Cart (and its items) if any exists for this child
    linked_carts = frappe.get_all(
        "Active Cart",
        filters={"child_customer_id": child_customer_id},
        fields=["name"],
    )
    for cart in linked_carts:
        frappe.db.delete("Active Cart Item", {"parent": cart["name"]})
        frappe.db.delete("Active Cart", cart["name"])

    # Block deletion if child has any active (non-cancelled, non-delivered) orders.
    # Raw SQL is required because child_customer_id was added via SQL patch and is
    # invisible to Frappe's ORM filter mechanism.
    active_order = frappe.db.sql(
        """
        SELECT name FROM `tabOrder`
        WHERE  child_customer_id = %s
        AND    COALESCE(workflow_state, status, '') NOT IN ('Cancelled', 'Delivered')
        LIMIT 1
        """,
        (child_customer_id,),
    )
    if active_order:
        return {
            "status": "error",
            "message": "Customer can not be deleted due to order is placed.",
        }

    # NULL out child_customer_id on completed orders so no stale reference remains
    frappe.db.sql(
        "UPDATE `tabOrder` SET child_customer_id = NULL WHERE child_customer_id = %s",
        (child_customer_id,),
    )

    # Delete all Address records linked to this child via Dynamic Link
    linked_addresses = frappe.db.sql(
        """
        SELECT addr.name
        FROM   `tabAddress` addr
        INNER JOIN `tabDynamic Link` dl ON dl.parent = addr.name
        WHERE  dl.link_doctype = 'Child Customer'
        AND    dl.link_name    = %s
        """,
        (child_customer_id,),
        as_dict=True,
    )
    for row in linked_addresses:
        frappe.db.sql(
            "DELETE FROM `tabDynamic Link` WHERE parent = %s AND link_doctype = 'Child Customer'",
            (row.name,),
        )
        frappe.db.sql("DELETE FROM `tabAddress` WHERE name = %s", (row.name,))

    # Delete the Child Customer row via raw SQL to bypass Frappe's link checker
    # (frappe.delete_doc raises LinkExistsError even when orders are already completed)
    frappe.db.sql("DELETE FROM `tabChild Customer` WHERE name = %s", (child_customer_id,))
    frappe.db.commit()

    return {
        "status": "success",
        "message": "Child customer deleted",
        "child_customer_id": child_customer_id,
    }
