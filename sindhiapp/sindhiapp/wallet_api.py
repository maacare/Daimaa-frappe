import frappe, json ,datetime ,requests
import http.client
import random
from datetime import date
from frappe import utils
from datetime import datetime
from dateutil.tz import gettz
import pytz
from datetime import datetime, timedelta
from frappe.model.naming import make_autoname
from frappe import enqueue
from frappe.utils.background_jobs import enqueue
import requests
from sindhiapp.utils.validate_request import validate_request
from sindhiapp.utils.api_response import api_response
import json
import string
import glob
import random
from frappe.model.mapper import get_mapped_doc
from sindhiapp.typesense_function import create_collection,upsert_document, delete_document, delete_collection, insert_document, search_document
from frappe.utils import now_datetime, add_to_date

@frappe.whitelist()
def get_wallet_balance(customer_id=None):
    #coins = frappe.get_value("MaaCoins Wallet", {"customer": customer_id}, "coins")
    #balance = coins if coins is not None else 0
    if customer_id:
        balance = {"summary": {"walletBalance": 1030, "totalRedeemed": 950},"status":200,"msg":""}
    else:
        balance = {"status":400,"msg":"Bad Request"}
    return balance

@frappe.whitelist()
def get_wallet_txns(customer_id=None):
    #coins = frappe.get_value("MaaCoins Wallet", {"customer": customer_id}, "coins")
    #balance = coins if coins is not None else 0
    if customer_id:
        txns = {"transactions":[{"transaction_type":"Debit","transaction_coins":385,"transaction_date":"31-08-2025","expiry_date":"30-09-2025","title":"Health Coins Redeemed!"},{"transaction_type":"Credit","transaction_coins":50,"transaction_date":"30-08-2025","expiry_date":"30-09-2025","title":"Health Coins Credited"},{"transaction_type":"Credit","transaction_coins":75,"transaction_date":"28-08-2025","expiry_date":"07-09-2025","title":"Health Coins Bonus! in case of Refer&earn"}],
                "status":200,"msg":""
                }

        return txns
    else:
        msg= {"status":400,"msg":""}
        return msg

