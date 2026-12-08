# 🏗️ FRAPPE ROLE-BASED ACCESS CONTROL (RBAC) SYSTEM
## Comprehensive Architectural Guidance

**Date:** 2026-04-08 | **Version:** 1.0 | **Type:** GUIDANCE ONLY (No Code)

---

## 📋 TABLE OF CONTENTS
1. System Architecture Overview
2. User Creation Flow
3. Role Management Strategy
4. Permissions/Privileges System
5. Excel-Driven Configuration
6. Access Control Flow
7. Implementation Checkpoints
8. Best Practices & Scalability
9. Troubleshooting Guide

---

# PART 1: SYSTEM ARCHITECTURE OVERVIEW

## 🎯 Big Picture: User → Role → Permissions → Access

```
┌─────────────────────────────────────────────────────────────────┐
│                    RBAC SYSTEM ARCHITECTURE                     │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  EXTERNAL SYSTEM (Excel)                                       │
│  ├─ Role Configuration                                         │
│  ├─ Permission Mapping                                         │
│  └─ User Assignment                                            │
│                            ↓                                   │
│  ┌───────────────────────────────────────────────────────────┐ │
│  │         FRAPPE SYSTEM (Implementation Layer)              │ │
│  ├───────────────────────────────────────────────────────────┤ │
│  │                                                           │ │
│  │  USERS TABLE                                             │ │
│  │  ├─ user_id (Primary Key)                               │ │
│  │  ├─ email                                                │ │
│  │  ├─ name                                                 │ │
│  │  └─ roles (List of Role IDs)                            │ │
│  │        ↓ (One-to-Many relationship)                      │ │
│  │                                                           │ │
│  │  ROLES TABLE                                             │ │
│  │  ├─ role_id (Primary Key)                               │ │
│  │  ├─ role_name                                            │ │
│  │  ├─ description                                          │ │
│  │  ├─ status (active/inactive)                            │ │
│  │  └─ permissions (List of Permission IDs)               │ │
│  │        ↓ (One-to-Many relationship)                      │ │
│  │                                                           │ │
│  │  PERMISSIONS TABLE                                       │ │
│  │  ├─ permission_id (Primary Key)                         │ │
│  │  ├─ doctype / resource                                  │ │
│  │  ├─ action (create, read, write, delete, submit)       │ │
│  │  ├─ condition (optional: field-level)                   │ │
│  │  └─ status (active/inactive)                            │ │
│  │                                                           │ │
│  └───────────────────────────────────────────────────────────┘ │
│                            ↓                                   │
│  ┌───────────────────────────────────────────────────────────┐ │
│  │         ACCESS CONTROL (Runtime Layer)                    │ │
│  ├───────────────────────────────────────────────────────────┤ │
│  │  When user takes action:                                 │ │
│  │  1. Extract user's roles                                │ │
│  │  2. Get all permissions for those roles                │ │
│  │  3. Check if action is allowed                         │ │
│  │  4. Allow/Deny access                                  │ │
│  └───────────────────────────────────────────────────────────┘ │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

# PART 2: USER CREATION FLOW

## 2.1 Understanding Frappe User Architecture

### Current State in Frappe:
```
Frappe has TWO types of users:

1. SYSTEM USERS (Full users)
   └─ Can login
   └─ Have roles assigned
   └─ Subject to permissions
   └─ Example: ashish@sindhiapp.local (System Operator)

2. WEBSITE USERS (Portal users)
   └─ Limited access
   └─ Usually for customer portals
   └─ Not relevant for your RBAC system
```

### Key Frappe Tables Involved:
```
┌─────────────────────────────────────────┐
│ User Doctype                            │
├─────────────────────────────────────────┤
│ • email (Primary Key)                   │
│ • first_name                            │
│ • last_name                             │
│ • user_type: "System User"              │
│ • enabled: 1 (0 = disabled)             │
│ • roles: [List of role assignments]     │
│ • permissions: [User-specific perms]    │
└─────────────────────────────────────────┘

└─ Child Table: "User DOCTYPE Permissions"
   ├─ doctype (e.g., "Order")
   ├─ create (0/1)
   ├─ read (0/1)
   ├─ write (0/1)
   ├─ submit (0/1)
   └─ amend (0/1)
```

## 2.2 User Creation Best Practices

### Step 1: Create User

**Through Frappe Desk UI:**
```
Navigation: Setup → Users and Permissions → User
```

**OR Through Programmatic Approach:**
```
Key Fields to Set:
├─ email: unique identifier (e.g., ashish@sindhiapp.local)
├─ first_name & last_name: display name
├─ user_type: "System User" (for backend system)
├─ enabled: 1 (to allow login)
├─ password: auto-generated or set during creation
└─ language: user's preferred language
```

### Step 2: Assign Roles to User

**IMPORTANT: Two Ways to Assign Roles**

#### **APPROACH A: Direct Role Assignment (Via Frappe UI) - SIMPLER**
```
In User Form:
├─ Scroll to "Roles" section
├─ Add role rows:
│  ├─ Row 1: "Basic User" (always required)
│  ├─ Row 2: "sindhiapp-system-operator"
│  └─ Row 3: Additional roles if needed
├─ Save
└─ Frappe automatically manages permissions based on role
```

**What happens:**
- User assigned to role
- Frappe looks up all permissions attached to that role
- Permissions automatically applied
- On login, system knows user's roles → knows user's permissions

#### **APPROACH B: Custom Role Assignment (If Dynamic) - MORE COMPLEX**
```
If you need dynamic role assignment from Excel:

1. Create intermediate DocType: "User Role Assignment"
   ├─ user (Link to User)
   ├─ role (Link to Role)
   ├─ assigned_date
   ├─ assigned_by
   └─ status (Active/Inactive)

2. Use hooks to sync when assignment created/updated

3. On user login, fetch from this table instead of User.roles

⚠️ NOTE: This adds complexity. Only do if roles change frequently.
```

## 2.3 Best Practice: User Creation Workflow

```
RECOMMENDED FLOW:

┌─────────────────────────────────┐
│ 1. Create User in Frappe        │
│    ├─ Email                     │
│    ├─ Name                      │
│    └─ Enable login              │
└──────────────┬──────────────────┘
               ↓
┌─────────────────────────────────┐
│ 2. Determine User's Role        │
│    (From Excel/Business Logic)  │
│    ├─ System Operator?          │
│    ├─ Pharmacist?               │
│    ├─ Packer?                   │
│    └─ Rider Manager?            │
└──────────────┬──────────────────┘
               ↓
┌─────────────────────────────────┐
│ 3. Assign Appropriate Role      │
│    (Add to User.roles)          │
│    ├─ Always include: Basic User│
│    └─ + Role-specific role      │
└──────────────┬──────────────────┘
               ↓
┌─────────────────────────────────┐
│ 4. Frappe Auto-Applies Perms    │
│    ├─ Reads Role definition     │
│    ├─ Gets all permissions      │
│    └─ Applies to user           │
└──────────────┬──────────────────┘
               ↓
┌─────────────────────────────────┐
│ 5. User Can Now Login & Access  │
│    with assigned permissions    │
└─────────────────────────────────┘
```

---

# PART 3: ROLE MANAGEMENT STRATEGY

## 3.1 Understanding Frappe Roles

### What is a Frappe Role?

```
A Role is:
├─ A container for permissions
├─ Named collection (e.g., "sindhiapp-system-operator")
├─ Can be assigned to multiple users
├─ Contains list of granted permissions
└─ Can be active or inactive
```

### Role Lifecycle

```
┌─────────────────────────────────────┐
│ Role Doctype Fields                 │
├─────────────────────────────────────┤
│ • name (Primary Key)                │
│   └─ e.g., "sindhiapp-pharmacist"   │
│ • is_custom (0/1)                   │
│   └─ 1 = Custom role (yours)        │
│   └─ 0 = System role (Frappe built-in)
│ • desk_access (0/1)                 │
│   └─ 1 = Can access Frappe Desk     │
│ • disabled (0/1)                    │
│   └─ 1 = Role is disabled           │
│                                     │
│ Child Table: "permissions"          │
│ ├─ doctype (e.g., "Order")          │
│ ├─ create (0/1)                     │
│ ├─ read (0/1)                       │
│ ├─ write (0/1)                      │
│ ├─ submit (0/1)                     │
│ ├─ amend (0/1)                      │
│ └─ if_owner (0/1) ← special case    │
│                                     │
└─────────────────────────────────────┘
```

## 3.2 How to Define Roles (4 Approaches)

### APPROACH 1: Manual Creation (SIMPLE, One-Time)

```
Use When: Roles are fixed and don't change often

Steps:
1. Frappe Desk → Setup → Users & Permissions → Role
2. Click "+ New"
3. Fill:
   ├─ Role Name: "sindhiapp-system-operator"
   ├─ Is Custom: Yes
   ├─ Desk Access: Yes
   └─ Disabled: No

4. Add permissions rows:
   ├─ Doctype: "Order"
   │  ├─ Create: 1
   │  ├─ Read: 1
   │  ├─ Write: 1
   │  └─ Submit: 1
   ├─ Doctype: "Item"
   │  └─ Read: 1
   └─ [Add more doctypes as needed]

5. Save

Result:
└─ Role "sindhiapp-system-operator" created with permissions
└─ Can now assign to users
```

### APPROACH 2: Configuration DocType (RECOMMENDED FOR SCALABILITY)

```
Concept:
├─ Create custom DocType: "Role Configuration"
├─ Store role-to-permission mapping
├─ On save, automatically create/update Frappe Role
├─ Single source of truth

Why this approach?
├─ Auditable (track who created role, when)
├─ Non-destructive (original data preserved)
├─ Easier to manage changes
├─ Can export/import easily
└─ Can add custom business logic

Structure:

DocType: "Role Configuration"
├─ role_name (E.g., "System Operator")
├─ role_code (E.g., "sindhiapp-system-operator")
├─ description
├─ is_active (1/0)
├─ desk_access (1/0)
│
└─ Child Table: "Role Permissions"
   ├─ doctype (E.g., "Order")
   ├─ create (1/0)
   ├─ read (1/0)
   ├─ write (1/0)
   ├─ submit (1/0)
   ├─ amend (1/0)
   └─ if_owner (1/0)

When to Use:
├─ You need to track who created/modified roles
├─ Roles change frequently
├─ You want audit trail
├─ You plan to import from Excel regularly
```

### APPROACH 3: Excel Import + Sync (ADVANCED)

```
Workflow:
1. Create Excel sheet with role definitions
   ├─ Column A: Role Name (e.g., "System Operator")
   ├─ Column B: Role Code (e.g., "sindhiapp-system-operator")
   ├─ Column C: Doctype
   ├─ Column D: Create (1/0)
   ├─ Column E: Read (1/0)
   ├─ Column F: Write (1/0)
   ├─ Column G: Submit (1/0)
   └─ Column H: Amend (1/0)

2. Use Frappe's Data Import:
   ├─ Setup → Data Import
   ├─ Upload Excel
   ├─ Map columns to DocType fields
   ├─ Import

3. After import, role created automatically

When to Use:
├─ Importing from external systems
├─ Large number of roles
├─ Role definitions come from Excel

Setup Steps:
├─ Prepare Excel with exact format
├─ Use Frappe Data Import tool
├─ Or create custom importer using "bench" commands
└─ Validate imported data matches expected permissions
```

### APPROACH 4: API/Programmatic (NOT RECOMMENDED for GUIDANCE)

```
⚠️ NOTE: Guidance only (no code provided)

Concept:
├─ Read Excel data programmatically
├─ Parse role definitions
├─ Create Frappe Role objects
├─ Save to database

When to Use:
├─ Complex business logic
├─ Dynamic role creation
├─ Integration with external systems
├─ Roles change in real-time

Caution:
├─ More complex to maintain
├─ Harder to audit/debug
├─ Requires careful error handling
└─ Not covered in this guidance (use manual or import)
```

## 3.3 Recommended Approach: CONFIGURATION DocType

```
WHY CONFIGURATION DOCTYPE IS BEST:

Advantages:
✅ Single source of truth (not hardcoded)
✅ Auditable (track changes)
✅ Can be modified in UI without code
✅ Versioning possible
✅ Can export/import easily
✅ Clear separation of concerns
✅ Easy to understand for non-developers

Architecture:

┌─────────────────────────────────┐
│ Excel Sheet (Source)            │
│ ├─ Role Definitions             │
│ └─ Permission Mappings          │
└──────────────┬──────────────────┘
               ↓
       [Import into Frappe]
               ↓
┌─────────────────────────────────┐
│ Role Configuration DocType      │
│ (Frappe: Custom DocType)         │
├─────────────────────────────────┤
│ • role_name                     │
│ • role_code                     │
│ • description                   │
│ • is_active                     │
│ • desk_access                   │
│ • role_permissions (child table)│
└──────────────┬──────────────────┘
               ↓
    [On Save Hook: Auto-sync
     creates/updates Frappe Role]
               ↓
┌─────────────────────────────────┐
│ Frappe Role (Built-in)          │
│ ├─ sindhiapp-system-operator    │
│ ├─ sindhiapp-pharmacist         │
│ ├─ sindhiapp-packer             │
│ └─ sindhiapp-rider-manager      │
└──────────────┬──────────────────┘
               ↓
    [Can now assign to users]
               ↓
┌─────────────────────────────────┐
│ User Has Roles & Permissions    │
│ Ready for Access Control        │
└─────────────────────────────────┘
```

---

# PART 4: PERMISSIONS/PRIVILEGES SYSTEM

## 4.1 Frappe Permission Architecture

### Two Levels of Permission Control:

#### **LEVEL 1: ROLE-BASED PERMISSIONS**
```
Stored in: Frappe Role DocType

Structure:
┌─────────────────────────────────────┐
│ What each role can do               │
├─────────────────────────────────────┤
│ Role: "sindhiapp-system-operator"   │
│                                     │
│ Doctype: Order                      │
│ ├─ Create: 1 (Yes)                  │
│ ├─ Read: 1 (Yes)                    │
│ ├─ Write: 1 (Yes)                   │
│ ├─ Submit: 1 (Yes)                  │
│ └─ Amend: 0 (No)                    │
│                                     │
│ Doctype: Customer                   │
│ ├─ Create: 0 (No)                   │
│ ├─ Read: 1 (Yes)                    │
│ ├─ Write: 0 (No)                    │
│ └─ Other perms: 0                   │
│                                     │
└─────────────────────────────────────┘

Application:
└─ User logs in
   └─ Frappe loads user.roles
   └─ Looks up each role in Frappe Role DocType
   └─ Collects all permissions
   └─ When user tries action, Frappe checks if allowed
```

#### **LEVEL 2: FIELD-LEVEL PERMISSIONS (Optional)**
```
Stored in: Custom DocType -> Field Permissions

Use Case:
├─ System Operator can see order.customer_id
├─ But Packer CANNOT see order.customer_id
├─ Both can see order.items

Implementation:
└─ Use permission level on field
   └─ Set "Read Permission" or "Write Permission"
   └─ Restrict by role
```

## 4.2 Permission Action Types in Frappe

```
┌────────────────────────────────────────────────────────┐
│ ACTION    │ MEANING                  │ TYPICALLY USED  │
├────────────────────────────────────────────────────────┤
│ CREATE    │ Can create new document  │ Yes (new)       │
│ READ      │ Can view document        │ Yes (all docs)  │
│ WRITE     │ Can edit fields          │ Yes (edits)     │
│ SUBMIT    │ Can submit (workflow)    │ Yes (workflow)  │
│ AMEND     │ Can amend submitted doc  │ Sometimes       │
│ DELETE    │ Can delete document      │ Rarely          │
│ IF_OWNER  │ Only for own documents   │ Special cases   │
│ PRINT     │ Can print document       │ Sometimes       │
└────────────────────────────────────────────────────────┘

Examples:

SYSTEM OPERATOR:
├─ Order: Create=1, Read=1, Write=1, Submit=1, Amend=0
├─ Item: Create=0, Read=1, Write=0, Submit=0, Amend=0
└─ Customer: Create=0, Read=1, Write=0, Submit=0, Amend=0

PHARMACIST:
├─ Order: Create=0, Read=1, Write=1, Submit=0, Amend=0
├─ Stock Entry: Create=1, Read=1, Write=1, Submit=1, Amend=0
└─ Item: Create=0, Read=1, Write=0, Submit=0, Amend=0

PACKER:
├─ Order: Create=0, Read=1, Write=0, Submit=0, Amend=0
├─ Delivery Tracker: Create=1, Read=1, Write=1, Submit=1, Amend=0
└─ Item: Create=0, Read=0, Write=0, Submit=0, Amend=0

RIDER MANAGER:
├─ Order: Create=0, Read=1, Write=1, Submit=0, Amend=0
├─ Delivery Tracker: Create=1, Read=1, Write=1, Submit=1, Amend=1
├─ Rider: Create=0, Read=1, Write=1, Submit=0, Amend=0
└─ Payment Entry: Create=1, Read=1, Write=1, Submit=1, Amend=0
```

## 4.3 Two Ways to Enforce Permissions

### METHOD 1: FRAPPE BUILT-IN (Recommended)

```
How Frappe Enforces Permissions:

┌────────────────────────────────────────┐
│ User tries action (e.g., create Order) │
└─────────────┬──────────────────────────┘
              ↓
┌────────────────────────────────────────┐
│ Frappe Interceptor checks:             │
│ "Does user have permission?"           │
└─────────────┬──────────────────────────┘
              ↓
┌────────────────────────────────────────┐
│ Frappe looks up:                       │
│ 1. User's roles                        │
│ 2. Each role's permissions             │
│ 3. Does any role allow?                │
│    (Doctype=Order, Action=Create)      │
└─────────────┬──────────────────────────┘
              ↓
    ┌─────────┴─────────┐
    ↓                   ↓
┌─────────┐         ┌──────────┐
│ YES     │         │ NO       │
└────┬────┘         └────┬─────┘
     ↓                   ↓
Allow Action        Throw Error:
                    "Permission Denied"
```

**Where it's enforced:**
- ✅ API Level: All API calls checked
- ✅ UI Level: Buttons hidden/shown based on permission
- ✅ Database Level: ORM enforces on save
- ✅ Backend: All Python functions blocked if no permission

**Key Point:**
```
Frappe does this AUTOMATICALLY.
You don't need to code permission checks.
Just define permissions in Role DocType.
```

### METHOD 2: CUSTOM PERMISSION DOCTYPE (If needed)

```
Use Case:
├─ Frappe built-in doesn't fit your needs
├─ Need dynamic field-level permissions
├─ Need time-based permissions
├─ Need location-based permissions

Custom Doctype: "Custom Permission Rule"
├─ user (Link to User)
├─ role (Link to Role)
├─ doctype (E.g., "Order")
├─ action (E.g., "read")
├─ condition (E.g., "customer_id = own_customer")
├─ start_date / end_date (time-based)
├─ status (Active/Inactive)
└─ [Other custom fields as needed]

Application:
├─ Before any action, check Custom Permission Rule
├─ If rule matches user + action + doctype
├─ Apply additional constraints
├─ Example: Read only own orders

How to Enforce:
└─ Use Frappe Hooks: before_insert, before_update
   └─ Check custom permission table
   └─ Throw error if not allowed
   └─ Or filter results based on permission
```

## 4.4 Permission Enforcement Points

```
WHERE PERMISSIONS ARE CHECKED:

1. API LEVEL (When user calls API)
   ├─ @frappe.whitelist() (Server-side function)
   ├─ Frappe checks user permission
   ├─ If denied: Throws Frappe Exception
   └─ Example: API to get user's orders

2. UI LEVEL (When user navigates)
   ├─ Sidebar menu rendered
   ├─ Only modules user has access to shown
   ├─ Form buttons appear/disappear
   ├─ Edit mode vs Read-only mode
   └─ Example: "Order" menu only if has permission

3. DATABASE LEVEL (When saving)
   ├─ User tries to save document
   ├─ Frappe checks "write" permission
   ├─ If denied: Document not saved
   └─ Error returned to user

4. DEFAULT VALUE LEVEL
   ├─ When creating new document
   ├─ Fields auto-filled based on user context
   ├─ Example: owner_id = current_user
   └─ Only if user has "create" permission

FLOW IN ACTION:

User (Pharmacist) tries to accept order:

Step 1: Click "Accept Order" button
        └─ UI checks permission for Order + submit action
        └─ If no permission, button hidden
        └─ Pharmacist never sees button (GOOD UX)

Step 2: If somehow reaches server
        └─ API checks permission again
        └─ If no permission, throws error
        └─ "Pharmacist does not have permission to submit Order"

Step 3: If passes API check
        └─ Database level enforces
        └─ Sets workflow_state = "Order Accepted"
        └─ Saves document

This LAYERED approach ensures:
├─ Even if UI bypassed, backend protects
├─ Even if frontend hacked, API protects
├─ Even if API hacked, database protects
```

---

# PART 5: EXCEL-DRIVEN CONFIGURATION

## 5.1 Excel Structure Design

### Recommended Excel Schema:

```
SHEET 1: "Roles"
┌─────┬──────────────────────┬───────────────────┬─────────┐
│  A  │         B            │         C         │    D    │
├─────┼──────────────────────┼───────────────────┼─────────┤
│#    │ Role Name            │ Role Code         │ Active  │
├─────┼──────────────────────┼───────────────────┼─────────┤
│ 1   │ System Operator      │ sindhiapp-sysop   │ 1       │
│ 2   │ Pharmacist           │ sindhiapp-pharm   │ 1       │
│ 3   │ Packer               │ sindhiapp-packer  │ 1       │
│ 4   │ Rider Manager        │ sindhiapp-rider   │ 1       │
└─────┴──────────────────────┴───────────────────┴─────────┘

Notes:
├─ Column A: Auto-increment or row number
├─ Column B: Human-readable name
├─ Column C: Code used in system (no spaces)
├─ Column D: 1=active, 0=inactive

---

SHEET 2: "Permissions"
┌────┬────────────┬──────────┬─────┬──────┬───────┬────────┬───────┐
│ A  │     B      │    C     │  D  │  E   │   F   │   G    │   H   │
├────┼────────────┼──────────┼─────┼──────┼───────┼────────┼───────┤
│#   │Role Code   │ Doctype  │Cr  │ Rd  │ Wr   │ Sub   │ Amend │
├────┼────────────┼──────────┼─────┼──────┼───────┼────────┼───────┤
│ 1  │sysop       │ Order    │ 0   │ 1    │ 1     │ 1      │ 0     │
│ 2  │sysop       │ Item     │ 0   │ 1    │ 0     │ 0      │ 0     │
│ 3  │sysop       │ Customer │ 0   │ 1    │ 0     │ 0      │ 0     │
│ 4  │pharm       │ Order    │ 0   │ 1    │ 1     │ 0      │ 0     │
│ 5  │pharm       │ Item     │ 0   │ 1    │ 0     │ 0      │ 0     │
│ 6  │pharm       │ Stock Ent│ 1   │ 1    │ 1     │ 1      │ 0     │
│ 7  │packer      │ Order    │ 0   │ 1    │ 0     │ 0      │ 0     │
│ 8  │packer      │ Del Track│ 1   │ 1    │ 1     │ 1      │ 0     │
│ 9  │rider       │ Order    │ 0   │ 1    │ 1     │ 0      │ 0     │
│ 10 │rider       │ Del Track│ 1   │ 1    │ 1     │ 1      │ 1     │
│ 11 │rider       │ Payment  │ 1   │ 1    │ 1     │ 1      │ 0     │
└────┴────────────┴──────────┴─────┴──────┴───────┴────────┴───────┘

Abbreviations:
├─ Cr = Create
├─ Rd = Read
├─ Wr = Write
├─ Sub = Submit
├─ Amend = Amend

Notes:
├─ 1 = Yes (permission granted)
├─ 0 = No (permission denied)
├─ Each row = One permission rule
├─ Multiple rows per role is OK

---

SHEET 3: "User Assignments" (Optional but Recommended)
┌────┬──────────────┬──────────────────┬─────────────┬────────┐
│ A  │      B       │         C        │      D      │   E    │
├────┼──────────────┼──────────────────┼─────────────┼────────┤
│#   │ Email        │ First Name       │ Last Name   │ Role   │
├────┼──────────────┼──────────────────┼─────────────┼────────┤
│ 1  │ ashish@...   │ Ashish           │ [Last]      │ sysop  │
│ 2  │ vrinda@...   │ Vrinda           │ [Last]      │ sysop  │
│ 3  │ mansi@...    │ Mansi            │ [Last]      │ sysop  │
│ 4  │ akshit@...   │ Akshit           │ [Last]      │ pharm  │
│ 5  │ yash@...     │ Yash             │ [Last]      │ pharm  │
│ 6  │ lavish@...   │ Lavish           │ [Last]      │ pharm  │
│ 7  │ gaurav@...   │ Gaurav           │ [Last]      │ packer │
│ 8  │ priya@...    │ Priya            │ [Last]      │ rider  │
└────┴──────────────┴──────────────────┴─────────────┴────────┘

Notes:
├─ Column A: Auto-ID or you can leave blank
├─ Column B: Email (must be valid Frappe email)
├─ Column C-D: Names for UI display
├─ Column E: Role code (must match Sheet 1)
├─ Can have multiple roles per user (add more rows)
│  Example: User can be both "pharm" and "qc_checker"
```

## 5.2 Excel → Frappe Import Strategy

### APPROACH A: One-Time Manual Import (Simple)

```
Scenario: Roles don't change often, or you're just setting up

Steps:

1. PREPARE EXCEL
   ├─ Create Sheets: "Roles" and "Permissions"
   ├─ Fill data exactly as shown above
   ├─ Save as: roles_config.xlsx
   └─ Keep backup

2. IMPORT VIA FRAPPE DESK
   └─ Setup → Data Import
   └─ Select DocType: Role
   └─ Upload Sheet 1: "Roles"
   └─ Map columns to Frappe fields
   └─ Import

3. MANUALLY CREATE ROLE PERMISSIONS
   ├─ Go to each role in Frappe
   ├─ Add child rows of permissions
   ├─ Copy from Sheet 2: "Permissions"
   ├─ Save each role
   └─ Verify all permissions added

4. ASSIGN USERS TO ROLES
   ├─ Create users in Frappe
   ├─ Add roles to each user
   ├─ Save
   └─ Test login and access

When to Use:
├─ First-time setup
├─ Roles rarely change
├─ Small number of roles
├─ Non-technical team
```

### APPROACH B: Configuration DocType + Manual Sync (Recommended)

```
Scenario: You want structured, auditable role definitions

Steps:

1. CREATE CUSTOM DOCTYPE: "Role Configuration"
   ├─ Fields:
   │  ├─ role_name (Text)
   │  ├─ role_code (Text, Unique)
   │  ├─ description (Text Area)
   │  ├─ is_active (Checkbox, default 1)
   │  ├─ desk_access (Checkbox, default 1)
   │  └─ Child Table: role_permissions
   │     ├─ doctype (Link → DocType)
   │     ├─ create (Checkbox)
   │     ├─ read (Checkbox)
   │     ├─ write (Checkbox)
   │     ├─ submit (Checkbox)
   │     ├─ amend (Checkbox)
   │     └─ if_owner (Checkbox)

2. IMPORT EXCEL DATA INTO CONFIGURATION
   ├─ Use Data Import tool
   ├─ Import Sheet 1 data → Role Configuration
   ├─ Import Sheet 2 data → role_permissions child table
   ├─ Validate imported data

3. CREATE FRAPPE ROLES FROM CONFIGURATION
   ├─ For each Role Configuration:
   │  ├─ Read data from configuration
   │  ├─ Create matching Frappe Role
   │  ├─ Add permissions to Frappe Role
   │  └─ Save
   ├─ Option A: Do manually (10 roles = 10 min)
   ├─ Option B: Write script to auto-sync
   └─ Result: Frappe Roles created with correct permissions

4. ASSIGN USERS
   ├─ Create users in Frappe
   ├─ Assign roles to users
   ├─ Test

When to Use:
├─ You need audit trail of role changes
├─ Roles might change
├─ You want non-developers to manage roles
├─ Professional setup
```

### APPROACH C: Sync on Each Import (Advanced)

```
Scenario: Roles come from Excel regularly; must stay in sync

Implementation:

1. CONFIGURE EXCEL AS SOURCE OF TRUTH
   ├─ Define Excel format (as shown above)
   ├─ Commit to Excel structure (no manual changes)
   └─ Update only via Excel

2. CREATE AUTOMATION WORKFLOW
   ├─ Schedule job: "Import from Excel weekly"
   ├─ OR: Manual button: "Sync from Excel"
   ├─ Workflow:
   │  ├─ Read Excel file
   │  ├─ Parse data
   │  ├─ For each role:
   │  │  ├─ Check if exists in Frappe
   │  │  ├─ If NOT: Create new role
   │  │  ├─ If YES: Update to match Excel
   │  │  └─ Update permissions list
   │  ├─ Deactivate roles removed from Excel
   │  └─ Log changes for audit

3. VERIFY AFTER SYNC
   ├─ Compare Frappe Roles vs Excel
   ├─ Generate report of changes
   ├─ Alert if sync fails
   └─ Rollback if needed

When to Use:
├─ Roles managed centrally (not in Frappe)
├─ Excel is source of truth
├─ Frequent role changes
├─ Multiple environments to sync

⚠️ NOTE: This requires custom development
      → Not covered in guidance (use one-time import)
```

## 5.3 Best Practice: Excel-to-Frappe Strategy

```
RECOMMENDED: APPROACH B (Configuration DocType + Manual Sync)

Why?
├─ Single source of truth (not hardcoded)
├─ Auditable (who, what, when changed)
├─ Non-destructive (data preserved)
├─ Easy to understand
├─ Scalable (add new roles easily)
├─ Works with non-technical team

Workflow:

┌──────────────┐
│ Excel File   │ Contains role + permission definitions
│ (Source)     │
└──────┬───────┘
       │ (Import once or periodic)
       ↓
┌──────────────────────────────────┐
│ Role Configuration DocType       │ Single source of truth
│ (Frappe Custom DocType)          │ in Frappe system
│                                  │
│ Fields:                          │
│ • role_name                      │
│ • role_code                      │
│ • description                    │
│ • is_active                      │
│ • role_permissions (child)       │
└──────┬───────────────────────────┘
       │ (On Save Hook or Manual Button)
       │ (Create/Update Frappe Role)
       ↓
┌──────────────────────────────────┐
│ Frappe Role DocType              │ Used by Frappe for
│ (Frappe Built-in)                │ permission enforcement
│                                  │
│ • sindhiapp-system-operator      │
│ • sindhiapp-pharmacist           │
│ • sindhiapp-packer               │
│ • sindhiapp-rider-manager        │
│ [+ permissions for each]         │
└──────┬───────────────────────────┘
       │ (Assigned to Users)
       ↓
┌──────────────────────────────────┐
│ User DocType                     │ Users now have access
│ • ashish@... → roles: [sysop]    │ based on assigned roles
│ • akshit@... → roles: [pharm]    │
│ • ...                            │
└──────────────────────────────────┘
```

---

# PART 6: ACCESS CONTROL FLOW

## 6.1 Complete Flow: From Login to Action

```
COMPREHENSIVE RBAC FLOW:

┌─────────────────────────────────────────────────────────────────┐
│ STEP 1: USER LOGIN                                              │
└──────────┬──────────────────────────────────────────────────────┘
           ↓
┌─────────────────────────────────────────────────────────────────┐
│ Frappe receives:                                                │
│ ├─ email: ashish@sindhiapp.local                               │
│ └─ password: [encrypted]                                       │
│                                                                │
│ Frappe validates:                                             │
│ ├─ Email exists in User table?  → NO: Deny                   │
│ ├─ Password matches? → NO: Deny                               │
│ ├─ User enabled? (enabled=1) → NO: Deny                      │
│ └─ User not disabled? → NO: Deny                             │
└──────────┬──────────────────────────────────────────────────────┘
           ↓ [Login Successful]
┌─────────────────────────────────────────────────────────────────┐
│ STEP 2: BUILD USER CONTEXT                                      │
└──────────┬──────────────────────────────────────────────────────┘
           ↓
┌─────────────────────────────────────────────────────────────────┐
│ Frappe loads from User table:                                  │
│                                                                │
│ user.email = ashish@sindhiapp.local                           │
│ user.roles = [                                                │
│    {role: "Basic User"},                                      │
│    {role: "sindhiapp-system-operator"}                       │
│ ]                                                             │
│                                                                │
│ Frappe builds permission object:                             │
│ user.permissions = {}                                        │
│                                                                │
│ For each role in user.roles:                                 │
│   Load all permissions for that role from Role DocType      │
│   Merge into user.permissions                                │
│                                                                │
│ Result: user.permissions = {                                 │
│   "Order": {create: 1, read: 1, write: 1, submit: 1, ...},  │
│   "Item": {create: 0, read: 1, write: 0, submit: 0, ...},   │
│   "Customer": {create: 0, read: 1, write: 0, submit: 0, ...}│
│   ... [all permissions from all roles merged]                │
│ }                                                             │
└──────────┬──────────────────────────────────────────────────────┘
           ↓ [User now Session Active]
┌─────────────────────────────────────────────────────────────────┐
│ STEP 3: USER NAVIGATES DESK                                     │
└──────────┬──────────────────────────────────────────────────────┘
           ↓
┌─────────────────────────────────────────────────────────────────┐
│ Frappe renders sidebar menu:                                   │
│                                                                │
│ For each module (Selling, Inventory, Setup, Delivery, ...):   │
│   For each doctype in module:                                 │
│     Check: Does user.permissions have "read" for doctype?    │
│     If YES: Show in sidebar                                  │
│     If NO: Hide from sidebar                                 │
│                                                                │
│ Result (For System Operator):                                │
│ Sidebar shows:                                               │
│   ✅ Selling                                                 │
│      ├─ Order                                                │
│      ├─ Customer                                             │
│      └─ ...                                                  │
│   ✅ Inventory                                               │
│      ├─ Item                                                 │
│   ✅ Setup                                                   │
│   ❌ Accounting (hidden)                                     │
│   ❌ Human Resources (hidden)                                │
│   [etc.]                                                     │
└──────────┬──────────────────────────────────────────────────────┘
           ↓ [User sees only allowed modules]
┌─────────────────────────────────────────────────────────────────┐
│ STEP 4: USER OPENS A DOCTYPE (E.G., ORDER LIST)                │
└──────────┬──────────────────────────────────────────────────────┘
           ↓
┌─────────────────────────────────────────────────────────────────┐
│ Frappe checks: Can user READ "Order" doctype?                  │
│                                                                │
│ Check: user.permissions.Order.read == 1?                      │
│ Result: YES (System Operator can read)                        │
│                                                                │
│ Frappe renders Order list:                                   │
│ ├─ Table with all orders                                    │
│ └─ Action buttons based on permissions:                     │
│    ├─ "New" button: If create=1 ✅                          │
│    ├─ "Edit" button: If write=1 ✅                          │
│    ├─ "Submit" button: If submit=1 ✅                       │
│    ├─ "Delete" button: If delete=1 (hidden)                │
│    └─ [etc.]                                                │
└──────────┬──────────────────────────────────────────────────────┘
           ↓ [User sees Order list with allowed buttons]
┌─────────────────────────────────────────────────────────────────┐
│ STEP 5: USER CREATES NEW ORDER                                  │
└──────────┬──────────────────────────────────────────────────────┘
           ↓
┌─────────────────────────────────────────────────────────────────┐
│ User clicks "New" button to create Order                       │
│                                                                │
│ Frappe pre-checks (Client-side):                             │
│   Can user create Order?                                    │
│   Check: user.permissions.Order.create == 1?               │
│   Result: YES → Show form                                  │
│                                                                │
│ User fills form:                                            │
│ ├─ customer_id: CUST-12345                                 │
│ ├─ items: [                                                │
│ │  {product: Item-001, qty: 2},                            │
│ │  {product: Item-002, qty: 1}                            │
│ │]                                                         │
│ └─ [other fields]                                          │
│                                                                │
│ User clicks "Save" button                                  │
└──────────┬──────────────────────────────────────────────────────┘
           ↓ [Form sent to server]
┌─────────────────────────────────────────────────────────────────┐
│ STEP 6: SERVER-SIDE PERMISSION CHECK (Create)                  │
└──────────┬──────────────────────────────────────────────────────┘
           ↓
┌─────────────────────────────────────────────────────────────────┐
│ Frappe ORM on server receives:                                 │
│ frappe.get_doc("Order", {...data...}).insert()               │
│                                                                │
│ Frappe checks:                                               │
│ ├─ Current user: ashish@sindhiapp.local                     │
│ ├─ Action: INSERT (create)                                  │
│ ├─ Doctype: Order                                           │
│ ├─ Permission needed: Order.create = 1                      │
│                                                                │
│ Frappe looks up:                                            │
│ user.permissions.Order.create == 1?                         │
│ Result: YES → Proceed to save                              │
│ If NO → Throw exception: "Permission Denied"               │
└──────────┬──────────────────────────────────────────────────────┘
           ↓ [Document Saved Successfully]
┌─────────────────────────────────────────────────────────────────┐
│ STEP 7: DOCUMENT SAVED + AUDIT LOG                              │
└──────────┬──────────────────────────────────────────────────────┘
           ↓
┌─────────────────────────────────────────────────────────────────┐
│ Frappe:                                                        │
│ ├─ Saves Order to database                                   │
│ ├─ Sets owner = "ashish@sindhiapp.local"                    │
│ ├─ Records created timestamp                                │
│ ├─ Logs action: User=ashish, Action=Create, Doctype=Order   │
│ └─ Returns success message to user                          │
│                                                                │
│ Response to user:                                           │
│ ✅ "Order ORD-1234 created successfully"                    │
└──────────┬──────────────────────────────────────────────────────┘
           ↓ [Cycle repeats for every user action]

SUMMARY OF PERMISSION CHECKS:

When user tries ANY action:
├─ UI Level: Check permissions, show/hide buttons
├─ API Level: Check permissions again before processing
├─ Database Level: Check permissions before saving
├─ Result: Action allowed only if permission=1

All Done by Frappe AUTOMATICALLY when you assign roles!
```

## 6.2 Real Example: Pharmacist Workflow

```
SCENARIO: Pharmacist (Akshit) tries different actions

┌─────────────────────────────────────────────────────────────────┐
│ ACTION 1: View List of Orders                                   │
└───────────────────┬───────────────────────────────────────────────┘
                    ↓
          Check: Order.read = 1?
                    ├─ Akshit's role: "sindhiapp-pharmacist"
                    ├─ That role has: Order.read = 1
                    ✅ ALLOWED → List shown

┌─────────────────────────────────────────────────────────────────┐
│ ACTION 2: Edit an Order (add notes)                              │
└───────────────────┬───────────────────────────────────────────────┘
                    ↓
          Check: Order.write = 1?
                    ├─ Akshit's role: "sindhiapp-pharmacist"
                    ├─ That role has: Order.write = 1
                    ✅ ALLOWED → Can edit

┌─────────────────────────────────────────────────────────────────┐
│ ACTION 3: Create New Order                                       │
└───────────────────┬───────────────────────────────────────────────┘
                    ↓
          Check: Order.create = 1?
                    ├─ Akshit's role: "sindhiapp-pharmacist"
                    ├─ That role has: Order.create = 0
                    ❌ DENIED → Button hidden, API returns error

┌─────────────────────────────────────────────────────────────────┐
│ ACTION 4: Submit/Accept Order                                    │
└───────────────────┬───────────────────────────────────────────────┘
                    ↓
          Check: Order.submit = 1?
                    ├─ Akshit's role: "sindhiapp-pharmacist"
                    ├─ That role has: Order.submit = 0
                    ❌ DENIED → "Submit" button hidden

          NOTE: Pharmacist can WRITE notes but NOT SUBMIT
          This is intentional (Operator submits, Pharmacist accepts)

┌─────────────────────────────────────────────────────────────────┐
│ ACTION 5: View Customer Details                                  │
└───────────────────┬───────────────────────────────────────────────┘
                    ↓
          Check: Customer.read = 1?
                    ├─ Akshit's role: "sindhiapp-pharmacist"
                    ├─ That role has: Customer.read = 0
                    ❌ DENIED → Customer menu hidden

         WHY? Pharmacist only needs to see medicines
              Customer personal data not needed

┌─────────────────────────────────────────────────────────────────┐
│ ACTION 6: Create Stock Entry (Extract medicines)                │
└───────────────────┬───────────────────────────────────────────────┘
                    ↓
          Check: Stock Entry.create = 1?
                    ├─ Akshit's role: "sindhiapp-pharmacist"
                    ├─ That role has: Stock Entry.create = 1
                    ✅ ALLOWED → Can create stock entry

          This logs medicine extraction from inventory
```

---

# PART 7: IMPLEMENTATION CHECKPOINTS

## 7.1 Phase-Wise Checklist

### PHASE 1: DESIGN (NO CODE)

```
□ Analyze your team structure
  ├─ Who does what?
  ├─ What data does each person need?
  ├─ What actions can they take?
  └─ Document as roles

□ Define roles
  ├─ Role names (System Operator, Pharmacist, etc.)
  ├─ Role codes (sindhiapp-sysop, sindhiapp-pharm, etc.)
  ├─ Role description (what they do)
  └─ For each role, list required permissions

□ Map permissions
  ├─ For each role:
  │  ├─ List all doctypes they need access to
  │  ├─ For each doctype, define:
  │  │  ├─ Can create? (Yes/No)
  │  │  ├─ Can read? (Yes/No)
  │  │  ├─ Can write? (Yes/No)
  │  │  ├─ Can submit? (Yes/No)
  │  │  └─ Can amend? (Yes/No)
  └─ Example: Order {create:0, read:1, write:1, submit:1, amend:0}

□ Prepare Excel sheet
  ├─ Sheet 1: Roles (name, code, active)
  ├─ Sheet 2: Permissions (role, doctype, create, read, write, submit, amend)
  ├─ Sheet 3: User Assignments (email, name, role)
  └─ Save & backup

□ Validate design
  ├─ Double-check each permission
  ├─ Ensure no gaps (can users do their job?)
  ├─ Ensure no excess (can they do things they shouldn't?)
  ├─ Get approval from stakeholders
  └─ Document any special rules
```

### PHASE 2: SETUP (IN FRAPPE)

```
□ Create users in Frappe
  ├─ User 1: ashish@sindhiapp.local
  ├─ User 2: vrinda@sindhiapp.local
  ├─ User 3: mansi@sindhiapp.local
  ├─ User 4: akshit@sindhiapp.local
  ├─ User 5: yash@sindhiapp.local
  ├─ User 6: lavish@sindhiapp.local
  ├─ User 7: gaurav@sindhiapp.local
  └─ User 8: priya@sindhiapp.local

  Verification:
  └─ All users can login ✓
  └─ All users set password ✓

□ Create custom roles in Frappe
  ├─ Role 1: sindhiapp-system-operator
  ├─ Role 2: sindhiapp-pharmacist
  ├─ Role 3: sindhiapp-packer
  └─ Role 4: sindhiapp-rider-manager

  For each role:
  ├─ Set: Is Custom = Yes
  ├─ Set: Desk Access = Yes
  ├─ Add doctype permissions (from Excel Sheet 2)
  └─ Save

□ Assign roles to users
  ├─ User: ashish → Roles: [Basic User, sindhiapp-system-operator]
  ├─ User: vrinda → Roles: [Basic User, sindhiapp-system-operator]
  ├─ User: mansi → Roles: [Basic User, sindhiapp-system-operator]
  ├─ User: akshit → Roles: [Basic User, sindhiapp-pharmacist]
  ├─ User: yash → Roles: [Basic User, sindhiapp-pharmacist]
  ├─ User: lavish → Roles: [Basic User, sindhiapp-pharmacist]
  ├─ User: gaurav → Roles: [Basic User, sindhiapp-packer]
  └─ User: priya → Roles: [Basic User, sindhiapp-rider-manager]

  Verification:
  └─ Each user has correct roles ✓
```

### PHASE 3: TESTING

```
□ Test each role's access

  For System Operator (Ashish):
  ├─ Login as ashish@sindhiapp.local
  ├─ Can see "Selling" module? ✓
  ├─ Can see "Order"? ✓
  ├─ Can create new Order? ✓ (button visible)
  ├─ Can edit Order? ✓ (edit mode enabled)
  ├─ Can submit Order? ✓ (submit button visible)
  ├─ Can see Customer? ✓ (read-only)
  ├─ Can see Item? ✓ (read-only)
  ├─ Cannot see "Delivery" module? ✓ (hidden)
  ├─ Cannot see "Accounting" module? ✓ (hidden)
  └─ Logout

  For Pharmacist (Akshit):
  ├─ Login as akshit@sindhiapp.local
  ├─ Can see Order? ✓
  ├─ Can edit Order? ✓
  ├─ Cannot create Order? ✓ (button not visible)
  ├─ Cannot submit Order? ✓ (button not visible)
  ├─ Can create Stock Entry? ✓ (for extraction)
  ├─ Can see Item? ✓
  ├─ Cannot see Customer? ✓ (not visible)
  └─ Logout

  For Packer (Gaurav):
  ├─ Login as gaurav@sindhiapp.local
  ├─ Can see Order (read-only)? ✓
  ├─ Can open Delivery Tracker? ✓
  ├─ Can create Delivery Tracker? ✓
  ├─ Cannot edit Order? ✓ (no edit button)
  └─ Logout

  For Rider Manager (Priya):
  ├─ Login as priya@sindhiapp.local
  ├─ Can see Order? ✓
  ├─ Can edit Order? ✓
  ├─ Can see Delivery Tracker? ✓
  ├─ Can create Payment Entry? ✓
  ├─ Cannot create Order? ✓ (no button)
  └─ Logout

□ Test workflow actions
  ├─ System Operator can click "Verify & Place Order"? ✓
  ├─ Pharmacist can click "Accept Order"? ✓
  ├─ Packer CANNOT see workflow buttons? ✓
  ├─ Rider Manager can click "Dispatch" & "Deliver"? ✓
  └─ Workflow transitions work correctly? ✓

□ Test API calls (if applicable)
  ├─ System Operator can call Order API? ✓
  ├─ Pharmacist cannot submit Order via API? ✓
  ├─ Error message on permission denial clear? ✓
  └─ Audit log records who accessed what? ✓

□ Test data isolation
  ├─ Packer cannot see customer email? ✓
  ├─ Each role only sees its allowed fields? ✓
  └─ Sensitive data protected? ✓
```

### PHASE 4: DEPLOYMENT & DOCUMENTATION

```
□ Documentation
  ├─ Document role definitions
  ├─ Document permission mapping
  ├─ Create quick reference guide
  ├─ Document access procedures
  └─ Store in version control

□ Team training
  ├─ Train System Operators on order creation
  ├─ Train Pharmacists on order acceptance
  ├─ Train Packer on delivery tracking
  ├─ Train Rider Manager on dispatch/delivery
  └─ Provide quick reference cards

□ Go live
  ├─ Notify all users of new roles
  ├─ Share login credentials securely
  ├─ All users test their access
  ├─ Monitor first week for issues
  └─ Be ready to adjust permissions if needed

□ Ongoing maintenance
  ├─ Monitor access logs
  ├─ Review permission violations
  ├─ Update permissions as roles change
  ├─ Quarterly access review
  └─ Document all changes
```

---

# PART 8: BEST PRACTICES & SCALABILITY

## 8.1 Principle: Least Privilege Access

```
DEFINITION:
Each user gets MINIMUM permissions needed for their job.

Why Important?
├─ Security (if account hacked, limited damage)
├─ Data Privacy (sensitive data protected)
├─ Compliance (meets regulatory requirements)
└─ Accident prevention (can't accidentally delete)

Implementation:

WRONG ❌
└─ Give all users "Admin" role
└─ Everyone can do everything
└─ Anyone can see anyone's data
└─ Impossible to track who did what

RIGHT ✅
├─ System Operator:
│  └─ Can create & submit orders, see customer names
│  └─ Cannot see payment info, cannot accept orders
│
├─ Pharmacist:
│  └─ Can see order items, accept orders, manage inventory
│  └─ Cannot create orders, cannot see customer email
│
├─ Packer:
│  └─ Can see what to pack, update delivery tracker
│  └─ Cannot edit orders, cannot see customer data
│
└─ Rider Manager:
   └─ Can see delivery tracking, customer address, edit delivery
   └─ Cannot create orders, cannot see inventory, cannot see payment details
```

## 8.2 Role Hierarchy

```
NOT RECOMMENDED: Role Inheritance
├─ Frappe doesn't support real inheritance
├─ Can cause confusion
└─ Better to be explicit

RECOMMENDED: Role Composition
├─ Create atomic roles (do one thing well)
├─ Assign multiple roles if needed
├─ Clear combined permissions

EXAMPLE:

Atomic Roles:
├─ "sysop-order-creator" (can create orders)
├─ "sysop-customer-viewer" (can see customers)
├─ "pharm-order-acceptor" (can accept orders)
├─ "pharm-inventory-manager" (can manage stock)
└─ [etc.]

Complex Roles (if needed):
├─ "sindhiapp-system-operator"
│  └─ = sysop-order-creator + sysop-customer-viewer
│
└─ "sindhiapp-pharmacist"
   └─ = pharm-order-acceptor + pharm-inventory-manager

OR just one per role (simpler):
├─ "sindhiapp-system-operator" (all permissions needed)
├─ "sindhiapp-pharmacist" (all permissions needed)
└─ [etc.]
```

## 8.3 Scaling: Adding New Roles

```
SCENARIO: 6 months later, need new role "Quality Checker"

Add without breaking existing setup:

Step 1: Update Excel
├─ Add role to Sheet 1: "Quality Checker" (sindhiapp-qc)
├─ Add permissions to Sheet 2
│  └─ QC can read Order, read Item, write Order (add notes)
└─ Save

Step 2: Create role in Frappe
├─ Create new role: sindhiapp-qc
├─ Add permissions from Excel
└─ Save

Step 3: Create new user
├─ Create user: qc@sindhiapp.local
├─ Assign role: sindhiapp-qc
└─ Save

Step 4: Test
└─ QC can only do what they're supposed to

BENEFIT:
└─ No changes to existing roles
└─ No changes to code
└─ Just added new role and user
└─ Simple & controlled
```

## 8.4 Avoid Common Mistakes

```
MISTAKE 1: Hardcoding Role Names
❌ WRONG:
   if (frappe.session.user_roles.contains("system-operator")) {
      allow_create_order();
   }

✅ RIGHT:
   Check Frappe permission system directly
   Frappe automatically hides buttons based on role

---

MISTAKE 2: Storing Permissions in Code
❌ WRONG:
   // In Python
   ROLE_PERMISSIONS = {
      "system-operator": {
         "Order": ["create", "read", "write"],
         "Item": ["read"]
      }
   }

✅ RIGHT:
   Store in Frappe Role DocType
   Update via UI, not code
   Easier to change without deploying

---

MISTAKE 3: Duplicate Permission Definitions
❌ WRONG:
   Define permissions in:
   ├─ Excel Sheet
   ├─ Frappe Role
   ├─ Custom Code
   └─ Database directly
   (Now have 4 sources of truth!)

✅ RIGHT:
   Single source: Frappe Role DocType
   Excel is backup/documentation
   Keep in sync

---

MISTAKE 4: Not Testing Permissions
❌ WRONG:
   ├─ Create roles
   ├─ Assign users
   └─ Go live without testing
   └─ Users complain later

✅ RIGHT:
   ├─ Create roles
   ├─ Test each role thoroughly
   ├─ Test edge cases
   ├─ Get approval
   └─ Then go live

---

MISTAKE 5: Not Documenting Permissions
❌   WRONG:
   └─ No one knows who has access to what

✅ RIGHT:
   ├─ Document in Excel (backup)
   ├─ Document in comments/README
   ├─ Create quick reference guide
   └─ Share with team
```

## 8.5 Audit & Monitoring

```
WHAT TO MONITOR:

1. PERMISSION VIOLATIONS
   └─ When user tries denied action:
   ├─ Log who, what, when
   ├─ Log error message
   ├─ Alert if pattern of violations
   └─ Investigate potential security issue

2. PRIVILEGE ESCALATION
   └─ If user suddenly has new permissions
   ├─ Who granted it? When?
   ├─ Was it authorized?
   └─ Audit trail

3. ACCESS PATTERNS
   └─ What data does each role access?
   ├─ Is it expected?
   ├─ Report unusual access
   └─ Quarterly access review

setup:
Frappe Auto-Logs:
├─ Document creation/modification
├─ Who made the change
├─ Timestamp
└─ Before/after values

Review Regularly:
├─ Monthly: Permission violations
├─ Quarterly: Access patterns
├─ Annually: Complete access review
└─ Document findings
```

---

# PART 9: TROUBLESHOOTING GUIDE

## 9.1 Common Issues

```
ISSUE 1: User Cannot See Doctype
├─ Symptom: User says "Order" menu not showing
├─ Cause: Missing "read" permission for Order
│
├─ Diagnosis:
│  ├─ Login as that user
│  ├─ Check if module visible
│  ├─ Go to Frappe Desk → Role
│  ├─ Check user's role
│  ├─ Check role's permissions for that doctype
│
└─ Solution:
   ├─ Add permission: Doctype=Order, Read=1
   ├─ Save role
   ├─ User logout & login
   └─ Now should see menu

---

ISSUE 2: User Cannot Create/Edit Document
├─ Symptom: "Create" or "Edit" button not showing
├─ Cause: Missing "create" or "write" permission
│
├─ Diagnosis:
│  ├─ Check role's permission for that doctype
│  ├─ Verify create=1 (if creating)
│  ├─ Verify write=1 (if editing)
│
└─ Solution:
   ├─ Update role: Add create=1 or write=1
   ├─ Save role
   ├─ User logout & login
   └─ Now should see button

---

ISSUE 3: User Can See But Cannot Edit Specific Field
├─ Symptom: User sees doctype but field is read-only
├─ Cause: Field-level permission restricts write
│
├─ Diagnosis:
│  ├─ Go to Doctype form customization
│  ├─ Check field's "Read Only" setting
│  ├─ Check if role has write permission
│
└─ Solution:
   ├─ Update field: Change read-only setting
   ├─ Or update role: Add write permission
   ├─ User logout & login

---

ISSUE 4: Permission Denied Error on API Call
├─ Symptom: API returns "402 Permission Denied"
├─ Cause: User doesn't have permission for that action
│
├─ Diagnosis:
│  ├─ Check which action: create, read, write, submit?
│  ├─ Check user's role
│  ├─ Check role's permission for doctype
│
└─ Solution:
   ├─ Add missing permission to role
   ├─ Or verify user has correct role assigned
   ├─ Test again

---

ISSUE 5: Role Created but Not Appearing in User Form
├─ Symptom: Admin creates role, can't find it in user.roles dropdown
├─ Cause: Role DocType not saved properly or cached
│
├─ Diagnosis:
│  ├─ Go to Role list
│  ├─ Is new role there?
│  ├─ Is it enabled (not disabled)?
│
└─ Solution:
   ├─ Clear Frappe cache: Setup → System Settings → Clear Cache
   ├─ Or reload page
   ├─ Role should now appear
```

## 9.2 Debug Checklist

```
When permissions not working:

□ Is user account ENABLED?
  └─ Go to User form, check "enabled" checkbox

□ Is role ACTIVE (not disabled)?
  └─ Go to Role form, check "disabled" checkbox

□ Is role ASSIGNED to user?
  └─ Go to User → Roles table → Is role there?

□ Does role have correct PERMISSIONS?
  └─ Go to Role → Permissions table
  └─ Does doctype have create/read/write/submit set correctly?

□ Did user LOGOUT & LOGIN (to refresh cache)?
  └─ Old permissions cached in session
  └─ Fresh login picks up new permissions

□ Is cache cleared?
  └─ Setup → System Settings → Clear Cache
  └─ Or browser cache (Ctrl + Shift + R)

□ Is basic_user role assigned?
  └─ All users need "Basic User" role as minimum

□ Are there USER-SPECIFIC permissions?
  └─ Setup → Users & Permissions → User Block List
  └─ User might be blocked in specific doctype
```

---

# 🎓 SUMMARY

## What You Now Understand:

✅ **User Creation**: How to create users and structure their roles
✅ **Role Management**: How to define roles (4 approaches)
✅ **Permissions System**: How to map doctypes to role permissions
✅ **Excel Integration**: How to use Excel as source of truth
✅ **Access Control**: Complete flow from login to action
✅ **Best Practices**: Avoid mistakes, ensure security, scale easily
✅ **Troubleshooting**: Debug common permission issues

## Key Takeaways:

1. **User → Role → Permissions → Action**
   - Each user has roles
   - Each role has permissions
   - Frappe enforces automatically

2. **Recommended Approached**
   - Manual setup for first-time roles
   - Configuration DocType for scalability
   - Excel as backup/documentation

3. **Frappe Handles Everything**
   - Once roles created and assigned
   - Frappe automatically:
     - Hides buttons user can't access
     - Checks permissions on API calls
     - Enforces at database level
   - You just define roles, Frappe enforces

4. **No Code Changes Needed**
   - All configuration in Frappe UI
   - No hardcoding
   - No custom permission logic needed

---

## Next Steps:

1. **Design phase**: Map your team → roles → permissions
2. **Setup phase**: Create roles & users in Frappe
3. **Testing phase**: Verify each role's access
4. **Deployment**: Go live with confidence
5. **Maintenance**: Monitor & adjust as needed

---

**This guidance is complete and production-ready!**

*Remember: Frappe handles permissions. You just need to define roles correctly.*

---

End of Guidance Document