# edge_mock — 边缘数据模拟端

## 目录

- [目录定位](#目录定位)
- [文件结构](#文件结构)
- [传感器一览](#传感器一览)
- [数据仿真模型说明](#数据仿真模型说明)
  - [机器温度](#机器温度mock_machine_temp_py)
  - [车间环境温湿度](#车间环境温湿度mock_env_thpy)
  - [生产计数器](#生产计数器mock_prod_counter_py)
- [MQTT 消息格式](#mqtt-消息格式)
- [配置加载机制](#配置加载机制commonpy)
- [运行方式](#运行方式)
  - [本地运行](#本地运行开发调试)
  - [Docker 容器运行](#docker-容器运行)
- [扩展指南](#扩展指南)

## 目录定位

`edge_mock/` 是整个 IoT Demo 系统的**数据源头**，负责模拟来自工业现场的传感器数据，并通过 MQTT 协议发布到 Mosquitto Broker，供后端服务消费。

它不依赖任何真实硬件，纯 Python 脚本即可独立运行，方便在没有产线的开发/演示环境中使用。

---

## 文件结构

```
edge_mock/
├── common.py                  # 共享基础模块（MQTT 连接 + .env 加载 + 消息构建）
├── mock_machine_temp_01.py    # 机器1温度传感器
├── mock_machine_temp_02.py    # 机器2温度传感器（差异化：更高基准温 + 热积累漂移）
├── mock_env_th.py             # 车间A环境温湿度（同时发布温度和湿度两条消息）
├── mock_prod_counter_01.py    # 产线1生产计数器（事件驱动）
├── mock_prod_counter_02.py    # 产线2生产计数器（事件驱动，含补产冲量模型）
├── requirements.txt           # Python 依赖
├── Dockerfile                 # 容器化构建配置
└── start.sh                   # Docker 内并行启动所有脚本的入口
```

---

## 传感器一览

| 脚本 | sensor_id | metric_type | 单位 | element_id（资产要素） | 发布频率 |
|---|---|---|---|---|---|
| `mock_machine_temp_01.py` | `machine_temp_01` | `temperature` | ℃ | `machine_01`（机器1） | 1 秒 |
| `mock_machine_temp_02.py` | `machine_temp_02` | `temperature` | ℃ | `machine_02`（机器2） | 1 秒 |
| `mock_env_th.py` | `env_temp_01` | `env_temperature` | ℃ | `zone_env_A`（车间A环境区域） | 2 秒 |
| `mock_env_th.py` | `env_humid_01` | `humidity` | % | `zone_env_A`（车间A环境区域） | 2 秒 |
| `mock_prod_counter_01.py` | `prod_cnt_01` | `prod_count` | pcs | `line_01`（1号产线） | 事件驱动 |
| `mock_prod_counter_02.py` | `prod_cnt_02` | `prod_count` | pcs | `line_02`（2号产线） | 事件驱动 |

---

## 数据仿真模型说明

每个脚本的仿真逻辑均经过物理合理性设计，生成具有工业特征的真实感数据：

### 机器温度（`mock_machine_temp_*.py`）
- **基准模型**：均值回归随机游走（Mean-Reverting Random Walk），温度始终围绕一个合理基准值波动
- **异常尖峰**：随机概率触发瞬间升温，模拟过载或摩擦热失控；尖峰后缓慢冷却
- **差异化**：机器2基准温度更高（42℃ vs 38℃），加入每30分钟的热积累漂移，尖峰触发概率更高、冷却更慢，模拟老旧设备

### 车间环境温湿度（`mock_env_th.py`）
- **正弦漂移**：模拟室内环境随生产节律的缓慢变化
- **温湿度负相关**：温度升高时湿度略降，符合物理直觉
- **偶发扰动**：5% 概率模拟开门/人员进出引起的温湿度突变

### 生产计数器（`mock_prod_counter_*.py`）
- **事件驱动**：每生产一件产品才发布一次消息（非固定时间间隔）
- **停线模型**：随机概率触发停线事件，停线期间不发布消息
- **产线1**：高速线，20 件/分钟（~3 秒/件），停线概率 2%
- **产线2**：中速线，12 件/分钟（~5 秒/件），节拍波动更大（σ=35%），偶发补单冲量模式（25 件/分钟）
- **换班重置**：每运行 3600 秒计数器自动清零

---

## MQTT 消息格式

**Topic 规则**：`iot/sensor/{sensor_id}`

**Payload（JSON）**：
```json
{
  "sensor_id":   "machine_temp_01",
  "metric_type": "temperature",
  "value":       42.53,
  "unit":        "℃",
  "ts":          1719500000.123
}
```
> **时区说明**：`ts` 字段为 UTC Unix 时间戳（由 `common.py::build_payload` 的 `time.time()` 生成）。后端直接以 UTC 存入 InfluxDB，前端通过浏览器 `new Date()` 自动转换为本地时区显示。

后端订阅 `iot/sensor/#`，根据 `metric_type` 分流到对应处理通道。

---

## 配置加载机制（`common.py`）

所有脚本均通过 `common.py` 中的 `create_client()` 函数获取 MQTT 连接参数。

**优先级**（从高到低）：
1. 系统环境变量（Docker Compose 注入时生效）
2. 项目根目录 `.env` 文件
3. 默认值（`localhost:1883`）

| 配置项 | 含义 | 默认值 |
|---|---|---|
| `MQTT_HOST` | Broker 地址 | `localhost` |
| `MOSQUITTO_PORT` | Broker 端口 | `1883` |

> **注意**：在 Docker 容器内运行时，`MQTT_HOST` 必须设为 `mosquitto-server`（容器网络 DNS 名）。

---

## 运行方式

### 一键启动（推荐）
```bash
cd /home/xingji/iot_demo
./venv/bin/python start_demo.py
```
自动启动后端 + 全部 5 个模拟脚本，`Ctrl+C` 一次停止所有服务。日志输出到 `logs/` 目录。

### 本地运行（开发调试）

```bash
# 激活虚拟环境并安装依赖
source ../venv/bin/activate
pip install -r requirements.txt

# 单个脚本运行
python mock_machine_temp_01.py

# 或同时运行全部（后台方式）
bash start.sh
```

### Docker 容器运行

```bash
# 在项目根目录执行
docker compose build edge-mock
docker compose up -d edge-mock
```

容器内 `start.sh` 会自动并行启动全部 5 个脚本。

---

## 扩展指南

如需新增一个传感器脚本，请按以下步骤操作：

1. **新建脚本** `mock_xxx.py`，参考现有脚本结构
2. **导入公共模块**：
   ```python
   import sys, os
   sys.path.insert(0, os.path.dirname(__file__))
   from common import create_client, build_payload
   ```
3. **在 `start.sh` 末尾追加启动命令**：
   ```bash
   python mock_xxx.py &
   ```
4. **在 `deploy/02_seed_assets.sql` 中插入对应资产要素（如需要新设备/产线）**
5. **在 `deploy/03_seed_sensors.sql` 中插入对应传感器资产记录**
6. **在 `AGENTS.md` 的资产树和传感器目录表中补充新要素和传感器信息**
