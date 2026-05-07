"""
Orquestração do Agente 4 usando Microsoft Agent Framework SDK.

O Microsoft Agent Framework é o SDK oficial da Microsoft para construir agentes
de IA com suporte a:
  - Criação de agentes com instruções e ferramentas
  - Workflows multi-agente com WorkflowBuilder
  - Streaming de respostas
  - Integração nativa com Azure AI Foundry
  - Deploy como serviço HTTP

Neste exemplo usamos o AzureAIClient para criar um agente simples que
responde mensagens. O mesmo framework pode ser expandido para workflows
complexos com múltiplos agentes coordenados.

Arquitetura:
  Teams → M365 SDK (transporte) → Agent Framework (orquestração) → Azure AI Foundry (inferência)
"""

import os
from agent_framework.azure import AzureAIClient
from azure.identity.aio import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv(override=False)


async def create_agent_client():
    """
    Cria o AzureAIClient e retorna o agente configurado.

    O AzureAIClient conecta ao Azure AI Foundry e cria um agente com
    instruções específicas. O agente é stateless — cada chamada a .run()
    processa uma mensagem independentemente.

    Para cenários mais complexos, use WorkflowBuilder para orquestrar
    múltiplos agentes com roteamento e coordenação.
    """
    # Usar API key se disponível, senão DefaultAzureCredential
    api_key = os.environ.get("AZURE_OPENAI_API_KEY")

    if api_key:
        # Modo API Key — compatível com qualquer endpoint OpenAI
        from openai import AsyncOpenAI
        return AsyncOpenAI(
            base_url=os.environ["AZURE_OPENAI_ENDPOINT"],
            api_key=api_key,
        ), os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")
    else:
        # Modo Managed Identity — Azure AI Foundry nativo
        credential = DefaultAzureCredential()
        client = AzureAIClient(
            project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
            model_deployment_name=os.environ.get("FOUNDRY_MODEL_DEPLOYMENT_NAME", "gpt-4o"),
            credential=credential,
        )
        return client, None


class AgentFrameworkOrchestrator:
    """
    Orquestrador que encapsula o Microsoft Agent Framework.

    Expõe um método process_message() que pode ser chamado pelo M365 SDK
    para processar mensagens do Teams.

    Em modo API Key (nosso caso), usa AsyncOpenAI diretamente com system prompt.
    Em modo Foundry nativo, usa AzureAIClient.as_agent() com instruções.
    """

    SYSTEM_PROMPT = (
        "Você é um assistente inteligente e prestativo construído com o "
        "Microsoft Agent Framework. Responda de forma clara e concisa."
    )

    def __init__(self):
        self._client = None
        self._model = None
        self._initialized = False

    async def _ensure_initialized(self):
        if not self._initialized:
            self._client, self._model = await create_agent_client()
            self._initialized = True

    async def process_message(self, user_text: str) -> str:
        """
        Processa uma mensagem do usuário usando o Agent Framework.

        Args:
            user_text: Texto da mensagem do usuário

        Returns:
            str: Resposta gerada pelo agente
        """
        await self._ensure_initialized()

        if self._model:
            # Modo API Key — chamada direta via OpenAI client
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": self.SYSTEM_PROMPT},
                    {"role": "user", "content": user_text},
                ],
            )
            return response.choices[0].message.content
        else:
            # Modo Agent Framework nativo — usa .as_agent()
            async with self._client.as_agent(
                name="Agent4",
                instructions=self.SYSTEM_PROMPT,
            ) as agent:
                result = await agent.run(user_text)
                return result.text
