"""
Orquestração do Agente 3 usando AWS Agent Squad (antigo Multi-Agent Orchestrator).

O Agent Squad é o framework de orquestração multi-agente da AWS (awslabs).
Ele substitui o LangGraph como camada de orquestração, oferecendo:
  - Roteamento inteligente de intenções entre múltiplos agentes
  - Classificador baseado em LLM para direcionar mensagens
  - Suporte a agentes Bedrock, OpenAI, Lambda, Lex, e custom
  - Gerenciamento de contexto de conversa entre agentes
  - Respostas streaming e não-streaming

Neste exemplo criamos agentes customizados que usam AsyncOpenAI com o
endpoint do Azure AI Foundry, mas poderiam ser substituídos por
BedrockLLMAgent para usar modelos AWS nativos.

Arquitetura:
  Teams → M365 SDK (transporte) → Agent Squad (orquestração) → OpenAI/Foundry (inferência)
"""

import os
from typing import AsyncIterable, Union
from openai import AsyncOpenAI
from agent_squad.orchestrator import AgentSquad, AgentSquadConfig
from agent_squad.agents import Agent, AgentOptions, AgentProcessingResult
from agent_squad.classifiers import Classifier, ClassifierResult
from agent_squad.types import ConversationMessage


class FoundryClassifier(Classifier):
    """Classificador customizado usando Azure AI Foundry para rotear mensagens."""

    def __init__(self):
        super().__init__()
        self.client = AsyncOpenAI(
            base_url=os.environ["AZURE_OPENAI_ENDPOINT"],
            api_key=os.environ["AZURE_OPENAI_API_KEY"],
        )
        self.model = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")

    async def process_request(
        self,
        input_text: str,
        chat_history: list[ConversationMessage],
    ) -> ClassifierResult:
        # Montar descrição dos agentes disponíveis
        agents_desc = "\n".join(
            f"- {name}: {agent.description}"
            for name, agent in self.agent_descriptions.items()
        )

        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": f"""Você é um classificador de intenções.
Analise a mensagem do usuário e retorne APENAS o nome do agente mais adequado.
Agentes disponíveis:
{agents_desc}

Responda SOMENTE com o nome exato do agente, sem explicação."""},
                {"role": "user", "content": input_text},
            ],
        )

        selected = response.choices[0].message.content.strip()

        # Encontrar o agente pelo nome (ou fallback para o primeiro)
        matched_agent = None
        for name, agent in self.agent_descriptions.items():
            if name.lower() in selected.lower() or selected.lower() in name.lower():
                matched_agent = agent
                break

        if not matched_agent:
            # Fallback: usar primeiro agente
            matched_agent = next(iter(self.agent_descriptions.values()))

        return ClassifierResult(
            selected_agent=matched_agent,
            confidence=0.9,
        )


class FoundryAgent(Agent):
    """
    Agente customizado que usa AsyncOpenAI com Azure AI Foundry.
    Implementa a interface Agent do Agent Squad.
    """

    def __init__(self, options: AgentOptions, system_prompt: str = "Você é um assistente inteligente."):
        super().__init__(options)
        self.client = AsyncOpenAI(
            base_url=os.environ["AZURE_OPENAI_ENDPOINT"],
            api_key=os.environ["AZURE_OPENAI_API_KEY"],
        )
        self.model = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")
        self.system_prompt = system_prompt

    async def process_request(
        self,
        input_text: str,
        user_id: str,
        session_id: str,
        chat_history: list[ConversationMessage],
        additional_params: dict | None = None,
    ) -> Union[AgentProcessingResult, AsyncIterable[any]]:
        # Construir mensagens com histórico
        messages = [{"role": "system", "content": self.system_prompt}]
        for msg in chat_history:
            messages.append({"role": msg.role, "content": msg.content[0].get("text", "")})
        messages.append({"role": "user", "content": input_text})

        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
        )
        reply = response.choices[0].message.content

        return AgentProcessingResult(
            input_text=input_text,
            output=reply,
            agent_name=self.name,
        )


def create_orchestrator() -> AgentSquad:
    """
    Cria e configura o orquestrador Agent Squad com agentes especializados.
    """

    # Classificador customizado usando Foundry
    classifier = FoundryClassifier()

    orchestrator = AgentSquad(
        options=AgentSquadConfig(
            LOG_AGENT_CHAT=True,
            LOG_CLASSIFIER_CHAT=True,
            LOG_CLASSIFIER_RAW_OUTPUT=False,
        ),
        classifier=classifier,
    )

    # Agente generalista
    orchestrator.add_agent(FoundryAgent(
        options=AgentOptions(
            name="Assistente Geral",
            description="Agente generalista que responde perguntas sobre qualquer tema. "
                        "Use este agente quando a pergunta não se encaixa em nenhuma categoria específica.",
        ),
        system_prompt="Você é um assistente inteligente e prestativo. Responda de forma clara e concisa.",
    ))

    # Agente técnico
    orchestrator.add_agent(FoundryAgent(
        options=AgentOptions(
            name="Especialista Técnico",
            description="Especialista em tecnologia, programação, cloud computing (Azure, AWS, GCP), "
                        "DevOps, containers, Kubernetes, e arquitetura de software. "
                        "Use para perguntas técnicas e de engenharia.",
        ),
        system_prompt="Você é um especialista em tecnologia e engenharia de software. "
                      "Responda com profundidade técnica, incluindo exemplos de código quando relevante.",
    ))

    return orchestrator
