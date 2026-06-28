# IoT Demo Backend

> FastAPI 后端服务 —— 接收 MQTT 传感器数据，写入 InfluxDB（时序），检测报警规则写入 MySQL，通过 WebSocket 实时推送至前端，并内置浅色简洁风监控大屏。

## 目录

- [1. 功能概述](#1-功能概述)
- [2. 文件结构](#2-文件结构)
- [3. 技术栈](#3-技术栈)
- [4. REST API](#4-rest-api)
- [5. WebSocket](#5-websocket)
- [6. 前端大屏](#6-前端大屏)
- [7. 启动方式](#7-启动方式)
  - [7.1 本地启动](#71-本地启动)
  - [7.2 Docker 启动](#72-docker-启动)
- [8. 使用示例](#8-使用示例)

---

## 1. 功能概述

本后端在系统中承担**数据中枢**角色：

```
edge_mock (传感器模拟)
    │  MQTT Publish
    ▼
Mosquitto Broker (port 1883)
    │  MQTT Subscribe
    ▼
┌──────────────────────────────────────────┐
│              backend/                    │
│                                          │
│  MQTT 接收 → InfluxDB (每条必写)          │
│            → MySQL 报警检测 (超阈值时)     │
│            → WebSocket 实时推送前端        │
│                                          │
│  REST API → 查询传感器/历史/报警/资产      │
│            → 传感器最新值聚合              │
│            → 告警统计 & 标记解决           │
│                                          │
│  Static    → 浅色简洁风监控大屏            │
└──────────────────────────────────────────┘
```

**核心职责：**
1. 订阅 `iot/sensor/#`，解析 JSON 传感器数据
2. 每条读数写入 InfluxDB（时序存储，供历史曲线）
3. 对比 `alarm_rules` 阈值，超限时写入 MySQL `alarm_logs`
4. 通过 WebSocket 实时推送数据给前端
5. 提供 REST API 供前端查询
6. 内置浅色简洁风监控大屏（ECharts 图表）

---

## 2. 文件结构

```
backend/
├── main.py                   # FastAPI 入口：REST 端点 + WebSocket + 生命周期管理
├── config.py                 # 配置中心：从 .env 读取所有凭据
├── requirements.txt          # Python 依赖
├── Dockerfile                # 容器镜像
│
├── services/
│   ├── mqtt_handler.py       # MQTT 订阅者：接收消息 → 分流到 DB + WebSocket
│   └── db_handler.py         # 双数据库：InfluxDB 写入 + MySQL 报警检测 + 查询 API
│
└── static/                   # 前端静态文件（浅色简洁风监控大屏）
    ├── index.html            # 主页面（三栏布局）
    ├── css/
    │   └── style.css         # 浅色主题样式表
    └── js/
        ├── app.js            # 主逻辑：页面初始化、事件处理、WebSocket 数据路由
        ├── charts.js         # ECharts 图表管理（温度/湿度/产量趋势图）
        └── websocket.js      # WebSocket 连接管理与自动重连
```

**各文件职责：**

| 文件 | 职责 |
|---|---|
| `config.py` | 读取 `.env`，导出 MySQL/InfluxDB/MQTT/Backend 配置常量 |
| `mqtt_handler.py` | 后台线程订阅 MQTT，解析 JSON，路由到 InfluxDB + MySQL + WebSocket |
| `db_handler.py` | InfluxDB 时序写入、MySQL 报警规则评估与日志插入、REST 查询方法（含嵌套资产树、传感器最新值、告警统计、告警解决） |
| `main.py` | FastAPI 应用：启动时初始化 DB + MQTT，提供 10 个 REST 端点和 1 个 WebSocket 端点 |
| `static/index.html` | 前端监控大屏入口 |
| `static/css/style.css` | 浅色简洁风样式（CSS 变量 + Flexbox 布局） |
| `static/js/app.js` | 前端主逻辑：API 调用、数据路由、卡片/资产树/告警列表渲染 |
| `static/js/charts.js` | ECharts 浅色主题图表（温度趋势、湿度/产量双列图） |
| `static/js/websocket.js` | WebSocket 连接管理（自动重连、心跳保活） |

---

## 3. 技术栈

| 组件 | 技术 | 版本 |
|---|---|---|
| Web 框架 | FastAPI | 0.115.12 |
| ASGI 服务器 | uvicorn | 0.34.3 |
| MQTT 客户端 | paho-mqtt | 2.1.0 |
| 时序数据库 | influxdb-client | 1.47.0 |
| 关系数据库 | pymysql | 1.1.1 |
| 前端图表 | ECharts 5 | CDN |
| 前端样式 | Vanilla CSS | CSS 变量 + Flexbox |

---

## 4. REST API

启动后访问 `http://localhost:8000/docs` 查看 Swagger 文档。

### 查询类

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查 + MQTT 统计 |
| GET | `/api/sensors` | 所有传感器 + 资产要素信息（扁平结构） |
| GET | `/api/sensors/latest` | 所有传感器 + 最新读数（一次请求初始化前端） |
| GET | `/api/sensors/{id}/history?metric_type=temperature&duration=1h` | InfluxDB 历史数据 |
| GET | `/api/alarms?limit=50` | 最近报警日志 |
| GET | `/api/alarms/stats?hours=24` | 告警统计（按传感器聚合，默认最近 24 小时） |
| GET | `/api/assets` | 资产拓扑树（扁平列表） |
| GET | `/api/assets/tree` | 资产拓扑树（嵌套结构，前端直接渲染） |

### 操作类

| 方法 | 路径 | 说明 |
|---|---|---|
| PATCH | `/api/alarms/{alarm_id}/resolve` | 标记告警为已解决 |

### 请求/响应示例

**GET `/api/sensors/latest`**

```json
{
  "sensors": [
    {
      "sensor_id": "machine_temp_01",
      "sensor_name": "机器1 温度",
      "metric_type": "temperature",
      "unit": "℃",
      "status": "online",
      "element_id": "machine_01",
      "element_name": "机器1",
      "latest": {
        "value": 42.5,
        "ts": 1719500000.123
      }
    }
  ]
}
```

**GET `/api/assets/tree`**

```json
{
  "assets": [
    {
      "element_id": "ws_A",
      "element_name": "车间A",
      "element_type": "WORKSHOP",
      "children": [
        {
          "element_id": "zone_env_A",
          "element_name": "车间A-环境区域",
          "element_type": "ZONE",
          "children": []
        },
        {
          "element_id": "line_01",
          "element_name": "1号产线",
          "element_type": "LINE",
          "children": [
            {
              "element_id": "machine_01",
              "element_name": "机器1",
              "element_type": "DEVICE",
              "children": []
            }
          ]
        }
      ]
    }
  ]
}
```

**GET `/api/alarms/stats?hours=24`**

```json
{
  "hours": 24,
  "stats": [
    {"sensor_id": "machine_temp_01", "count": 15},
    {"sensor_id": "machine_temp_02", "count": 8},
    {"sensor_id": "env_humid_01", "count": 3}
  ]
}
```

**PATCH `/api/alarms/1/resolve`**

```json
{
  "status": "ok",
  "alarm_id": 1
}
```

---

## 5. WebSocket

| 路径 | 说明 |
|---|---|
| `ws://localhost:8000/ws` | 实时传感器数据推送 |

每条消息格式（与 MQTT payload 一致）：

```json
{
  "sensor_id": "machine_temp_01",
  "metric_type": "temperature",
  "value": 42.5,
  "unit": "℃",
  "ts": 1719500000.123
}
```

**心跳机制**：前端每 30 秒发送 `"ping"`，服务端回复 `{"type": "pong"}` 保活。

---

## 6. 前端大屏

启动后端后，浏览器访问 `http://localhost:8000/static/index.html` 查看监控大屏。

### 布局

```
┌────────────────────────────────────────────────────────────────┐
│  工业 IoT 实时监控大屏        ● 在线    2026-06-29 10:00:00    │  ← 顶部栏
├──────────┬───────────────────────────────────────┬───────────┤
│          │ 机器1 │ 机器2 │ 环境 │ 环境 │ 产线 │ 产线 │ 告警 │  ← 7 张概览卡片
│ 资产拓扑  │ 温度  │ 温度  │ 温度  │ 湿度  │ 1产量 │ 2产量 │ 计数 │
│          ├───────────────────────────────────────┤           │
│ Workshop A│                                      │  告警列表   │
│ ├─Env Zone│      产量速率 (pcs/min)              │  ● 机器1 超温 │
│ ├─Line 01 │      (产线1 + 产线2) — LARGEST       │  ● 湿度过高  │  ← 右侧面板
│ │ └─Mach01│                                      │             │
│ ├─Line 02 ├──────────────────────────────────────┤             │
│ │ └─Mach02│      机器温度趋势 (°C)               │             │
│          │      (机器1 + 机器2)                  │             │
│          ├──────────────────┬────────────────────┤             │
│ 传感器状态 │  Env Temp Trend  │  Env Humid Trend  │             │
│          │  (°C)            │  (%)               │             │
├──────────┴──────────────────┴────────────────────┴───────────┤
│  传感器状态列表（6 个传感器实时值）                              │  ← 左侧面板下方
└────────────────────────────────────────────────────────────────┘
```

> 环境温度/湿度图表标题从数据库 `sensors.element_name` 动态加载（如 "Workshop A - Env Zone Temp Trend (°C)"）。

### 设计风格

- **主题**：浅色简洁风
- **背景**：#f0f2f5 浅灰
- **卡片**：白色 + 圆角 8px + 轻微阴影
- **功能色**：绿色（正常）、橙色（警告）、红色（告警）
- **图表**：ECharts 浅色主题配色
- **响应式**：Flexbox 弹性布局

### 功能模块

| 模块 | 说明 |
|---|---|
| 顶部栏 | 平台标题 + WebSocket 连接状态指示器 + 本地时钟 |
| 左侧面板 | 资产拓扑树（嵌套树形展开）+ 传感器实时状态列表 |
| 中间面板 | 7 张概览卡片 + 产量速率趋势图（最大/置顶）+ 机器温度趋势图 + 环境温度/湿度并排图 |
| 右侧面板 | 实时告警列表（含告警动画高亮）+ 标记已解决按钮 |
| WebSocket | 实时推送更新所有卡片和图表 |

> 环境温度/湿度图表标题动态从数据库 `sensors.element_name` 读取，不硬编码。

---

## 7. 启动方式

### 7.1 一键启动（推荐）

```bash
cd /home/xingji/iot_demo
./venv/bin/python start_demo.py
```
自动启动后端 + 全部 5 个模拟传感器脚本。`Ctrl+C` 一次停止所有服务。日志输出到 `logs/` 目录。

### 7.2 本地启动（分离模式）

**前置条件：** MySQL、InfluxDB、Mosquitto 三个 Docker 容器已运行。

```bash
# 激活虚拟环境
cd /home/xingji/iot_demo
source venv/bin/activate

# 安装依赖（首次）
pip install -r backend/requirements.txt

# 启动（带热重载）
python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

启动成功输出：

```
============================================================
  IoT Demo Backend Starting
============================================================
[db_handler] Loaded 6 alarm rules from MySQL
[db_handler] Loaded metadata for 6 sensors
[mqtt] Connecting to localhost:1883 ...
[main] Backend ready — http://0.0.0.0:8000
============================================================
[mqtt] Connected to broker (rc=0)
[mqtt] Subscribed to iot/sensor/#
```

启动后：
- API 文档：`http://localhost:8000/docs`
- 监控大屏：`http://localhost:8000/static/index.html`

### 7.3 Docker 启动

```bash
# 启动全部服务（含后端）
docker compose up -d

# 或仅启动后端（依赖服务已运行时）
docker compose up -d iot-backend

# 查看日志
docker logs -f backend-server
```

> Docker 容器内运行时，`docker-compose.yml` 自动覆盖主机名：`DB_HOST=mysql-server`、`MQTT_HOST=mosquitto-server`、`INFLUXDB_HOST=influxdb-server`。

---

## 8. 使用示例

### 完整 Demo 流程

**第一步：启动基础设施**

```bash
cd /home/xingji/iot_demo
docker compose up -d iot-mysql iot-influxdb iot-mosquitto
```

**第二步：一键启动后端 + 模拟数据**

```bash
./venv/bin/python start_demo.py
```

**第三步：访问监控大屏**

浏览器打开 `http://localhost:8000/static/index.html`

### 分离启动（调试用）

### 分离启动（调试用）

如需分别控制后端和模拟数据：

```bash
# 终端1: 启动后端
source venv/bin/activate
python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload

# 终端2: 启动模拟数据
source venv/bin/activate
bash edge_mock/start.sh
```

### API 测试

```bash
# 健康检查
curl http://localhost:8000/api/health

# 传感器列表（含最新值）
curl http://localhost:8000/api/sensors/latest | python3 -m json.tool

# 历史数据（最近 1 小时）
curl "http://localhost:8000/api/sensors/machine_temp_01/history?metric_type=temperature&duration=1h"

# 报警日志
curl http://localhost:8000/api/alarms | python3 -m json.tool

# 告警统计（最近 24 小时）
curl http://localhost:8000/api/alarms/stats?hours=24

# 标记告警已解决
curl -X PATCH http://localhost:8000/api/alarms/1/resolve

# 资产嵌套树
curl http://localhost:8000/api/assets/tree | python3 -m json.tool
```

### WebSocket 测试

```bash
# 使用 wscat（需 npm install -g wscat）
wscat -c ws://localhost:8000/ws
```

连接后会持续收到传感器实时数据流。
