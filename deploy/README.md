# Implantação em produção — Pluvia IA

Esta pasta contém **os quatro arquivos exatos** usados na VPS Hostinger para
executar o Pluvia IA em produção (`/opt/pluvia`). São publicados aqui para que a
implantação possa ser reproduzida a partir de um clone deste repositório.

| Arquivo | Papel |
|---|---|
| `Dockerfile` | Build multi-stage: `node:22-bookworm-slim` compila o Vue 3 → `python:3.12-slim` roda FastAPI + Uvicorn. O frontend compilado é servido pelo próprio FastAPI (`StaticFiles` em `web/backend/app.py`). |
| `docker-compose.yml` | Serviço `pluvia-app`, rede `pluvia_net`, porta `127.0.0.1:8020 → 8000`, `restart: unless-stopped`, logs `json-file`, healthcheck. |
| `.dockerignore` | Exclui `.git`, caches, `node_modules`, `dist`, backups e o estado local do cache Open-Meteo. |
| `README-DEPLOY.md` | Comandos de operação (atualizar, logs, reiniciar). |

## Estrutura em produção (importante)

Na VPS, o **contexto do build é `/opt/pluvia`** e o repositório é clonado dentro
dele como **`app/`**. Por isso os caminhos dentro do `Dockerfile` e do
`.dockerignore` começam com `app/`:

```
/opt/pluvia/
├── Dockerfile            <- copiado desta pasta
├── docker-compose.yml    <- copiado desta pasta
├── .dockerignore         <- copiado desta pasta
├── README-DEPLOY.md      <- copiado desta pasta
└── app/                  <- clone deste repositório (git clone ... app)
```

**Não execute `docker compose build` de dentro de `deploy/`**: o contexto
precisa conter a subpasta `app/`. Para reproduzir:

```bash
install -d /opt/pluvia
git clone https://github.com/Bypaulohx/inteligencia-artificial.git /opt/pluvia/app
cp deploy/{Dockerfile,docker-compose.yml,.dockerignore,README-DEPLOY.md} /opt/pluvia/
cd /opt/pluvia && docker compose build && docker compose up -d
```

## Isolamento

- Diretório exclusivo `/opt/pluvia`; container `pluvia-app`; rede `pluvia_net`.
- Porta **apenas local** `127.0.0.1:8020` — exposta à internet somente pelo proxy.
- **Nenhum volume** é montado: os seis modelos treinados, `metadata.json`,
  `metricas.json`, `previsoes_teste.json` e as figuras já estão versionados em
  `web/runtime/` e ficam imutáveis dentro da imagem. O boot **não executa
  treinamento** (`/api/treinamento` permanece `ocioso`).
- Não reutilize portas, nomes de containers, redes ou volumes de outros projetos.

## Proxy reverso e HTTPS

O Caddy (serviço systemd) recebe apenas **um bloco novo** no Caddyfile ativo,
sem substituir o arquivo:

```
pluvia-ia.duckdns.org {
    encode zstd gzip
    reverse_proxy 127.0.0.1:8020

    header {
        -Server
        X-Content-Type-Options "nosniff"
        Referrer-Policy "strict-origin-when-cross-origin"
    }
}
```

Antes de editar, **faça backup** do Caddyfile; valide com
`caddy validate --config /etc/caddy/Caddyfile` e aplique com
`systemctl reload caddy` (**reload, não restart**) para não interromper os
domínios dos outros projetos.

O certificado Let's Encrypt é emitido automaticamente assim que o DNS aponta
para a VPS. Configure no DuckDNS apenas o registro **A** com o IPv4 público da
VPS; **não crie AAAA** se o servidor não tem IPv6. Se o navegador exibir
`ERR_SSL_PROTOCOL_ERROR` logo após a configuração do DNS, pode ser cache da
janela de desafio ACME: limpe HSTS/socket pools/Alt-Svc do domínio ou teste em
janela anônima.

## O que NÃO versionar

`.env`, tokens, senhas, chaves privadas, `node_modules/`, `dist/` gerado,
`__pycache__/`, `.pytest_cache/`, backups (`web/runtime/backup_pre_treino_*`),
`web/runtime/estado_tempo_real.json` (cache local) e logs (`build.log`).
O `README_SISTEMA_WEB.md` na raiz documenta instalação, configuração, testes e
a separação entre a previsão externa (Open-Meteo) e a IA local (INMET).
