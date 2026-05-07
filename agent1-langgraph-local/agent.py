"""
Agente de IA simples usando LangGraph com Azure AI Foundry.
"""

import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import MessagesState

load_dotenv()

# Configuração do modelo via Azure AI Foundry (Models API - compatível com OpenAI)
llm = ChatOpenAI(
    base_url=os.environ["AZURE_OPENAI_ENDPOINT"],
    model=os.environ["AZURE_OPENAI_DEPLOYMENT"],
    api_key=os.environ["AZURE_OPENAI_API_KEY"],
)


def chatbot(state: MessagesState) -> MessagesState:
    """Nó principal do agente — chama o LLM."""
    response = llm.invoke(state["messages"])
    return {"messages": [response]}


# Grafo do agente
graph_builder = StateGraph(MessagesState)
graph_builder.add_node("chatbot", chatbot)
graph_builder.add_edge(START, "chatbot")
graph_builder.add_edge("chatbot", END)

agent = graph_builder.compile()
