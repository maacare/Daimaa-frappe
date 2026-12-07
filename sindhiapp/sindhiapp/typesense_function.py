import requests
import json
import frappe    
typesense_logger = frappe.logger("typesense_logger")  # Rotates after 10 files

env_config = frappe.conf.get("env") or {}
api_key = env_config.get("TS_API_KEY")
ts_url = env_config.get("TS_URL")
search_weightage = frappe.conf.get("search_weightage")

headers = {
    'Content-Type': 'application/json',
    'X-TYPESENSE-API-KEY' : api_key
}

# Function to Create a Collention    
def create_collection(name, document):
    try:
        url = ts_url+"/collections/"
        response = requests.post(url, json=json.loads(document),headers=headers)
        typesense_logger.info(f"Transaction Product: {json.dumps(document['id'], indent=2)}")        
        typesense_logger.info(f"Reponse of Upsertion is {response.json()}" )
        return response
    except Exception as e:
        typesense_logger.info(f"Create Collection {name} {document} Error is {str(e)}" )

# Function to Delete a Collection
def delete_collection(collection_name):
    try:
        url = ts_url+"/collections/"+collection_name
        response = requests.delete(url,headers=headers)
        typesense_logger.info(f"DeleteCollection: {json.dumps(collection_name, indent=2)}")        
        typesense_logger.info(f"Reponse of Deletion Document is {response.json()}" )
        return response
    except Exception as e:
        typesense_logger.info(f"Delete Document Error is {str(e)}" )

# Function to Insert a Document
def insert_document(collection_name, document):
    try:    
        url = ts_url+"/collections/"+collection_name+"/documents/import?action=create"
        response = requests.post(url, json=document, headers=headers, timeout=10)
        typesense_logger.info(f"Transaction Product: {json.dumps(document['id'], indent=2)}")        
        typesense_logger.info(f"Reponse of Upsertion is {response.json()}" )
        return response
    except Exception as e:
        typesense_logger.info(f"Upsertion Error is {str(e)}" )

# Function to Upsert a Document
def upsert_document(collection_name, document):
    try:    
        url = ts_url+"/collections/"+collection_name+"/documents/import?action=upsert"
        response = requests.post(url, json=document, headers=headers, timeout=10)
        typesense_logger.info(f"Transaction Product: {json.dumps(document['id'], indent=2)}")        
        typesense_logger.info(f"Reponse of Upsertion is {response.json()}" )
        return response
    except Exception as e:
        typesense_logger.info(f"Upsertion Error is {str(e)}" )

# Function to Delete a Document
def delete_document(collection_name, doc_id):
    try:
        url = ts_url+"/collections/"+collection_name+"/documents/"+doc_id
        headers = {
            "X-TYPESENSE-API-KEY": api_key
        }
        response = requests.delete(url, headers=headers, timeout=10)
        typesense_logger.info(f"Transaction Product: {json.dumps(doc_id, indent=2)}")        
        typesense_logger.info(f"Reponse of Deletion Document is {response.json()}" )
        return response
    except Exception as e:
        typesense_logger.info(f"Delete Document Error is {str(e)}" )

import requests

def search_document(collection_name, query, page_no):
    try:
        print("\n" + "="*80)
        print("TYPESENSE SEARCH_DOCUMENT FUNCTION CALLED")
        print("="*80)

        url = ts_url + "/collections/" + collection_name + "/documents/search"

        print(f"Collection Name: {collection_name}")
        print(f"Search Query: {query}")
        print(f"Page Number: {page_no}")
        print(f"Typesense URL: {url}")
        print(f"API Key exists: {api_key is not None}")
        print(f"Search Weightage: {search_weightage}")
        print(f"Search Weightage Type: {type(search_weightage)}")

        headers = {
            "X-TYPESENSE-API-KEY": api_key
        }

        search_params = {
            'q': query,
            'query_by': 'product_name,search_product_name,brand_name,composition_salt,product_info',
            'include_fields': 'product_name,name,packing_unit_master,image,sale_price,search_product_name,mrp_price,unit_master,quantity,product_info,out_of_stock',
            'page': page_no,
            "prefix": "true,false,false,false,false",
            "weights": f"{search_weightage['product_name']},{search_weightage['search_product_name']},{search_weightage['brand_name']},{search_weightage['composition_salt']},{search_weightage['product_info']}",
            # out-of-stock products are searchable too; in-stock ones are ranked first
            "filter_by": "is_deleted:=0",
            "sort_by": "out_of_stock:asc,_text_match:desc"
        }

        print("\n--- TYPESENSE SEARCH PARAMETERS ---")
        print(json.dumps(search_params, indent=2))
        print("-----------------------------------\n")

        response = requests.get(url, headers=headers, params=search_params, timeout=5)

        print("STEP 2: Status Code:", response.status_code)
        print("STEP 3: Raw Response:", response.text)

        # ✅ SAFE JSON PARSE
        try:
            json_data = response.json()
            print("STEP 4: Parsed JSON:", json_data)

            found = json_data.get("found", "KEY NOT FOUND")
            typesense_logger.info(f"Search Document Found {found} for {query}")

        except Exception as json_error:
            print("❌ JSON PARSE ERROR:", str(json_error))
            typesense_logger.error(f"JSON Error: {str(json_error)} | Raw: {response.text}")

        return response  # ✅ ALWAYS RETURN

    except Exception as e:
        print("❌ EXCEPTION:", str(e))
        print(f"❌ EXCEPTION TYPE: {type(e).__name__}")
        import traceback
        print("❌ FULL TRACEBACK:")
        traceback.print_exc()
        typesense_logger.error(f"Search Document Error: {str(e)}")

        return None  # explicit




# def search_document(collection_name, query, page_no) :
#     try:
#         url = ts_url+"/collections/"+collection_name+"/documents/search"
#         headers = {
#             "X-TYPESENSE-API-KEY": api_key
#         }        
#         search_params = {
#             'q': query,
#             'query_by': 'product_name,search_product_name,brand_name,composition_salt,product_info',
#             'include_fields' : 'product_name,name,packing_unit_master,image,sale_price,search_product_name,mrp_price,unit_master,quantity,product_info',
#             'page': page_no,
#             "prefix": f"true,false,false,false,false",
#             "weights": f"{search_weightage['product_name']},{search_weightage['search_product_name']},{search_weightage['brand_name']},{search_weightage['composition_salt']},{search_weightage['product_info']}",
#             "filter_by": "out_of_stock:=0 && is_deleted:= 0"

#         }
#         response = requests.get(url, headers=headers,  params=search_params)
#         typesense_logger.info(f"Search Document Found {response.json()['found']} for {query}" )
#         return response
#     except Exception as e:
#         typesense_logger.info(f"Search Document Error is {str(e)}" )
        