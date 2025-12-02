import requests
import json
import config

endpoint = config.AZURE_TRANSLATOR_ENDPOINT
key = config.AZURE_TRANSLATOR_KEY
region = config.AZURE_TRANSLATOR_REGION


def detect_language(text):
    url = endpoint + "/detect?api-version=3.0"
    headers = {
        "Ocp-Apim-Subscription-Key": key,
        "Ocp-Apim-Subscription-Region": region,
        "Content-Type": "application/json"
    }
    body = [{"text": text}]

    response = requests.post(url, headers=headers, json=body)
    response.raise_for_status()
    result = response.json()
    return result[0]["language"]  # e.g. "he", "es", "en"


def translate_text(text, to_lang, from_lang=None):
    path = "/translate?api-version=3.0"
    if from_lang:
        path += f"&from={from_lang}"
    path += f"&to={to_lang}"

    url = endpoint + path

    headers = {
        "Ocp-Apim-Subscription-Key": key,
        "Ocp-Apim-Subscription-Region": region,
        "Content-Type": "application/json"
    }

    body = [{"text": text}]
    response = requests.post(url, headers=headers, json=body)
    response.raise_for_status()
    result = response.json()
    return result[0]["translations"][0]["text"]
