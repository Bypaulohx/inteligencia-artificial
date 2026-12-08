# Sistema Web de Previsão de Chuva com IA — Palmas/TO (INMET)

Sistema web completo de análise meteorológica e previsão da precipitação do
**próximo dia**, usando séries temporais e redes neurais artificiais, com dados
**reais** do INMET (Estação A009 – Palmas/TO).

> **Preservação:** todos os arquivos, pastas, códigos, relatórios e documentação
> originais do repositório foram mantidos intactos. Este trabalho é **aditivo**:
> nenhum arquivo existente foi apagado ou sobrescrito, nenhum comando Git
> destrutivo foi executado e nada foi commitado/enviado. Os artefatos gerados
> pelo sistema ficam isolados em `web/runtime/`.

## Referências

- Dissertação: Augusto Carvalho Soares (2022), *Análise de Séries Temporais com
  uso de Redes Neurais Artificiais em dados Meteorológicos para Previsão de Chuva
  e Eventos Climáticos Severos* (`docs/AnaliseSeriesTemporais.pdf`).
- Relatório: *Previsão da Precipitação Diária em Palmas-TO com Redes Neurais
  Artificiais* (`docs/Relatório Inteligência Artificial.pdf` / `.docx`).

---

## 1. O que já existia e foi reaproveitado

O repositório já continha um pipeline científico completo em `src/`:

| Módulo original | Papel |
|---|---|
| `src/coleta.py` | Aquisição dos ZIPs/CSVs horários do INMET |
| `src/auditoria.py` | Auditoria de completude dos meses |
| `src/preparacao.py` | Limpeza, agregação horária→diária, janelas, split e normalização |
| `src/referencias.py` | Baselines (persistência e climatologia mensal) |
| `src/regressao_linear.py`, `src/rede_mlp.py`, `src/rede_lstm.py` | Modelos |
| `src/metricas.py` | MSE, RMSE, MAE, MAPE condicional e habilidade |
| `src/treinamento.py`, `src/graficos.py` | Orquestração e figuras |

**Stack respeitada:** Python + Pandas + NumPy + Scikit-learn + **PyTorch**
(o projeto já usava `torch`, não TensorFlow/Keras). O sistema web **reutiliza
todos esses módulos**; apenas a camada HTTP (FastAPI) e a interface (Vue 3) são
novas.

**Dados reais:** `dados/processados/serie_diaria.csv` (1.399 dias,
2016-02-01 a 2019-11-30) e `resultados/metricas/metricas_teste.json` já estavam
no projeto. Os CSVs horários brutos (`dados/cru/`) **não** acompanham o
repositório; por isso o pipeline web reconstrói os exemplos a partir da série
diária real já processada, usando **exatamente as mesmas funções** de
`src/preparacao.py`. A reconstrução reproduz o split original
(867 treino / 243 validação / 275 teste) e as métricas originais.

Nenhum dado é simulado e nenhuma previsão/métrica é inventada.

---

## 2. Arquitetura (separação por responsabilidade)

```
web/
├── backend/
│   ├── configuracao.py     # caminhos e constantes (janelas, semente, rótulos)
│   ├── dados.py            # leitura/agregação da série REAL, filtros, correlação
│   ├── modelo_dense.py     # modelo "Dense" (1 camada) reaproveitando rede_mlp
│   ├── treinamento_web.py  # pipeline de treino reaproveitando TODO o src/
│   ├── previsao.py         # previsão do próximo dia + observado × previsto
│   ├── estado.py           # estado, métricas e TRAVA contra treinos simultâneos
│   ├── schemas.py          # modelos Pydantic (validação/documentação)
│   ├── util.py             # JSON seguro (NaN/Inf → null, numpy → nativo)
│   └── app.py              # API FastAPI + serving do frontend compilado
├── frontend/               # Vue 3 + Vite + Tailwind + Chart.js
│   └── src/{api.js,store.js,utils.js,App.vue,components/,views/}
├── runtime/                # artefatos GERADOS (modelos, métricas, figuras) — isolado
└── tests/                  # 84 testes automatizados
requirements-web.txt
README_SISTEMA_WEB.md       # este arquivo
```

**Modelos implementados (6):** Persistência, Climatologia mensal,
Regressão Linear, **Dense** (1 camada oculta), **MLP** (2 camadas) e **LSTM**.
Janelas de **7 e 14 dias**. Há ainda baselines de comparação por habilidade.

**Metodologia:** separação cronológica treino/validação/teste; normalização
`StandardScaler` ajustada **exclusivamente no treino** (sem vazamento); seleção
de hiperparâmetros por RMSE de validação com *early stopping*; conjunto de teste
usado **somente na avaliação final**; semente fixa (42).

**Métricas:** MSE, RMSE, MAE e **MAPE condicional** (erro relativo médio apenas
nos dias com ≥ 1 mm — *não* é porcentagem de acerto). Previsões negativas são
limitadas a zero antes do cálculo e dias sem chuva não entram no MAPE.

---

## 3. Instalação

Pré-requisitos: Python 3.12+ e Node.js 18+.

```bash
# 1) Dependências científicas (pipeline original)
pip install -r requirements.txt

# 2) Dependências do servidor web e dos testes
pip install -r requirements-web.txt

# 3) Dependências do frontend
cd web/frontend
npm install
cd ../..
```

> O `requirements.txt` original fixa versões do stack científico (inclui
> `torch`). Instale-o para que o treinamento funcione. O backend usa Pandas/
> NumPy/Scikit-learn/PyTorch em tempo de execução.

> Para ajustar estação, período, coordenadas, fuso horário, portas e cache,
> consulte a **seção 11 (Configuração)**.

---

## 4. Como executar

### Backend (API)

```bash
uvicorn web.backend.app:app --reload --port 8000
```

- API: `http://localhost:8000/api`
- Documentação interativa (Swagger): `http://localhost:8000/docs`
- Health check: `http://localhost:8000/api/saude`

### Frontend — desenvolvimento

```bash
cd web/frontend
npm run dev
```

Acesse `http://localhost:5173`. O Vite faz proxy de `/api` para a porta 8000.

### Frontend — build + servidor único (produção local)

```bash
cd web/frontend
npm run build
cd ../..
uvicorn web.backend.app:app --port 8000
```

Com `web/frontend/dist/` presente, o próprio FastAPI serve a SPA em
`http://localhost:8000/` (API continua em `/api`). É a forma mais simples de
subir tudo com um único comando.

### Treinamento

Três formas:

1. **Pela interface:** aba *Treinamento* → *Executar treinamento*. O botão fica
   bloqueado durante a execução; o backend impede treinos simultâneos (HTTP 409).
2. **Pela API:** `POST /api/treinamento` (consulte `GET /api/treinamento`).
3. **Linha de comando:** `python -m web.backend.treinamento_web`.

O treino gera modelos, métricas e previsões em `web/runtime/` (novos arquivos)
e atualiza automaticamente todo o sistema. Antes do primeiro treino, a API
informa claramente que os modelos de aprendizado ainda não existem e oferece
apenas os baselines reais.

> Para (re)obter dados brutos do INMET em uma instalação nova, use
> `python -m src.coleta` e depois `python -m src.preparacao` (pipeline original).
> O sistema web, porém, já funciona com a série diária real versionada.

---

## 5. Endpoints da API

| Método | Rota | Descrição |
|---|---|---|
| GET | `/api/saude` | Disponibilidade de dados/modelos e status |
| GET | `/api/dashboard` | KPIs, previsão do próximo dia e melhor modelo |
| GET | `/api/historico?inicio=&fim=` | Séries diária/mensal, temp/umidade, correlação |
| GET | `/api/modelos` | Métricas de todos os modelos + melhor resultado |
| GET | `/api/previsao` | Previsão, histórico usado e observado × previsto |
| GET | `/api/treinamento` | Status do treinamento |
| POST | `/api/treinamento` | Inicia treinamento (202 / 409 se ocupado) |
| GET | `/api/imagens` / `/api/imagens/{nome}` | Figuras PNG reais |
| GET | `/api/tempo-real?lat=&lon=&cidade=` | Condições atuais + previsão horária/diária (Open-Meteo) |
| POST | `/api/tempo-real/atualizar` | Força nova consulta (botão Atualizar) |
| GET | `/api/tempo-real/localidades?nome=` | Busca de cidades (geocoding) |
| GET | `/api/tempo-real/estado` | Horário da última atualização / cache |
| GET | `/api/tempo-real/compatibilidade` | Auditoria de compatibilidade com a IA local |
| GET | `/api/previsoes-origens` | Open-Meteo × IA local, com origens identificadas |
| POST | `/api/previsao-local-cenario` | Cenário experimental opt-in (somente passado) |

Entradas são validadas (datas `AAAA-MM-DD`, `início ≤ fim`, lista branca de
imagens → 400/422/404). Respostas são JSON estritamente válido (sem `NaN`).

---

## 6. Telas da interface

- **Dashboard:** precipitação acumulada, temperatura, umidade, pressão, vento,
  previsão do próximo dia, melhor modelo e gráfico de precipitação recente.
- **Análise histórica:** filtros por período; gráficos diário e mensal;
  temperatura/umidade (eixos independentes); mapa de correlação.
- **Previsão:** data prevista, estimativa em mm, modelo utilizado, tabela de
  previsões por modelo, histórico real de 14 dias e comparação observado ×
  previsto no conjunto de teste.
- **Comparação dos modelos:** tabela e gráficos com MSE/RMSE/MAE/MAPE
  condicional/habilidade, recorte sazonal e nota explicativa sobre o MAPE.
- **Treinamento:** execução controlada, status em tempo real e resultados.

Todos os gráficos usam dados reais retornados pela API.

---

## 7. Testes

Quatro comandos cobrem backend, frontend, build e sintaxe:

```bash
python -m pytest web/tests -q          # 84 testes (backend + integração Open-Meteo)
cd web/frontend && npm test            # 14 testes (node:test, cliente HTTP e utils)
cd web/frontend && npm run build       # compilação de produção (Vite)
cd ../.. && python -m compileall web/backend   # verificação de sintaxe dos módulos Python
```

**84 testes no backend** (`web/tests/`) cobrindo: métricas (clipagem de
negativos, MAPE condicional, habilidade), carregamento/agregação dos dados
reais, preparação sem vazamento, previsão, limpeza de JSON, validação de
entradas, serving do frontend, controle de concorrência do treinamento, o
comportamento honesto quando não há modelos treinados e a integração
Open-Meteo (conversão, validação, timeout, erros HTTP, cache, última
atualização, geocoding, auditoria de compatibilidade, rótulos de origem,
cenário experimental e regressão das rotas antigas). As respostas da
Open-Meteo são **simuladas** nos testes (fixtures em `conftest.py`), sem
depender de internet.

**14 testes no frontend** (`web/frontend/src/*.test.js`) cobrem formatação,
conversão de datas/horas, cores de correlação, montagem de datasets e o
cliente HTTP (URLs, parâmetros, POST, mensagens de erro e falha de rede).

> As seções 3, 4 e 10 também descrevem esses comandos; a configuração
> (arquivos, coordenadas, fuso e cache) está na seção 11.

---

## 8. Comportamento honesto

- Se não houver série diária: a API retorna erro claro (503).
- Se não houver modelos treinados: a interface mostra apenas os baselines reais
  e um aviso orientando a treinar; **nenhuma previsão é fabricada**.
- Se não houver métricas: a tela de comparação informa a ausência.
- O "melhor modelo" é escolhido pelo **menor RMSE no teste** (resultado real);
  no conjunto atual, a climatologia mensal supera as redes, o que é reportado
  sem maquiagem.

---

## 9. Checklist de preservação

- ✅ Nenhum arquivo/pasta/documento original removido ou sobrescrito.
- ✅ Nenhum comando Git destrutivo, commit, push, merge ou publicação.
- ✅ Nenhuma alteração descartada; working tree original estava limpo.
- ✅ Apenas arquivos **novos** foram criados (`web/`, `requirements-web.txt`,
  `README_SISTEMA_WEB.md`) e artefatos gerados em `web/runtime/`.
- ✅ Todo o trabalho permanece local.

---

## 10. Integração meteorológica em tempo real (Open-Meteo)

### Fonte dos dados

- **API:** [Open-Meteo Forecast](https://open-meteo.com/en/docs) —
  `https://api.open-meteo.com/v1/forecast` (uso gratuito não comercial,
  **sem chave de API**).
- **Geocoding:** `https://geocoding-api.open-meteo.com/v1/search`.
- **Fuso horário:** `America/Sao_Paulo` (UTC−3). Palmas/TO é a localidade
  inicial (`-10.2491, -48.3243`); é possível trocar por **busca de cidade** ou
  por **latitude/longitude** na interface e nos endpoints.
- **Variáveis consultadas:** temperatura, umidade relativa, pressão
  atmosférica, velocidade do vento, precipitação, probabilidade de chuva,
  previsão horária (48 h) e previsão diária (hoje + 7 dias).
- **Unidades:** solicitamos `wind_speed_unit=ms` para que o vento fique em
  **m/s**, como no INMET (o padrão da Open-Meteo é km/h). Pressão em hPa ≈ mb.

> Os dados da Open-Meteo são **previsões/ saídas de modelo numérico (NWP)**, não
> observações de estação. Os **dados históricos e os resultados de IA** do
> sistema continuam vindo exclusivamente do **INMET** (estação A009). As duas
> fontes são claramente identificadas na interface e **nunca são combinadas**.

### Arquivos criados / modificados

| Arquivo | Tipo | Papel |
|---|---|---|
| `web/backend/open_meteo.py` | **novo** | Módulo independente: HTTP, conversão, validação, timeout, cache, geocoding, registro da última atualização |
| `web/backend/compatibilidade.py` | **novo** | Auditoria calculada de variáveis, unidades, frequência, distribuição, janelas e vazamento futuro |
| `web/backend/tempo_real.py` | **novo** | `APIRouter` com os endpoints novos e o cenário experimental |
| `web/backend/app.py` | modificado (2 linhas) | `include_router` — nenhuma rota antiga alterada |
| `web/frontend/src/components/PainelTempoReal.vue` | **novo** | Painel de tempo real no dashboard |
| `web/frontend/src/api.js` | modificado | Novos métodos do cliente HTTP |
| `web/frontend/src/utils.js` | modificado | `horaBR()` (adição) |
| `web/frontend/src/views/Dashboard.vue` | modificado | Inclui `<PainelTempoReal />`; bloco histórico intacto |
| `web/frontend/package.json` | modificado | Script `npm test` |
| `web/frontend/src/utils.test.js`, `api.test.js` | **novos** | Testes do frontend (`node:test`) |
| `web/tests/test_tempo_real.py`, `test_compatibilidade.py` | **novos** | Testes da integração |
| `web/tests/conftest.py` | modificado | Fixtures de payloads simulados (adição) |
| `README_SISTEMA_WEB.md` | modificado | Esta seção |

Nenhum módulo `src/`, modelo treinado, métrica histórica, teste ou documento
existente foi removido ou alterado. `web/runtime/` continua isolado.

### Backend: robustez

- **Timeout** de 8 s por requisição; **cache em memória com TTL de 15 min**
  (6 h para geocoding) para evitar requisições excessivas, com trava de thread.
- **Validação** da estrutura do JSON (`current`/`hourly`/`daily`, tamanhos
  alinhados); valores ausentes/NaN viram `null` — **nunca valores inventados**.
- **Degradação graciosa:** em falha/timeout, se houver cache, devolve os
  **últimos dados reais obtidos** rotulados como `desatualizado`; sem cache,
  responde `disponivel: false` com mensagem genérica. **Erros internos, URLs,
  IPs e stack traces nunca são expostos** (ficam apenas em log). O frontend
  exibe estados de carregamento, erro e indisponibilidade.
- `GET /api/tempo-real/estado` registra `ultima_atualizacao`, `ultima_falha`,
  `total_consultas` e TTL; o estado também é persistido em
  `web/runtime/estado_tempo_real.json`.

### Integração com a inteligência artificial (ponto fundamental)

`GET /api/tempo-real/compatibilidade` executa uma **auditoria calculada** (não
declarada) comparando o payload da Open-Meteo com o esquema de treino real
(`media_treino`/`desvio_treino` de `web/runtime/modelos/metadata.json`), com 7
verificações: variáveis, unidades, frequência/agregação, janelas 7/14,
distribuição (z-scores reais), domínio do `StandardScaler` e vazamento futuro.

**Veredito: `manter_separadas`.**

- **Estruturalmente compatível:** as 5 variáveis existem, as unidades são
  convertíveis (vento → m/s), a agregação diária e as janelas de 7/14 dias
  podem ser reproduzidas.
- **Estatisticamente incompatível para uso automático:** Open-Meteo é saída de
  modelo numérico (NWP) e não observação da estação INMET; a agregação tem
  semântica/controle de qualidade diferentes; o `StandardScaler` foi ajustado
  **apenas em 2016–2019**; há hiato temporal até a série histórica
  (fim em 2019-11-30). Aplicar esses dados produziria inferência fora do
  domínio de calibração, não comparável às métricas oficiais.

Consequências:

1. A **previsão da Open-Meteo** é exibida com o rótulo explícito
   *"API externa de previsão numérica — NÃO foi produzida pela IA local"*
   (`produzido_pela_ia_local: false`).
2. A **previsão da IA local** (`/api/previsao`) permanece **intacta**, calculada
   somente com as observações reais do INMET e os modelos já treinados
   (`produzido_pela_ia_local: true`). Não é uma previsão em tempo real e isso é
   informado.
3. `GET /api/previsoes-origens` mostra as duas lado a lado com origem, data e
   avisos. **Nenhum dado recente é usado para retreinar ou alterar os modelos**
   e nenhuma previsão futura entra como entrada do modelo local
   (`usa_informacao_futura_como_entrada: false`).
4. **Cenário experimental opt-in:** `POST /api/previsao-local-cenario` com
   `{"confirmar": true, "janela": 7|14}` demonstra a viabilidade estrutural
   agregando **apenas `past_days`** (passado) da Open-Meteo no mesmo esquema do
   INMET e usando o mesmo scaler/modelos, **somente leitura**. Retorna
   `oficial: false`, `experimental: true` e avisos de que o resultado **não é
   calibrado, não é oficial e não é comparável às métricas de teste**. Está
   desativado por padrão e não é apresentado como previsão da Open-Meteo nem
   como previsão oficial.

### Frontend

O dashboard mantém a identidade visual e ganha o painel *Condições atuais e
previsão · Open-Meteo*: 6 cartões de condições atuais (temperatura, umidade,
pressão, vento, precipitação, probabilidade de chuva), gráfico de previsão
horária (48 h), gráfico de precipitação diária, tabela de hoje + 7 dias,
horário da última atualização, botão **Atualizar dados**, seletor de localidade
(busca de cidade ou coordenadas) e o painel *Origens das previsões — mantidas
separadas* com o veredito da auditoria.

### Testes da integração

```bash
python -m pytest web/tests -q          # 84 testes (47 originais + 37 novos)
cd web/frontend && npm test            # 14 testes (node:test)
cd web/frontend && npm run build       # compilação de produção
```

Os testes **simulam as respostas da Open-Meteo** (fixtures em `conftest.py`) e
não dependem de internet: cobrem conversão, validação, cache, `forçar` refresh,
timeout, falha com/sem cache, geocoding, endpoints, não exposição de erros
internos, veredito da auditoria, rótulos de origem, cenário experimental e a
**regressão de todas as rotas antigas**. A integração também foi validada com a
API Open-Meteo real (consulta, geocoding, cenário) e servidor uvicorn ativo.

### Execução

Os comandos da seção 4 permanecem os mesmos — nenhuma dependência nova é
necessária (a consulta usa `urllib`/`zoneinfo` da biblioteca padrão;

`requirements-web.txt` segue com FastAPI/uvicorn/httpx/pytest):

```bash
uvicorn web.backend.app:app --reload --port 8000     # API + SPA compilada
# ou: cd web/frontend && npm run dev                  # Vite com proxy /api
```

Sem conexão com a internet, o painel de tempo real mostra
*API meteorológica indisponível* (ou os últimos dados em cache) e **todo o
restante do sistema — dashboard histórico, modelos, previsão da IA local,
comparação e treinamento — continua funcionando normalmente**.

---

## 11. Configuração

Não há variáveis de ambiente obrigatórias, chave de API, arquivo `.env` ou
banco de dados. Toda a configuração vem de arquivos versionados e de
constantes em código. A tabela abaixo indica onde ajustar cada item.

| O que configurar | Onde | Observação |
|---|---|---|
| Estação, período, cortes treino/validação/teste, diretórios | `config.yaml` (raiz) | Pipeline científico original |
| Caminhos e hiperparâmetros do sistema web | `web/backend/configuracao.py` | Constantes `C.*` |
| Coordenadas, fuso, variáveis e cache Open-Meteo | `web/backend/open_meteo.py` | Constantes `PALMAS`, `FUSO`, `TTL_*` |
| Porta do backend | comando `uvicorn ... --port 8000` (§4) | Não é constante em código |
| Porta e proxy do frontend de desenvolvimento | `web/frontend/vite.config.js` | `5173` → `/api` em `localhost:8000` |
| Dependências | `requirements.txt`, `requirements-web.txt`, `web/frontend/package.json` | Ver §3 |
| Arquivos ignorados pelo Git | `.gitignore`, `web/.gitignore` | `web/runtime/`, `node_modules/`, `dist/`, `__pycache__/` |

### 11.1 `config.yaml` — pipeline INMET (raiz do projeto)

Lido por `src/preparacao.py` (`carregar_configuracao`), `src/coleta.py`,
`src/auditoria.py` e por `web/backend/previsao.py` (`_climatologia_real`).

| Bloco | Chaves e valores atuais |
|---|---|
| `pesquisa` | título, disciplina, curso, instituição, cidade `Palmas-TO`, alunos |
| `estacao` | `codigo: "A009"`, `nome: "PALMAS"`, `uf: "TO"` |
| `fonte` | `instituicao: INMET`, `pagina: https://portal.inmet.gov.br/dadoshistoricos`, `url_zip: https://portal.inmet.gov.br/uploads/dadoshistoricos/{ano}.zip`, `ano_inicial: 2005`, `ano_final: 2024` |
| `periodo` | `inicio: 2016-02-01`, `fim: 2019-11-30`, `horas_minimas_no_dia: 20`, `treino_fim: 2018-06-30`, `validacao_fim: 2019-02-28` |
| `auditoria` | `limite_ausencia_mes: 0.05`; `variaveis_essenciais`: precipitação, temperatura, umidade, pressão, vento |
| `diretorios` | `bruto: dados/cru`, `processado: dados/processados`, `tabelas: resultados/tabelas`, `figuras: resultados/imagens`, `metricas: resultados/metricas` |

> Alterar `periodo.treino_fim` / `validacao_fim` muda a separação cronológica
> usada no treinamento. **Não recomendado sem refazer o treino**, para preservar
> as métricas e os resultados históricos já reproduzidos.

### 11.2 `web/backend/configuracao.py` — caminhos e hiperparâmetros

- **Somente leitura (artefatos do projeto):** `SERIE_DIARIA`
  (`dados/processados/serie_diaria.csv`), `METRICAS_COMITIDAS`
  (`resultados/metricas/metricas_teste.json`), `IMAGENS_COMITIDAS`,
  `CONFIG_YAML`, `FRONTEND_DIST` (`web/frontend/dist`).
- **Gerados, isolados em `web/runtime/`:** `MODELOS_DIR`, `FIGURAS_DIR`,
  `METRICAS_RUNTIME`, `PREVISOES_TESTE`, `METADATA`
  (`web/runtime/modelos/metadata.json`, com `media_treino`/`desvio_treino`
  usados pela auditoria de compatibilidade).
- **Hiperparâmetros:** `SEMENTE = 42`, `JANELAS = (7, 14)`,
  `JANELA_MAXIMA = 14`, `CAMADAS_MLP = ((32,), (64, 32))`,
  `CAMADAS_DENSE = ((16,))`, `UNIDADES_LSTM = (16, 32)`.
- **Esquema de entrada:** `VARIAVEIS = ["precipitacao_mm", "temperatura_c",
  "umidade_pct", "pressao_mb", "vento_ms"]` (precipitação = soma diária;
  demais = média diária).

### 11.3 `web/backend/open_meteo.py` — tempo real

| Constante | Valor | Finalidade |
|---|---|---|
| `BASE_URL` | `https://api.open-meteo.com/v1/forecast` | Previsão |
| `GEO_URL` | `https://geocoding-api.open-meteo.com/v1/search` | Busca de cidades |
| `FUSO` | `America/Sao_Paulo` | Enviado como `timezone` e usado no relógio local (`_fuso_local()`; em Windows sem `tzdata` há fallback UTC−3 equivalente, sem DST desde 2019) |
| `PALMAS` | `nome: "Palmas, TO"`, `latitude: -10.2491`, `longitude: -48.3243` | Localidade inicial |
| `CURRENT` / `HOURLY` / `DAILY` | listas de campos | temperatura, umidade, pressão, vento, precipitação, probabilidade de chuva; somas/máximas diárias |
| parâmetro `wind_speed_unit` | `ms` | Converte o vento para **m/s**, como no INMET (padrão da API é km/h) |
| `TTL_CACHE` | `900` s (15 min) | Cache de previsão, evita requisições excessivas |
| `TTL_GEO` | `21600` s (6 h) | Cache de geocoding |
| `TEMPO_LIMITE` | `8.0` s | Timeout por requisição HTTP |
| `DIAS_PREVISAO` | `8` | Hoje + 7 dias (`forecast_days`) |
| `HORAS_PREVISAO` | `48` | Previsão horária (`forecast_hours`) |
| `DIAS_PASSADO` | `14` | Usado **somente** no cenário experimental (`past_days`) |
| `ESTADO_ARQUIVO` | `web/runtime/estado_tempo_real.json` | Registro durável da última atualização |

**Coordenadas/localidade em execução:** o padrão é `PALMAS`. Sem alterar
código, selecione outra localidade pela interface (*Buscar cidade* → geocoding,
ou *Usar coordenadas*) ou pelos parâmetros `lat`, `lon` e `cidade` dos
endpoints `/api/tempo-real`, `/api/tempo-real/atualizar` e
`/api/previsoes-origens`. O geocoding retorna até 6 resultados
(`count=6`, `language=pt`); a busca por nome usa o primeiro resultado.

**Fuso e unidades:** a API devolve `hPa` (≈ `mb`) e, com
`wind_speed_unit=ms`, vento em `m/s`; o conversor em `converter()` mantém as
5 variáveis no mesmo vocabulário do projeto. Valores ausentes/NaN viram
`null` — nunca são inventados.

**Cache e última atualização:** cache **em memória, por processo**, protegido
por `threading.Lock`. `GET /api/tempo-real/estado` expõe
`ultima_atualizacao`, `ultima_falha`, `total_consultas`, `ttl_cache_s`,
`fonte` e `fuso_horario`; o mesmo estado é gravado em
`web/runtime/estado_tempo_real.json`. Em falha da API, o último dado real é
devolvido com `em_cache: true` e `desatualizado: true` (o frontend exibe o
alerta *Dados em cache*); sem cache, `disponivel: false` com mensagem
genérica. Reiniciar o servidor ou usar múltiplos workers cria caches
independentes — o cache não é compartilhado entre processos.

### 11.4 `web/frontend/vite.config.js` — desenvolvimento

`server.port = 5173` e `server.proxy['/api'] → http://localhost:8000`.
A porta do backend é definida apenas no comando `uvicorn --port 8000` (§4);
para usar outra porta, ajuste **os dois** lugares. Em produção local,
`npm run build` gera `web/frontend/dist/`, servido pelo próprio FastAPI em `/`.

### 11.5 Separação das fontes (regra fixa)

A configuração acima **não** mistura dados: `config.yaml` e
`web/backend/configuracao.py` governam exclusivamente o pipeline INMET e os
modelos treinados; `open_meteo.py` governa apenas a consulta externa. A
auditoria em `web/backend/compatibilidade.py` conclui `manter_separadas`, e o
cenário experimental (`POST /api/previsao-local-cenario`) exige
`confirmar: true`, usa somente dias passados e não altera modelos nem
resultados. Detalhes na seção 10.
