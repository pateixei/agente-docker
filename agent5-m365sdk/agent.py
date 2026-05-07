"""
Agente 5 - M365 Agents SDK como única camada (transporte + roteamento).

Este agente demonstra o pattern mais simples e leve: usa apenas o M365 Agents
SDK sem nenhum framework de orquestração externo. O roteamento é feito via
decorators nativos do SDK (@AGENT_APP.activity, @AGENT_APP.message) e o LLM
é chamado diretamente no handler.

Ideal para:
  - Agentes simples de Q&A sem lógica de orquestração complexa
  - POCs rápidas que precisam de integração com Teams
  - Cenários onde o overhead de um framework de orquestração não se justifica

Camadas:
  M365 Agents SDK (transporte + roteamento) → OpenAI/Foundry (inferência direta)
"""

import os
import re
import sys
import traceback
import logging

from dotenv import load_dotenv
from openai import AsyncOpenAI

from microsoft_agents.hosting.aiohttp import CloudAdapter
from microsoft_agents.hosting.core import (
    AgentApplication,
    TurnState,
    TurnContext,
    MemoryStorage,
)
from microsoft_agents.activity import load_configuration_from_env
from microsoft_agents.authentication.msal import MsalConnectionManager

from telemetry import setup_telemetry

load_dotenv()

logger = logging.getLogger(__name__)
tracer = setup_telemetry()

# --- LLM client (chamada direta, sem orquestrador) ---
llm_client = AsyncOpenAI(
    base_url=os.environ["AZURE_OPENAI_ENDPOINT"],
    api_key=os.environ["AZURE_OPENAI_API_KEY"],
)
deployment = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")

# --- M365 SDK setup ---
agents_sdk_config = load_configuration_from_env(os.environ)
STORAGE = MemoryStorage()
CONNECTION_MANAGER = MsalConnectionManager(**agents_sdk_config)
ADAPTER = CloudAdapter(connection_manager=CONNECTION_MANAGER)

AGENT_APP = AgentApplication[TurnState](
    storage=STORAGE,
    adapter=ADAPTER,
    **agents_sdk_config,
)


# --- Handlers nativos do M365 SDK (sem orquestrador externo) ---

@AGENT_APP.conversation_update("membersAdded")
async def on_members_added(context: TurnContext, _state: TurnState):
    await context.send_activity(
        "Olá! Sou o Agente 5, usando apenas o M365 Agents SDK. "
        "Sem orquestrador externo — simples e direto. Envie uma mensagem!"
    )
    return True


# Exemplo de roteamento por regex — o SDK suporta pattern matching nativo
@AGENT_APP.message(re.compile(r"^/help$", re.IGNORECASE))
async def on_help(context: TurnContext, _state: TurnState):
    await context.send_activity(
        "Comandos disponíveis:\n"
        "- `/help` — esta mensagem\n"
        "- `/ping` — verifica se o agente está respondendo\n"
        "- Qualquer outra mensagem — resposta via LLM"
    )


@AGENT_APP.message(re.compile(r"^/ping$", re.IGNORECASE))
async def on_ping(context: TurnContext, _state: TurnState):
    await context.send_activity("Pong! 🏓")


# Handler catch-all para mensagens — chama o LLM diretamente
@AGENT_APP.activity("message")
async def on_message(context: TurnContext, _state: TurnState):
    user_text = (context.activity.text or "").replace("\u00a0", " ").replace("&nbsp;", " ").strip()
    with tracer.start_as_current_span("agent5.on_message") as span:
        span.set_attribute("user.message", user_text[:200])
        span.set_attribute("channel.id", context.activity.channel_id or "")
        try:
            with tracer.start_as_current_span("agent5.llm_direct") as llm_span:
                llm_span.set_attribute("llm.model", deployment)
                response = await llm_client.chat.completions.create(
                    model=deployment,
                    messages=[
                        {"role": "system", "content": "Você é um assistente inteligente e prestativo."},
                        {"role": "user", "content": user_text},
                    ],
                )
                reply = response.choices[0].message.content
                llm_span.set_attribute("llm.usage.total_tokens", getattr(response.usage, 'total_tokens', 0))
            span.set_attribute("reply.length", len(reply))
            await context.send_activity(reply)
            span.set_attribute("reply.sent", True)
        except Exception as e:
            span.set_attribute("error", True)
            span.record_exception(e)
            logger.error(f"Erro ao chamar LLM: {e}")
            await context.send_activity(f"Erro ao processar: {e}")


@AGENT_APP.error
async def on_error(context: TurnContext, error: Exception):
    print(f"\n[on_turn_error] erro: {error}", file=sys.stderr)
    traceback.print_exc()
    await context.send_activity("Ocorreu um erro no agente.")
