"""
Marg ERP HTTP client.

Handles:
- AES-128 CBC decryption  (key == IV, PKCS7 padding)
- Raw Deflate decompression  (zlib wbits=-15)
- Paginated calls with index parameter

Marg API responses are: base64(AES_encrypt(base64(deflate_compress(json_string))))
Correct decode path (per official C# code):
  base64 → AES decrypt → UTF8 string (inner base64) → base64 → raw deflate → JSON

Actual response structure (MargMST2017):
  {"Details": {"pro_N": [...], "pro_U": [...], "pro_S": [...], "pro_R": [...],
               "Stype": [...], "Party": [...], "Status": "Sucess", "DateTime": "..."}}

Dependencies: pycryptodome  (pip install pycryptodome)
"""

import base64
import json
import zlib

import frappe
import requests

try:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import unpad
    CRYPTO_AVAILABLE = True
except ImportError:
    CRYPTO_AVAILABLE = False
    frappe.log_error("pycryptodome not installed. Run: bench pip install pycryptodome", "Marg Client")


# ---------------------------------------------------------------------------
# Low-level crypto helpers
# ---------------------------------------------------------------------------

def _get_key_bytes(key: str) -> bytes:
    """Return a 16-byte AES key from the Marg config string (truncated/zero-padded)."""
    raw = key.encode("utf-8")
    padded = raw[:16].ljust(16, b"\x00")
    return padded


def decrypt_marg_response(encrypted_b64: str, key: str) -> str:
    """
    Decrypt a Marg API response.

    Official C# flow (from Decryptionlogic.txt):
      Decrypt():
        1. Base64 decode the input
        2. AES-128 CBC decrypt (key == IV, PKCS7)
        3. UTF8 decode decrypted bytes → inner base64 string
      Decompress():
        4. Base64 decode the inner string
        5. Raw Deflate decompress (DeflateStream ↔ zlib wbits=-15)

    Error responses (Failure/No Record Found) skip AES:
        base64 decode → raw deflate → UTF8 → JSON
    """
    if not CRYPTO_AVAILABLE:
        raise RuntimeError("pycryptodome not installed. Run: bench pip install pycryptodome")

    key_bytes = _get_key_bytes(key)
    raw_bytes = base64.b64decode(encrypted_b64)

    # Error response path (not multiple of 16 → no AES)
    if len(raw_bytes) % 16 != 0:
        try:
            return zlib.decompress(raw_bytes, -15).decode("utf-8-sig")
        except Exception as e:
            raise ValueError(f"Marg error response could not be decompressed: {e}")

    # Step 2: AES decrypt + PKCS7 unpad
    cipher = AES.new(key_bytes, AES.MODE_CBC, iv=key_bytes)
    decrypted = cipher.decrypt(raw_bytes)
    decrypted = unpad(decrypted, AES.block_size)

    # Step 3: UTF8 decode → inner base64 string
    inner_b64 = decrypted.decode("utf-8")

    # Step 4: Base64 decode the inner string
    compressed = base64.b64decode(inner_b64)

    # Step 5: Raw deflate decompress
    decompressed = zlib.decompress(compressed, -15)
    return decompressed.decode("utf-8")


# ---------------------------------------------------------------------------
# Settings helper
# ---------------------------------------------------------------------------

def get_marg_settings() -> dict:
    """
    Fetch Marg connection settings from the 'Marg Settings' Single doctype.
    Returns a dict with keys: api_url, company_code, marg_id, decryption_key
    """
    try:
        settings = frappe.get_single("Marg Settings")
        return {
            "api_url": settings.api_url or "https://corporate.margerp.com/api/eOnlineData",
            "company_code": settings.company_code,
            "marg_id": settings.marg_id,
            "decryption_key": settings.decryption_key,
            "party_code": settings.default_party_code or "",
            "salesman_id": settings.salesman_id or "001",
        }
    except Exception as e:
        frappe.log_error(f"Could not load Marg Settings: {e}", "Marg Client")
        raise


# ---------------------------------------------------------------------------
# API call wrappers
# ---------------------------------------------------------------------------

def call_marg_master(datetime_str: str = "", index: int = 0) -> list:
    """
    Call MargMST2017 and return a list of product dicts.

    Parameters:
        datetime_str: ISO datetime for delta fetch. Empty = full pull.
        index: Pagination index (0-based page).

    Returns:
        list of product records from Marg, or [] on error.
    """
    cfg = get_marg_settings()
    url = f"{cfg['api_url']}/MargMST2017"
    payload = {
        "CompanyCode": cfg["company_code"],
        "MargID": cfg["marg_id"],
        "Datetime": datetime_str,
        "index": str(index),
    }
    try:
        resp = requests.post(url, json=payload, timeout=30)
        resp.raise_for_status()
        raw = resp.text.strip()
        if not raw:
            return []
        decrypted = decrypt_marg_response(raw, cfg["decryption_key"])
        data = json.loads(decrypted)
        # Actual structure: {"Details": {"pro_N": [...], "pro_U": [...], "pro_S": [...], "pro_R": [...]}}
        if isinstance(data, dict):
            details = data.get("Details", {})
            if isinstance(details, dict):
                # Check for failure
                if str(details.get("Status", "")).lower() in ("failure", "failed"):
                    return []
                # Combine all product lists (new, updated, stock-only, rate-only)
                all_products = []
                for pkey in ("pro_N", "pro_U", "pro_S", "pro_R"):
                    items = details.get(pkey)
                    if isinstance(items, list):
                        all_products.extend(items)
                return all_products
        if isinstance(data, list):
            return data
        return []
    except requests.RequestException as e:
        frappe.log_error(f"Marg MargMST2017 HTTP error: {e}", "Marg Client")
        return []
    except Exception as e:
        frappe.log_error(f"Marg MargMST2017 error: {e}\n{frappe.get_traceback()}", "Marg Client")
        return []


def call_insert_order_b2c(order_payload: dict) -> dict:
    """
    Push an order to Marg via InsertOrderDetailB2C.

    Returns:
        dict with 'success' bool and 'response' raw data.
    """
    cfg = get_marg_settings()
    url = f"{cfg['api_url']}/InsertOrderDetailB2C"
    try:
        resp = requests.post(url, json=order_payload, timeout=30)
        resp.raise_for_status()
        raw = resp.text.strip()
        if raw:
            try:
                decrypted = decrypt_marg_response(raw, cfg["decryption_key"])
                response_data = json.loads(decrypted)
            except Exception:
                # Some endpoints return plain JSON
                response_data = resp.json()
        else:
            response_data = {}
        return {"success": True, "response": response_data}
    except requests.RequestException as e:
        frappe.log_error(f"Marg InsertOrderDetailB2C HTTP error: {e}", "Marg Client")
        return {"success": False, "error": str(e)}
    except Exception as e:
        frappe.log_error(f"Marg InsertOrderDetailB2C error: {e}\n{frappe.get_traceback()}", "Marg Client")
        return {"success": False, "error": str(e)}


def call_dispatch_status(datetime_str: str = "", index: int = 0) -> list:
    """
    Call LiveOrderDispatchStatus2017 and return dispatch records.

    Returns:
        list of dispatch status dicts, or [] on error.
    """
    cfg = get_marg_settings()
    url = f"{cfg['api_url']}/LiveOrderDispatchStatus2017"
    payload = {
        "CompanyCode": cfg["company_code"],
        "MargID": cfg["marg_id"],
        "SalesmanID": cfg["salesman_id"],
        "Type": "S",
        "Datetime": datetime_str,
        "index": str(index),
    }
    try:
        resp = requests.post(url, json=payload, timeout=30)
        resp.raise_for_status()
        raw = resp.text.strip()
        if not raw:
            return []
        decrypted = decrypt_marg_response(raw, cfg["decryption_key"])
        data = json.loads(decrypted)
        # Actual structure: {"Details": {"Order Main": [...], "OrderInfo": [...], ...}}
        if isinstance(data, dict):
            details = data.get("Details", {})
            if isinstance(details, dict):
                if str(details.get("Status", "")).lower() in ("failure", "failed"):
                    return []
                # OrderInfo has OrderId + dates; Order Main has billing data
                all_records = []
                for dkey in ("OrderInfo", "Order Main", "order_info", "order_main"):
                    items = details.get(dkey)
                    if isinstance(items, list):
                        all_records.extend(items)
                return all_records
        if isinstance(data, list):
            return data
        return []
    except requests.RequestException as e:
        frappe.log_error(f"Marg LiveOrderDispatchStatus2017 HTTP error: {e}", "Marg Client")
        return []
    except Exception as e:
        frappe.log_error(f"Marg LiveOrderDispatchStatus2017 error: {e}\n{frappe.get_traceback()}", "Marg Client")
        return []
