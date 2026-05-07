"""
Agente 3 - M365 Agents SDK + AWS Agent Squad como camada de orquestração.

Substitui o LangGraph do agent2 pelo Agent Squad (awslabs/agent-squad),
demonstrando que a camada de transporte (M365 SDK / Bot Framework) é
agnóstica em relação ao framework de orquestração.

Camadas:
  M365 Agents SDK (transporte) → Agent Squad (orquestração) → OpenAI/Foundry (inferência)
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

load_dotenv()

logger = logging.getLogger(__name__)
tracer = setup_telemetry()

# --- AWS Agent Squad (orquestração) ---
from orchestrator import create_orchestrator
squad = create_orchestrator()

# --- M365 SDK setup (idêntico ao agent2) ---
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
        "Olá! Sou o Agente 3, construído com M365 Agents SDK + AWS Agent Squad. "
        "Tenho especialistas em tecnologia e temas gerais. Envie uma mensagem!"
    )
    return True


@AGENT_APP.activity("message")
async def on_message(context: TurnContext, _state: TurnState):
    user_text = (context.activity.text or "").replace("\u00a0", " ").replace("&nbsp;", " ").strip()

    # Usar conversation ID como user/session para o Agent Squad
    user_id = context.activity.from_property.id if context.activity.from_property else "unknown"
    session_id = context.activity.conversation.id if context.activity.conversation else "session"

    with tracer.start_as_current_span("agent3.on_message") as span:
        span.set_attribute("user.message", user_text[:200])
        span.set_attribute("channel.id", context.activity.channel_id or "")
        try:
            # Invoca o Agent Squad — ele classifica a intenção e roteia
            # automaticamente para o agente mais adequado (geral ou técnico)
            with tracer.start_as_current_span("agent3.squad_route") as sq_span:
                response = await squad.route_request(
                    user_text,
                    user_id,
                    session_id,
                )
                # AgentProcessingResult.output pode ser string ou objeto com .content
                output = response.output
                reply = output.content if hasattr(output, 'content') else str(output)
                sq_span.set_attribute("squad.agent_name", response.metadata.agent_name if response.metadata else "unknown")

            span.set_attribute("reply.length", len(reply))
            span.set_attribute("routed_to", response.metadata.agent_name)
            await context.send_activity(reply)
            span.set_attribute("reply.sent", True)
        except Exception as e:
            span.set_attribute("error", True)
            span.set_attribute("error.message", str(e))
            span.record_exception(e)
            logger.error(f"Erro no Agent Squad: {e}")
            await context.send_activity(f"Erro ao processar: {e}")


@AGENT_APP.error
async def on_error(context: TurnContext, error: Exception):
    print(f"\n[on_turn_error] erro: {error}", file=sys.stderr)
    traceback.print_exc()
    await context.send_activity("Ocorreu um erro no agente.")
