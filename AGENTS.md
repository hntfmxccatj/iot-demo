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
│
├── edge_mock/                    # Sensor simulation scripts (edge layer)
│   ├── common.py                 # Shared: .env loader, MQTT client factory, payload builder
│   ├── mock_machine_temp_01.py   # Machine 1 temperature (1s interval)
│   ├── mock_machine_temp_02.py   # Machine 2 temperature (1s interval, thermal drift model)
│   ├── mock_env_th.py            # Workshop temp + humidity (2s interval, 2 sensors in 1 script)
│   ├── mock_prod_counter_01.py   # Line 1 production counter (event-driven, 90 pcs/min)
│   ├── mock_prod_counter_02.py   # Line 2 production counter (event-driven, 55 pcs/min + burst)
│   ├── requirements.txt          # paho-mqtt==2.1.0
│   ├── Dockerfile                # python:3.11-slim, runs start.sh
│   └── start.sh                  # Launches all 5 mock scripts in parallel
│
├── backend/                      # (Planned) FastAPI backend
│   ├── main.py                   # FastAPI entry point, MQTT listener init
│   ├── config.py                 # Reads .env
│   ├── services/
│   │   ├── mqtt_handler.py       # Routes MQTT messages by metric_type
│   │   └── db_handler.py         # Writes to InfluxDB (time-series) + MySQL (alarms)
│   └── static/                   # Frontend files (HTML/CSS/JS, ECharts)
│
├── deploy/
│   ├── 01_schema.sql           # MySQL schema auto-init (runs on first container start)
│   ├── 02_seed_assets.sql      # Asset topology tree seed data (WORKSHOP/LINE/DEVICE/ZONE)
│   └── 03_seed_sensors.sql     # Sensor seed data (inserts into sensors table)
│
├── mosquitto/config/
│   └── mosquitto.conf            # Mosquitto config (listener 1883, allow_anonymous true)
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
| Backend API | FastAPI + uvicorn | (planned) | REST API + WebSocket + MQTT subscriber |
| Time-series DB | InfluxDB | 2.7 | Stores every sensor reading for history charts |
| Relational DB | MySQL | 8.0 | Stores sensor metadata, alarm rules, alarm logs |
| Frontend | Vanilla JS / Vue + ECharts | (planned) | Real-time dashboard |
| Container runtime | Docker + Docker Compose | — | Orchestrates all services |

---

## 4. Infrastructure: Docker Compose Services

| Service name | Container | Port | Data volume |
|---|---|---|---|
| `iot-mysql` | `mysql-server` | `${MYSQL_PORT}:3306` | `mysql_data` (named volume) |
| `iot-influxdb` | `influxdb-server` | `${INFLUXDB_PORT}:8086` | `./influxdb_workspace` |
| `iot-mosquitto` | `mosquitto-server` | `${MOSQUITTO_PORT}:1883` | `./mosquitto_workspace/{data,log}` |

MySQL auto-runs `deploy/01_schema.sql` → `deploy/02_seed_assets.sql` → `deploy/03_seed_sensors.sql` (alphabetical order) on first initialization via `/docker-entrypoint-initdb.d/`.

---

## 5. Environment Configuration (`.env`)

All services read from `.env` in the project root. **Never hardcode credentials.**

```
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_ROOT_PASSWORD=mysql_password123
DB_HOST=localhost

INFLUXDB_PORT=8086
INFLUXDB_USER=admin
INFLUXDB_PASSWORD=mysql_password123
INFLUXDB_TOKEN=my-super-secret-iot-token-2026
INFLUXDB_ORG=my_iot_org
INFLUXDB_BUCKET=iot_sensor_bucket

MOSQUITTO_PORT=1883
MQTT_HOST=localhost   # Change to "mosquitto-server" when running inside Docker
```

**Python scripts** load `.env` via `edge_mock/common.py::_load_env_file()`. Priority: system env vars > `.env` file > defaults.

---

## 6. MySQL Database: `iot_demo_db`

### Table: `assets` — Industrial asset & location topology tree
| Field | Type | Notes |
|---|---|---|
| element_id | VARCHAR(50) PK | Unique element ID, e.g. `ws_A`, `line_01`, `machine_01` |
| element_name | VARCHAR(100) NOT NULL | Human-readable name, e.g. `车间A`, `1号产线`, `机器1` |
| element_type | VARCHAR(20) NOT NULL | `WORKSHOP` / `ZONE` / `LINE` / `DEVICE` |
| parent_element_id | VARCHAR(50) | Parent element ID for tree hierarchy, NULL for root |

### Table: `sensors` — Sensor asset registry
| Field | Type | Notes |
|---|---|---|
| sensor_id | VARCHAR(50) PK | Unique sensor identifier |
| sensor_name | VARCHAR(100) NOT NULL | Human-readable name |
| metric_type | VARCHAR(50) NOT NULL | e.g. `temperature`, `humidity`, `prod_count` |
| unit | VARCHAR(20) NOT NULL | e.g. `℃`, `%`, `pcs` |
| status | VARCHAR(20) DEFAULT 'online' | `online` / `offline` / `fault` |
| element_id | VARCHAR(50) NOT NULL | FK to `assets.element_id` — replaces old `line_id`/`device_id`/`location` |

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

---

## 7. MQTT Data Contract

All edge scripts publish to topic: `iot/sensor/{sensor_id}`

**Payload (JSON):**
```json
{
  "sensor_id":   "machine_temp_01",
  "metric_type": "temperature",
  "value":       42.5,
  "unit":        "℃",
  "ts":          1719500000.123
}
```

The backend's `mqtt_handler.py` subscribes to `iot/sensor/#` and routes by `metric_type`.

---

## 8. Asset Tree & Sensor Catalog

### Asset Topology Tree (`assets` table)
| element_id | element_name | element_type | parent_element_id |
|---|---|---|---|
| `ws_A` | 车间A | WORKSHOP | — |
| `zone_env_A` | 车间A-环境区域 | ZONE | `ws_A` |
| `line_01` | 1号产线 | LINE | `ws_A` |
| `line_02` | 2号产线 | LINE | `ws_A` |
| `machine_01` | 机器1 | DEVICE | `line_01` |
| `machine_02` | 机器2 | DEVICE | `line_02` |

### Sensor Catalog (`sensors` table)
| sensor_id | metric_type | unit | element_id | Normal Range | Alarm Threshold |
|---|---|---|---|---|---|
| `machine_temp_01` | `temperature` | ℃ | `machine_01` | 32–48℃ | > 50℃ |
| `machine_temp_02` | `temperature` | ℃ | `machine_02` | 36–52℃ | > 55℃ |
| `env_temp_01` | `env_temperature` | ℃ | `zone_env_A` | 19–25℃ | > 32℃ or < 15℃ |
| `env_humid_01` | `humidity` | % | `zone_env_A` | 47–63% | > 75% or < 35% |
| `prod_cnt_01` | `prod_count` | pcs | `line_01` | 90 pcs/min | — |
| `prod_cnt_02` | `prod_count` | pcs | `line_02` | 55 pcs/min | — |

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
                        ──▶  WebSocket signal ──▶  Frontend (device block flashes red)
```

---

## 10. Key Conventions for Agents

1. **Config loading**: Always read credentials from `.env`. Never hardcode. Use `edge_mock/common.py` pattern for Python.
2. **Docker exec**: When running SQL commands use `docker exec mysql-server mysql -u root -pmysql_password123 iot_demo_db -e "..."`.
3. **No local mysql CLI**: The host machine has no `mysql` binary. All MySQL operations go through `docker exec`.
4. **Python environment**: Use the project venv at `./venv/`. Activate with `source venv/bin/activate`. Python binary is `python3` (not `python`).
5. **Schema changes**: When modifying MySQL tables, update BOTH the live DB (via docker exec) AND `deploy/01_schema.sql` to keep them in sync.
6. **MQTT host**: `localhost` for local dev; must be changed to `mosquitto-server` inside Docker containers.
7. **Named volume**: MySQL data uses named volume `mysql_data` (not a bind mount) in docker-compose.
8. **edge_mock scripts**: Each script is standalone and imports from `common.py` via `sys.path.insert`. Do not break this pattern.
