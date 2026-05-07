"""
Grafo LangGraph para o Agente 2.

Define o fluxo de orquestração do agente usando LangGraph. O grafo é invocado
pelo handler on_message() do M365 Agents SDK, separando a camada de transporte
(Bot Framework) da camada de raciocínio (LangGraph).

Arquitetura:
  Teams → M365 SDK (transporte) → LangGraph (orquestração) → LLM (inferência)

O grafo atual é simples (chatbot → END), mas pode ser expandido para incluir:
  - Tool calling (buscar dados, APIs, banco de dados)
  - Roteamento condicional (direcionar para diferentes especialistas)
  - Memória de longo prazo (checkpoint, conversation history)
  - Human-in-the-loop (aprovação antes de executar ações)
  - Multi-agent (delegar para sub-agentes especializados)
"""

import os
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import MessagesState


def create_graph():
    """
    Cria e compila o grafo LangGraph.

    O LLM é configurado como ChatOpenAI com base_url apontando para o
    Azure AI Foundry (ou qualquer endpoint compatível com OpenAI).

    Returns:
        CompiledGraph: Grafo compilado pronto para ser invocado via .ainvoke()
    """
    llm = ChatOpenAI(
        base_url=os.environ["AZURE_OPENAI_ENDPOINT"],
        model=os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o"),
        api_key=os.environ["AZURE_OPENAI_API_KEY"],
    )

    async def chatbot(state: MessagesState) -> MessagesState:
        """Nó principal — chama o LLM com o histórico de mensagens."""
        response = await llm.ainvoke(state["messages"])
        return {"messages": [response]}

    # Construção do grafo
    graph = StateGraph(MessagesState)
    graph.add_node("chatbot", chatbot)
    graph.add_edge(START, "chatbot")
    graph.add_edge("chatbot", END)

    return graph.compile()
