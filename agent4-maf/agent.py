"""
Agente 4 - M365 Agents SDK + Microsoft Agent Framework como camada de orquestração.

Substitui o LangGraph (agent2) e o Agent Squad (agent3) pelo Microsoft Agent
Framework SDK, demonstrando três opções de orquestração diferentes com a
mesma camada de transporte M365 SDK.

Camadas:
  M365 Agents SDK (transporte) → Agent Framework (orquestração) → Azure AI Foundry (inferência)
"""

import os
import sys
import traceback
import logging

from dotenv import load_dotenv

# --- M365 Agents SDK (transporte) ---
from microsoft_agents.hosting.aiohttp import CloudAdapter
from microsoft_agents.hosting.core import (
    AgentApplication,
    TurnState,
    TurnContext,
    MemoryStorage,
)
from microsoft_agents.activity import load_configuration_from_env
from microsoft_agents.authentication.msal import MsalConnectionManager

# --- Telemetria ---
from telemetry import setup_telemetry

load_dotenv(override=False)

logger = logging.getLogger(__name__)
tracer = setup_telemetry()

# --- Microsoft Agent Framework (orquestração) ---
from orchestrator import AgentFrameworkOrchestrator
framework_agent = AgentFrameworkOrchestrator()

# --- M365 SDK setup (idêntico aos agents 2 e 3) ---
agents_sdk_config = load_configuration_from_env(os.environ)
STORAGE = MemoryStorage()
CONNECTION_MANAGER = MsalConnectionManager(**agents_sdk_config)
ADAPTER = CloudAdapter(connection_manager=CONNECTION_MANAGER)

AGENT_APP = AgentApplication[TurnState](
    storage=STORAGE,
    adapter=ADAPTER,
    **agents_sdk_config,
)


@AGENT_APP.conversation_update("membersAdded")
async def on_members_added(context: TurnContext, _state: TurnState):
    await context.send_activity(
        "Olá! Sou o Agente 4, construído com M365 Agents SDK + Microsoft Agent Framework. "
        "Envie uma mensagem!"
    )
    return True


@AGENT_APP.activity("message")
async def on_message(context: TurnContext, _state: TurnState):
    user_text = (context.activity.text or "").replace("\u00a0", " ").replace("&nbsp;", " ").strip()
    with tracer.start_as_current_span("agent4.on_message") as span:
        span.set_attribute("user.message", user_text[:200])
        span.set_attribute("channel.id", context.activity.channel_id or "")
        try:
            with tracer.start_as_current_span("agent4.framework_invoke") as fw_span:
                fw_span.set_attribute("orchestrator", "microsoft-agent-framework")
                reply = await framework_agent.process_message(user_text)
                fw_span.set_attribute("reply.length", len(reply))
            span.set_attribute("reply.length", len(reply))
            await context.send_activity(reply)
            span.set_attribute("reply.sent", True)
        except Exception as e:
            span.set_attribute("error", True)
            span.set_attribute("error.message", str(e))
            span.record_exception(e)
            logger.error(f"Erro no Agent Framework: {e}")
            await context.send_activity(f"Erro ao processar: {e}")


@AGENT_APP.error
async def on_error(context: TurnContext, error: Exception):
    print(f"\n[on_turn_error] erro: {error}", file=sys.stderr)
    traceback.print_exc()
    await context.send_activity("Ocorreu um erro no agente.")
