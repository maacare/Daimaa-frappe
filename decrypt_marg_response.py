"""
Standalone Python script to decrypt Marg API responses for Postman testing.

Usage:
    python decrypt_marg_response.py "encrypted_base64_response" "decryption_key"

Example:
    python decrypt_marg_response.py "Huy7X7t6Wh20ILOL+yeIJ..." "CJ4IJ1O85Q7Y"

The script will print the decrypted JSON to stdout.
"""

import sys
import base64
import zlib

try:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import unpad
except ImportError:
    print("ERROR: pycryptodome not installed")
    print("Install with: pip install pycryptodome")
    sys.exit(1)


def decrypt_marg_response(encrypted_b64: str, key: str) -> str:
    """
    Decrypt Marg API response.

    Official C# flow (from Decryptionlogic.txt):
      Decrypt():
        1. Base64 decode the input
        2. AES-128 CBC decrypt (key == IV, PKCS7 padding, KeySize=128, BlockSize=128)
        3. UTF8 decode the decrypted bytes → this gives an INNER base64 string

      Decompress():
        4. Base64 decode the inner base64 string
        5. Raw Deflate decompress (C# DeflateStream = zlib wbits=-15)
        6. UTF8 decode → final JSON

    Error responses (no data / failure) skip AES entirely:
        1. Base64 decode → raw deflate decompress → UTF8 decode → JSON
    """
    # Prepare 16-byte key (truncate or pad with zeros)
    key_bytes = key.encode("utf-8")[:16].ljust(16, b"\x00")

    # Strip whitespace and surrounding JSON quotes (if pasted directly from Postman JSON view)
    encrypted_b64 = encrypted_b64.strip().strip('"')

    # Fix missing base64 padding
    missing_padding = len(encrypted_b64) % 4
    if missing_padding:
        encrypted_b64 += "=" * (4 - missing_padding)

    # Step 1: Base64 decode
    raw_bytes = base64.b64decode(encrypted_b64)

    print(f"[DEBUG] Base64 length: {len(encrypted_b64)}, Decoded bytes: {len(raw_bytes)}")

    # Error response path: Marg sends non-AES blob for failure/no-data responses
    # (not a multiple of 16 → can't be AES CBC)
    if len(raw_bytes) % 16 != 0:
        try:
            decompressed = zlib.decompress(raw_bytes, -15)
            return decompressed.decode("utf-8-sig")
        except Exception:
            raise ValueError(
                f"Decoded bytes ({len(raw_bytes)}) is not a multiple of 16 and raw-deflate also failed. "
                f"The string may be truncated. In Postman: Raw view → Ctrl+A → Ctrl+C."
            )

    # Step 2: AES-128 CBC decrypt + PKCS7 unpad
    cipher = AES.new(key_bytes, AES.MODE_CBC, iv=key_bytes)
    decrypted = cipher.decrypt(raw_bytes)
    decrypted = unpad(decrypted, AES.block_size)

    # Step 3: UTF8 decode → inner base64 string (per C# Encoding.UTF8.GetString)
    inner_b64 = decrypted.decode("utf-8")

    # Step 4: Base64 decode the inner string (per C# Decompress → Convert.FromBase64String)
    compressed = base64.b64decode(inner_b64)

    # Step 5: Raw Deflate decompress (C# DeflateStream = zlib wbits=-15)
    decompressed = zlib.decompress(compressed, -15)
    return decompressed.decode("utf-8-sig")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python decrypt_marg_response.py <encrypted_base64> <key>")
        print()
        print("Example:")
        print('  python decrypt_marg_response.py "Huy7X7t6Wh..." "CJ4IJ1O85Q7Y"')
        sys.exit(1)
    
    encrypted = sys.argv[1]
    key = sys.argv[2]
    
    try:
        result = decrypt_marg_response(encrypted, key)
        print("=" * 70)
        print("DECRYPTED RESPONSE:")
        print("=" * 70)
        print(result)
        print("=" * 70)
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
