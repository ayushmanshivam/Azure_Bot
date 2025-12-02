import "dotenv/config";
import express from "express";
import axios from "axios";
import WebSocket from "ws";

import * as sdk from "microsoft-cognitiveservices-speech-sdk";

import {
  CallAutomationClient,
  MediaStreamingType,
  MediaStreamingTransportType,
  MediaStreamingAudioFormat
} from "@azure/communication-call-automation";


// --------------------------------------------------------------------
// ENV
// --------------------------------------------------------------------
const PORT = process.env.PORT || 5050;
const ACS_CONNECTION_STRING = process.env.ACS_CONNECTION_STRING;
const SPEECH_KEY = process.env.SPEECH_KEY;
const SPEECH_REGION = process.env.SPEECH_REGION;
const PYTHON_RECOGNIZED_URL = process.env.PYTHON_RECOGNIZED_URL;


// --------------------------------------------------------------------
// ACS CLIENT
// --------------------------------------------------------------------
const callClient = new CallAutomationClient(ACS_CONNECTION_STRING);


// --------------------------------------------------------------------
// EXPRESS SERVER
// --------------------------------------------------------------------
const app = express();
app.use(express.json());


// ====================================================================
// 1. Start media streaming for the given call_id
// ====================================================================
app.post("/startMedia", async (req, res) => {
  const callId = req.body.call_id;

  console.log("Start media streaming for:", callId);

  try {
    const callConnection = callClient.getCallConnection(callId);

    await callConnection.startMediaStreaming({
      transportType: MediaStreamingTransportType.Websocket,
      contentType: MediaStreamingType.Audio,
      audioFormat: MediaStreamingAudioFormat.Pcm16K
    });

    const url = callConnection.getMediaStreaming().mediaStreamingUrl;
    console.log("WebSocket URL:", url);

    createSpeechStream(url, callId);

    res.json({ status: "stream_started" });
  } catch (err) {
    console.error(err);
    res.status(500).json({ error: err.message });
  }
});


// ====================================================================
// 2. Speech Stream Processor
// ====================================================================
function createSpeechStream(wsUrl, callId) {
  const ws = new WebSocket(wsUrl);

  const pushStream = sdk.AudioInputStream.createPushStream();
  const audioConfig = sdk.AudioConfig.fromStreamInput(pushStream);
  const speechConfig = sdk.SpeechConfig.fromSubscription(SPEECH_KEY, SPEECH_REGION);

  speechConfig.speechRecognitionLanguage = "en-US";

  const recognizer = new sdk.SpeechRecognizer(speechConfig, audioConfig);

  recognizer.recognized = async (sender, event) => {
    const text = event.result.text;
    if (text && text.length > 1) {
      console.log("Recognized:", text);

      await axios.post(PYTHON_RECOGNIZED_URL, {
        call_id: callId,
        text: text
      });
    }
  };

  recognizer.startContinuousRecognitionAsync();

  ws.onopen = () => console.log("ACS WebSocket opened");

  ws.onmessage = (msg) => {
    const data = msg.data;
    if (data instanceof Buffer) pushStream.write(data);
  };

  ws.onerror = (err) => console.error("WS Error:", err);

  ws.onclose = () => {
    console.log("Stream closed");
    pushStream.close();
  };
}


// --------------------------------------------------------------------
app.listen(PORT, () => {
  console.log(`Node STT Gateway running on port ${PORT}`);
});
