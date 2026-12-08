# 📇 SINDHIAPP TEAM QUICK REFERENCE CARD
**Print & Laminate for Team Desk**

---

## 👤 YOUR ROLE & RESPONSIBILITIES

### 🟢 SYSTEM OPERATOR (Ashish, Vrinda, Mansi)
```
YOU ARE: Order Punching & Customer Connect
YOUR MISSION: Receive prescription → Create order → Verify → Place

YOUR DAILY STEPS:
1. Receive prescription via: WA / App / DoubleClick
2. ✅ Verify: Medicines readable, quantity clear
3. Create order in Frappe with all details
4. Call customer: Confirm price, dosage, availability
5. Click: "Verify & Place Order" button
6. ✅ Done! Order goes to Pharmacist

YOUR FRAPPE ACCESS:
✅ Can: Create orders, Edit order items, Submit orders
❌ Cannot: Edit inventory, Accept orders, Dispatch delivery

WORKFLOW BUTTON: "Verify & Place Order"
└─ Transitions: Payment Pending → Order Placed
```

---

### 🔵 PHARMACIST (Akshit, Yash, Lavish)
```
YOU ARE: Medicine Verification & Extraction Expert
YOUR MISSION: Receive order → Check stock → Extract medicines → Accept

YOUR DAILY STEPS:
1. See new order notification in Frappe
2. ✅ Check availability: Search Bin for each medicine
3. Extract medicines from shelf
4. ✅ Verify: Quantity matches order
5. Send medicines to Packing team (Gaurav)
6. Click: "Accept Order" button in Frappe
7. ✅ Done! Order goes to Packing

YOUR FRAPPE ACCESS:
✅ Can: View orders, Edit orders (notes), Check inventory
❌ Cannot: Create orders, Submit orders, Dispatch delivery

WORKFLOW BUTTON: "Accept Order"
└─ Transitions: Order Placed → Order Accepted
```

---

### 🟡 PACKER (Gaurav)
```
YOU ARE: Order Packing & Preparation Master
YOUR MISSION: Receive medicines → Verify → Pack securely → Prepare delivery

YOUR DAILY STEPS:
1. Receive medicines from Pharmacist (Akshit/Yash/Lavish)
2. ✅ Verify: All medicines match delivery slip
3. Pack securely in box/bag (sealed if needed)
4. Add medicines list inside package
5. Update Delivery Tracker in Frappe (medicines description, weight)
6. Mark as "Ready" in Delivery Tracker
7. ✅ Done! Package ready for Priya (Rider Manager)

YOUR FRAPPE ACCESS:
✅ Can: Create Delivery Tracker, View order details
❌ Cannot: Create orders, Modify order details, Accept orders

NO WORKFLOW BUTTON: You don't perform workflow actions
└─ Workflow handled automatically by system
```

---

### 🔴 RIDER MANAGER (Priya)
```
YOU ARE: Delivery & Payment Collection Master
YOUR MISSION: Dispatch → Track → Deliver → Collect payment

YOUR DAILY STEPS:
1. Receive packed orders from Packing team (Gaurav)
2. ✅ Verify: Package sealed, address correct
3. Assign to available delivery rider
4. Click: "Dispatch Order" button
   └─ Order goes to: In Process → Out For Delivery
5. ✅ Customer notified: "Order is Out For Delivery"
6. Receive order back from rider (after delivery)
7. ✅ If COD: Collect payment from rider
8. Click: "Mark Delivered" button
   └─ Order goes to: Out For Delivery → Delivered
9. ✅ Customer notified: "Order Delivered"
10. Update cash register with COD amount

YOUR FRAPPE ACCESS:
✅ Can: Edit orders, Create delivery tracker, Collect payments
❌ Cannot: Create orders, Accept orders, Check inventory

WORKFLOW BUTTONS:
├─ "Dispatch Order" (In Process → Out For Delivery)
└─ "Mark Delivered" (Out For Delivery → Delivered)
```

---

## 🎯 WORKFLOW STATE TRACKER

```
┌─────────────────────────────────────────────────────────────────┐
│                    ORDER STATUS FLOW                             │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│   💻 SYSTEM OPERATOR          🟢 ASHISH/VRINDA/MANSI            │
│      ↓                                                            │
│   📲 Creates Order                                               │
│      ↓                                                            │
│   ✅ Submit → "Verify & Place Order" (Workflow Button)          │
│      ↓                                                            │
│   🔵 PHARMACIST               🟢 AKSHIT/YASH/LAVISH            │
│      ↓                                                            │
│   📋 Sees in My Queue                                            │
│      ↓                                                            │
│   💊 Checks Stock → Extracts Medicines                          │
│      ↓                                                            │
│   ✅ Submit → "Accept Order" (Workflow Button)                  │
│      ↓                                                            │
│   🟡 PACKER                   🟢 GAURAV                          │
│      ↓                                                            │
│   📦 Receives Medicines                                          │
│      ↓                                                            │
│   ✨ Packs Order (No workflow button - manual process)          │
│      ↓                                                            │
│   🔴 RIDER MANAGER            🟢 PRIYA                          │
│      ↓                                                            │
│   📍 Receives Packed Order                                       │
│      ↓                                                            │
│   ✅ Submit → "Dispatch Order" (Workflow Button)                │
│      ↓                                                            │
│   🚗 Rider Delivers                                              │
│      ↓                                                            │
│   💰 Collects Payment (if COD)                                   │
│      ↓                                                            │
│   ✅ Submit → "Mark Delivered" (Workflow Button)                │
│      ↓                                                            │
│   🎉 ORDER COMPLETE!                                             │
│      ↓                                                            │
│   👥 Customer can now Review & Rate Order                        │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## 🖥️ FRAPPE NAVIGATION QUICK LINKS

**For System Operators:**
```
Frappe Desk Menu:
├─ Selling
│  └─ Order (List view shows all orders)
│     └─ Click order → Edit → Add items → "Verify & Place Order"
├─ Setup
│  └─ Customer (View customer details)
└─ Inventory
   └─ Item (Check medicine names, prices)
```

**For Pharmacists:**
```
Frappe Desk Menu:
├─ Selling
│  └─ Order (List view shows "Order Placed" orders)
│     └─ Click order → "Accept Order" button
├─ Stock
│  └─ Bin (Search medicine code → See available quantity)
└─ Setup
   └─ Item (View medicine details)
```

**For Packer:**
```
Frappe Desk Menu:
├─ Delivery
│  └─ Delivery Tracker (Create new for packing status)
│     └─ Update medicines description, weight, status
└─ Selling
   └─ Order (View what to pack - READ ONLY)
```

**For Rider Manager:**
```
Frappe Desk Menu:
├─ Selling
│  ├─ Order (List view - filter by status)
│  │  └─ "Dispatch Order" or "Mark Delivered" buttons
│  └─ Delivery Partner (Assign riders)
├─ Delivery
│  └─ Delivery Tracker (Track delivery status)
├─ Setup
│  └─ Rider (View list of delivery riders)
└─ Accounting
   └─ Payment Entry (Record COD payments)
```

---

## 📱 NOTIFICATIONS YOU'LL RECEIVE

```
SYSTEM OPERATOR gets notified:
├─ When payment is received (order ready to verify)
└─ When operator action is needed

PHARMACIST gets notified:
├─ When new order is placed (ready to accept)
└─ When medicines are extracted (ready for packing)

PACKER gets notified:
├─ When order is accepted (ready to pack)
└─ When rider is assigned (ready for dispatch)

RIDER MANAGER gets notified:
├─ When order is packed (ready to dispatch)
├─ When delivery is complete (ready to mark delivered)
└─ When payment needs to be recorded

CUSTOMER gets notified:
├─ When order is accepted 📲
├─ When order is being packed/processed 📲
├─ When order is out for delivery 📲
├─ When order is delivered 📲
└─ Can then review & rate order ⭐
```

---

## ⚠️ COMMON ISSUES & FIXES

**Issue: Can't see the order?**
```
✅ Solution:
├─ Refresh page (Ctrl + Shift + R)
├─ Check filter (Orders filtered by status?)
└─ Ask admin if permissions changed
```

**Issue: Workflow button not showing?**
```
✅ Solution:
├─ Check order status (button only shows in correct state)
├─ Check if order already processed by you
├─ Try logging out & back in
└─ If still missing, contact admin
```

**Issue: Can't save order changes?**
```
✅ Solution:
├─ Check if you have "Write" permission
├─ Fill all required fields (asterisk *)
├─ Don't submit if you don't need to
└─ If error says "Permission denied", contact admin
```

**Issue: Order not saving medicines?**
```
✅ Solution:
├─ Check if Item exists (search by code/name)
├─ Fill medicine name, quantity, price
├─ Add row again if error occurs
└─ Save order first, then add items
```

---

## 📞 WHEN TO CONTACT ADMIN

```
📧 Contact Admin (with order ID) when:
├─ Technical error (500, page broken)
├─ Permission denied (cannot create/edit)
├─ Feature not working (button disappeared)
├─ System not responding (slow/frozen)
├─ Data missing or corrupted
└─ Need training on new feature

NOT needed:
├─ Workflow questions → Ask trainer
├─ Responsibility questions → Ask manager
├─ How to use feature → Check this guide
└─ Why order status changed → Check workflow guide
```

---

## 🔑 YOUR LOGIN CREDENTIALS

```
📧 Email: [Your email - e.g., ashish@sindhiapp.local]
🔐 Password: [Check welcome email you received]

⚠️ IMPORTANT:
├─ ✅ Change password on first login
├─ ❌ Don't share password with anyone
├─ ✅ Logout when leaving computer
└─ 🔄 If forgot password, ask admin
```

---

## 🎯 RULES TO REMEMBER

```
✅ DO:
├─ Submit orders when asked (workflow progression)
├─ Add clear notes in order comments
├─ Notify next person when your work is done
├─ Check order details twice before submitting
└─ Log out when done for the day

❌ DON'T:
├─ Edit orders after someone else processed them
├─ Submit orders you're not supposed to
├─ Delete or modify customer phone numbers
├─ Skip any workflow step
└─ Override system by direct database editing
```

---

## 🎓 QUICK LEARNING

**First Day Checklist:**
```
□ Receive login credentials
□ Successfully login to Frappe
□ See my assigned role in sidebar
□ Find my main doctype (Order/Delivery Tracker)
□ Read this Quick Reference Card fully
□ Ask trainer about my specific workflow
□ Complete 1 practice order/task
```

**First Week Checklist:**
```
□ Completed 10+ orders/tasks
□ Know how to handle common errors
□ Know who to contact for help
□ Understand notification system
□ Comfortable with full workflow
```

---

## 🆘 EMERGENCY CONTACTS

```
📱 EMERGENCY (System Down):
└─ Admin: [Admin Phone/Email]

🐛 BUG REPORT:
├─ What happened?
├─ What were you doing?
├─ Order ID affected
└─ Screenshot of error

❓ QUESTION:
├─ Check this card first
├─ Then check full guide
├─ Then ask trainer
└─ Then contact admin
```

---

## 📊 TODAY'S CHECKLIST TEMPLATE

**System Operator Checklist:**
```
□ Morning: Check for pending prescriptions
□ Create all orders from list
□ Call customers to verify prices
□ Submit all orders by 2:00 PM
□ Log pending orders in tracker
□ End of day: Handover list to pharmacist
```

**Pharmacist Checklist:**
```
□ Morning: Check new orders (Order Placed)
□ Check stock availability
□ Extract all medicines
□ Accept all orders
□ End of day: Hand over to packer
```

**Packer Checklist:**
```
□ Morning: Check accepted orders (Order Accepted)
□ Pack medicines securely
□ Add packing slip & list
□ Update Delivery Tracker
□ End of day: Prepare for dispatch
```

**Rider Manager Checklist:**
```
□ Morning: Check packed orders ready to dispatch
□ Review delivery addresses
□ Assign to riders
□ Click "Dispatch Order"
□ Afternoon: Receive delivered orders
□ Collect COD payments
□ Click "Mark Delivered"
□ Update cash register
□ End of day: Reconcile payments
```

---

## 🏆 SUCCESS METRICS

**System Operator:**
- ✅ 100% orders submitted with correct items
- ✅ 95%+ customer calls completed successfully
- ✅ Zero food contamination issues
- ✅ All orders placed by end of day

**Pharmacist:**
- ✅ 99%+ stock accuracy (no out-of-stock surprises)
- ✅ 100% orders accepted same day
- ✅ Zero medicine extraction errors
- ✅ All deliveries on time

**Packer:**
- ✅ 100% orders packed securely
- ✅ 100% packing slips accurate
- ✅ Zero damaged packages
- ✅ Ready for dispatch on schedule

**Rider Manager:**
- ✅ 100% deliveries completed
- ✅ 99%+ payment collection success
- ✅ 100% orders marked delivered
- ✅ 100% cash reconciliation

---

**Print this → Laminate it → Keep at your desk!**

**Last Updated:** 2026-04-08
**Version:** 1.0
**Status:** Ready to Use ✅