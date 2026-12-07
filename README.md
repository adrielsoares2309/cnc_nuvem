# Sistema CNC em Nuvem — MVP Integrado

Sistema industrial de supervisão, rastreamento de Ordens de Produção (OP) por RFID e gerenciamento de parâmetros de motor de passo, integrando **ESP32**, **Eclipse Mosquitto (MQTT)**, **FastAPI (Python)**, **PostgreSQL 18** e **React + Vite (ERP)**.

---

## 1. Arquitetura Integrada

```text
ESP32 (RC522 RFID / ULN2003 Motor)
        │  Wi-Fi + MQTT (1883)
        ▼
Eclipse Mosquitto (Broker MQTT)
        │  paho-mqtt (QoS 1 / LWT / Outbox)
        ▼
Backend FastAPI (porta 8001) ◄──► PostgreSQL 18 (banco cnc_cloud, usuario cnc_user)
        │  HTTP/JSON (/api/v1) + SSE (/api/v1/events/stream)
        ▼
Frontend React + Vite (porta 5173)
```

**Regras arquiteturais garantidas:**
- O ESP32 não acessa diretamente o PostgreSQL.
- O frontend não acessa diretamente o PostgreSQL nem publica diretamente no Mosquitto.
- Toda a lógica de negócio, validação, autenticação (JWT + Argon2id), autorização (RBAC) e idempotência permanece no backend FastAPI.
- O banco `cnc_cloud` é a fonte oficial de verdade; não há dados mockados no frontend nem registros fictícios semeados no banco.

---

## 2. Estrutura do Projeto

```text
projeto-esp/
├── backend/                  # API FastAPI, SQLAlchemy 2.x, Alembic, cliente MQTT, worker Outbox e testes
│   ├── alembic/              # Migrações versionadas (0001_initial_schema, 0002_widen_motor_sentido)
│   ├── app/
│   │   ├── api/              # Rotas HTTP/SSE, autenticação Bearer JWT, RBAC e erros padronizados
│   │   ├── core/             # Configurações (.env), Argon2id/JWT, logs JSON e broker SSE
│   │   ├── database/         # Engine e sessão SQLAlchemy
│   │   ├── models/           # 8 modelos ORM alinhados ao PostgreSQL
│   │   ├── mqtt/             # Cliente paho-mqtt v2, tópicos e handlers idempotentes
│   │   ├── schemas/          # Schemas Pydantic v2 + normalização de UID hexadecimal
│   │   ├── services/         # Regras de negócio (OPs, RFID, produção, paradas, motor, dispositivos)
│   │   ├── workers/          # Publicador Transactional Outbox e monitor de timeout/offline
│   │   ├── cli.py            # CLI para provisionamento seguro de usuários reais
│   │   └── main.py           # Aplicação FastAPI + lifespan
│   ├── tests/                # Testes unitários, DB/API, MQTT e E2E ao vivo
│   ├── .env.example
│   ├── Dockerfile
│   └── requirements.txt
├── database/
│   └── schema.sql            # DDL de referência sincronizado com as migrações Alembic
├── docs/                     # Documentação técnica original do projeto
├── firmware/                 # Projeto PlatformIO (ESP32 DOIT DevKit V1)
│   ├── config.h              # Rede, tópicos MQTT, pinagem SPI/ULN2003 e trava MOTOR_PHYSICAL_ENABLED
│   ├── main.cpp              # RFID MFRC522 + Wi-Fi + MQTT (JSON, LWT, heartbeat, ACK) + Watchdog
│   ├── motor_controller.h    # Controlador não bloqueante 28BYJ-48 / ULN2003
│   ├── motor_controller.cpp
│   ├── platformio.ini        # Build PlatformIO (src_dir = ., include_dir = .)
│   └── secrets.h.example     # Modelo de credenciais Wi-Fi/MQTT (secrets.h ignorado no Git)
├── frontend/                 # Interface ERP em React 18 + Vite + TypeScript + Lucide React
│   ├── src/
│   │   ├── auth/             # AuthContext e sessão Bearer
│   │   ├── components/       # AppTopbar, StatusBadge
│   │   ├── hooks/            # useRealtimeEvents (SSE autenticado via fetch stream)
│   │   ├── pages/            # Login, Operador e Gerente (Acompanhamento, Cadastro OP, Histórico, Motor, Usuários)
│   │   ├── routes/           # ProtectedRoute com controle por perfil
│   │   ├── services/         # Cliente HTTP padronizado (api.ts)
│   │   └── styles/           # tokens.css (paleta #0F7180/#F2F4F5/#FFFFFF) e global.css
│   ├── .env.example
│   ├── Dockerfile
│   └── nginx.conf
├── infrastructure/
│   └── mosquitto/templates/  # Exemplos de mosquitto.conf e ACL para hardening com autenticação
├── docker-compose.yml        # Orquestração dos contêineres backend e frontend
└── .gitignore
```

---

## 3. Variáveis de Ambiente

### Backend (`backend/.env` — baseado em `backend/.env.example`)

| Variável | Exemplo / Padrão | Descrição |
| --- | --- | --- |
| `APP_ENV` | `development` | Ambiente de execução |
| `APP_HOST` | `0.0.0.0` | Interface de escuta do Uvicorn |
| `APP_PORT` | `8001` | Porta da API (8001 escolhida para não conflitar com serviço pré-existente na porta 8000) |
| `API_PREFIX` | `/api/v1` | Prefixo versionado da API |
| `DATABASE_URL` | `postgresql+psycopg://cnc_user:SENHA@127.0.0.1:5432/cnc_cloud` | String de conexão PostgreSQL (não usar `postgres`) |
| `MQTT_ENABLED` | `true` | Habilita/desabilita cliente MQTT no startup |
| `MQTT_HOST` | `127.0.0.1` | Host do broker Mosquitto |
| `MQTT_PORT` | `1883` | Porta MQTT |
| `MQTT_CLIENT_ID` | `cnc-backend-api` | Client ID do backend no Mosquitto |
| `MQTT_USERNAME` / `MQTT_PASSWORD` | vazio | Credenciais MQTT quando autenticação estiver habilitada |
| `MQTT_TOPIC_PREFIX` | `producao/dispositivos` | Prefixo oficial de tópicos |
| `MQTT_LEGACY_RFID_TOPIC` | `senai/adriel/rfid` | Compatibilidade opcional com firmware anterior (deixe vazio para desativar) |
| `MQTT_DEFAULT_MOTOR_DEVICE_ID` | `motor-01` | Dispositivo padrão para despacho automático de configuração de motor |
| `DEVICE_OFFLINE_TIMEOUT_SECONDS` | `45` | Timeout sem heartbeat para marcar dispositivo `OFFLINE` |
| `MOTOR_COMMAND_TIMEOUT_SECONDS` | `30` | Timeout aguardando ACK do ESP32 para marcar comando `TIMEOUT` |
| `JWT_SECRET_KEY` | string aleatória forte | Chave de assinatura JWT (gerada localmente em `.env`) |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `480` | Expiração do token de sessão em minutos |
| `CORS_ORIGINS` | `http://localhost:5173,...` | Origens autorizadas pelo CORS |

### Frontend (`frontend/.env` — baseado em `frontend/.env.example`)

| Variável | Padrão | Descrição |
| --- | --- | --- |
| `VITE_API_BASE_URL` | vazio | Vazio usa proxy na mesma origem (`/api/v1`); ou URL explícita como `http://10.129.226.20:8001` |

---

## 4. Como Executar Cada Aplicação

### Inicialização rápida (toda a aplicação)

Na raiz do projeto, execute:

```bash
./start.sh
```

O script verifica PostgreSQL (`5432`) e Mosquitto (`1883`), aplica migrações Alembic, sobe o backend (`cnc-cloud-backend` na porta `8001`) e o frontend ERP (`cnc-cloud-frontend` na porta `5173`), valida `/api/v1/health` e exibe os links de acesso. Se `cloudflared` estiver instalado, também abre um Cloudflare Quick Tunnel e exibe uma URL pública `trycloudflare.com`. Essa URL é temporária e muda quando o túnel é recriado; para um domínio permanente, configure um túnel nomeado no painel da Cloudflare. Use `./start.sh --rebuild` para reconstruir backend e frontend, ou `./stop.sh` para encerrar os contêineres e o túnel.

### 4.1. Banco de Dados (PostgreSQL 18) e Migrações Alembic

Confirme que o banco `cnc_cloud` e o usuário `cnc_user` estão acessíveis e aplique as migrações:

```bash
cd /home/adriel/projeto-esp/backend
.venv/bin/alembic upgrade head
```

### 4.2. Provisionar Usuários Reais (Obrigatório antes do primeiro login)

O sistema não cria contas fictícias automaticamente. Cadastre os usuários reais com hash Argon2id pela CLI administrativa:

```bash
cd /home/adriel/projeto-esp/backend

# Criar Gerente de Processos (solicita senha de forma segura no terminal)
.venv/bin/python -m app.cli create-user --nome "Gerente Producao" --usuario gestor --perfil GESTOR

# Criar Operador
.venv/bin/python -m app.cli create-user --nome "Operador Turno 1" --usuario operador --perfil OPERADOR

# Listar usuários cadastrados
.venv/bin/python -m app.cli list-users
```

### 4.3. Backend FastAPI (Porta 8001)

```bash
cd /home/adriel/projeto-esp/backend
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8001
```

- Health check: `http://10.129.226.20:8001/health`
- Documentação Swagger / OpenAPI: `http://10.129.226.20:8001/docs`

### 4.4. Frontend React + Vite (Porta 5173)

**Execução em produção via Nginx + Docker (já configurado com proxy `/api` e SSE):**

```bash
# Recompilar o frontend após alterações
docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp \
  -v /home/adriel/projeto-esp/frontend:/app -w /app node:22-alpine \
  sh -c "npm install && npm run build"

# Servir na porta 5173
docker rm -f cnc-cloud-frontend 2>/dev/null || true
docker run -d --name cnc-cloud-frontend --restart unless-stopped \
  --add-host=host.docker.internal:host-gateway -p 5173:80 \
  -v /home/adriel/projeto-esp/frontend/dist:/usr/share/nginx/html:ro \
  -v /home/adriel/projeto-esp/frontend/nginx.conf:/etc/nginx/conf.d/default.conf:ro \
  nginx:1.27-alpine
```

Ou subir backend + frontend juntos via Docker Compose:

```bash
cd /home/adriel/projeto-esp
docker compose up -d --build
```

Acesse a interface em `http://10.129.226.20:5173` (ou `http://localhost:5173`).

---

## 5. Conexão e Gravação do Firmware ESP32

1. Copie `firmware/secrets.h.example` para `firmware/secrets.h` (caso ainda não exista) e preencha `WIFI_SSID`, `WIFI_PASSWORD` e, se aplicável, `MQTT_USER`/`MQTT_PASSWORD`.
2. Verifique em `firmware/config.h`:
   - `MQTT_BROKER_IP = "10.129.226.20"` e `MQTT_BROKER_PORT = 1883`
   - `DEVICE_ID = "rfid-01"`
   - `ENABLE_HYBRID_MOTOR_SUBSCRIPTION`: `1` (escuta também `motor-01/config/set` na mesma placa) ou `0` (se houver um segundo ESP32 dedicado ao motor).
   - `MOTOR_PHYSICAL_ENABLED`: mantido em `0` por segurança; **só altere para `1` após validar em bancada a fonte externa de 5V, GND comum, ordem das fases (GPIOs 25, 14, 32, 33) e limites mecânicos do conjunto**.
3. Compile no PlatformIO:

```bash
cd /home/adriel/projeto-esp/firmware
~/.platformio/penv/bin/pio run
```

4. Para gravar no ESP32 conectado via USB (no Windows com VSCode + PlatformIO ou no Linux se a porta serial estiver mapeada):

```bash
pio run -t upload
pio device monitor -b 115200
```

---

## 6. Tópicos MQTT e Contratos JSON

| Tópico | Direção | QoS | Finalidade |
| --- | --- | --- | --- |
| `producao/dispositivos/{device_id}/eventos` | ESP32 → Backend | 1 | Eventos `rfid.read` (e `ping` legado) |
| `producao/dispositivos/{device_id}/eventos/ack` | Backend → ESP32 | 1 | Confirmação de aplicação após commit no PostgreSQL |
| `producao/dispositivos/{device_id}/metricas` | ESP32 → Backend | 1 | Métricas incrementais (`good_count_delta`, `scrap_count_delta`, `productive_time_delta`, `period_result`) |
| `producao/dispositivos/{device_id}/config/set` | Backend → ESP32 | 1 | Envio de configuração de motor com `command_id` e `config_version` |
| `producao/dispositivos/{device_id}/config/ack` | ESP32 → Backend | 1 | Confirmação `applied` ou `rejected` pelo dispositivo |
| `producao/dispositivos/{device_id}/comandos` | Backend → ESP32 | 1 | Comandos de controle do motor |
| `producao/dispositivos/{device_id}/status` | ESP32 → Backend | 0 | Heartbeat periódico (uptime, RSSI, IP, `boot_id`, `sequence_number`) |
| `producao/dispositivos/{device_id}/availability` | ESP32/Broker → Backend | 1 | Disponibilidade retida (`online` / LWT `offline`) |
| `senai/adriel/rfid` *(legado configurável)* | ESP32 → Backend | 0 | Compatibilidade com firmware inicial antes da regravação |

**Envelope RFID oficial (`producao/dispositivos/rfid-01/eventos`):**
```json
{
  "schema_version": 1,
  "message_id": "550e8400-e29b-41d4-a716-446655440000",
  "device_id": "rfid-01",
  "boot_id": "A1B2C3D4E5F60708",
  "sequence_number": 1,
  "event_type": "rfid.read",
  "occurred_at": "2026-12-04T17:00:00Z",
  "payload": {
    "uid_hex": "04A1B2C3D4"
  }
}
```

---

## 7. Endpoints HTTP e SSE Implementados

Todos os endpoints protegidos exigem `Authorization: Bearer <token>` e estão documentados em `/docs`:

- **Saúde:** `GET /health`, `GET /api/v1/health`
- **Autenticação:** `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, `POST /api/v1/auth/logout`
- **Usuários (`GESTOR`/`ADMIN`):** `GET /api/v1/users`, `POST /api/v1/users`, `PATCH /api/v1/users/{user_id}`
- **Ordens de Produção:** `GET /api/v1/ops`, `POST /api/v1/ops`, `GET /api/v1/ops/{op_id}`, `PATCH /api/v1/ops/{op_id}`, `GET /api/v1/ops/{op_id}/metrics`, `POST /api/v1/ops/{op_id}/results`
- **RFID:** `GET /api/v1/rfid/current`, `GET /api/v1/rfid/events`, `GET /api/v1/rfid/{uid}`, `POST /api/v1/rfid/associations`
- **Produção e Paradas:** `GET /api/v1/production/summary`, `GET /api/v1/production/events`, `GET /api/v1/production/stop-reasons`, `GET /api/v1/production/stops`, `POST /api/v1/production/stops`, `PATCH /api/v1/production/stops/{stop_id}/close`
- **Dispositivos ESP32:** `GET /api/v1/devices`, `GET /api/v1/devices/{device_id}`
- **Motor de Passo:** `GET /api/v1/motor/config`, `PUT /api/v1/motor/config`, `GET /api/v1/motor/commands`, `GET /api/v1/motor/commands/{command_id}`
- **Tempo Real (SSE):** `GET /api/v1/events/stream`

---

## 8. Como Executar os Testes

```bash
# Testes automatizados (unitários, DB PostgreSQL, API/RBAC, MQTT idempotência e E2E ao vivo)
cd /home/adriel/projeto-esp/backend
.venv/bin/pytest -v

# Verificação de build do firmware ESP32
cd /home/adriel/projeto-esp/firmware
~/.platformio/penv/bin/pio run

# Verificação de tipos TypeScript e build do frontend
docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp \
  -v /home/adriel/projeto-esp/frontend:/app -w /app node:22-alpine \
  npm run build
```

---

## 9. Estado das Funcionalidades

- **Concluídas e testadas em software:**
  - Esquema PostgreSQL (`cnc_cloud`) via Alembic (4 tabelas principais + 4 tabelas técnicas de integração + triggers + restrições de integridade).
  - API FastAPI completa com JWT, Argon2id, RBAC, padronização de erros, logs JSON e OpenAPI.
  - Integração MQTT (`paho-mqtt`) com deduplicação transacional (`mensagens_processadas`), detecção de lacunas de sequência, monitoramento `ONLINE`/`OFFLINE` (LWT + timeout) e padrão Transactional Outbox com ciclo de ACK.
  - Atualização em tempo real via SSE (`/api/v1/events/stream`) autenticada por Bearer token.
  - Frontend ERP React + Vite + TypeScript seguindo `docs_front.pdf` (telas de Login, Operador e Gerente de Processos) sem dados mockados.
  - Firmware ESP32 compilado com sucesso no PlatformIO com envelope RFID normalizado, fila offline com `message_id` estável, LWT, heartbeat, Watchdog e controlador ULN2003 com trava de segurança.
- **Pendentes de validação física / intervenção manual:**
  - Criação dos usuários reais iniciais no PostgreSQL via `python -m app.cli create-user`.
  - Gravação (`upload`) do firmware atualizado no ESP32 físico via porta serial no computador Windows.
  - Teste físico com aproximação de tag RFID real no leitor após regravação.
  - Validação em bancada e calibração do motor 28BYJ-48 + ULN2003 (fonte externa 5V, GND comum, ordem de fases GPIOs 25/14/32/33, limites mecânicos e definição de unidades reais antes de ativar `MOTOR_PHYSICAL_ENABLED 1`).
  - Hardening opcional do Mosquitto com usuário/senha e ACL (templates em `infrastructure/mosquitto/templates/`).
