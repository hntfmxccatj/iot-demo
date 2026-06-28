#!/usr/bin/env python3
"""
edge_mock/common.py
共享工具模块：MQTT 连接管理 + .env 配置加载 + 消息构建
"""
import os
import time
import json
import paho.mqtt.client as mqtt


# ---------------------------------------------------------------------------
# 配置加载
# ---------------------------------------------------------------------------

def _load_env_file(path: str) -> dict:
    """从 .env 文件解析 key=value，忽略注释、空行和行内注释。"""
    cfg: dict = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    k, v = line.split("=", 1)
                    # 去除行内注释（值后面的 # ...）
                    v = v.split("#", 1)[0].strip()
                    cfg[k.strip()] = v
    except FileNotFoundError:
        pass
    return cfg


def get_mqtt_config() -> dict:
    """
    读取 MQTT 连接配置，优先级：
      1. 系统环境变量（Docker compose 注入）
      2. 项目根目录 .env 文件
      3. 默认值（localhost:1883）
    """
    env_path = os.path.join(os.path.dirname(__file__), "..", ".env")
    cfg = _load_env_file(env_path)

    return {
        "host": os.environ.get("MQTT_HOST") or cfg.get("MQTT_HOST", "localhost"),
        "port": int(os.environ.get("MOSQUITTO_PORT") or cfg.get("MOSQUITTO_PORT", 1883)),
    }


# ---------------------------------------------------------------------------
# MQTT 客户端
# ---------------------------------------------------------------------------

def create_client(client_id: str) -> mqtt.Client:
    """创建并连接 MQTT 客户端，返回已连接的实例。"""
    cfg = get_mqtt_config()

    client = mqtt.Client(client_id=client_id, clean_session=True)

    def on_connect(c, userdata, flags, rc):
        status = "OK" if rc == 0 else f"FAILED(rc={rc})"
        print(f"[{client_id}] MQTT connect → {cfg['host']}:{cfg['port']} {status}")

    def on_disconnect(c, userdata, rc):
        if rc != 0:
            print(f"[{client_id}] Unexpected disconnect (rc={rc}), will auto-reconnect ...")

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.connect(cfg["host"], cfg["port"], keepalive=60)
    return client


# ---------------------------------------------------------------------------
# 消息构建
# ---------------------------------------------------------------------------

def build_payload(sensor_id: str, metric_type: str, value: float, unit: str) -> str:
    """
    构建标准 JSON 消息体。
    格式：{"sensor_id", "metric_type", "value", "unit", "ts"}
    ts 使用 UTC 时间戳（秒），前端通过浏览器时区自动转换为本地时间。
    """
    return json.dumps({
        "sensor_id":   sensor_id,
        "metric_type": metric_type,
        "value":       value,
        "unit":        unit,
        "ts":          round(time.time(), 3),
    }, ensure_ascii=False)
