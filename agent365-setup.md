# Relatório de Setup: Agente AI Docker + Microsoft 365 Agents SDK + Teams

**Data:** 14 de Abril de 2026  

---

## 1. Visão Geral

Este projeto demonstra como construir **agentes de IA em containers Docker**
integrados ao **Microsoft Teams** usando o **M365 Agents SDK**, com **diferentes
frameworks de orquestração** intercambiáveis. Os agentes podem rodar em
**qualquer plataforma de containers** (Azure, AWS, on-premises) sem restrições.

### Agentes e Frameworks

| Agente | Porta | Orquestração | Transporte | Descrição |
|--------|:---:|-------------|-----------|-----------|
| `agent1-langgraph-local` | 8000 | LangGraph | FastAPI (standalone) | Agente simples sem Teams, acesso via REST |
| `agent2-langgraph` | 8001 | LangGraph | M365 SDK + Teams | LangGraph como orquestrador com integração Teams |
| `agent3-agentsquad` | 8002 | AWS Agent Squad | M365 SDK + Teams | Multi-agent com classificador de intenções |
| `agent4-maf` | 8003 | MS Agent Framework | M365 SDK + Teams | SDK oficial Microsoft para agentes Foundry |
| `agent5-m365sdk` | 8004 | M365 SDK (nativo) | M365 SDK + Teams | Sem orquestrador externo, LLM direto + regex routing |

### Endpoints

Todos os agentes expõem o mesmo contrato REST, permitindo uso intercambiável:

| Endpoint | Método | Auth | Descrição |
|----------|--------|------|-----------|
| `/health` | GET | Não | Health check para monitoramento e load balancers |
| `/chat` | POST | Não | Endpoint REST simples — `{"message":"..."}` → `{"reply":"..."}` |
| `/api/messages` | POST | JWT (Bot Framework) | Protocolo Bot Framework para Teams, WebChat, etc. |

O endpoint `/chat` é independente do Bot Framework e funciona com chamadas HTTP
diretas (curl, chat.py, Postman, frontend web). O `/api/messages` é exclusivo para
canais Bot Framework (Teams) e exige autenticação JWT.

### Plataformas de Hosting

Os containers são **Docker padrão** (Python 3.12 slim) sem dependências de infraestrutura
Azure. Rodam em qualquer plataforma de containers:

| Plataforma | Azure | AWS | On-Prem |
|-----------|:---:|:---:|:---:|
| Container Apps / ECS Fargate | ✅ | ✅ | — |
| AKS / EKS | ✅ | ✅ | — |
| App Service (container) | ✅ | — | — |
| Docker / Podman / Kubernetes | ✅ | ✅ | ✅ |
| OpenShift | — | — | ✅ |

As únicas dependências externas são:
- **Entra ID** (`login.microsoftonline.com`) — autenticação JWT, acessível via HTTPS de qualquer rede
- **Bot Framework** (`smba.trafficmanager.net`) — comunicação com Teams, acessível via HTTPS
- **LLM endpoint** — configurável para qualquer provedor (Azure AI Foundry, AWS Bedrock, OpenAI, IARA, etc.)

### Arquitetura Final

![Arquitetura - 5 Agentes Docker + M365 SDK + Teams](architecture.png)

> Para editar o diagrama, abra [architecture.drawio](architecture.drawio) no VS Code
> (extensão Draw.io) ou em https://app.diagrams.net

---

## 2. Agent 1 — LangGraph + FastAPI (porta 8000)

### 2.1 Criação do projeto

Criamos um agente simples usando **LangGraph** com um único nó `chatbot` que chama o LLM.

**Arquivos:**<br>
- `agent.py` — Grafo LangGraph com `StateGraph(MessagesState)`, nó chatbot usando `ChatOpenAI`<br>
- `app.py` — API FastAPI com endpoints `/health` e `/chat`<br>
- `chat.py` — CLI interativo que conecta à API REST do container<br>
- `requirements.txt` — `langgraph`, `langchain-openai`, `langchain-core`, `python-dotenv`, `fastapi`, `uvicorn`<br>
- `Dockerfile` — Python 3.12 slim + uvicorn<br>
- `docker-compose.yml` — Orquestração dos containers<br>

### 2.2 Configuração do Azure AI Foundry

O endpoint do Foundry usa o formato OpenAI `/v1` (Models API).<br>
**Importante**: Usamos `ChatOpenAI` (com `base_url`) em vez de `AzureChatOpenAI`

```python
llm = ChatOpenAI(
    base_url=os.environ["AZURE_OPENAI_ENDPOINT"],
    model=os.environ["AZURE_OPENAI_DEPLOYMENT"],
    api_key=os.environ["AZURE_OPENAI_API_KEY"],
)
```

> **Nota:** Neste exemplo usamos o **Microsoft AI Foundry** para hospedar o modelo GPT-4o,
> mas o agente é agnóstico em relação ao provedor de LLM. O cliente pode usar o modelo
> ou API de sua preferência — incluindo as governadas na **plataforma IARA do Itaú** —
> bastando ajustar o `base_url`, `api_key` e `model` para apontar ao endpoint desejado.
> O M365 Agents SDK não tem acoplamento com o provedor de LLM.

```env
AZURE_OPENAI_ENDPOINT=https://ptx-*******.services.ai.azure.com/api/projects/ai-******/openai/v1
AZURE_OPENAI_DEPLOYMENT=gpt-4o
AZURE_OPENAI_API_KEY=<chave>
```

---

## 3. Agent 2 — Microsoft 365 Agents SDK (porta 8001)

### 3.1 Criação do agente

Criamos um segundo agente usando os pacotes oficiais do **Microsoft 365 Agents SDK para Python**:<br>

- `microsoft-agents-hosting-aiohttp`<br>
- `microsoft-agents-hosting-core`<br>
- `microsoft-agents-authentication-msal`<br>
- `microsoft-agents-activity`<br>
- `openai`<br>

**Arquivos em `agent2-langgraph/`:**<br>
- `agent.py` — `AgentApplication` do M365 SDK + `AsyncOpenAI` para LLM<br>
- `app.py` — Servidor aiohttp com rotas separadas:<br>
  - `/health` (GET) — sem auth<br>
  - `/chat` (POST) — sem auth, REST simples para testes<br>
  - `/api/messages` (POST) — Bot Framework com JWT middleware<br>
- `requirements.txt`<br>
- `Dockerfile` — Python 3.12 slim<br>

**Nota:** Os demais agentes-exemplo seguem o mesmo padrão de arquitetura deste agente 

### 3.2 Autenticação Bot Framework

O agent2-langgraph usa **MSAL** (Microsoft Authentication Library) para autenticar as mensagens
recebidas do Teams. Isso é necessário porque o protocolo Bot Framework exige validação
de tokens JWT em todas as requisições — cada mensagem enviada pelo Teams ao agente
inclui um token Bearer que precisa ser verificado para garantir que a mensagem é
legítima e veio do Bot Framework Service (não de um atacante).

O MSAL é responsável por:
- **Validar tokens JWT** recebidos nas requisições do Teams (verificação de audience,
  issuer, assinatura)
- **Obter tokens `client_credentials`** para enviar replies de volta ao Bot Connector
  (`smba.trafficmanager.net`)

```python
from microsoft_agents.authentication.msal import MsalConnectionManager
CONNECTION_MANAGER = MsalConnectionManager(**agents_sdk_config)
ADAPTER = CloudAdapter(connection_manager=CONNECTION_MANAGER)
```

#### Por que o endpoint `/api/messages`?

O endpoint `POST /api/messages` é o **padrão do protocolo Bot Framework**. É para esta
URL que o Bot Framework Service envia todas as atividades (mensagens, typing indicators,
conversation updates, etc.) do canal Teams. O caminho `/api/messages` é configurado no
Teams Developer Portal como **messaging endpoint** do bot.

As rotas foram separadas em sub-apps para que `/health` e `/chat` não exijam
autenticação JWT — esses endpoints são usados para testes locais e health checks,
e não fazem parte do protocolo Bot Framework:

```python
# Sub-app com JWT auth — protocolo Bot Framework (Teams, WebChat)
bot_app = web.Application(middlewares=[jwt_authorization_middleware])
bot_app.router.add_post("/messages", messages)

# App principal sem auth — endpoints auxiliares
app = web.Application()
app.router.add_get("/health", health)
app.router.add_post("/chat", chat)
app.add_subapp("/api/", bot_app)
```

---

## 4. Infraestrutura

### 4.1 Docker

Os agentes rodam em containers Docker orquestrados por `docker-compose`.

Instale o Docker segundo as recomendações para seu sistema operacional. Para Windows:
```powershell
winget install Docker.DockerDesktop
```

**docker-compose.yml:**

```yaml
services:
  langgraph-local:
    build: ./agent1-langgraph-local
    ports:
      - "8000:8000"
    env_file:
      - .env
    restart: unless-stopped

  langgraph:
    build: ./agent2-langgraph
    ports:
      - "8001:8001"
    env_file:
      - .env
    restart: unless-stopped

  agentcore:
    build: ./agent3-agentsquad
    ports:
      - "8002:8002"
    env_file:
      - .env
    restart: unless-stopped

  maf:
    build: ./agent4-maf
    ports:
      - "8003:8003"
    env_file:
      - .env
    restart: unless-stopped

  m365sdk:
    build: ./agent5-m365sdk
    ports:
      - "8004:8004"
    env_file:
      - .env
    restart: unless-stopped
```

> **Nota:** em um ambiente produtivo, os agentes podem ser executados em um ambiente corporativo que suporte containers, como o Azure Kubernetes Service, Azure Container Apps, AWS EKS ou AWS ECS, dentre outros. Para um agente produtivo, deve-se adotar uma arquitetura construída com mecanismos de escalabilidade, segurança e compliance adequados. 

### 4.2 Publicação de Endpoint Público

O Bot Framework Service precisa alcançar o endpoint `/api/messages` do agente via
**HTTPS público**. Isso é um requisito do protocolo — o Bot Framework envia atividades
(mensagens, typing, etc.) via HTTP POST para a URL configurada no Teams Developer
Portal como messaging endpoint (i.e. a URL do agente no endpoint `/api/messages`).

#### Para desenvolvimento: exposição via tunnel https `ngrok`

Neste exemplo usamos **ngrok** para expor o container local via túnel HTTPS:

```bash
# Instalar ngrok no WSL
wsl -e bash -c "curl -s https://ngrok-agent.s3.amazonaws.com/ngrok.asc | \
  sudo tee /etc/apt/trusted.gpg.d/ngrok.asc && \
  echo 'deb https://ngrok-agent.s3.amazonaws.com buster main' | \
  sudo tee /etc/apt/sources.list.d/ngrok.list && \
  sudo apt-get update && sudo apt-get install -y ngrok"

# Configurar token
wsl -e bash -c "ngrok config add-authtoken <token>"

# Iniciar túnel
wsl -e bash -c "ngrok http 8001 --log=stdout"
```

URL pública gerada neste exemplo: `https://embezzle-massive-wasabi.ngrok-free.dev`

#### Para produção: soluções seguras

O ngrok **não é adequado para produção**. Em ambientes corporativos, o endpoint do
agente deve ser protegido por soluções robustas, como por exemplo:

- **Azure API Management** ou **AWS API Gateway** como reverse proxy com WAF,
  rate limiting e IP whitelisting (apenas IPs do Bot Framework Microsoft)
- **Azure Front Door** ou **AWS CloudFront** como CDN global com WAF
- **Azure Container Apps** ou **AWS ECS** com internal ingress + private endpoint
- mTLS entre o gateway e o backend do agente

O endpoint público deve ser o gateway (APIM, API Gateway, Front Door) — nunca
o container do agente diretamente.

---

## 5. Integração com Microsoft 365 (A365)

### 5.1 Login no tenant A365

O primeiro passo é autenticar o Azure CLI no tenant Microsoft 365 onde o agente
será registrado. Neste caso, o tenant `1a5f06a0-****-****-****-31c21077572c`
(Contoso/M365CPI) é um **tenant de desenvolvimento** que possui licenças M365 e
Entra ID, mas **não tem subscriptions Azure** associadas.

O parâmetro `--allow-no-subscriptions` é obrigatório porque, por padrão, o `az login`
espera encontrar pelo menos uma subscription Azure. Sem este flag, o login falharia
com erro de "no subscriptions found". O `--use-device-code` foi necessário porque
o ambiente corporativo bloqueava o fluxo de login interativo via browser redirect.

Esta sessão do Azure CLI é usada por todos os passos seguintes (`a365 config init`,
`setup blueprint`, `create-instance`) para:<br>
- Identificar o tenant e o usuário logado<br>
- Obter tokens para o Microsoft Graph<br>
- Criar e configurar recursos no Entra ID<br>

```powershell
az login --tenant 1a5f06a0-****-****-****-31c21077572c --allow-no-subscriptions --use-device-code
```

### 5.2 `a365 config init`

O `config init` é um wizard interativo que gera o arquivo `a365.config.json` —
o manifesto central que define todos os parâmetros do agente. Este arquivo é
consumido por todos os comandos subsequentes (`setup blueprint`, `create-instance`,
`deploy`, etc.).

O wizard detectou automaticamente:<br>
- **Tenant e subscription** a partir da sessão do `az login`<br>
- **Tipo de projeto** (Python) ao analisar a pasta do deploy path<br>
- **Nomes padrão** para blueprint, identity, UPN e user display name

O **Client App ID** (`b3e4cf94...`) é a app registration previamente criada no
Entra ID com permissões delegadas específicas para o CLI (como
`AgentIdentityBlueprint.ReadWrite.All`, `Application.ReadWrite.All`). Esta app
não é o agente em si — é a identidade que o CLI usa para executar operações
administrativas no tenant.<br>

Definimos `needDeployment: false` porque o agente roda localmente em Docker
(não será deployado no Azure App Service pelo CLI).

> **Nota:** _A criação do Client App Id foi executada previamente e uma única vez no tenant por um global admin, não há necessidade de ter um Client App ID por agente_. 


Wizard interativo configurou:

| Parâmetro | Valor |
|----------|-------|
| Client App ID | `b3e4cf94-****-****-****-2fc25ef5666e` |
| Agent Name | `agent2a365docker` |
| Messaging Endpoint | `https://embezzle-massive-wasabi.ngrok-free.dev/api/messages` |
| Agent UPN | `agent2a365docker@M365CPI287*****.onmicrosoft.com` |
| Manager Email | `admin@M365CPI287*****.onmicrosoft.com` |
| Location | `eastus` |
| Need Deployment | `false` (sem Azure App Service) |

Arquivo gerado: `a365.config.json`

### 5.3 `a365 setup blueprint`

O blueprint é o conceito central do modelo de identidade do Microsoft 365 Agents SDK.
Ele funciona como um **template de identidade** — uma app registration no Entra ID que
define quem o agente é, quais permissões ele pode herdar, e como ele se autentica no
ecossistema Microsoft 365.

O que o `setup blueprint` faz internamente:

1. **Cria uma App Registration no Entra ID** — registra uma nova aplicação
   (`agent2a365docker Blueprint`) com o tipo especial "agentic application",
   que é reconhecido pelo M365 como uma identidade de agente.

2. **Cria o Service Principal** — provisiona o enterprise application correspondente
   no tenant, permitindo que a app seja usada para autenticação e autorização.

3. **Configura permissões herdáveis** — define os scopes do Microsoft Graph que
   instâncias criadas a partir deste blueprint poderão herdar (Mail, Chat, Files,
   ChannelMessage, etc.). Estas são permissões **delegadas** — o agente atua em nome
   de um usuário, não como aplicação standalone.

4. **Concede delegated consent** para `AgentIdentityBlueprint.ReadWrite.All` — permissão
   necessária para que o CLI possa gerenciar blueprints no tenant.

O processo exige autenticação interativa via browser (Windows Account Manager) porque
a operação `Application.ReadWrite.All` no Graph requer consentimento do usuário
administrador.

```powershell
a365 setup blueprint --config a365.config.json
```

- **Blueprint App ID:** `9173c79a-****-****-****-ebc6c13a6c47`
- **Service Principal ID:** `3749069b-****-****-****-e0999fd107fe`
- Permissão `AgentIdentityBlueprint.ReadWrite.All` concedida automaticamente

> **Nota:** O Blueprint App é classificado como "agentic application" pelo Entra ID.
> Isso significa que ele **não pode obter tokens app-only** (`client_credentials`)
> para recursos como o Bot Framework Connector (erro `AADSTS82001`). Por isso,
> na integração com Teams, usamos um Bot ID separado (seção 6.1 passo 3).

### 5.4 Geração do Client Secret

O comando `a365 setup blueprint` cria a app registration (blueprint) no Entra ID, mas
**não gera automaticamente um client secret** para ela. O secret é necessário porque
o `a365 create-instance` (passo seguinte) precisa autenticar como a app do blueprint
para registrar a identidade do agente no tenant — operação que exige credenciais
`client_credentials` (app-only token) contra o Microsoft Graph.

Sem o secret, o `create-instance` falha com erro de autenticação, pois não consegue
obter um token em nome da app do blueprint.

```powershell
az ad app credential reset --id 9173c79a-****-****-****-ebc6c13a6c47 --append
```

> **Nota:** Usamos `--append` para adicionar um novo secret sem remover credenciais
> existentes. O secret foi adicionado manualmente ao `a365.config.json`
> (campo `agentBlueprintClientSecret`) e ao `.env`.

### 5.5 `a365 create-instance`

Este passo cria a **instância operacional** do agente no tenant Microsoft 365. Enquanto
o blueprint (passo 6.3) define o "template" da identidade do agente, o `create-instance`
materializa essa identidade criando:

1. **Agentic App (Enterprise Application)** — um service principal no Entra ID que
   representa o agente em execução. É esta app que recebe os grants de permissão
   delegada para acessar recursos do Microsoft Graph (Mail, Chat, Files, etc.)

2. **Agentic User** — um usuário no tenant M365 associado ao agente
   (`agent2a365docker@M365CPI287*****.onmicrosoft.com`). Este usuário é necessário
   porque o modelo de permissões do M365 Agents SDK opera com identidade delegada —
   o agente age "em nome de" este usuário ao acessar recursos do Graph.

3. **Consent dos scopes do Microsoft Graph** — o CLI concede automaticamente admin
   consent para os scopes herdáveis definidos no blueprint, permitindo que o agente
   acesse os recursos sem interação adicional do administrador.

```powershell
a365 create-instance --config a365.config.json
```

| Resultado | Valor |
|----------|-------|
| Agentic App ID | `d633515e-****-****-****-ac84f80400de` |
| Agentic User ID | `9781e739-****-****-****-df75ebf28070` |
| Microsoft Graph consent | Granted |

**Scopes concedidos (Microsoft Graph):**<br>
- `Mail.ReadWrite`, `Mail.Send`<br>
- `Chat.ReadWrite`<br>
- `User.Read.All`<br>
- `Sites.Read.All`, `Files.ReadWrite.All`<br>
- `ChannelMessage.Read.All`, `ChannelMessage.Send`<br>

> **Importante:** O Agentic App ID e o Agentic User ID são diferentes do Blueprint App ID.
> O Blueprint é o "molde"; a instância é o agente real operando no tenant.
> Em cenários de produção, é possível criar múltiplas instâncias a partir do mesmo blueprint.

### 5.6 Admin Consent

O admin consent é o ato de um administrador do tenant **aprovar explicitamente**
que uma aplicação pode exercer as permissões que solicita. Mesmo que o `create-instance`
(passo 6.5) tenha concedido consent para os scopes do Graph, o admin consent
adicional no nível da app registration garante que:

1. **Usuários do tenant** possam interagir com o agente sem prompts de consentimento
   individual — o admin aprova uma vez para toda a organização.

2. **O Teams Developer Portal** reconheça o app como aprovado — sem admin consent,
   o Teams exibe o warning "Permissions needed. Ask your IT admin to add
   agent2a365docker" ao tentar instalar o bot.

Este passo é necessário porque o Teams verifica não apenas se os scopes do Graph
estão consentidos, mas também se a app registration em si tem admin consent no
tenant. A flag `appRoleAssignmentRequired` estava deve ser `true`, pois a política de
apps do Teams exigiu aprovação administrativa.

```powershell
az ad app permission admin-consent --id 9173c79a-****-****-****-ebc6c13a6c47
```

> **Nota:** Este comando concede consent para **todas** as permissões configuradas
> na app registration. Em produção, recomenda-se revisar os scopes antes de executar
> e conceder apenas o mínimo necessário (princípio do menor privilégio).

---

## 6. Configuração no Teams Developer Portal

### 6.1 Criação do app

No portal https://dev.teams.microsoft.com:

1. **New app** → nome do agente (ex: `agent2a365docker`)

2. **Basic information** — preencha **todos** os campos obrigatórios antes de salvar:<br>
   - **Short description**: descrição curta do agente (ex: `Agente AI com LangGraph e Azure AI Foundry`)<br>
   - **Long description**: descrição detalhada<br>
   - **Developer name**: nome da organização (ex: `Contoso, Inc.`)<br>
   - **Website URL**: URL válida com `https://` (ex: `https://github.com`)<br>
   - **Privacy policy**: URL válida com `https://` (ex: `https://privacy.microsoft.com`)<br>
   - **Terms of use**: URL válida com `https://` (ex: `https://privacy.microsoft.com`)<br>

   > **Dica:** Todos os campos de URL devem começar com `https://` — campos vazios
   > ou sem protocolo causam erro de validação do manifest.

3. **App features** → **Bot**:<br>
   - Selecione **"Enter a bot ID"**<br>
   - Cole o App ID da app registration criada no Entra ID para o bot<br>
   - Em **Scopes**, marque apenas **Personal** e opcionalmente **Group Chat**<br>
   - **NÃO marque "Team"** — o manifest v1.25+ exige a propriedade<br>
     `supportsChannelFeatures` para scope Team, o que adiciona complexidade desnecessária<br>

   > **IMPORTANTE sobre o Bot ID:**
   > - O Bot ID deve ser uma app registration **normal** (multi-tenant, `AzureADMultipleOrgs`)
   > - **NÃO use o Blueprint App ID** (`9173c79a...`) — apps "agentic" criadas pelo
   >   `a365 setup blueprint` não podem obter tokens `client_credentials` para o Bot
   >   Framework Connector (erro `AADSTS82001`)
   > - Se você não tem uma app registration para o bot, crie uma antes:
   >   ```powershell
   >   az ad app create --display-name "meu-agente-bot" --sign-in-audience AzureADMultipleOrgs
   >   az ad app credential reset --id <app-id-criado> --append
   >   ```
   > - O **mesmo App ID** usado aqui como Bot ID deve ser configurado como
   >   `CONNECTIONS__SERVICE_CONNECTION__SETTINGS__CLIENTID` no `.env` do agente

### 6.2 Publicação: Preview vs. Produção

Existem formas distintas de disponibilizar o agente no Teams, cada uma com
requisitos diferentes:

| Método | Requer Sideloading? | Quem aprova? | Uso |
|--------|:---:|---|---|
| **Preview in Teams** (Dev Portal) | **Sim** | O próprio desenvolvedor | Desenvolvimento e testes |
| **Upload custom app** (manual no Teams) | **Sim** | O próprio usuário | Testes pontuais |
| **Publish to org** (Dev Portal → Admin Center) | **Não** | Admin do tenant no M365 Admin Center | Produção interna |
| **Publish to Store** (marketplace público) | **Não** | Microsoft review + Admin do tenant | Distribuição pública |

#### Para desenvolvimento (Preview in Teams)

Requer que o **sideloading esteja habilitado** na política do Teams. Verifique e
habilite se necessário:

```powershell
Install-Module MicrosoftTeams -Force -Scope CurrentUser
Connect-MicrosoftTeams -TenantId <tenant-id>
# Verificar
Get-CsTeamsAppSetupPolicy -Identity Global | Select-Object AllowSideloading
# Habilitar se necessário
Set-CsTeamsAppSetupPolicy -Identity Global -AllowSideloading $true
```

A propagação pode levar alguns minutos. Após habilitado, use **Preview in Teams** →
**Add** no Developer Portal para testar.

#### Para produção (Publish to org)

1. No Developer Portal, clique em **Publish** → **Publish to org**
2. O app aparece no **M365 Admin Center** → **Integrated Apps**
   (ou **Teams Admin Center** → **Manage Apps**)
3. O admin do tenant **aprova** o app
4. Usuários encontram o app no catálogo do Teams

Neste fluxo, sideloading **não é necessário** e em produção **deveria permanecer
desabilitado** por segurança — ele é um bypass do fluxo de aprovação administrativa.

### 6.3 Troubleshooting

Erros comuns ao configurar o agente no Teams, suas causas e resoluções:

#### Erros de validação do manifest

| Erro | Causa | Resolução |
|------|-------|-----------|
| `developer.websiteUrl` / `privacyUrl` / `termsOfUseUrl` não correspondem ao regex `^[Hh][Tt][Tt][Pp][Ss]?://` | O Teams Developer Portal permite salvar campos vazios, mas o manifest v1.25+ exige URLs válidas com protocolo. A validação só ocorre ao tentar Preview ou Publish. | Preencher os 3 campos de URL em **Basic Information** com URLs iniciando em `https://`. |
| `Short Description can not be empty` | Campo obrigatório no manifest que o portal não valida ao salvar, apenas ao publicar/preview. | Preencher a descrição curta em **Basic Information**. |
| `developer name missing` | Mesmo comportamento — campo obrigatório validado apenas no momento do Preview/Publish. | Preencher o nome do desenvolvedor em **Basic Information**. |
| `supportsChannelFeatures required for team scope` | A partir do manifest v1.25, bots com scope "Team" (canais) precisam declarar `supportsChannelFeatures` no manifest JSON. O portal não adiciona essa propriedade automaticamente. | Remover o scope **"Team"** na configuração do Bot (manter apenas Personal e/ou Group Chat), ou adicionar manualmente `"supportsChannelFeatures": true` via **App package editor**. |

#### Erros de permissão e autenticação

| Erro | Causa | Resolução |
|------|-------|-----------|
| `Permissions needed. Ask your IT admin to add <app>` | O sideloading de apps customizados está desabilitado na política global do Teams (`AllowSideloading: false`). Isso impede o uso de **Preview in Teams** e **Upload custom app**. Não afeta apps publicados via Admin Center. | Habilitar sideloading: `Set-CsTeamsAppSetupPolicy -Identity Global -AllowSideloading $true` (ver seção 6.2). Ou usar **Publish to org** que não requer sideloading. |
| `Invalid audience: <guid>` (401 nos logs do container) | O token JWT enviado pelo Teams tem como `audience` o Bot ID registrado no Teams Dev Portal. Se o `.env` do agente configurar um Client ID diferente (ex: o Blueprint App ID), o SDK rejeita o token por audience mismatch. | Garantir que `CONNECTIONS__SERVICE_CONNECTION__SETTINGS__CLIENTID` no `.env` seja **exatamente o mesmo App ID** usado como Bot ID no Teams Dev Portal (ver seção 6.1 passo 3). |
| `Authorization has been denied for this request` (401 ao enviar reply via `smba.trafficmanager.net`) | O SDK obtém um token `client_credentials` para enviar a reply ao Bot Connector, mas o token é rejeitado. Causas comuns: (a) o Client ID é um Blueprint App "agentic" que não pode obter tokens app-only (`AADSTS82001`); (b) o `TYPE` não está como `MultiTenant`; (c) o `AUTHORITY` não aponta para `botframework.com`. | Usar uma app registration **normal** (não-agentic) como Client ID; definir `TYPE=MultiTenant` e `AUTHORITY=https://login.microsoftonline.com/botframework.com` (ver seção 7). |

### 6.4 IDs de Referência

| Recurso | App ID | Uso |
|---------|--------|-----|
| Client App (a365 CLI) | `b3e4cf94-****-****-****-2fc25ef5666e` | Login do a365 CLI |
| Blueprint App (agentic) | `9173c79a-****-****-****-ebc6c13a6c47` | Identidade do agente no Entra ID |
| Bot App (Teams Dev Portal) | `b5148c83-****-****-****-614c19ca78e4` | Bot Framework auth + reply |
| Agentic App ID | `d633515e-****-****-****-ac84f80400de` | Instance do agente |
| Agentic User ID | `9781e739-****-****-****-df75ebf28070` | Usuário do agente no tenant |

---

## 7. Variáveis de Ambiente Finais (`.env`)

```env
# Azure AI Foundry
AZURE_OPENAI_ENDPOINT=https://ptx-*******.services.ai.azure.com/api/projects/ai-******/openai/v1
AZURE_OPENAI_DEPLOYMENT=gpt-4o
AZURE_OPENAI_API_KEY=<chave>

# M365 Agents SDK - Bot Framework (Bot ID do Teams Dev Portal, NÃO o Blueprint)
CONNECTIONS__SERVICE_CONNECTION__TYPE=MultiTenant
CONNECTIONS__SERVICE_CONNECTION__SETTINGS__CLIENTID=b5148c83-****-****-****-614c19ca78e4
CONNECTIONS__SERVICE_CONNECTION__SETTINGS__CLIENTSECRET=<secret>
CONNECTIONS__SERVICE_CONNECTION__SETTINGS__TENANTID=1a5f06a0-****-****-****-31c21077572c
CONNECTIONS__SERVICE_CONNECTION__SETTINGS__AUTHORITY=https://login.microsoftonline.com/botframework.com
```

> **Atenção:** Três configurações críticas para funcionar com Teams:
> 1. O Client ID deve ser o **Bot ID do Teams Dev Portal** (`b5148c83...`), não o Blueprint
> 2. O `TYPE` deve ser `MultiTenant`
> 3. O `AUTHORITY` deve ser `https://login.microsoftonline.com/botframework.com`
>    (sem isso o SDK usa tenant-specific authority e o Bot Connector retorna 401)

> **Por que `MultiTenant` e não `SingleTenant`?**
>
> Embora o princípio do menor privilégio sugira usar `SingleTenant`, o Bot Framework
> Service (`smba.trafficmanager.net`) é operado pela Microsoft em um tenant separado
> (`botframework.com`). Quando o agente envia uma reply ao Teams, ele precisa obter
> um token `client_credentials` para o scope `https://api.botframework.com/.default`.
>
> - Com `SingleTenant`, o token é emitido pelo tenant específico
>   (`login.microsoftonline.com/<tenant-id>`) — o Bot Connector **rejeita** esse token (401)
> - Com `MultiTenant`, o token é emitido por `login.microsoftonline.com/botframework.com`
>   — o Bot Connector **aceita**
>
> Isso é um **requisito do protocolo Bot Framework**, não uma escolha de design.
> Qualquer bot que se comunica com o Teams via Bot Framework precisa ser `MultiTenant`,
> independentemente de onde o agente roda (Azure, AWS, Docker local, on-prem).
> A app registration no Entra ID também deve ter `signInAudience: AzureADMultipleOrgs`.

---

## 8. Comandos de Operação

```powershell
# Subir todos os containers
docker compose up --build -d

# Subir um agente específico
docker compose up --build -d agent2

# Verificar status
docker compose ps

# Logs de um agente
docker compose logs -f agent2

# Iniciar ngrok no WSL (para expor agent2-langgraph ao Teams)
wsl -e bash -c "ngrok http 8001 --log=stdout"

# Testar health de cada agente
curl http://localhost:8000/health   # agent1-langgraph-local
curl http://localhost:8001/health   # agent2-langgraph
curl http://localhost:8002/health   # agent3-agentsquad
curl http://localhost:8003/health   # agent4-maf
curl http://localhost:8004/health   # agent5-m365sdk

# Testar chat (REST direto) — mesmo contrato para todos
curl -X POST http://localhost:8000/chat -H "Content-Type: application/json" -d '{"message": "Olá"}'
curl -X POST http://localhost:8001/chat -H "Content-Type: application/json" -d '{"message": "Olá"}'
curl -X POST http://localhost:8002/chat -H "Content-Type: application/json" -d '{"message": "Olá"}'
curl -X POST http://localhost:8003/chat -H "Content-Type: application/json" -d '{"message": "Olá"}'
curl -X POST http://localhost:8004/chat -H "Content-Type: application/json" -d '{"message": "Olá"}'

# Chat CLI — conecta a qualquer agente via --url
python chat.py                              # agent1-langgraph-local (padrão, porta 8000)
python chat.py --url http://localhost:8001   # agent2-langgraph
python chat.py --url http://localhost:8002   # agent3-agentsquad
python chat.py --url http://localhost:8003   # agent4-maf
python chat.py --url http://localhost:8004   # agent5-m365sdk
```

---

## 9. Estrutura Final do Projeto

O projeto demonstra **5 variações de agentes** com a mesma camada de transporte
(M365 Agents SDK / Bot Framework) mas **orquestradores diferentes**, mostrando
que as camadas são desacopladas e intercambiáveis.

| Agente | Porta | Transporte | Orquestração | Pacote |
|--------|-------|-----------|-------------|--------|
| agent1-langgraph-local | 8000 | FastAPI (standalone) | LangGraph | `langgraph` |
| agent2-langgraph | 8001 | M365 SDK + Teams | LangGraph | `langgraph` + `microsoft-agents-*` |
| agent3-agentsquad | 8002 | M365 SDK + Teams | AWS Agent Squad | `agent-squad` + `microsoft-agents-*` |
| agent4-maf | 8003 | M365 SDK + Teams | MS Agent Framework | `agent-framework-*` + `microsoft-agents-*` |
| agent5-m365sdk | 8004 | M365 SDK + Teams | M365 SDK (nativo) | `microsoft-agents-*` |

Todos expõem o mesmo contrato REST (`POST /chat` → `{"message":"..."}` → `{"reply":"..."}`)
e Bot Framework (`POST /api/messages`), e compartilham o mesmo `.env`.

```
agente-docker/
├── chat.py                     # CLI interativo (conecta a qualquer agente via --url)
├── docker-compose.yml          # Orquestração dos 5 agentes
├── .env                        # Credenciais compartilhadas (gitignored)
├── .gitignore
├── a365.config.json            # Config do A365 CLI
├── a365.generated.config.json  # Config gerado pelo A365 CLI
├── agent365-setup.md           # Este relatório
│
├── agent1-langgraph-local/                     # LangGraph + FastAPI (standalone, sem Teams)
│   ├── agent.py                # Grafo LangGraph (StateGraph → chatbot → END)
│   ├── app.py                  # API FastAPI (/health, /chat)
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .dockerignore
│
├── agent2-langgraph/                     # LangGraph + M365 Agents SDK (Teams)
│   ├── agent.py                # M365 SDK handlers + LangGraph
│   ├── app.py                  # Servidor aiohttp (sub-app JWT + rotas públicas)
│   ├── graph.py                # Grafo LangGraph (camada de orquestração)
│   ├── telemetry.py            # OpenTelemetry setup
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .dockerignore
│
├── agent3-agentsquad/                     # AWS Agent Squad + M365 Agents SDK (Teams)
│   ├── agent.py                # M365 SDK handlers + Agent Squad
│   ├── app.py                  # Servidor aiohttp
│   ├── orchestrator.py         # Agent Squad (classificador + agentes especializados)
│   ├── telemetry.py            # OpenTelemetry setup
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .dockerignore
│
├── agent4-maf/                     # MS Agent Framework + M365 Agents SDK (Teams)
│   ├── agent.py                # M365 SDK handlers + Agent Framework
│   ├── app.py                  # Servidor aiohttp
│   ├── orchestrator.py         # AgentFrameworkOrchestrator (AzureAIClient)
│   ├── telemetry.py            # OpenTelemetry setup
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .dockerignore
│
└── agent5-m365sdk/                     # M365 SDK nativo (sem orquestrador externo)
    ├── agent.py                # M365 SDK handlers + LLM direto + regex routing
    ├── app.py                  # Servidor aiohttp
    ├── telemetry.py            # OpenTelemetry setup
    ├── requirements.txt
    ├── Dockerfile
    └── .dockerignore
```
