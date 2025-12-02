from langgraph.graph import StateGraph, END
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional

from rag import chat_rag
from rag import embeddings_util
from rag import ai_search
from bot import bot_logic
from snow import service_now

class BotState(BaseModel):
    user_query_text: Optional[str] = None
    messages: List[Dict[str, Any]] = Field(default_factory=list)
    answer: Optional[str] = None
    intent: Optional[str] = None
    retrieval: Any | None = None
    config: Dict[str, Any] | None = None

    history: List[Dict[str, Any]] = Field(default_factory=list)

    ticket_result: Optional[Dict[str, Any]] = None
    ticket_number: Optional[str] = None
    ticket_priority: Optional[str] = None
    ticket_impact: Optional[str] = None
    ticket_urgency: Optional[str] = None


def append_bot_response(state: BotState, text: str) -> BotState:
    updated_history = state.history + [{"role": "bot", "content": text}]
    return state.model_copy(update={"history": updated_history, "answer": text})


def memory_update_node(state: BotState) -> BotState:
    if state.messages:
        updated_history = state.history + [
            {"role": "user", "content": state.messages[-1]["content"]}
        ]
    else:
        updated_history = state.history
    return state.model_copy(update={"history": updated_history})


def intent_classifier(state: BotState) -> BotState:
    user_msg = (state.messages[-1]["content"] if state.messages else "") or ""
    intent = bot_logic.classify_intent(user_msg)
    return state.model_copy(update={"user_query_text": user_msg, "intent": intent})


def rag_node(state: BotState) -> BotState:
    history_context = "\n".join([m["content"] for m in state.history[-2:]])
    combined_query = f"{history_context}\nUser: {state.user_query_text}"
    embedding = embeddings_util.get_embedding(combined_query)
    docs = ai_search.search_similar_docs(embedding, top_k=3)
    return state.model_copy(update={"retrieval": docs})


def response_generator(state: BotState) -> BotState:
    if not state.retrieval:
        answer = "I could not find information about this issue."
        return append_bot_response(state, answer)

    answer = chat_rag.generate_answer(state.user_query_text, state.retrieval)
    return append_bot_response(state, answer)


def general_response_generator(state: BotState) -> BotState:
    answer = chat_rag.generate_general_response(state.user_query_text)
    return append_bot_response(state, answer)


def unknown_query_node(state: BotState) -> BotState:
    print("Inside unknown_query_node")
    answer = "I'm not sure about that. Could you try asking differently?"
    return append_bot_response(state, answer)


def ticket_create_node(state: BotState) -> BotState:
    print("inside_ticket_creation node")
    short_desc = bot_logic.generate_short_description(state.history)
    full_history_text = "\n".join([f"{m['role']}: {m['content']}" for m in state.history])

    description = (
        "Conversation Transcript:\n"
        "-------------------------\n"
        f"{full_history_text}\n\n"
        f"Detected Intent: {state.intent}\n"
        f"User Query: {state.user_query_text}\n"
    )

    priority, impact, urgency = bot_logic.determine_priority_from_history(state.history)

    result = service_now.create_incident(
        short_description=short_desc,
        description=description,
        priority=priority,
        impact=impact,
        urgency=urgency
    )

    if result and "number" in result:
        ticket_number = result["number"]
        answer = f"Your ticket was created successfully. Ticket Number: {ticket_number}"
    else:
        ticket_number = None
        answer = "I could not create a ServiceNow ticket at this time."

    new_state = state.model_copy(update={
        "ticket_result": result,
        "ticket_number": ticket_number,
        "ticket_priority": priority,
        "ticket_impact": impact,
        "ticket_urgency": urgency,
        "answer": answer
    })
    return append_bot_response(new_state, answer)


def ticket_read_node(state: BotState) -> BotState:
    ticket_number = None
    text_to_scan = (state.user_query_text or "") + " " + " ".join([m["content"] for m in state.history[-3:]])
    for token in text_to_scan.split():
        token_clean = token.strip().upper()
        if token_clean.startswith("INC") and len(token_clean) > 5:
            ticket_number = token_clean
            break

    if not ticket_number:
        answer = "Please provide a valid ticket number (for example: INC0012345)."
        return append_bot_response(state, answer)

    incident = service_now.get_incident(ticket_number)
    if incident:
        answer = (
            f"Ticket {incident.get('number')} - {incident.get('short_description')}\n"
            f"State: {incident.get('state')}, Priority: {incident.get('priority')}"
        )
    else:
        answer = f"I could not find a ticket with number {ticket_number}."

    new_state = state.model_copy(update={"ticket_number": ticket_number, "ticket_result": incident, "answer": answer})
    return append_bot_response(new_state, answer)


def intent_router(state: BotState):
    intent = (state.intent or "").upper()

    if intent == "GREETING":
        return "general_response"

    if intent == "IT_ISSUE_REQUEST":
        return "rag"

    if intent == "TICKET_REQUEST":
        msg = (state.user_query_text or "").upper()
        if any(tok in msg for tok in ("CREATE", "OPEN", "RAISE")):
            return "ticket_create"
        if any(tok in msg for tok in ("CHECK", "STATUS", "READ", "UPDATE")):
            return "ticket_read"
        return "ticket_create"

    if intent == "OTHER":
        return "unknown"

    return "unknown"


def build_graph():
    graph = StateGraph(BotState)
    
    graph.add_node("memory_update", memory_update_node)
    graph.add_node("intent_classifier", intent_classifier)
    graph.add_node("rag", rag_node)
    graph.add_node("response_generator", response_generator)
    graph.add_node("general_response", general_response_generator)
    graph.add_node("unknown", unknown_query_node)
    graph.add_node("ticket_create", ticket_create_node)
    graph.add_node("ticket_read", ticket_read_node)

    graph.add_conditional_edges(
        "intent_classifier",
        intent_router,
        {
            "general_response": "general_response",
            "rag": "rag",
            "ticket_create": "ticket_create",
            "ticket_read": "ticket_read",
            "unknown": "unknown"
        }
    )

    # Edges
    graph.add_edge("memory_update", "intent_classifier")

    graph.add_edge("rag", "response_generator")
    graph.add_edge("response_generator", END)

    graph.add_edge("general_response", END)
    graph.add_edge("unknown", END)

    graph.add_edge("ticket_create", END)
    graph.add_edge("ticket_read", END)

    # Entry
    graph.set_entry_point("memory_update")

    return graph.compile()

app = build_graph()
