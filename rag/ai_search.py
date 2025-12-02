import requests
import config

def search_similar_docs(embedding_vector, top_k=1, intent_filter=None):

    url = f"{config.AZURE_SEARCH_ENDPOINT}/indexes/{config.AZURE_SEARCH_INDEX}/docs/search?api-version=2023-11-01"

    headers = {
        "Content-Type": "application/json",
        "api-key": config.AZURE_SEARCH_KEY
    }

    payload = {
        "vectorQueries": [
            {
                "kind": "vector",
                "vector": embedding_vector,
                "fields": "embedding",
                "k": top_k
            }
        ],
        "select": "id,title,content,category"
    }

    if intent_filter:
        intent_map = {
            "shared_folder_access": "category eq 'Shared Folder Access'",
            "shared_folder_mapping": "category eq 'Shared Folder Mapping'",
            "teams_issue": "category eq 'Teams Issue'",
            "vpn_issue": "category eq 'VPN Issue'",
            "outlook_issue": "category eq 'Outlook Issue'",
            "password_reset": "category eq 'Password Reset'",
        }

        filter_condition = intent_map.get(intent_filter)
        if filter_condition:
            payload["filter"] = filter_condition

    try:
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()

        results = response.json()
        hits = results.get("value", [])
        docs = [hit.get("content", "") for hit in hits]
        print(f"Retrieved {len(docs)} document(s) from Azure Search.")
        return docs

    except Exception as e:
        print("Vector search error (REST API):", e)
        if hasattr(e, "response") and e.response is not None:
            print("Response text:", e.response.text)
        return []


