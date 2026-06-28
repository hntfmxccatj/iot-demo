"""
backend/config.py
Centralized configuration: reads credentials from .env or system env vars.
Priority: system env vars > .env file > defaults
"""
import os

# ---------------------------------------------------------------------------
# .env parser (shared with edge_mock pattern)
# ---------------------------------------------------------------------------

def _load_env_file(path: str) -> dict:
    """Parse key=value from .env, ignoring comments and blank lines."""
    cfg: dict = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    k, v = line.split("=", 1)
                    v = v.split("#", 1)[0].strip()
                    cfg[k.strip()] = v
    except FileNotFoundError:
        pass
    return cfg


# Load .env from project root (one level up from backend/)
_ENV_PATH = os.path.join(os.path.dirname(__file__), "..", ".env")
_env = _load_env_file(_ENV_PATH)


def _get(key: str, default: str = "") -> str:
    return os.environ.get(key) or _env.get(key, default)


# ---------------------------------------------------------------------------
# MySQL
# ---------------------------------------------------------------------------
MYSQL_HOST = _get("DB_HOST", "localhost")
MYSQL_PORT = int(_get("MYSQL_PORT", "3306"))
MYSQL_USER = _get("MYSQL_USER", "root")
MYSQL_PASSWORD = _get("MYSQL_ROOT_PASSWORD", "")
MYSQL_DB = "iot_demo_db"


# ---------------------------------------------------------------------------
# InfluxDB
# ---------------------------------------------------------------------------
INFLUXDB_URL = f"http://{_get('INFLUXDB_HOST', 'localhost')}:{_get('INFLUXDB_PORT', '8086')}"
INFLUXDB_TOKEN = _get("INFLUXDB_TOKEN", "")
INFLUXDB_ORG = _get("INFLUXDB_ORG", "my_iot_org")
INFLUXDB_BUCKET = _get("INFLUXDB_BUCKET", "iot_sensor_bucket")


# ---------------------------------------------------------------------------
# MQTT
# ---------------------------------------------------------------------------
MQTT_HOST = _get("MQTT_HOST", "localhost")
MQTT_PORT = int(_get("MOSQUITTO_PORT", "1883"))


# ---------------------------------------------------------------------------
# Backend
# ---------------------------------------------------------------------------
BACKEND_HOST = _get("BACKEND_HOST", "0.0.0.0")
BACKEND_PORT = int(_get("BACKEND_PORT", "8000"))
