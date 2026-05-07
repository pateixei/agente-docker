# Agente LangGraph + Azure AI Foundry (Docker)

Agente de IA simples usando **LangGraph** com modelo hospedado no **Azure AI Foundry**, servido via **FastAPI** em um container Docker.

## Pré-requisitos

- Docker / Docker Desktop
- Recurso Azure OpenAI (ou Azure AI Foundry) com um modelo implantado (ex: `gpt-4o`)

## Configuração

1. Copie o arquivo de exemplo e preencha com suas credenciais:

```bash
cp .env.example .env
```

Edite o `.env`:

```
AZURE_OPENAI_ENDPOINT=https://<seu-recurso>.openai.azure.com/
AZURE_OPENAI_DEPLOYMENT=gpt-4o
AZURE_OPENAI_API_KEY=<sua-chave>
AZURE_OPENAI_API_VERSION=2024-12-01-preview
```

## Executar

```bash
docker compose up --build
```

A API estará disponível em `http://localhost:8000`.

## Endpoints

| Método | Rota      | Descrição              |
|--------|-----------|------------------------|
| GET    | `/health` | Health check           |
| POST   | `/chat`   | Enviar mensagem ao agente |

### Exemplo de uso

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Olá, quem é você?"}'
```

Resposta:

```json
{
  "reply": "Olá! Sou um assistente de IA. Como posso ajudá-lo?"
}
```

## Estrutura

```
├── agent.py            # Grafo LangGraph (agente)
├── app.py              # API FastAPI
├── requirements.txt    # Dependências Python
├── Dockerfile
├── docker-compose.yml
├── .env.example
└── README.md
```
