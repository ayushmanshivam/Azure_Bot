# service_now.py
import requests
from requests.auth import HTTPBasicAuth
import config
from typing import Optional, Dict, Any

INSTANCE_URL = config.SERVICE_NOW_INSTANCE.rstrip("/")
USERNAME = config.SERVICE_NOW_USER
PASSWORD = config.SERVICE_NOW_PASSWORD


def test_connection() -> bool:
    url = f"{INSTANCE_URL}/api/now/table/incident"
    params = {"sysparm_limit": 1}
    try:
        r = requests.get(url, auth=HTTPBasicAuth(USERNAME, PASSWORD),
                         headers={"Content-Type": "application/json", "Accept": "application/json"},
                         params=params, timeout=10)
        if r.status_code == 200:
            print("ServiceNow connection OK")
            return True
        print("ServiceNow connection failed:", r.status_code, r.text)
        return False
    except Exception as e:
        print("ServiceNow connection error:", e)
        return False


def create_incident(
    short_description: str,
    description: str,
    priority: str = "3",
    impact: str = "3",
    urgency: str = "3",
    caller: str | None = None,
    category: str | None = None,
    channel: str = "Virtual Agent"
) -> Optional[Dict[str, Any]]:

    url = f"{INSTANCE_URL}/api/now/table/incident"

    payload = {
        "short_description": short_description,
        "description": description,
        "priority": priority,
        "impact": impact,
        "urgency": urgency,
        "contact_type": channel,      # This sets "Channel"
    }

    if caller:
        payload["caller_id"] = caller      # SNOW expects sys_id OR name depending on configuration

    if category:
        payload["category"] = category

    try:
        r = requests.post(
            url,
            auth=HTTPBasicAuth(USERNAME, PASSWORD),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            json=payload,
            timeout=15
        )

        if r.status_code in (200, 201):
            return r.json().get("result")

        print("Failed create incident:", r.status_code, r.text)
        return None

    except Exception as e:
        print("ServiceNow create incident exception:", e)
        return None


def get_incident(incident_number: str) -> Optional[Dict[str, Any]]:
    url = f"{INSTANCE_URL}/api/now/table/incident"
    params = {"sysparm_query": f"number={incident_number}"}
    try:
        r = requests.get(url, auth=HTTPBasicAuth(USERNAME, PASSWORD),
                         headers={"Content-Type": "application/json", "Accept": "application/json"},
                         params=params, timeout=10)
        if r.status_code == 200:
            results = r.json().get("result", [])
            if results:
                return results[0]
            return None
        print("Failed get incident:", r.status_code, r.text)
        return None
    except Exception as e:
        print("ServiceNow get incident exception:", e)
        return None
