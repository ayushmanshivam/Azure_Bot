# bot_logic.py
from botbuilder.core import ActivityHandler, TurnContext
from botbuilder.schema import Activity, ActivityTypes
from rag.translator import detect_language, translate_text
from openai import AzureOpenAI
from typing import Dict, List, Tuple

from rag.langgraph_flow import app, BotState
import config
import asyncio

# In-memory conversation store (replace with Redis for production)
CONVERSATION_STATE: Dict[str, BotState] = {}

client = AzureOpenAI(
    azure_endpoint=config.AZURE_OPENAI_ENDPOINT,
    api_key=config.AZURE_OPENAI_KEY,
    api_version=getattr(config, "AZURE_OPENAI_API_VERSION", "2024-08-01-preview")
)


def classify_intent(user_query: str) -> str:
    messages = [
        {
            "role": "system",
            "content": (
                "You are an intent classifier for an IT Helpdesk assistant. "
                "Classify into exactly one label: GREETING, IT_ISSUE_REQUEST, TICKET_REQUEST, OTHER. "
                "Return only the label."
            ),
        },
        {"role": "user", "content": user_query}
    ]
    try:
        resp = client.chat.completions.create(
            model=config.CHAT_MODEL,
            messages=messages,
            max_completion_tokens=8,
            temperature=0.0
        )
        print("Intent Classified as -  ")
        print (resp.choices[0].message.content.strip().upper())
        return resp.choices[0].message.content.strip().upper()
    except Exception as e:
        print("Intent classification failed:", e)
        return "OTHER"


def generate_short_description(history: List[Dict[str, str]]) -> str:
    
    conversation_text = "\n".join([f"{m['role']}: {m['content']}" for m in history])
    prompt = [
        {"role": "system", "content": (
            """You are an IT service management assistant tasked with generating concise and clear short descriptions for ServiceNow tickets.
            Given the ticket details including the issue or request description, affected service or system, and urgency or priority, create a short description that:
            - Summarizes the core problem or request clearly in 8 to 12 words.
            - Uses an action-oriented and professional tone.
            - Avoids jargon, filler, or unnecessary details.
            - Highlights the main impact or action needed.
            - Follows consistent formatting for easy reading and classification.
            
            Examples of effective short descriptions:
            - "Cannot access corporate email on Outlook desktop"
            - "Password reset request for VPN access"
            - "Network printer offline after firmware upgrade"
            - "Request access to finance shared folder"""
        )},
        {"role": "user", "content": conversation_text}
    ]
    try:
        resp = client.chat.completions.create(
            model=config.CHAT_MODEL,
            messages=prompt,
            max_completion_tokens=20,
            temperature=0.2
        )
        title = resp.choices[0].message.content.strip()
        return title.replace("\n", " ").strip()[:140]
    except Exception as e:
        print("Short description generation failed:", e)
        fallback = (history[-1]["content"] if history else "IT Support Request")
        return fallback[:140]


def determine_priority_from_history(history: List[Dict[str, str]]) -> Tuple[str, str, str]:
    
    text = " ".join([m["content"].lower() for m in history])
    if any(kw in text for kw in ("vpn down", "vpn unavailable", "cannot login", "domain down", "email down", "outage")):
        return ("1", "1", "1")
    if any(kw in text for kw in ("cannot access", "shared folder", "lost access", "permission denied")):
        return ("2", "2", "2")
    # lower-impact items
    if any(kw in text for kw in ("camera", "microphone", "peripheral", "printer")):
        return ("4", "4", "4")
    # default
    
    print ("determine_priority_from_history", "3", "3", "3" )
    return ("3", "3", "3")


class HelpdeskBot(ActivityHandler):
    async def on_message_activity(self, turn_context: TurnContext):
        user_query_raw = (turn_context.activity.text or "").strip()
        print(f"\nUSER MESSAGE: '{user_query_raw}'")
        await turn_context.send_activity(Activity(type=ActivityTypes.typing))

        current_lang = detect_language(f"User said: {user_query_raw}")
        print(f"DETECTED LANGUAGE → {current_lang}")
        if current_lang != "en":
            user_query = translate_text(user_query_raw, to_lang="en", from_lang=current_lang)
            print(f"TRANSLATED QUERY → {user_query}")
        else:
            user_query = user_query_raw

        thread_id = turn_context.activity.conversation.id

        # Load previous state or new BotState
        previous_state = CONVERSATION_STATE.get(thread_id, BotState())

        # Merge the incoming user message into previous state
        graph_input = previous_state.model_copy(update={
            "messages": [{"role": "user", "content": user_query}]
        })

        raw_state = app.invoke(graph_input.model_dump(), config={"configurable": {"thread_id": thread_id}})
        out_state = BotState(**raw_state)
        
        # Persist new state
        CONVERSATION_STATE[thread_id] = out_state

        final_answer = out_state.answer or "Sorry, I couldn't process that."

        print(f"LANGGRAPH ANSWER → {final_answer}")

        # Translate back if needed
        if current_lang != "en":
            final_answer = translate_text(final_answer, to_lang=current_lang, from_lang="en")
            print(f"TRANSLATED RESPONSE → {final_answer}")

        await turn_context.send_activity(final_answer)

    async def on_members_added_activity(self, members_added, turn_context: TurnContext):
        for member in members_added:
            if member.id != turn_context.activity.recipient.id:
                await turn_context.send_activity(
                    "Hi! I'm Teva Assistant, your IT Helpdesk bot. I can help with VPN, Teams, Outlook, "
                    "shared folder access, and password resets. How can I assist?"
                )