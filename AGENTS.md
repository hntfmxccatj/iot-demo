# IoT Demo — AGENTS.md
> This file is the primary context source for AI agents working on this project.
> Read this before making ANY code changes or running commands.

---

## 1. Project Overview

An industrial IoT monitoring demo system that:
- Simulates multi-sensor data from a workshop production line
- Streams data via MQTT → backend → InfluxDB (time-series) + MySQL (alarm events)
- Displays a real-time dashboard via a FastAPI-served frontend (ECharts)

---

## 2. Directory Structure

```
iot_demo/
├── .env                          # All credentials and ports (single source of truth)
├── docker-compose.yml            # Orchestrates MySQL, InfluxDB, Mosquitto containers
├── pyrightconfig.json            # Type checker config (suppresses noisy warnings)
├── start_demo.py                 # One-click: starts backend + 5 mock sensors + prints frontend URL
├── clear_influxdb.py             # Clears all data from InfluxDB bucket
├── influxdb_inspect.py           # Inspects InfluxDB: buckets, measurements, sample rows
├── mysqldb_inspect.py            # Inspects MySQL: tables, schemas, sample rows
├── AGENTS.md                     # This file
│
├── edge_mock/                    # Sensor simulation scripts (edge layer)
│   ├── common.py                 # Shared: .env loader, MQTT client factory, payload builder
│   ├── mock_machine_temp_01.py   # Machine 1 temperature (1s interval, mean-reverting)
│   ├── mock_machine_temp_02.py   # Machine 2 temperature (1s interval, thermal drift model)
│   ├── mock_env_th.py            # Workshop temp + humidity (2s interval, 2 sensors in 1 script)
│   ├── mock_prod_counter_01.py   # Line 1 production counter (event-driven, 20 pcs/min)
│   ├── mock_prod_counter_02.py   # Line 2 production counter (event-driven, 12 pcs/min)
│   ├── requirements.txt          # paho-mqtt==2.1.0
│   ├── Dockerfile                # python:3.11-slim, runs start.sh
│   ├── start.sh                  # Launches all 5 mock scripts in parallel
│   └── README.md                 # Edge mock documentation
│
├── backend/                      # FastAPI backend (MQTT subscriber + REST API + WebSocket + Frontend)
│   ├── main.py                   # FastAPI entry: lifespan, REST endpoints, WebSocket
│   ├── config.py                 # Centralized config from .env
│   ├── requirements.txt          # fastapi, uvicorn, paho-mqtt, influxdb-client, pymysql
│   ├── Dockerfile                # python:3.11-slim container
│   ├── services/
│   │   ├── mqtt_handler.py       # Subscribes to iot/sensor/#, routes to DB + WebSocket
│   │   └── db_handler.py         # InfluxDB writes + MySQL alarm checks + query APIs
│   ├── static/                   # Frontend files (Vanilla JS + ECharts)
│   │   ├── index.html            # Main page (three-column layout)
│   │   ├── css/
│   │   │   └── style.css         # Light theme stylesheet
│   │   └── js/
│   │       ├── app.js            # Main logic: API calls, data routing, card rendering
│   │       ├── charts.js         # ECharts chart manager (temp, humidity, production)
│   │       └── websocket.js      # WebSocket connection with auto-reconnect
│   └── README.md                 # Backend documentation
│
├── logs/                         # Runtime logs (auto-created by start_demo.py)
│   ├── backend.log
│   └── mock_*.log
│
├── deploy/
│   ├── 01_schema.sql             # MySQL schema auto-init
│   ├── 02_seed_assets.sql        # Asset topology tree seed data
│   ├── 03_seed_sensors.sql       # Sensor seed data
│   └── 04_seed_alarm_rules.sql   # Alarm rules seed data
│
├── mosquitto/config/
│   └── mosquitto.conf            # Mosquitto config (listener 1883, allow_anonymous true)
│
├── frontend design.txt           # Frontend design reference
│
└── Project Design/               # Original design documents (reference only, do not modify)
    ├── demo project design.txt
    ├── iot demo mysqldb design.txt
    └── data flow.txt
```

---

## 3. Technology Stack

| Layer | Technology | Version | Role |
|---|---|---|---|
| Edge simulation | Python + paho-mqtt | 3.11 / 2.1.0 | Publish synthetic sensor data via MQTT |
| Message broker | Eclipse Mosquitto | 2.0 | MQTT broker, no auth (anonymous) |
| Backend API | FastAPI + uvicorn | 0.115 / 0.34 | REST API + WebSocket + MQTT subscriber |
| Time-series DB | InfluxDB | 2.7 | Stores every sensor reading for history charts |
| Relational DB | MySQL | 8.0 | Stores sensor metadata, alarm rules, alarm logs |
| Frontend | Vanilla JS + ECharts 5 | — | Real-time dashboard (light theme, three-column layout) |
| Container runtime | Docker + Docker Compose | — | Orchestrates all services |

---

## 4. Infrastructure: Docker Compose Services

| Service name | Container | Port | Data volume |
|---|---|---|---|
| `iot-mysql` | `mysql-server` | `${MYSQL_PORT}:3306` | `mysql_data` (named volume) |
| `iot-influxdb` | `influxdb-server` | `${INFLUXDB_PORT}:8086` | `./influxdb_workspace` |
| `iot-mosquitto` | `mosquitto-server` | `${MOSQUITTO_PORT}:1883` | `./mosquitto_workspace/{data,log}` |
| `iot-backend` | `backend-server` | `${BACKEND_PORT}:8000` | `.env` mounted read-only |

MySQL auto-runs `deploy/01_schema.sql` → `02_seed_assets.sql` → `03_seed_sensors.sql` → `04_seed_alarm_rules.sql` (alphabetical order) on first initialization via `/docker-entrypoint-initdb.d/`.

---

## 5. Environment Configuration (`.env`)

All services read from `.env` in the project root. **Never hardcode credentials.**

```
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_ROOT_PASSWORD=mysql_password123
DB_HOST=localhost

INFLUXDB_HOST=localhost
INFLUXDB_PORT=8086
INFLUXDB_USER=admin
INFLUXDB_PASSWORD=mysql_password123
INFLUXDB_TOKEN=my-super-secret-iot-token-2026
INFLUXDB_ORG=my_iot_org
INFLUXDB_BUCKET=iot_sensor_bucket

MOSQUITTO_PORT=1883
MQTT_HOST=localhost   # Change to "mosquitto-server" when running inside Docker

BACKEND_PORT=8000
```

**Python scripts** load `.env` via `edge_mock/common.py::_load_env_file()` or `backend/config.py`. Priority: system env vars > `.env` file > defaults.

---

## 6. MySQL Database: `iot_demo_db`

### Table: `assets` — Industrial asset & location topology tree
| Field | Type | Notes |
|---|---|---|
| element_id | VARCHAR(50) PK | Unique element ID, e.g. `ws_A`, `line_01`, `machine_01` |
| element_name | VARCHAR(100) NOT NULL | Human-readable name, e.g. `Workshop A`, `Line 01`, `Machine 01` |
| element_type | VARCHAR(20) NOT NULL | `WORKSHOP` / `ZONE` / `LINE` / `DEVICE` |
| parent_element_id | VARCHAR(50) | Parent element ID for tree hierarchy, NULL for root |

### Table: `sensors` — Sensor asset registry
| Field | Type | Notes |
|---|---|---|
| sensor_id | VARCHAR(50) PK | Unique sensor identifier |
| sensor_name | VARCHAR(100) NOT NULL | Human-readable name |
| metric_type | VARCHAR(50) NOT NULL | e.g. `temperature`, `humidity`, `prod_count` |
| unit | VARCHAR(20) NOT NULL | e.g. `C`, `%`, `pcs` |
| status | VARCHAR(20) DEFAULT 'online' | `online` / `offline` / `fault` |
| element_id | VARCHAR(50) NOT NULL | FK to `assets.element_id` |

### Table: `alarm_rules` — Alarm threshold config
| Field | Type | Notes |
|---|---|---|
| id | INT PK AUTO_INCREMENT | |
| sensor_id | VARCHAR(50) NOT NULL | FK to sensors |
| operator | VARCHAR(2) NOT NULL | `>`, `<`, `>=`, `<=`, `=` |
| threshold_value | FLOAT NOT NULL | Trigger threshold |
| message_template | VARCHAR(255) NOT NULL | Supports `{sensor_name}`, `{element_name}`, `{value}` |

### Table: `alarm_logs` — Alarm event history
| Field | Type | Notes |
|---|---|---|
| id | INT PK AUTO_INCREMENT | |
| sensor_id | VARCHAR(50) NOT NULL | |
| alarm_value | FLOAT NOT NULL | Actual value that triggered alarm |
| message | VARCHAR(255) | Rendered alarm text |
| is_resolved | TINYINT(1) DEFAULT 0 | 0=unresolved, 1=resolved |
| created_at | TIMESTAMP DEFAULT CURRENT_TIMESTAMP | |

### Seeded Alarm Rules

| id | sensor_id | operator | threshold | Trigger scenario |
|---|---|---|---|---|
| 1 | `machine_temp_01` | `>` | 50.0 | Heat spike |
| 2 | `machine_temp_02` | `>` | 55.0 | Overheat-prone machine |
| 3 | `env_temp_01` | `>` | 30.0 | Environment overheat |
| 4 | `env_temp_01` | `<` | 16.0 | Environment too cold |
| 5 | `env_humid_01` | `>` | 70.0 | Humidity spike |
| 6 | `env_humid_01` | `<` | 35.0 | Humidity too low |

> `prod_cnt_01` / `prod_cnt_02` are cumulative counters — they use rate-based logic in the backend, not simple threshold rules.

---

## 7. MQTT Data Contract

All edge scripts publish to topic: `iot/sensor/{sensor_id}`

**Payload (JSON):**
```json
{
  "sensor_id":   "machine_temp_01",
  "metric_type": "temperature",
  "value":       42.5,
  "unit":        "C",
  "ts":          1719500000.123
}
```

> **Time zone**: `ts` is a UTC Unix timestamp. The backend stores it directly as UTC in InfluxDB. The frontend's `new Date(ts * 1000)` automatically converts to the browser's local timezone.

The backend's `mqtt_handler.py` subscribes to `iot/sensor/#` and routes by `metric_type`.

---

## 8. Asset Tree & Sensor Catalog

### Asset Topology Tree (`assets` table)
| element_id | element_name | element_type | parent_element_id |
|---|---|---|---|
| `ws_A` | Workshop A | WORKSHOP | — |
| `zone_env_A` | Workshop A - Env Zone | ZONE | `ws_A` |
| `line_01` | Line 01 | LINE | `ws_A` |
| `line_02` | Line 02 | LINE | `ws_A` |
| `machine_01` | Machine 01 | DEVICE | `line_01` |
| `machine_02` | Machine 02 | DEVICE | `line_02` |

### Sensor Catalog (`sensors` table)
| sensor_id | metric_type | unit | element_id | Normal Range | Alarm Threshold |
|---|---|---|---|---|---|
| `machine_temp_01` | `temperature` | C | `machine_01` | 32–48℃ | > 50℃ |
| `machine_temp_02` | `temperature` | C | `machine_02` | 36–52℃ | > 55℃ |
| `env_temp_01` | `env_temperature` | C | `zone_env_A` | 19–25℃ | > 30℃ or < 16℃ |
| `env_humid_01` | `humidity` | % | `zone_env_A` | 47–63% | > 70% or < 35% |
| `prod_cnt_01` | `prod_count` | pcs | `line_01` | 20 pcs/min | — |
| `prod_cnt_02` | `prod_count` | pcs | `line_02` | 12 pcs/min | — |

---

## 9. Data Flow

```
edge_mock (Python scripts)
    │  MQTT publish  iot/sensor/{sensor_id}  QoS=1  every 1-2s
    ▼
Mosquitto broker (port 1883)
    │  MQTT subscribe
    ▼
backend / mqtt_handler.py
    ├── ALL readings  ──▶  InfluxDB  (time-series history for charts)
    │                      WebSocket ──▶  Frontend (real-time ECharts scroll)
    └── IF value exceeds alarm_rules threshold
              ──▶  MySQL alarm_logs  (INSERT new alarm row)
                        ──▶  WebSocket signal ──▶  Frontend (alarm badge)
```

---

## 10. Backend API Reference

### REST Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/api/health` | Health check + MQTT stats |
| GET | `/api/sensors` | All sensors joined with asset element info |
| GET | `/api/sensors/latest` | All sensors + latest reading (one-shot init) |
| GET | `/api/sensors/{sensor_id}/history?metric_type=...&duration=1h` | InfluxDB time-series query |
| GET | `/api/alarms?limit=50` | Recent alarm logs from MySQL |
| GET | `/api/alarms/stats?hours=24` | Alarm count grouped by sensor |
| GET | `/api/assets` | Flat asset list |
| GET | `/api/assets/tree` | Nested asset tree structure |
| PATCH | `/api/alarms/{alarm_id}/resolve` | Mark alarm as resolved |

### WebSocket

| Path | Description |
|---|---|
| `/ws` | Real-time sensor data push. Connect and receive JSON messages. Send `"ping"` for health check. |

### Architecture Notes
- `db_handler.py` caches alarm rules and sensor metadata on startup for fast evaluation
- `mqtt_handler.py` runs in a background thread, bridges to async WebSocket via `run_coroutine_threadsafe`
- InfluxDB writes use SYNCHRONOUS mode for simplicity; switch to batch for production
- All timestamps are UTC epoch; frontend converts to local time via `new Date()`
- ECharts titles are rendered natively (not via DOM `.chart-title` divs); use `Charts.setChartTitle()` API to update
- Environment sensor chart titles are dynamically set from `sensors.element_name` via `_updateEnvLabels()`

---

## 11. Frontend Layout

```
┌──────────────────────────────────────────────────────────────────┐
│  Header: title + connection status + clock                       │
├────────┬───────────────────────────────────────────┬────────────┤
│ Asset   │ Overview cards (7 cards)                   │ Alarm list │
│ Tree    ├───────────────────────────────────────────┤ (right     │
│         │ 1. 产量速率 (pcs/min) — LARGEST, top       │  panel)    │
│ Sensor  ├───────────────────────────────────────────┤            │
│ Status  │ 2. 机器温度趋势 (°C) — machine 1 + 2      │            │
│ (left   ├──────────────────┬────────────────────────┤            │
│  panel) │ 3. Env Temp      │ 4. Env Humid           │            │
│         │    Trend (°C)    │    Trend (%)            │            │
└─────────┴──────────────────┴────────────────────────┴────────────┘
```

Chart titles for env sensors are dynamically loaded from the database (`element_name`), e.g. "Workshop A - Env Zone Temp Trend (°C)".

---

## 12. Key Conventions for Agents

1. **Config loading**: Always read credentials from `.env`. Never hardcode. Use `edge_mock/common.py` pattern for Python.
2. **Docker exec**: When running SQL commands use `docker exec mysql-server mysql -u root -pmysql_password123 iot_demo_db -e "..."`.
3. **No local mysql CLI**: The host machine has no `mysql` binary. All MySQL operations go through `docker exec`.
4. **Python environment**: Use the project venv at `./venv/`. Python binary is `./venv/bin/python`.
5. **One-click startup**: `./venv/bin/python start_demo.py` starts backend + all 5 mock sensors. Press `Ctrl+C` to stop all. Logs go to `logs/` directory.
6. **Clear InfluxDB**: `./venv/bin/python clear_influxdb.py` deletes all data from the bucket.
7. **Schema changes**: When modifying MySQL tables, update BOTH the live DB (via docker exec) AND `deploy/01_schema.sql` to keep them in sync.
8. **MQTT host**: `localhost` for local dev; must be changed to `mosquitto-server` inside Docker containers.
9. **Named volume**: MySQL data uses named volume `mysql_data` (not a bind mount) in docker-compose.
10. **edge_mock scripts**: Each script is standalone and imports from `common.py` via `sys.path.insert`. Do not break this pattern.
11. **Timestamps**: All `ts` values are UTC Unix timestamps. No timezone offset applied anywhere — the frontend browser handles conversion.
12. **Frontend chart titles**: Use `Charts.setChartTitle(chartId, title)` API (not DOM manipulation) to update ECharts titles. Titles are rendered natively by ECharts.
13. **Type checking**: `pyrightconfig.json` at project root suppresses noisy type warnings for inspection scripts.
