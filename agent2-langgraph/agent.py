"""
Agente 2 - Usando Microsoft 365 Agents SDK com Azure AI Foundry.

Este módulo implementa um agente de IA integrado ao Microsoft Teams usando o
M365 Agents SDK. O SDK fornece o protocolo Bot Framework para comunicação
bidirecional com o Teams (receber mensagens e enviar respostas).

Componentes do M365 Agents SDK utilizados:
- AgentApplication: Container principal do agente. Gerencia o ciclo de vida
  das conversas, roteamento de atividades (messages, conversation updates,
  typing indicators) e estado (TurnState).
- CloudAdapter: Adaptador que conecta o agente ao Bot Framework Service.
  Responsável por processar requisições HTTP do Bot Connector e enviar
  respostas de volta via smba.trafficmanager.net.
- MsalConnectionManager: Gerencia autenticação MSAL (Microsoft Authentication
  Library). Valida tokens JWT recebidos do Teams e obtém tokens
  client_credentials para enviar replies ao Bot Connector.
- MemoryStorage: Armazenamento em memória para estado da conversa.
  Em produção, substituir por BlobStorage ou CosmosDbStorage.
- load_configuration_from_env: Carrega configuração do SDK a partir de
  variáveis de ambiente CONNECTIONS__SERVICE_CONNECTION__*.

O LLM (Azure AI Foundry / GPT-4o) é agnóstico ao SDK — qualquer provedor
com API compatível com OpenAI pode ser usado.

Camadas:
  M365 Agents SDK (transporte) → LangGraph (orquestração) → LLM (inferência)
"""

import os
import re
import sys
import traceback
import logging

from dotenv import load_dotenv
from openai import AsyncOpenAI
from langchain_core.messages import HumanMessage

# --- Imports do M365 Agents SDK ---
# CloudAdapter: processa requisições HTTP do Bot Framework e envia replies
from microsoft_agents.hosting.aiohttp import CloudAdapter

# AgentApplication: container do agente com roteamento de atividades
# TurnState: estado da conversa por turno (cada mensagem é um "turno")
# TurnContext: contexto da atividade atual (mensagem, conversa, canal)
# MemoryStorage: storage em memória para estado (substituir em produção)
from microsoft_agents.hosting.core import (
    AgentApplication,
    TurnState,
    TurnContext,
    MemoryStorage,
)
# load_configuration_from_env: lê CONNECTIONS__SERVICE_CONNECTION__* do environ
# e constrói o dict de configuração esperado pelo SDK
from microsoft_agents.activity import load_configuration_from_env

load_dotenv()

logger = logging.getLogger(__name__)

# --- Telemetria OpenTelemetry ---
from telemetry import setup_telemetry
tracer = setup_telemetry()

# --- Azure AI Foundry LLM client (usado pelo endpoint /chat) ---
endpoint = os.environ["AZURE_OPENAI_ENDPOINT"]
api_key = os.environ["AZURE_OPENAI_API_KEY"]
deployment = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")

# Client OpenAI direto — usado apenas pelo endpoint /chat (sem Bot Framework)
llm_client = AsyncOpenAI(
    base_url=endpoint,
    api_key=api_key,
)

# --- LangGraph: camada de orquestração ---
# O grafo LangGraph é invocado pelo handler on_message() para processar
# mensagens do Teams. Separa a lógica de raciocínio do transporte Bot Framework.
from graph import create_graph
langgraph_agent = create_graph()

# --- M365 Agents SDK setup ---
# load_configuration_from_env lê as variáveis CONNECTIONS__SERVICE_CONNECTION__*
# e constrói um dict com a estrutura esperada pelo SDK:
# {
#   'CONNECTIONS': {'SERVICE_CONNECTION': {
#     'TYPE': 'MultiTenant',
#     'SETTINGS': {'CLIENTID': '...', 'CLIENTSECRET': '...', 'TENANTID': '...', 'AUTHORITY': '...'}
#   }}
# }
agents_sdk_config = load_configuration_from_env(os.environ)
STORAGE = MemoryStorage()

# MsalConnectionManager: gerencia autenticação via MSAL.
# - Valida tokens JWT nas requisições recebidas do Teams (audience, issuer, assinatura)
# - Obtém tokens client_credentials para enviar replies ao Bot Connector
# O TYPE=MultiTenant e AUTHORITY=botframework.com são obrigatórios porque o
# Bot Connector só aceita tokens emitidos pelo tenant botframework.com.
from microsoft_agents.authentication.msal import MsalConnectionManager
CONNECTION_MANAGER = MsalConnectionManager(**agents_sdk_config)

# CloudAdapter com connection_manager: habilita autenticação nas requisições.
# Sem connection_manager, o adapter aceita requisições anônimas (apenas para dev).
ADAPTER = CloudAdapter(connection_manager=CONNECTION_MANAGER)

# AgentApplication: container principal do agente.
# Gerencia o ciclo de vida das conversas e roteia atividades para os handlers
# registrados abaixo (@AGENT_APP.activity, @AGENT_APP.conversation_update, etc.)
AGENT_APP = AgentApplication[TurnState](
    storage=STORAGE,
    adapter=ADAPTER,
    **agents_sdk_config,
)


# Handler: conversation_update/membersAdded
# Disparado quando um usuário abre o chat com o bot pela primeira vez.
# No Teams, isso acontece ao clicar "Add" no app ou iniciar uma conversa.
@AGENT_APP.conversation_update("membersAdded")
async def on_members_added(context: TurnContext, _state: TurnState):
    await context.send_activity(
        "Olá! Sou o Agente 2, construído com o Microsoft 365 Agents SDK. "
        "Envie uma mensagem e eu responderei usando Azure AI Foundry."
    )
    return True


# Handler: activity/message
# Disparado para cada mensagem de texto enviada pelo usuário no Teams.
# O context.activity contém a atividade completa (texto, remetente, conversa, canal).
# O context.send_activity() envia a resposta de volta via Bot Connector.
# Nota: O Teams envia caracteres &nbsp; e \u00a0 no texto — limpamos antes de processar.
@AGENT_APP.activity("message")
async def on_message(context: TurnContext, _state: TurnState):
    user_text = (context.activity.text or "").replace("\u00a0", " ").replace("&nbsp;", " ").strip()
    with tracer.start_as_current_span("agent2.on_message") as span:
        span.set_attribute("user.message", user_text[:200])
        span.set_attribute("activity.id", context.activity.id or "")
        span.set_attribute("conversation.id", context.activity.conversation.id if context.activity.conversation else "")
        span.set_attribute("channel.id", context.activity.channel_id or "")
        try:
            # Invoca o grafo LangGraph com a mensagem do usuário.
            # O grafo orquestra o fluxo: chatbot → LLM → resposta.
            # Em grafos mais complexos, pode incluir tool calling, roteamento,
            # memória, multi-agent, etc.
            with tracer.start_as_current_span("agent2.langgraph_invoke") as lg_span:
                lg_span.set_attribute("langgraph.graph", "chatbot")
                result = await langgraph_agent.ainvoke(
                    {"messages": [HumanMessage(content=user_text)]}
                )
                reply = result["messages"][-1].content
                lg_span.set_attribute("reply.length", len(reply))
            span.set_attribute("reply.length", len(reply))
            await context.send_activity(reply)
            span.set_attribute("reply.sent", True)
        except Exception as e:
            span.set_attribute("error", True)
            span.set_attribute("error.message", str(e))
            span.record_exception(e)
            logger.error(f"Erro ao chamar LangGraph: {e}")
            await context.send_activity(f"Erro ao processar: {e}")


# Handler: error
# Disparado quando ocorre uma exceção não tratada em qualquer handler.
# Importante para logging e para informar o usuário que algo deu errado.
@AGENT_APP.error
async def on_error(context: TurnContext, error: Exception):
    print(f"\n[on_turn_error] erro: {error}", file=sys.stderr)
    traceback.print_exc()
    await context.send_activity("Ocorreu um erro no agente.")
