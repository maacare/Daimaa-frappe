# 🔄 ORDER WORKFLOW ACTIONS & STATE TRANSITIONS GUIDE
**Date:** 2026-04-08 | **Version:** 1.0

---

## 📊 CURRENT ORDER WORKFLOW STATES

```
┌──────────────────────────────────────────────────────────────────────┐
│                    ORDER WORKFLOW STATE MACHINE                      │
├──────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  DRAFT → PAYMENT PENDING → ORDER PLACED → ORDER ACCEPTED            │
│                   ↓           ↓              ↓                       │
│              [Auto-Trans]  [Op Verifies] [Pharm Accepts]            │
│                                                                      │
│  → IN PROCESS → OUT FOR DELIVERY → DELIVERED                        │
│     ↓               ↓                ↓                               │
│  [Packing]    [Rider Assigned]   [Final]                           │
│                                                                      │
└──────────────────────────────────────────────────────────────────────┘
```

---

## 🎯 ROLE-BASED WORKFLOW ACTIONS

### SYSTEM OPERATOR: ORDER PUNCHING & VERIFICATION

**Allowed States:** Payment Pending → Order Placed

**When to Perform Action:**
1. Operator receives prescription/order from customer via:
   - WhatsApp
   - Mobile App
   - DoubleClick (auto-extracted)

2. Operator verifies:
   - ✅ All medicines are legible
   - ✅ Dosage is clear
   - ✅ Quantity matches prescription
   - ✅ Customer address is correct

3. **Action: Submit Order** (Payment Pending → Order Placed)
   - System automatically transitions COD and post-payment Razorpay orders
   - Operator manually confirms order is correctly extracted
   - Operator clicks "Order Placed" button in workflow

**UI Location in Frappe:**
```
Order Form → [Workflow] → "Verify & Place Order" button
```

**In Code (custom_doc_events.py):**
```python
# Lines 83-90 in custom_doc_events.py
if order.payment_mode == "Cash On Delivery" and order.workflow_state == "Payment Pending":
    order.workflow_state = "Order Placed"
    order.save(ignore_permissions=True)
elif order.payment_mode == "Razorpay" and order.workflow_state == "Payment Pending":
    if doc.razorpay_payment_status == "Captured" or doc.razorpay_payment_status == "Authorized":
        order.workflow_state = "Order Placed"
        order.save(ignore_permissions=True)
```

**What Happens:**
- ✅ Order moves to Pharmacist queue
- ✅ Pharma Notification sent (optional)
- ✅ Order cannot be edited by operator anymore
- ✅ Pharmacist sees order in their queue

---

### PHARMACIST: MEDICINE VERIFICATION & EXTRACTION

**Allowed States:** Order Placed → Order Accepted

**When to Perform Action:**
1. Pharmacist receives order notification (after operator places order)

2. Pharmacist performs:
   - ✅ Reads medicine list from order
   - ✅ Checks availability in Bin (inventory)
   - ✅ Extracts medicines from shelves
   - ✅ Verifies quantity extracted matches order
   - ✅ Sends medicines to packing team with delivery slip

3. **Action: Accept Order** (Order Placed → Order Accepted)
   - Pharmacist clicks "Accept Order" button in workflow
   - System confirms medicines are available
   - Order moves to packing queue

**UI Location in Frappe:**
```
Order Form → [Workflow] → "Accept Order" button
```

**Permissions:**
```
Doctype: Order
├─ Read: ✅ (Can see all orders)
├─ Write: ✅ (Can add notes)
├─ Create: ❌ (Cannot create new orders)
├─ Submit: ❌ (Cannot submit without being operator)
└─ Amend: ❌ (Cannot amend submitted orders)

Doctype: Stock Entry
├─ Create: ✅ (Can create stock pull entries)
└─ Submit: ✅ (Can submit to record inventory deduction)
```

**Code Reference (custom_doc_events.py lines 94-102):**
```python
if doc.workflow_state == "Order Accepted":
    notifi = frappe.new_doc('Pharma Notification')
    notifi.customer_id = doc.customer_id
    notifi.appontment_id = doc.name
    notifi.doctype_name = doc.doctype
    notifi.date = date.today()
    notifi.title = "Order Accepted"
    notifi.message = "Hi "+customer+", Your "+ doc.name +" Has Been Accepted."
    notifi.save(ignore_permissions=True)
```

**What Happens:**
- ✅ Pharma Notification sent to customer
- ✅ System records "Order Accepted" timestamp
- ✅ Order moves to packing queue
- ✅ Cannot be moved back to previous state

---

### PACKER: ORDER PREPARATION

**Allowed States:** Order Accepted → In Process (No direct workflow action)

**Responsibility:**
1. Packer receives order details with medicines from pharmacist

2. Packer performs:
   - ✅ Receives medicines from pharmacist
   - ✅ Verifies medicines match order slip
   - ✅ Packs medicines securely in box/bag
   - ✅ Adds medicines list inside package
   - ✅ Prepares for delivery handover
   - ✅ Updates Delivery Tracker with packing status

3. **Action: Create Delivery Tracker Entry**
   - Packer updates "Delivery Tracker" form (not Order form)
   - Records: Medicines description, package weight, special instructions
   - Status: Mark package as "Ready"

**UI Location in Frappe:**
```
Frappe Desk → Delivery Tracker → [Create/Edit]
└─ No workflow action on Order form
```

**Permissions:**
```
Doctype: Order
├─ Read: ✅ (Can see order details)
├─ Write: ❌ (Cannot edit order)
├─ Create: ❌ (Cannot create orders)
└─ Submit: ❌ (Cannot submit)

Doctype: Delivery Tracker
├─ Create: ✅ (Can create new delivery tracker)
├─ Write: ✅ (Can update tracking details)
└─ Submit: ✅ (Can submit when ready)
```

**What Happens:**
- ✅ Delivery Tracker created/updated
- ✅ Package moved to delivery handover area
- ✅ System ready for next stage

---

### RIDER MANAGER: DISPATCH & DELIVERY

**Allowed States:** In Process → Out For Delivery → Delivered

#### **ACTION 1: DISPATCH ORDER** (In Process → Out For Delivery)

**When to Perform:**
1. Rider Manager receives packed orders from packing team

2. Rider Manager performs:
   - ✅ Verifies package seal and condition
   - ✅ Verifies delivery address with order
   - ✅ Assigns delivery to available rider
   - ✅ Hands package to rider
   - ✅ Updates delivery tracker with rider info

3. **Action: Mark "Out For Delivery"**
   - Rider Manager clicks "Dispatch" button on Order form
   - System transitions: In Process → Out For Delivery
   - Order status updated in mobile app (customer notified)

**UI Location:**
```
Order Form → [Workflow] → "Dispatch" button
```

**Permissions:**
```
Doctype: Order
├─ Write: ✅ (Can edit delivery notes)
└─ Submit: ❌ (Cannot submit)

Doctype: Delivery Tracker
├─ Create: ✅ (Can create)
├─ Write: ✅ (Can update rider assignments)
└─ Submit: ✅ (Can submit)

Doctype: Rider
├─ Read: ✅ (Can see driver/rider list)
└─ Write: ✅ (Can assign to orders)
```

**Code Location (custom_doc_events.py lines 114-124):**
```python
elif doc.workflow_state == "Out For Delivery":
    notifi = frappe.new_doc('Pharma Notification')
    notifi.customer_id = doc.customer_id
    notifi.appontment_id = doc.name
    notifi.doctype_name = doc.doctype
    notifi.date = date.today()
    notifi.title = "Out For Delivery"
    notifi.message = "Hi "+customer+", Your "+ doc.name +" Is Out For Delivery."
    notifi.save(ignore_permissions=True)
    frappe.db.commit()
```

**What Happens:**
- ✅ Customer notified: "Order is Out For Delivery"
- ✅ Rider information shared with customer (if configured)
- ✅ Real-time tracking available (if GPS integrated)
- ✅ Order cannot be cancelled

#### **ACTION 2: MARK AS DELIVERED** (Out For Delivery → Delivered)

**When to Perform:**
1. Rider delivers package to customer address

2. Rider Manager performs (after rider handover):
   - ✅ Verifies delivery completion from rider
   - ✅ If COD: Receives payment from rider
   - ✅ Marks order as delivered in system
   - ✅ Records payment received

3. **Action: Mark "Delivered"**
   - Rider Manager clicks "Mark Delivered" button on Order form
   - System transitions: Out For Delivery → Delivered
   - Final order status updated

**UI Location:**
```
Order Form → [Workflow] → "Mark Delivered" button
```

**Permissions:**
```
Doctype: Order
├─ Write: ✅ (Can mark delivered)
└─ Submit: ❌

Doctype: Payment Entry
├─ Create: ✅ (Can record COD payment)
└─ Submit: ✅ (Can submit payment)
```

**Code Location (custom_doc_events.py lines 125-134):**
```python
elif doc.workflow_state == "Delivered":
    notifi = frappe.new_doc('Pharma Notification')
    notifi.customer_id = doc.customer_id
    notifi.appontment_id = doc.name
    notifi.doctype_name = doc.doctype
    notifi.date = date.today()
    notifi.title = "Delivered"
    notifi.message = "Hi "+customer+", Your "+ doc.name +" Has Been Delivered."
    notifi.save(ignore_permissions=True)
```

**What Happens:**
- ✅ Customer notification: "Order Delivered"
- ✅ Order completion timestamp recorded
- ✅ Referral rewards triggered (if applicable)
- ✅ Customer can leave feedback/review
- ✅ Order appears in completed orders list

---

## 🚫 PREVENTED TRANSITIONS

### System Operator CANNOT:
```
❌ Move order to "Order Accepted" (only pharmacist can)
❌ Move order to "In Process" (system/packing only)
❌ Move order to "Out For Delivery" (only rider manager can)
❌ Move order to "Delivered" (only rider manager can)
❌ Delete orders (only admin can)
```

### Pharmacist CANNOT:
```
❌ Create new orders (only system operator can)
❌ Submit orders (system auto-transitioning required)
❌ Move order to "In Process" (system automatic)
❌ Assign to riders (only rider manager can)
❌ Mark delivered (only rider manager can)
```

### Packer CANNOT:
```
❌ Create orders
❌ Edit orders
❌ Perform any workflow actions
❌ View customer data
❌ Access customer addresses
```

### Rider Manager CANNOT:
```
❌ Create orders
❌ Verify/accept orders (only pharmacist can)
❌ Access inventory (only pharmacist can)
❌ Delete orders (only admin can)
```

---

## 📋 CONFIGURATION CHECKLIST

### Workflow Setup (Already Configured in Code)

- ✅ Order doctype has workflow attached
- ✅ States defined: Payment Pending → Order Placed → Order Accepted → In Process → Out For Delivery → Delivered
- ✅ Auto-transitions configured for payment modes (COD, Razorpay)
- ✅ Pharma Notifications trigger on each state change
- ✅ Referral rewards process on delivery

### Role Permissions Setup (To Be Configured)

- [ ] sindhiapp-system-operator: Can submit orders
- [ ] sindhiapp-pharmacist: Can write/edit orders but not submit
- [ ] sindhiapp-packer: Read-only orders, full access to delivery tracker
- [ ] sindhiapp-rider-manager: Can update orders and submit delivery tracker

### Testing Checklist

- [ ] Create test order as System Operator
- [ ] Verify order appears for Pharmacist
- [ ] Pharmacist accepts order
- [ ] Verify Packer can see delivery tracker
- [ ] Rider Manager can mark dispatched
- [ ] Rider Manager can mark delivered
- [ ] Customer receives all notifications
- [ ] Final order status is "Delivered"

---

## 🔍 PERMISSION VALIDATION REFERENCE

**For Custom Doctype Permissions in Roles:**

```
Create:  Can create new documents
Read:    Can view documents (list & form)
Write:   Can edit documents (fields)
Submit:  Can submit documents (workflow actions)
Amend:   Can amend submitted documents
```

**Example: sindhiapp-system-operator Role**
```
Order:
├─ Create: 0  ← Cannot create from scratch (created by mobile app)
├─ Read: 1    ← Can see orders
├─ Write: 1   ← Can edit order items/notes
├─ Submit: 1  ← Can submit (perform workflow action)
└─ Amend: 0   ← Cannot amend after submission

Order Item:
├─ Create: 1  ← Can add items to order
└─ Write: 1   ← Can edit items
```

---

## 🐛 WORKFLOW TROUBLESHOOTING

### Issue: "Workflow action button not showing"

**Possible Causes:**
1. User doesn't have "Submit" permission on Order
2. Order is in a state where no further transitions are allowed
3. User role not properly assigned

**Solution:**
- Check user's role assignments
- Verify role has "Submit" permission on Order doctype
- Verify order's current workflow_state

### Issue: "Permission denied" when trying to accept order (Pharmacist)

**Possible Causes:**
1. Role missing "Write" permission on Order
2. Role missing appropriate workflow action
3. Order state is incorrect

**Solution:**
- Add "Write" permission to sindhiapp-pharmacist role for Order
- Verify sindhiapp-pharmacist role exists

### Issue: Order status not updating in mobile app

**Possible Cause:**
- Pharma Notification not created (check custom_doc_events.py)
- Mobile API not pulling latest order status

**Solution:**
- Check frappe.log for custom_doc_events errors
- Verify Pharma Notification doctype exists
- Restart Frappe: `bench restart`

---

## ✅ QUICK ACTION REFERENCE

| Action | Performer | FROM State | TO State | Doctype | Permission |
|--------|-----------|-----------|----------|---------|-----------|
| Verify & Place Order | System Operator | Payment Pending | Order Placed | Order | Submit |
| Accept Order | Pharmacist | Order Placed | Order Accepted | Order | Write |
| Mark Out For Delivery | Rider Manager | In Process | Out For Delivery | Order | Write |
| Mark Delivered | Rider Manager | Out For Delivery | Delivered | Order | Write |

---

**Document Version:** 1.0
**Last Updated:** 2026-04-08
**Workflow Version:** ERPNext Order Workflow
**Next Review:** 2026-05-08
