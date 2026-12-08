"""
Social Authentication API for MAA Health & Care App
Supports: Google Sign-In, Facebook Login, Apple Sign-In

This module provides OAuth 2.0 / OpenID Connect authentication for social login providers.
"""

import frappe
import json
import requests
from frappe import _
from frappe.utils import now_datetime, add_to_date
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
import jwt
from jwt.algorithms import RSAAlgorithm


# ============================================
# GOOGLE SIGN-IN
# ============================================

@frappe.whitelist(allow_guest=True)
def google_sign_in(id_token_str, fcm_token="", platform="android"):
    """
    Authenticate user via Google Sign-In
    
    Args:
        id_token_str: Google ID token from mobile app
        fcm_token: Firebase Cloud Messaging token for push notifications
        platform: 'android' or 'ios'
    
    Returns:
        dict: Customer data with authentication status
    """
    try:
        # Get Google client IDs from site config
        google_client_id = frappe.conf.get("google_client_id")
        google_client_id_android = frappe.conf.get("google_client_id_android")
        google_client_id_ios = frappe.conf.get("google_client_id_ios")
        
        if not google_client_id:
            frappe.log_error("Google Client ID not configured in site_config.json", "Social Auth Config Error")
            return {
                "status": False,
                "message": "Google Sign-In is not configured. Please contact support."
            }
        
        # Build list of valid audience values
        valid_audiences = [google_client_id]
        if google_client_id_android:
            valid_audiences.append(google_client_id_android)
        if google_client_id_ios:
            valid_audiences.append(google_client_id_ios)
        
        # Verify the ID token
        try:
            id_info = id_token.verify_oauth2_token(
                id_token_str, 
                google_requests.Request(),
                audience=None  # We'll verify audience manually
            )
            
            # Verify audience manually to support multiple client IDs
            if id_info.get('aud') not in valid_audiences:
                raise ValueError(f"Invalid audience. Token aud: {id_info.get('aud')}, Expected: {valid_audiences}")
                
        except Exception as e:
            error_msg = str(e)
            frappe.log_error(f"Google token verification failed: {error_msg}", "Google Auth Error")
            # Return actual error for debugging (remove in production)
            return {
                "status": False,
                "message": f"Token verification failed: {error_msg}"
            }
        
        # Extract user info from verified token
        google_id = id_info.get('sub')
        email = id_info.get('email', '')
        full_name = id_info.get('name', '')
        profile_picture = id_info.get('picture', '')
        email_verified = id_info.get('email_verified', False)
        
        if not google_id:
            return {
                "status": False,
                "message": "Unable to retrieve Google user ID."
            }
        
        # Log the authentication attempt
        log_social_auth_attempt("google", google_id, email, "success")

        # Find or create customer
        customer, is_existing = find_or_create_social_customer(
            provider="google",
            provider_id=google_id,
            email=email,
            full_name=full_name,
            profile_picture=profile_picture,
            fcm_token=fcm_token
        )

        return build_auth_response(customer, "google", is_existing)
        
    except Exception as e:
        error_msg = str(e)
        frappe.log_error(f"Google Sign-In Error: {error_msg}", "Social Auth Error")
        log_social_auth_attempt("google", "", "", "failed", error_msg)
        return {
            "status": False,
            "message": f"Authentication failed: {error_msg}"
        }


# ============================================
# FACEBOOK LOGIN
# ============================================

@frappe.whitelist(allow_guest=True)
def facebook_sign_in(access_token, fcm_token=""):
    """
    Authenticate user via Facebook Login
    
    Args:
        access_token: Facebook access token from mobile app
        fcm_token: Firebase Cloud Messaging token for push notifications
    
    Returns:
        dict: Customer data with authentication status
    """
    try:
        # Get Facebook app credentials from site config
        facebook_app_id = frappe.conf.get("facebook_app_id")
        facebook_app_secret = frappe.conf.get("facebook_app_secret")
        
        if not facebook_app_id or not facebook_app_secret:
            frappe.log_error("Facebook App credentials not configured in site_config.json", "Social Auth Config Error")
            return {
                "status": False,
                "message": "Facebook Login is not configured. Please contact support."
            }
        
        # Verify the access token with Facebook
        # First, get app access token
        app_token_url = f"https://graph.facebook.com/oauth/access_token?client_id={facebook_app_id}&client_secret={facebook_app_secret}&grant_type=client_credentials"
        
        try:
            app_token_response = requests.get(app_token_url)
            app_token_data = app_token_response.json()
            app_access_token = app_token_data.get('access_token')
            
            if not app_access_token:
                raise ValueError("Failed to get app access token")
                
        except Exception as e:
            frappe.log_error(f"Facebook app token error: {str(e)}", "Facebook Auth Error")
            return {
                "status": False,
                "message": "Facebook authentication configuration error."
            }
        
        # Debug token to verify user access token
        debug_url = f"https://graph.facebook.com/debug_token?input_token={access_token}&access_token={app_access_token}"
        
        try:
            debug_response = requests.get(debug_url)
            debug_data = debug_response.json()
            
            token_data = debug_data.get('data', {})
            
            if not token_data.get('is_valid'):
                error_msg = token_data.get('error', {}).get('message', 'Invalid token')
                frappe.log_error(f"Facebook token invalid: {error_msg}", "Facebook Auth Error")
                return {
                    "status": False,
                    "message": "Invalid Facebook token. Please try again."
                }
            
            # Verify app ID matches
            if str(token_data.get('app_id')) != str(facebook_app_id):
                frappe.log_error("Facebook app ID mismatch", "Facebook Auth Error")
                return {
                    "status": False,
                    "message": "Invalid Facebook token. Please try again."
                }
                
        except Exception as e:
            frappe.log_error(f"Facebook token verification error: {str(e)}", "Facebook Auth Error")
            return {
                "status": False,
                "message": "Failed to verify Facebook token."
            }
        
        # Get user profile from Facebook
        profile_url = f"https://graph.facebook.com/me?fields=id,name,email,picture.type(large)&access_token={access_token}"
        
        try:
            profile_response = requests.get(profile_url)
            profile_data = profile_response.json()
            
            if 'error' in profile_data:
                error_msg = profile_data['error'].get('message', 'Unknown error')
                frappe.log_error(f"Facebook profile error: {error_msg}", "Facebook Auth Error")
                return {
                    "status": False,
                    "message": "Failed to retrieve Facebook profile."
                }
                
        except Exception as e:
            frappe.log_error(f"Facebook profile fetch error: {str(e)}", "Facebook Auth Error")
            return {
                "status": False,
                "message": "Failed to retrieve Facebook profile."
            }
        
        # Extract user info
        facebook_id = profile_data.get('id')
        email = profile_data.get('email', '')
        full_name = profile_data.get('name', '')
        picture_data = profile_data.get('picture', {}).get('data', {})
        profile_picture = picture_data.get('url', '')
        
        if not facebook_id:
            return {
                "status": False,
                "message": "Unable to retrieve Facebook user ID."
            }
        
        # Log the authentication attempt
        log_social_auth_attempt("facebook", facebook_id, email, "success")

        # Find or create customer
        customer, is_existing = find_or_create_social_customer(
            provider="facebook",
            provider_id=facebook_id,
            email=email,
            full_name=full_name,
            profile_picture=profile_picture,
            fcm_token=fcm_token
        )

        return build_auth_response(customer, "facebook", is_existing)
        
    except Exception as e:
        frappe.log_error(f"Facebook Sign-In Error: {str(e)}", "Social Auth Error")
        log_social_auth_attempt("facebook", "", "", "failed", str(e))
        return {
            "status": False,
            "message": "Authentication failed. Please try again."
        }


# ============================================
# APPLE SIGN-IN (iOS Only)
# ============================================

@frappe.whitelist(allow_guest=True)
def apple_sign_in(id_token_str, full_name="", fcm_token=""):
    """
    Authenticate user via Apple Sign-In (iOS only)
    
    Args:
        id_token_str: Apple identity token from mobile app
        full_name: User's full name (only provided on first sign-in)
        fcm_token: Firebase Cloud Messaging token for push notifications
    
    Returns:
        dict: Customer data with authentication status
    """
    try:
        apple_client_id = frappe.conf.get("apple_client_id")
        
        if not apple_client_id:
            frappe.log_error("Apple Client ID not configured in site_config.json", "Social Auth Config Error")
            return {
                "status": False,
                "message": "Apple Sign-In is not configured. Please contact support."
            }
        
        # Verify Apple ID token
        try:
            # Get Apple's public keys
            apple_keys_url = "https://appleid.apple.com/auth/keys"
            keys_response = requests.get(apple_keys_url)
            apple_keys = keys_response.json().get('keys', [])
            
            # Decode token header to get key ID
            token_header = jwt.get_unverified_header(id_token_str)
            kid = token_header.get('kid')
            
            # Find matching key
            apple_key = None
            for key in apple_keys:
                if key.get('kid') == kid:
                    apple_key = key
                    break
            
            if not apple_key:
                raise ValueError("Unable to find matching Apple key")
            
            # Convert JWK to PEM format
            public_key = RSAAlgorithm.from_jwk(json.dumps(apple_key))
            
            # Verify and decode the token
            decoded_token = jwt.decode(
                id_token_str,
                public_key,
                algorithms=['RS256'],
                audience=apple_client_id,
                issuer='https://appleid.apple.com'
            )
            
        except jwt.ExpiredSignatureError:
            frappe.log_error("Apple token expired", "Apple Auth Error")
            return {
                "status": False,
                "message": "Apple token has expired. Please try again."
            }
        except jwt.InvalidTokenError as e:
            frappe.log_error(f"Apple token invalid: {str(e)}", "Apple Auth Error")
            return {
                "status": False,
                "message": "Invalid Apple token. Please try again."
            }
        except Exception as e:
            frappe.log_error(f"Apple token verification failed: {str(e)}", "Apple Auth Error")
            return {
                "status": False,
                "message": "Apple authentication failed. Please try again."
            }
        
        # Extract user info from verified token
        apple_id = decoded_token.get('sub')
        email = decoded_token.get('email', '')
        email_verified = decoded_token.get('email_verified', False)
        
        if not apple_id:
            return {
                "status": False,
                "message": "Unable to retrieve Apple user ID."
            }
        
        # Log the authentication attempt
        log_social_auth_attempt("apple", apple_id, email, "success")

        # Find or create customer
        customer, is_existing = find_or_create_social_customer(
            provider="apple",
            provider_id=apple_id,
            email=email,
            full_name=full_name,  # Apple only provides name on first sign-in
            profile_picture="",   # Apple doesn't provide profile picture
            fcm_token=fcm_token
        )

        return build_auth_response(customer, "apple", is_existing)
        
    except Exception as e:
        frappe.log_error(f"Apple Sign-In Error: {str(e)}", "Social Auth Error")
        log_social_auth_attempt("apple", "", "", "failed", str(e))
        return {
            "status": False,
            "message": "Authentication failed. Please try again."
        }


# ============================================
# HELPER FUNCTIONS
# ============================================

def find_or_create_social_customer(provider, provider_id, email, full_name, profile_picture, fcm_token):
    """
    Find existing customer by social provider ID or email, or create new customer

    Args:
        provider: 'google', 'facebook', or 'apple'
        provider_id: Unique ID from the social provider
        email: User's email address
        full_name: User's full name
        profile_picture: URL of profile picture
        fcm_token: FCM token for push notifications

    Returns:
        tuple: (Customer document, is_existing) - is_existing is True if customer already exists
    """
    import string
    import random

    def generate_unique_promo_code():
        while True:
            promo_code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
            existing = frappe.db.exists("Customer", {"promo_code": promo_code})
            if not existing:
                return promo_code

    provider_field = f"{provider}_id"

    # First, try to find by provider ID
    customer = frappe.db.get_value(
        "Customer",
        {provider_field: provider_id},
        ["name", "promo_code"],
        as_dict=True
    )

    if customer:
        # Found existing customer by provider ID
        customer_doc = frappe.get_doc("Customer", customer.name)

        # Update FCM token if provided
        if fcm_token:
            customer_doc.fcm_token = fcm_token
            customer_doc.save(ignore_permissions=True)
            frappe.db.commit()

        # Generate promo_code if missing
        if not customer.get("promo_code"):
            promo_code = generate_unique_promo_code()
            frappe.db.sql(
                "UPDATE `tabCustomer` SET `promo_code` = %s WHERE `name` = %s",
                (promo_code, customer.name)
            )
            frappe.db.commit()

        return customer_doc, True  # Existing customer

    # Try to find by email if no match by provider ID
    if email:
        customer = frappe.db.get_value(
            "Customer",
            {"email": email},
            ["name", "promo_code"],
            as_dict=True
        )

        if customer:
            # Found existing customer by email, link the social account
            customer_doc = frappe.get_doc("Customer", customer.name)
            customer_doc.set(provider_field, provider_id)

            # Update profile picture if not set
            if not customer_doc.get("profile_picture") and profile_picture:
                customer_doc.profile_picture = profile_picture

            # Update auth provider
            customer_doc.auth_provider = provider

            # Mark as existing customer (has already set up profile/account)
            customer_doc.is_existing = 1

            # Update FCM token if provided
            if fcm_token:
                customer_doc.fcm_token = fcm_token

            customer_doc.save(ignore_permissions=True)
            frappe.db.commit()

            # Generate promo_code if missing
            if not customer.get("promo_code"):
                promo_code = generate_unique_promo_code()
                frappe.db.sql(
                    "UPDATE `tabCustomer` SET `promo_code` = %s WHERE `name` = %s",
                    (promo_code, customer.name)
                )
                frappe.db.commit()

            return customer_doc, True  # Existing customer

    # Create new customer
    new_customer = frappe.new_doc("Customer")

    # Set standard fields
    new_customer.full_name = full_name
    new_customer.email = email

    # Set custom fields using .set() to ensure they are saved
    new_customer.set(provider_field, provider_id)
    new_customer.set("profile_picture", profile_picture)
    new_customer.set("auth_provider", provider)
    new_customer.set("is_existing", 0)  # ← NEW: Mark as new customer
    if fcm_token:
        new_customer.set("fcm_token", fcm_token)

    new_customer.insert(ignore_permissions=True)
    frappe.db.commit()

    # Generate and set promo_code + is_existing for new customer using direct SQL
    promo_code = generate_unique_promo_code()
    frappe.db.sql(
        "UPDATE `tabCustomer` SET `promo_code` = %s, `is_existing` = 0 WHERE `name` = %s",
        (promo_code, new_customer.name)
    )
    frappe.db.commit()

    # Sync promo_code back onto the in-memory object so build_auth_response reads it correctly
    new_customer.promo_code = promo_code

    return new_customer, False  # New customer


def build_auth_response(customer, provider, is_existing=True):
    """
    Build standardized authentication response

    Args:
        customer: Customer document
        provider: Auth provider used ('google', 'facebook', 'apple', 'phone')
        is_existing: Boolean flag (deprecated - uses database value now)

    Returns:
        dict: Standardized response with customer data
    """
    requires_mobile = not customer.get("mobile_number")
    is_new_user = not customer.get("default_address")

    # Get is_existing from database column (more reliable than parameter)
    is_existing_value = frappe.db.get_value("Customer", customer.name, "is_existing") or 0

    response = {
        "status": True,
        "message": "Login successful",
        "data": {
            "customer_id": customer.name,
            "full_name": customer.get("full_name") or "",
            "email": customer.get("email") or "",
            "mobile_number": customer.get("mobile_number") or "",
            "profile_picture": customer.get("profile_picture") or "",
            "is_new_user": is_new_user,
            "requires_mobile": requires_mobile,
            "auth_provider": provider,
            "has_google_linked": bool(customer.get("google_id")),
            "has_facebook_linked": bool(customer.get("facebook_id")),
            "has_apple_linked": bool(customer.get("apple_id")),
            "promo_code": customer.get("promo_code") or "",
            "existing": bool(is_existing_value)
        }
    }

    # If existing customer, include complete profile data
    if is_existing_value:
        response["data"]["profile_data"] = {
            "customer_id": customer.name,
            "full_name": customer.get("full_name") or "",
            "email": customer.get("email") or "",
            "date_of_birth": str(customer.get("date_of_birth") or ""),
            "gender": customer.get("gender") or "",
            "marital_status": customer.get("marital_status") or ""
        }

    return response



def log_social_auth_attempt(provider, provider_id, email, status, error_message=""):
    """
    Log social authentication attempt for auditing
    
    Args:
        provider: 'google', 'facebook', or 'apple'
        provider_id: Provider user ID
        email: User email
        status: 'success' or 'failed'
        error_message: Error message if failed
    """
    try:
        if frappe.db.exists("DocType", "Social Auth Log"):
            log_doc = frappe.new_doc("Social Auth Log")
            log_doc.update({
                "provider": provider,
                "provider_user_id": provider_id,
                "email": email,
                "status": status,
                "error_message": error_message,
                "ip_address": frappe.local.request_ip if hasattr(frappe.local, 'request_ip') else ""
            })
            log_doc.insert(ignore_permissions=True)
            frappe.db.commit()
    except Exception as e:
        # Don't fail auth if logging fails
        frappe.log_error(f"Failed to log social auth attempt: {str(e)}", "Social Auth Log Error")


# ============================================
# ACCOUNT LINKING APIS
# ============================================

@frappe.whitelist(allow_guest=True)
def link_mobile_to_social_account(customer_id, mobile_number, otp):
    """
    Link mobile number to a social account after OTP verification
    
    Args:
        customer_id: Customer ID
        mobile_number: Mobile number to link
        otp: OTP for verification (plain OTP, auto-fetched or manual entry)
    
    Returns:
        dict: Status of linking operation
    """
    try:
        # Validate inputs
        if not customer_id or not mobile_number or not otp:
            return {
                "status": False,
                "message": "Missing required parameters."
            }
        
        # Import OTP verification function
        from sindhiapp.api import verify_otp
        
        # Verify OTP
        otp_result = verify_otp(otp, mobile_number)
        
        try:
            otp_response = json.loads(otp_result)
        except:
            otp_response = {"type": "error"}
        
        if otp_response.get("type") != "success":
            return {
                "status": False,
                "message": "Invalid OTP. Please try again."
            }
        
        # Check if mobile number is already linked to another customer
        existing_customer = frappe.db.get_value(
            "Customer",
            {"mobile_number": mobile_number, "name": ["!=", customer_id]},
            ["name"]
        )
        
        if existing_customer:
            return {
                "status": False,
                "message": "This mobile number is already registered with another account."
            }
        
        # Update customer with mobile number
        customer = frappe.get_doc("Customer", customer_id)
        customer.mobile_number = mobile_number
        customer.save(ignore_permissions=True)
        frappe.db.commit()
        
        return {
            "status": True,
            "message": "Mobile number linked successfully.",
            "data": {
                "customer_id": customer.name,
                "mobile_number": mobile_number
            }
        }
        
    except Exception as e:
        frappe.log_error(f"Link Mobile Error: {str(e)}", "Social Auth Error")
        return {
            "status": False,
            "message": "Failed to link mobile number. Please try again."
        }


@frappe.whitelist(allow_guest=True)
def link_social_account(customer_id, provider, id_token_or_access_token, platform="android"):
    """
    Link a social account to an existing customer
    
    Args:
        customer_id: Customer ID
        provider: 'google', 'facebook', or 'apple'
        id_token_or_access_token: Token from the social provider
        platform: 'android' or 'ios' (for Google)
    
    Returns:
        dict: Status of linking operation
    """
    try:
        if not customer_id or not provider or not id_token_or_access_token:
            return {
                "status": False,
                "message": "Missing required parameters."
            }
        
        # Get customer
        if not frappe.db.exists("Customer", customer_id):
            return {
                "status": False,
                "message": "Customer not found."
            }
        
        customer = frappe.get_doc("Customer", customer_id)
        provider_field = f"{provider}_id"
        
        # Check if already linked
        if customer.get(provider_field):
            return {
                "status": False,
                "message": f"{provider.title()} account is already linked."
            }
        
        # Verify token and get provider user ID based on provider
        if provider == "google":
            result = _verify_google_token(id_token_or_access_token, platform)
        elif provider == "facebook":
            result = _verify_facebook_token(id_token_or_access_token)
        elif provider == "apple":
            result = _verify_apple_token(id_token_or_access_token)
        else:
            return {
                "status": False,
                "message": "Invalid provider."
            }
        
        if not result.get("valid"):
            return {
                "status": False,
                "message": result.get("error", "Invalid token.")
            }
        
        provider_id = result.get("provider_id")
        
        # Check if this social account is already linked to another customer
        existing = frappe.db.get_value(
            "Customer",
            {provider_field: provider_id, "name": ["!=", customer_id]},
            ["name"]
        )
        
        if existing:
            return {
                "status": False,
                "message": f"This {provider.title()} account is already linked to another customer."
            }
        
        # Link the account
        customer.set(provider_field, provider_id)
        customer.save(ignore_permissions=True)
        frappe.db.commit()
        
        return {
            "status": True,
            "message": f"{provider.title()} account linked successfully.",
            "data": {
                "customer_id": customer.name,
                "provider": provider,
                "linked": True
            }
        }
        
    except Exception as e:
        frappe.log_error(f"Link Social Account Error: {str(e)}", "Social Auth Error")
        return {
            "status": False,
            "message": "Failed to link account. Please try again."
        }


def _verify_google_token(id_token_str, platform):
    """Verify Google ID token and return provider ID"""
    try:
        google_client_id = frappe.conf.get("google_client_id")
        google_client_id_android = frappe.conf.get("google_client_id_android")
        google_client_id_ios = frappe.conf.get("google_client_id_ios")
        
        valid_audiences = [google_client_id]
        if google_client_id_android:
            valid_audiences.append(google_client_id_android)
        if google_client_id_ios:
            valid_audiences.append(google_client_id_ios)
        
        id_info = id_token.verify_oauth2_token(
            id_token_str, 
            google_requests.Request(),
            audience=None
        )
        
        if id_info.get('aud') not in valid_audiences:
            return {"valid": False, "error": "Invalid audience"}
        
        return {"valid": True, "provider_id": id_info.get('sub')}
        
    except Exception as e:
        return {"valid": False, "error": str(e)}


def _verify_facebook_token(access_token):
    """Verify Facebook access token and return provider ID"""
    try:
        facebook_app_id = frappe.conf.get("facebook_app_id")
        facebook_app_secret = frappe.conf.get("facebook_app_secret")
        
        app_token_url = f"https://graph.facebook.com/oauth/access_token?client_id={facebook_app_id}&client_secret={facebook_app_secret}&grant_type=client_credentials"
        app_token_response = requests.get(app_token_url)
        app_access_token = app_token_response.json().get('access_token')
        
        debug_url = f"https://graph.facebook.com/debug_token?input_token={access_token}&access_token={app_access_token}"
        debug_response = requests.get(debug_url)
        debug_data = debug_response.json()
        
        token_data = debug_data.get('data', {})
        if not token_data.get('is_valid'):
            return {"valid": False, "error": "Invalid token"}
        
        return {"valid": True, "provider_id": token_data.get('user_id')}
        
    except Exception as e:
        return {"valid": False, "error": str(e)}


def _verify_apple_token(id_token_str):
    """Verify Apple ID token and return provider ID"""
    try:
        apple_client_id = frappe.conf.get("apple_client_id")
        
        apple_keys_url = "https://appleid.apple.com/auth/keys"
        keys_response = requests.get(apple_keys_url)
        apple_keys = keys_response.json().get('keys', [])
        
        token_header = jwt.get_unverified_header(id_token_str)
        kid = token_header.get('kid')
        
        apple_key = None
        for key in apple_keys:
            if key.get('kid') == kid:
                apple_key = key
                break
        
        if not apple_key:
            return {"valid": False, "error": "Unable to find matching Apple key"}
        
        public_key = RSAAlgorithm.from_jwk(json.dumps(apple_key))
        
        decoded_token = jwt.decode(
            id_token_str,
            public_key,
            algorithms=['RS256'],
            audience=apple_client_id,
            issuer='https://appleid.apple.com'
        )
        
        return {"valid": True, "provider_id": decoded_token.get('sub')}
        
    except Exception as e:
        return {"valid": False, "error": str(e)}


# ============================================
# UTILITY APIS
# ============================================

@frappe.whitelist(allow_guest=True)
def get_auth_providers():
    """
    Get list of available authentication providers
    
    Returns:
        dict: Available auth providers and their status
    """
    google_enabled = bool(frappe.conf.get("google_client_id"))
    facebook_enabled = bool(frappe.conf.get("facebook_app_id") and frappe.conf.get("facebook_app_secret"))
    apple_enabled = bool(frappe.conf.get("apple_client_id"))
    
    return {
        "status": True,
        "data": {
            "phone_otp": True,  # Always available
            "google": google_enabled,
            "facebook": facebook_enabled,
            "apple": apple_enabled
        }
    }


@frappe.whitelist(allow_guest=True)
def unlink_social_account(customer_id, provider):
    """
    Unlink a social account from a customer
    
    Args:
        customer_id: Customer ID
        provider: 'google', 'facebook', or 'apple'
    
    Returns:
        dict: Status of unlinking operation
    """
    try:
        if not customer_id or not provider:
            return {
                "status": False,
                "message": "Missing required parameters."
            }
        
        if provider not in ['google', 'facebook', 'apple']:
            return {
                "status": False,
                "message": "Invalid provider."
            }
        
        customer = frappe.get_doc("Customer", customer_id)
        provider_field = f"{provider}_id"
        
        # Check if customer has mobile number or another linked account
        has_mobile = bool(customer.get("mobile_number"))
        has_google = bool(customer.get("google_id"))
        has_facebook = bool(customer.get("facebook_id"))
        has_apple = bool(customer.get("apple_id"))
        
        linked_accounts = sum([has_google, has_facebook, has_apple])
        
        if not has_mobile and linked_accounts <= 1:
            return {
                "status": False,
                "message": "Cannot unlink. You must have at least one login method (mobile number or social account)."
            }
        
        # Unlink the account
        customer.set(provider_field, None)
        customer.save(ignore_permissions=True)
        frappe.db.commit()
        
        return {
            "status": True,
            "message": f"{provider.title()} account unlinked successfully."
        }
        
    except Exception as e:
        frappe.log_error(f"Unlink Social Account Error: {str(e)}", "Social Auth Error")
        return {
            "status": False,
            "message": "Failed to unlink account. Please try again."
        }


@frappe.whitelist(allow_guest=True)
def get_customer_linked_accounts(customer_id):
    """
    Get list of linked social accounts for a customer
    
    Args:
        customer_id: Customer ID
    
    Returns:
        dict: Linked accounts status
    """
    try:
        if not customer_id:
            return {
                "status": False,
                "message": "Customer ID is required."
            }
        
        customer = frappe.db.get_value(
            "Customer",
            customer_id,
            ["mobile_number", "google_id", "facebook_id", "apple_id", "auth_provider"],
            as_dict=True
        )
        
        if not customer:
            return {
                "status": False,
                "message": "Customer not found."
            }
        
        return {
            "status": True,
            "data": {
                "mobile_number": customer.get("mobile_number") or "",
                "has_mobile": bool(customer.get("mobile_number")),
                "has_google": bool(customer.get("google_id")),
                "has_facebook": bool(customer.get("facebook_id")),
                "has_apple": bool(customer.get("apple_id")),
                "primary_auth_provider": customer.get("auth_provider") or "phone"
            }
        }
        
    except Exception as e:
        frappe.log_error(f"Get Linked Accounts Error: {str(e)}", "Social Auth Error")
        return {
            "status": False,
            "message": "Failed to get linked accounts."
        }
