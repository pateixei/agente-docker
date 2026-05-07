"""
Servidor do Agente 2 - Microsoft 365 Agents SDK com aiohttp.

Este módulo configura o servidor HTTP que expõe o agente para o mundo externo.
A arquitetura de rotas é dividida em duas partes:

1. Sub-app Bot Framework (/api/messages):
   - Protegida por jwt_authorization_middleware (valida tokens JWT do Bot Framework)
   - Usa start_agent_process para processar atividades do protocolo Bot Framework
   - É o endpoint configurado no Teams Developer Portal como messaging endpoint
   - Recebe atividades do Teams (mensagens, typing, conversation updates)

2. App principal (/, /health, /chat):
   - SEM autenticação JWT — acessível diretamente para testes e health checks
   - /health: health check para monitoramento e load balancers
   - /chat: endpoint REST simples que chama o LLM diretamente (sem Bot Framework)

A separação em sub-apps é necessária porque o jwt_authorization_middleware rejeita
requisições sem token Bearer válido — se fosse aplicado globalmente, /health e /chat
retornariam 401 para chamadas diretas (curl, chat.py, etc.).
"""

import json
import logging
import os

from aiohttp import web
from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()

# Logging
ms_agents_logger = logging.getLogger("microsoft_agents")
ms_agents_logger.addHandler(logging.StreamHandler())
ms_agents_logger.setLevel(logging.INFO)

# Importa o agente M365 SDK e componentes
from agent import AGENT_APP, ADAPTER, CONNECTION_MANAGER, llm_client, deployment, tracer
# start_agent_process: função do SDK que processa uma requisição HTTP como atividade
#   do Bot Framework, roteia para o AgentApplication e retorna a resposta HTTP
# jwt_authorization_middleware: middleware aiohttp que valida tokens JWT Bearer
#   em cada requisição, verificando audience, issuer e assinatura
from microsoft_agents.hosting.aiohttp import start_agent_process, jwt_authorization_middleware


# --- Rotas ---

async def health(request: web.Request) -> web.Response:
    return web.json_response({"status": "ok"})


async def messages(request: web.Request) -> web.Response:
    """Endpoint Bot Framework /api/messages."""
    try:
        return await start_agent_process(request, AGENT_APP, ADAPTER)
    except Exception as e:
        logging.error(f"Erro ao processar mensagem: {e}")
        return web.json_response({"error": str(e)}, status=500)


async def chat(request: web.Request) -> web.Response:
    """Endpoint REST simples para testes locais (sem Bot Framework)."""
    try:
        body = await request.json()
        user_message = body.get("message", "")
        if not user_message:
            return web.json_response({"error": "campo 'message' obrigatório"}, status=400)

        with tracer.start_as_current_span("agent2.chat_endpoint") as span:
            span.set_attribute("user.message", user_message[:200])
            response = await llm_client.chat.completions.create(
                model=deployment,
                messages=[
                    {"role": "system", "content": "Você é um assistente inteligente e prestativo."},
                    {"role": "user", "content": user_message},
                ],
            )
            reply = response.choices[0].message.content
            span.set_attribute("llm.model", deployment)
            span.set_attribute("llm.usage.total_tokens", getattr(response.usage, 'total_tokens', 0))
            span.set_attribute("reply.length", len(reply))
            return web.json_response({"reply": reply})
    except Exception as e:
        logging.error(f"Erro no chat: {e}")
        return web.json_response({"error": str(e)}, status=500)


def create_app() -> web.Application:
    """
    Cria a aplicação aiohttp com duas camadas:

    Sub-app (/api/):
      - Middleware JWT que valida tokens do Bot Framework em cada requisição
      - Configuração do agent_configuration para que o middleware saiba qual
        Client ID esperar no audience do token
      - Rota POST /api/messages processada por start_agent_process

    App principal (/):
      - Sem middleware de autenticação
      - GET /health para monitoramento
      - POST /chat para testes diretos (sem Bot Framework)
    """
    # Sub-app com JWT auth para Bot Framework
    bot_app = web.Application(middlewares=[jwt_authorization_middleware])
    # agent_configuration: informa ao middleware qual é o Client ID esperado
    # no campo "audience" do token JWT (deve ser o Bot App ID, não o Blueprint)
    bot_app["agent_configuration"] = CONNECTION_MANAGER.get_default_connection_configuration()
    bot_app["agent_app"] = AGENT_APP
    bot_app["adapter"] = ADAPTER
    bot_app.router.add_post("/messages", messages)

    # App principal sem auth para health e chat
    app = web.Application()
    app.router.add_get("/health", health)
    app.router.add_post("/chat", chat)
    app.add_subapp("/api/", bot_app)
    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8001))
    app = create_app()
    web.run_app(app, host="0.0.0.0", port=port)
