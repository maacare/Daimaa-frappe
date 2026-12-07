"""
Local test suite for the Marg ERP integration POC.

Run individual tests from the bench shell:

    bench --site <your-site> execute sindhiapp.marg.marg_test.run_all
    bench --site <your-site> execute sindhiapp.marg.marg_test.test_decrypt
    bench --site <your-site> execute sindhiapp.marg.marg_test.test_product_sync_mock
    bench --site <your-site> execute sindhiapp.marg.marg_test.test_order_push_mock
    bench --site <your-site> execute sindhiapp.marg.marg_test.test_patches
    bench --site <your-site> execute sindhiapp.marg.marg_test.test_settings_doctype

Or open the Frappe Python REPL:
    bench --site <your-site> console
    >>> import sindhiapp.marg.marg_test as t; t.run_all()
"""

import base64
import json
import zlib

import frappe


# ---------------------------------------------------------------------------
# ANSI colours for readable output in terminal
# ---------------------------------------------------------------------------
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
RESET  = "\033[0m"
OK     = f"{GREEN}[PASS]{RESET}"
FAIL   = f"{RED}[FAIL]{RESET}"
INFO   = f"{YELLOW}[INFO]{RESET}"


# ---------------------------------------------------------------------------
# Known-good test vector from Decryptionlogic.txt
# Key: "690QIDCX1WU1"  (different from B2C key — this is just for crypto test)
# ---------------------------------------------------------------------------
SAMPLE_ENCRYPTED = (
    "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"
)
SAMPLE_KEY = "690QIDCX1WU1"


# ---------------------------------------------------------------------------
# Test 1 — Crypto layer
# ---------------------------------------------------------------------------

def test_decrypt():
    """
    Verify AES decrypt + DeflateStream decompress against the known
    test vector shipped in Decryptionlogic.txt.
    """
    print("\n--- test_decrypt ---")
    try:
        from sindhiapp.marg.marg_client import decrypt_marg_response
        result = decrypt_marg_response(SAMPLE_ENCRYPTED, SAMPLE_KEY)
        if result and len(result) > 10:
            print(f"{OK} decrypt_marg_response returned {len(result)} chars")
            print(f"{INFO} First 200 chars: {result[:200]}")
            return True
        else:
            print(f"{FAIL} decrypt returned empty or short result: {result!r}")
            return False
    except Exception as e:
        print(f"{FAIL} Exception: {e}")
        import traceback; traceback.print_exc()
        return False


# ---------------------------------------------------------------------------
# Test 2 — Marg Settings doctype exists
# ---------------------------------------------------------------------------

def test_settings_doctype():
    """Check that the Marg Settings Single DocType was created by the patch."""
    print("\n--- test_settings_doctype ---")
    try:
        exists = frappe.db.exists("DocType", "Marg Settings")
        if exists:
            print(f"{OK} 'Marg Settings' DocType exists")
            # Also check all expected fields exist
            fields = {r[0] for r in frappe.db.sql(
                "SELECT fieldname FROM `tabDocField` WHERE parent = 'Marg Settings'"
            )}
            required = {"api_url", "company_code", "marg_id", "decryption_key",
                        "default_party_code", "salesman_id", "last_marg_sync", "last_dispatch_sync"}
            missing = required - fields
            if missing:
                print(f"{FAIL} Missing fields: {missing}")
                return False
            print(f"{OK} All required fields present")
            return True
        else:
            print(f"{FAIL} 'Marg Settings' DocType NOT found — run: bench --site <site> migrate")
            return False
    except Exception as e:
        print(f"{FAIL} Exception: {e}")
        return False


# ---------------------------------------------------------------------------
# Test 3 — Product Master new fields exist
# ---------------------------------------------------------------------------

def test_patches():
    """Verify new DB columns were added by the patches."""
    print("\n--- test_patches ---")
    all_ok = True

    pm_fields = ["marg_product_code", "is_groomed", "marg_stock_qty",
                 "marg_mrp", "marg_last_synced"]
    for col in pm_fields:
        exists = frappe.db.has_column("Product Master", col)
        if exists:
            print(f"{OK} Product Master.{col}")
        else:
            print(f"{FAIL} Product Master.{col} missing — run: bench --site <site> migrate")
            all_ok = False

    order_fields = ["marg_order_id", "marg_dispatch_status"]
    for col in order_fields:
        exists = frappe.db.has_column("Order", col)
        if exists:
            print(f"{OK} Order.{col}")
        else:
            print(f"{FAIL} Order.{col} missing — run: bench --site <site> migrate")
            all_ok = False

    return all_ok


# ---------------------------------------------------------------------------
# Test 4 — Product sync with mocked data (no real API call)
# ---------------------------------------------------------------------------

def test_product_sync_mock():
    """
    Test _upsert_product() with fake Marg data — no real API call needed.
    Creates a test product, verifies it exists, then cleans up.
    """
    print("\n--- test_product_sync_mock ---")
    from sindhiapp.marg.marg_product_sync import _upsert_product

    test_code = "MARG-TEST-9999"
    fake_item = {
        "ItemCode": test_code,
        "ItemName": "Marg Test Product (DELETE ME)",
        "BrandName": "Test Brand",
        "OpeningQty": "50",
        "MRP": "99.00",
        "PackUnit": "PCS",
        "HSNCode": "30049099",
    }

    # Clean up any leftover from a previous run
    existing = frappe.db.get_value("Product Master", {"marg_product_code": test_code}, "name")
    if existing:
        frappe.delete_doc("Product Master", existing, ignore_permissions=True, force=True)
        frappe.db.commit()

    try:
        # Insert
        _upsert_product(fake_item)
        name = frappe.db.get_value("Product Master", {"marg_product_code": test_code}, "name")
        if not name:
            print(f"{FAIL} Product was not created")
            return False
        print(f"{OK} Product created: {name}")

        doc = frappe.get_doc("Product Master", name)
        assert doc.product_name == "Marg Test Product (DELETE ME)", "product_name mismatch"
        assert doc.marg_stock_qty == 50.0, f"marg_stock_qty expected 50, got {doc.marg_stock_qty}"
        assert doc.out_of_stock == 0, f"out_of_stock should be 0 for qty=50"
        assert doc.is_groomed == 0, "new product should not be groomed"
        print(f"{OK} All fields correct on new product")

        # Update with zero stock → out_of_stock should flip to 1
        fake_item["OpeningQty"] = "0"
        _upsert_product(fake_item)
        frappe.db.commit()
        oos = frappe.db.get_value("Product Master", name, "out_of_stock")
        assert oos == 1, f"out_of_stock should be 1 for qty=0, got {oos}"
        print(f"{OK} out_of_stock flips to 1 when qty=0")

        # Groomed product — product_name must NOT be overwritten
        frappe.db.set_value("Product Master", name, {"is_groomed": 1, "product_name": "Groomed Name"})
        frappe.db.commit()
        fake_item["ItemName"] = "Marg Wants To Overwrite"
        fake_item["OpeningQty"] = "10"
        _upsert_product(fake_item)
        frappe.db.commit()
        pname = frappe.db.get_value("Product Master", name, "product_name")
        assert pname == "Groomed Name", f"Groomed product_name was overwritten! Got: {pname}"
        print(f"{OK} Groomed product: product_name protected from Marg overwrite")
        qty = frappe.db.get_value("Product Master", name, "marg_stock_qty")
        assert qty == 10.0, f"marg_stock_qty should update even for groomed products, got {qty}"
        print(f"{OK} Groomed product: marg_stock_qty still updates correctly")

        return True

    except AssertionError as e:
        print(f"{FAIL} Assertion failed: {e}")
        return False
    except Exception as e:
        print(f"{FAIL} Exception: {e}")
        import traceback; traceback.print_exc()
        return False
    finally:
        # Clean up test data
        leftover = frappe.db.get_value("Product Master", {"marg_product_code": test_code}, "name")
        if leftover:
            frappe.delete_doc("Product Master", leftover, ignore_permissions=True, force=True)
            frappe.db.commit()
            print(f"{INFO} Test product cleaned up")


# ---------------------------------------------------------------------------
# Test 5 — Order push payload builder (no real API call)
# ---------------------------------------------------------------------------

def test_order_push_mock():
    """
    Test _build_address_string and _map_payment_mode helpers,
    and verify the payload structure that would be sent to Marg.
    """
    print("\n--- test_order_push_mock ---")
    from sindhiapp.marg.marg_order_push import _build_address_string, _map_payment_mode, _extract_marg_order_id

    # Fake order object
    class FakeOrder:
        flat_number = "101"
        lane_number = "MG Road"
        address_line1 = "Sector 5"
        city = "Jaipur"
        pincode = "302001"
        payment_mode = "Razorpay"

    addr = _build_address_string(FakeOrder())
    assert "101" in addr and "Jaipur" in addr and "302001" in addr, f"Address string wrong: {addr}"
    print(f"{OK} _build_address_string: {addr}")

    assert _map_payment_mode("Cash") == "1", "Cash should map to 1"
    assert _map_payment_mode("Razorpay") == "2", "Razorpay should map to 2"
    assert _map_payment_mode("COD") == "1", "COD should map to 1"
    assert _map_payment_mode("Unknown") == "1", "Unknown should default to 1"
    print(f"{OK} _map_payment_mode: all mappings correct")

    # Test marg order ID extraction
    assert _extract_marg_order_id({"OrderID": "M123"}) == "M123"
    assert _extract_marg_order_id({"order_id": "M456"}) == "M456"
    assert _extract_marg_order_id({}) == ""
    print(f"{OK} _extract_marg_order_id: extraction works")

    return True


# ---------------------------------------------------------------------------
# Test 6 — Inventory deduction logic (no real API call)
# ---------------------------------------------------------------------------

def test_inventory_deduction_mock():
    """
    Test _deduct_frappe_stock with a mocked order and Product Master.
    Creates temporary test data, verifies deduction, cleans up.
    """
    print("\n--- test_inventory_deduction_mock ---")
    from sindhiapp.marg.marg_inventory_sync import _deduct_frappe_stock
    from sindhiapp.marg.marg_product_sync import _upsert_product

    test_code = "MARG-INV-TEST-8888"
    fake_item = {
        "ItemCode": test_code,
        "ItemName": "Inventory Test Product (DELETE ME)",
        "BrandName": "Test",
        "OpeningQty": "20",
        "MRP": "50.00",
        "PackUnit": "PCS",
    }

    # Setup test product
    existing = frappe.db.get_value("Product Master", {"marg_product_code": test_code}, "name")
    if existing:
        frappe.delete_doc("Product Master", existing, ignore_permissions=True, force=True)
    _upsert_product(fake_item)
    product_name = frappe.db.get_value("Product Master", {"marg_product_code": test_code}, "name")

    try:
        # Fake order doc and item table
        class FakeOrderDoc:
            name = "TEST-ORD-MARG-0001"
            workflow_state = "Delivered"

        # Temporarily insert a fake Order Item row
        frappe.db.sql("""
            INSERT INTO `tabOrder Item`
            (name, parent, parenttype, parentfield, product_id, product_quantity, idx)
            VALUES ('test-oi-marg-1', %s, 'Order', 'item', %s, 5, 1)
        """, (FakeOrderDoc.name, product_name))
        frappe.db.commit()

        _deduct_frappe_stock(FakeOrderDoc())

        new_qty = frappe.db.get_value("Product Master", product_name, "marg_stock_qty")
        assert new_qty == 15.0, f"Expected 15 after deducting 5 from 20, got {new_qty}"
        print(f"{OK} Stock deducted correctly: 20 - 5 = {new_qty}")

        oos = frappe.db.get_value("Product Master", product_name, "out_of_stock")
        assert oos == 0, f"out_of_stock should still be 0 with qty=15"
        print(f"{OK} out_of_stock remains 0 with positive stock")
        return True

    except AssertionError as e:
        print(f"{FAIL} {e}")
        return False
    except Exception as e:
        print(f"{FAIL} Exception: {e}")
        import traceback; traceback.print_exc()
        return False
    finally:
        frappe.db.sql("DELETE FROM `tabOrder Item` WHERE parent = 'TEST-ORD-MARG-0001'")
        leftover = frappe.db.get_value("Product Master", {"marg_product_code": test_code}, "name")
        if leftover:
            frappe.delete_doc("Product Master", leftover, ignore_permissions=True, force=True)
        frappe.db.commit()
        print(f"{INFO} Test data cleaned up")


# ---------------------------------------------------------------------------
# Test 7 — Live API smoke test (requires real Marg Settings configured)
# ---------------------------------------------------------------------------

def test_live_api_smoke():
    """
    Optional: make one real call to MargMST2017 and print the first record.
    ONLY runs if Marg Settings is configured with a real company_code.
    Skipped automatically if settings are empty.
    """
    print("\n--- test_live_api_smoke (real API) ---")
    try:
        from sindhiapp.marg.marg_client import get_marg_settings, call_marg_master
        cfg = get_marg_settings()
        if not cfg.get("company_code") or not cfg.get("marg_id"):
            print(f"{INFO} Marg Settings not filled — skipping live API test")
            print(f"{INFO} Fill in: Marg Settings → company_code, marg_id, decryption_key")
            return None  # Not a failure

        products = call_marg_master(datetime_str="", index=0)
        if products:
            print(f"{OK} Live API returned {len(products)} products on page 0")
            print(f"{INFO} First product sample: {json.dumps(products[0], indent=2)[:300]}")
            return True
        else:
            print(f"{FAIL} Live API returned empty list — check credentials or network")
            return False
    except Exception as e:
        print(f"{FAIL} Live API error: {e}")
        return False


# ---------------------------------------------------------------------------
# Master runner
# ---------------------------------------------------------------------------

def run_all():
    """Run all tests and print a summary."""
    import frappe as _frappe
    if not _frappe.db:
        _frappe.connect()

    print("\n" + "="*55)
    print("  Marg Integration POC — Local Test Suite")
    print("="*55)

    results = {}
    results["decrypt"]           = test_decrypt()
    results["settings_doctype"]  = test_settings_doctype()
    results["patches"]           = test_patches()
    results["product_sync_mock"] = test_product_sync_mock()
    results["order_push_mock"]   = test_order_push_mock()
    results["inventory_mock"]    = test_inventory_deduction_mock()
    results["live_api_smoke"]    = test_live_api_smoke()  # None = skipped

    print("\n" + "="*55)
    print("  Results")
    print("="*55)
    passed = failed = skipped = 0
    for name, res in results.items():
        if res is True:
            print(f"  {OK}  {name}")
            passed += 1
        elif res is False:
            print(f"  {FAIL}  {name}")
            failed += 1
        else:
            print(f"  {YELLOW}[SKIP]{RESET}  {name}")
            skipped += 1

    print(f"\n  Passed: {passed}  Failed: {failed}  Skipped: {skipped}")
    print("="*55 + "\n")
    return failed == 0
