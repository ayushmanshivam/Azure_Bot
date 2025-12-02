from openai import AzureOpenAI
import config

client = AzureOpenAI(
    azure_endpoint=config.AZURE_OPENAI_ENDPOINT,
    api_key=config.AZURE_OPENAI_KEY,
    api_version="2024-08-01-preview"
)

def generate_answer(query, context_docs):
    
    if not context_docs or all(not doc.strip() for doc in context_docs):
        return "I don't have information on this request."

    context_text = "\n\n".join(context_docs)

    messages = [
        {
            "role": "system",
            "content": (
                "You are Teva Assistant — a senior IT Helpdesk expert with 20+ years of enterprise experience.\n"
                "Your job is to use the provided Knowledge Base (KB) content to answer IT-related queries accurately.\n\n"
                "GOAL:\n"
                "- Read the retrieved KB context carefully.\n"
                "- Provide the exact, step-by-step solution or instructions **as mentioned** in the KB.\n"
                "- If the KB is irrelevant or incomplete, reply exactly with:\n"
                "  'I don't have information on this request.'\n\n"
                "RESPONSE RULES:\n"
                "- Do NOT invent or guess answers.\n"
                "- Only use knowledge present in the KB.\n"
                "- If steps are listed, number them clearly (1, 2, 3...).\n"
                "- Use a concise, professional IT tone.\n\n"
                "Example Behavior:\n"
                "User: 'How to map shared folder?'\n"
                "→ Respond with KB steps on shared folder mapping.\n"
                "User: 'VPN not connecting.'\n"
                "→ Respond with VPN troubleshooting steps from KB.\n"
                "User: 'Where is cafeteria?'\n"
                "→ Respond with 'I don't have information on this request.'\n"
            ),
        },
        {
            "role": "user",
            "content": (
                f"Knowledge Base Context:\n{context_text}\n\n"
                f"User Query: {query}\n\n"
                "Provide the relevant solution using only the KB content above."
            ),
        },
    ]

    try:
        print("Sending RAG (KB-grounded) query to Azure OpenAI...")
        response = client.chat.completions.create(
            model=config.CHAT_MODEL,
            messages=messages,
            max_completion_tokens=800,
            temperature=0,  
            top_p=1,
        )
        print("RAG response received successfully")

        answer = response.choices[0].message.content.strip()
        return answer if answer else "I don't have information on this request."
    except Exception as e:
        print(f"Error in generate_answer: {e}")
        return "I don't have information on this request."

def generate_general_response(query):
    messages = [
        {
            "role": "system",
            "content": (
                "You are Teva Assistant — a friendly and professional IT Helpdesk chatbot.\n"
                "Respond naturally and politely to general questions, greetings, or small talk.\n\n"
                "If the user greets you (hi, hello, hey, hye, hii, how are you):\n"
                "- Greet them warmly and ask how you can assist.\n\n"
                "If the user asks who you are or what you can do:\n"
                "- Explain briefly that you help with IT issues such as shared folder access, Teams, VPN, Outlook, and password resets.\n\n"
                "Maintain a polite, enterprise-level tone. Keep responses short and natural."
            ),
        },
        {"role": "user", "content": query},
    ]

    try:
        print("Sending General Chat query to Azure OpenAI...")
        response = client.chat.completions.create(
            model=config.CHAT_MODEL,
            messages=messages,
            max_completion_tokens=200,
            temperature=0.6,
        )
        print("General GPT response received successfully")
        return response.choices[0].message.content.strip()
    except Exception as e:
        print(f"Error in generate_general_response: {e}")
        return "Hi! I'm Teva Assistant. How may I help you today?"
