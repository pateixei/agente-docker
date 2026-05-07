"""
Servidor do Agente 3 - M365 Agents SDK + AWS Agent Squad com aiohttp.
Mesma arquitetura de rotas do agent2 (sub-app JWT para Bot Framework).
"""

import logging
import os

from aiohttp import web
from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()

ms_agents_logger = logging.getLogger("microsoft_agents")
ms_agents_logger.addHandler(logging.StreamHandler())
ms_agents_logger.setLevel(logging.INFO)

from agent import AGENT_APP, ADAPTER, CONNECTION_MANAGER, tracer
from microsoft_agents.hosting.aiohttp import start_agent_process, jwt_authorization_middleware

# LLM client direto para endpoint /chat (sem Bot Framework)
llm_client = AsyncOpenAI(
    base_url=os.environ["AZURE_OPENAI_ENDPOINT"],
    api_key=os.environ["AZURE_OPENAI_API_KEY"],
)
deployment = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")


async def health(request: web.Request) -> web.Response:
    return web.json_response({"status": "ok", "orchestrator": "agent-squad"})


async def messages(request: web.Request) -> web.Response:
    try:
        return await start_agent_process(request, AGENT_APP, ADAPTER)
    except Exception as e:
        logging.error(f"Erro ao processar mensagem: {e}")
        return web.json_response({"error": str(e)}, status=500)


async def chat(request: web.Request) -> web.Response:
    try:
        body = await request.json()
        user_message = body.get("message", "")
        if not user_message:
            return web.json_response({"error": "campo 'message' obrigatório"}, status=400)

        with tracer.start_as_current_span("agent3.chat_endpoint") as span:
            span.set_attribute("user.message", user_message[:200])
            response = await llm_client.chat.completions.create(
                model=deployment,
                messages=[
                    {"role": "system", "content": "Você é um assistente inteligente."},
                    {"role": "user", "content": user_message},
                ],
            )
            reply = response.choices[0].message.content
            span.set_attribute("reply.length", len(reply))
            return web.json_response({"reply": reply})
    except Exception as e:
        logging.error(f"Erro no chat: {e}")
        return web.json_response({"error": str(e)}, status=500)


def create_app() -> web.Application:
    bot_app = web.Application(middlewares=[jwt_authorization_middleware])
    bot_app["agent_configuration"] = CONNECTION_MANAGER.get_default_connection_configuration()
    bot_app["agent_app"] = AGENT_APP
    bot_app["adapter"] = ADAPTER
    bot_app.router.add_post("/messages", messages)

    app = web.Application()
    app.router.add_get("/health", health)
    app.router.add_post("/chat", chat)
    app.add_subapp("/api/", bot_app)
    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8002))
    app = create_app()
    web.run_app(app, host="0.0.0.0", port=port)
