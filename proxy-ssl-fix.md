# Azure CLI — SSL Certificate Error Behind Corporate Proxy

## Sintoma

```
HTTPSConnectionPool(host='login.microsoftonline.com', port=443): Max retries exceeded
Caused by SSLError(SSLCertVerificationError(1, '[SSL: CERTIFICATE_VERIFY_FAILED]
certificate verify failed: unable to get local issuer certificate (_ssl.c:1032)'))
```

## Causa

Redes corporativas frequentemente utilizam proxies com inspeção SSL. Esses proxies interceptam o tráfego HTTPS e apresentam um certificado próprio (auto-assinado ou emitido por uma CA interna). O Python — e por consequência o Azure CLI — não reconhece essa CA e bloqueia a conexão.

---

## Solução Recomendada — Adicionar o certificado da empresa ao bundle do Azure CLI

### Passo 1 — Exportar o certificado do proxy

#### Opção A: via terminal (macOS/Linux)

```bash
echo | openssl s_client -connect login.microsoftonline.com:443 -showcerts 2>/dev/null \
  | openssl x509 -outform PEM > ~/proxy-cert.pem
```

#### Opção B: via Keychain Access (macOS)

1. Abra **Keychain Access** (`Cmd + Space` → "Keychain Access")
2. Localize o certificado raiz da empresa (geralmente em **System** ou **System Roots**)
3. Clique com o botão direito → **Export** → formato **PEM (.pem)**

---

### Passo 2 — Localizar o bundle de certificados do Azure CLI

```bash
python3 -c "import certifi; print(certifi.where())"
```

Exemplo de saída:
```
/usr/local/lib/python3.11/site-packages/certifi/cacert.pem
```

---

### Passo 3 — Adicionar o certificado ao bundle

```bash
cat ~/proxy-cert.pem >> /usr/local/lib/python3.11/site-packages/certifi/cacert.pem
```

> Substitua o caminho pelo resultado do Passo 2.

---

### Passo 4 — Configurar variáveis de ambiente

```bash
export REQUESTS_CA_BUNDLE=/usr/local/lib/python3.11/site-packages/certifi/cacert.pem
export SSL_CERT_FILE=/usr/local/lib/python3.11/site-packages/certifi/cacert.pem
```

Para persistir entre sessões, adicione ao `~/.zshrc`:

```bash
echo 'export REQUESTS_CA_BUNDLE=/usr/local/lib/python3.11/site-packages/certifi/cacert.pem' >> ~/.zshrc
echo 'export SSL_CERT_FILE=/usr/local/lib/python3.11/site-packages/certifi/cacert.pem' >> ~/.zshrc
source ~/.zshrc
```

---

## Solução Alternativa — Reinstalar via Homebrew (macOS)

O Azure CLI instalado via Homebrew utiliza o bundle de certificados nativo do sistema operacional. Se o certificado corporativo já estiver no Keychain do macOS, essa opção resolve sem configurações adicionais.

```bash
brew install azure-cli
```

> Se já estiver instalado: `brew reinstall azure-cli`

---

## Solução Temporária — Desabilitar verificação SSL

> ⚠️ **Não recomendado em produção.** Use apenas para diagnóstico ou ambientes de desenvolvimento isolados.

```bash
az config set core.verify_ssl=false
```

Para desfazer:

```bash
az config set core.verify_ssl=true
```

---

## Referências

- [Azure CLI — Work behind a proxy](https://learn.microsoft.com/cli/azure/use-cli-effectively#work-behind-a-proxy)
- [certifi — Python CA bundle](https://pypi.org/project/certifi/)
