import os
import json
import uuid
import logging
from datetime import datetime, timedelta

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware

# Bot Framework
from botbuilder.core import BotFrameworkAdapter, BotFrameworkAdapterSettings, TurnContext
from botbuilder.schema import Activity
from bot.bot_logic import HelpdeskBot

# RAG (your pipeline)
from rag.chat_rag import generate_answer

# ACS — Call Automation
from azure.communication.callautomation import CallAutomationClient

# Blob Storage
from azure.storage.blob import (
    BlobServiceClient,
    ContentSettings,
    generate_blob_sas,
    BlobSasPermissions
)

# Speech SDK (TTS only)
import azure.cognitiveservices.speech as speechsdk


# ================================================================
# LOGGING
# ================================================================
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("voicebot")


# ================================================================
# ENV VARIABLES
# ================================================================
APP_ID = os.getenv("MicrosoftAppId", "")
APP_PASSWORD = os.getenv("MicrosoftAppPassword", "")

ACS_ENDPOINT = os.getenv("ACS_ENDPOINT")
ACS_KEY = os.getenv("ACS_KEY")

STORAGE_CONN = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
SPEECH_KEY = os.getenv("SPEECH_KEY")
SPEECH_REGION = os.getenv("SPEECH_REGION")

VOICE_CALLBACK_URL = os.getenv("VOICE_CALLBACK_URL")  # Used for Event Grid delivery

TTS_CONTAINER = "recordings"


# ================================================================
# CLIENTS
# ================================================================
# ACS Client
call_client = CallAutomationClient(endpoint=ACS_ENDPOINT, credential=ACS_KEY)

# Blob Client
blob_service = BlobServiceClient.from_connection_string(STORAGE_CONN)
blob_container = blob_service.get_container_client(TTS_CONTAINER)

try:
    blob_container.create_container()
except Exception:
    pass

# Speech Client (TTS)
speech_config = speechsdk.SpeechConfig(subscription=SPEECH_KEY, region=SPEECH_REGION)
speech_config.speech_synthesis_voice_name = "en-US-JennyNeural"


# ================================================================
# BOT FRAMEWORK (for text chat)
# ================================================================
SETTINGS = BotFrameworkAdapterSettings(APP_ID, APP_PASSWORD)
ADAPTER = BotFrameworkAdapter(SETTINGS)
BOT = HelpdeskBot()

async def on_error(context: TurnContext, error: Exception):
    logger.error(f"BotFramework error: {error}")
    await context.send_activity("Oops! Something went wrong.")
ADAPTER.on_turn_error = on_error


# ================================================================
# FASTAPI APP
# ================================================================
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)


@app.get("/health")
async def health():
    return {"status": "ok"}


# ================================================================
# BOT FRAMEWORK — TEXT CHAT
# ================================================================
@app.post("/api/messages")
async def messages(req: Request):
    try:
        body = await req.json()
        auth_header = req.headers.get("Authorization", "")
        activity = Activity().deserialize(body)
        await ADAPTER.process_activity(activity, auth_header, BOT.on_turn)
        return Response(status_code=200)
    except Exception as e:
        logger.error("Error processing bot message")
        raise HTTPException(status_code=500, detail=str(e))


# ================================================================
# ACS → EVENT GRID → PYTHON
# ================================================================
@app.post("/api/voice/events")
async def voice_events(req: Request):
    events = await req.json()
    items = events if isinstance(events, list) else [events]

    logger.info("=== ACS EVENTS RECEIVED ===")
    logger.info(json.dumps(items, indent=2))

    first = items[0]

    # EventGrid Subscription Validation
    if first.get("eventType") == "Microsoft.EventGrid.SubscriptionValidationEvent":
        code = first["data"]["validationCode"]
        return {"validationResponse": code}

    # Iterate through ACS events
    for e in items:
        etype = e.get("eventType")
        data = e.get("data", {})

        if etype.endswith("IncomingCall"):
            await handle_incoming_call(data)

        elif etype.endswith("CallStarted") or etype.endswith("CallConnected"):
            await handle_call_connected(data)

        elif etype.endswith("CallEnded") or etype.endswith("CallDisconnected"):
            await handle_call_disconnected(data)

        else:
            logger.info(f"Unhandled ACS event: {etype}")

    return Response(status_code=202)


# ================================================================
# ACS EVENT HANDLERS
# ================================================================
async def handle_incoming_call(data):
    incoming_call_context = data.get("incomingCallContext")

    logger.info("Accepting incoming ACS call...")

    result = call_client.answer_call(
        incoming_call_context=incoming_call_context,
        callback_url=VOICE_CALLBACK_URL
    )

    call_id = result.call_connection.call_connection_id
    logger.info(f"Call accepted: {call_id}")

    # No transcription here (unsupported)
    
import requests

async def handle_call_connected(data):
    call_id = data.get("callConnectionId")
    logger.info(f"Call connected: {call_id}")

    try:
        requests.post(
            f"{os.getenv('NODE_URL')}/startMedia",
            json={"call_id": call_id}
        )
        logger.info("Requested Node.js to start media streaming")
    except Exception as e:
        logger.error(f"Failed to contact Node.js service: {e}")



async def handle_call_disconnected(data):
    call_id = data.get("callConnectionId")
    logger.info(f"Call disconnected: {call_id}")


# ================================================================
# NEW ENDPOINT:
# Node.js Speech Gateway → Python Recognized Speech
# ================================================================
@app.post("/api/voice/recognized")
async def recognized_speech(req: Request):
    """
    Node.js sends:
    {
        "call_id": "...",
        "text": "recognized speech here"
    }
    """
    body = await req.json()
    call_id = body.get("call_id")
    text = body.get("text", "")

    logger.info(f"[STT] Recognized text from Node.js: {text}")

    if not text:
        return {"status": "no_text"}

    # Step 1: RAG
    answer = generate_answer(text)
    logger.info(f"[RAG] Answer: {answer}")

    # Step 2: TTS
    audio_bytes = synthesize_audio(answer)
    if not audio_bytes:
        logger.error("TTS synthesis failed")
        return {"status": "tts_failed"}

    # Step 3: Upload to Blob
    audio_url = upload_audio_to_blob(audio_bytes)
    logger.info(f"[TTS] Blob Audio URL: {audio_url}")

    # Step 4: Play audio through ACS
    try:
        call_client.play_audio(call_id, audio_url)
        logger.info("[ACS] Audio playback triggered")
    except Exception as e:
        logger.error(f"[ACS] Failed to play audio: {e}")

    return {"status": "ok"}


# ================================================================
# HELPER FUNCTIONS: TTS + BLOB
# ================================================================
def synthesize_audio(text: str) -> bytes:
    synthesizer = speechsdk.SpeechSynthesizer(
        speech_config=speech_config,
        audio_config=None
    )
    result = synthesizer.speak_text_async(text).get()

    return result.audio_data if result.audio_data else None


def upload_audio_to_blob(audio_bytes: bytes) -> str:
    blob_name = f"tts_{uuid.uuid4()}.wav"
    blob = blob_container.get_blob_client(blob_name)

    blob.upload_blob(
        audio_bytes,
        overwrite=True,
        content_settings=ContentSettings(content_type="audio/wav")
    )

    sas = generate_blob_sas(
        account_name=blob_service.account_name,
        container_name=TTS_CONTAINER,
        blob_name=blob_name,
        account_key=blob_service.credential.account_key,
        permission=BlobSasPermissions(read=True),
        expiry=datetime.utcnow() + timedelta(minutes=30)
    )

    return f"{blob.url}?{sas}"


# ================================================================
# MAIN
# ================================================================
if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 3978))
    uvicorn.run("app:app", host="0.0.0.0", port=port)
