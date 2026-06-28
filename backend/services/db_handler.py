"""
backend/services/db_handler.py
Dual-database persistence:
  - InfluxDB: every sensor reading → time-series (for charts)
  - MySQL: alarm rule checks → alarm_logs (when threshold exceeded)
"""
import time
import threading
import pymysql
from datetime import datetime, timezone
from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS

from backend.config import (
    MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DB,
    INFLUXDB_URL, INFLUXDB_TOKEN, INFLUXDB_ORG, INFLUXDB_BUCKET,
)


class DBHandler:
    """Manages InfluxDB writes and MySQL alarm checks."""

    def __init__(self):
        # ── InfluxDB ──────────────────────────────────────────────────────
        self._influx = InfluxDBClient(url=INFLUXDB_URL, token=INFLUXDB_TOKEN, org=INFLUXDB_ORG)
        self._write_api = self._influx.write_api(write_options=SYNCHRONOUS)
        self._query_api = self._influx.query_api()

        # ── MySQL ─────────────────────────────────────────────────────────
        self._mysql_lock = threading.Lock()

        # ── Cache alarm rules (loaded once, refreshed on demand) ──────────
        self._alarm_rules: list[dict] = []
        self._sensor_meta: dict[str, dict] = {}  # sensor_id → {sensor_name, element_name}
        self._load_alarm_rules()
        self._load_sensor_meta()

    # -----------------------------------------------------------------------
    # Initialization
    # -----------------------------------------------------------------------

    def _get_mysql_conn(self):
        return pymysql.connect(
            host=MYSQL_HOST, port=MYSQL_PORT,
            user=MYSQL_USER, password=MYSQL_PASSWORD,
            database=MYSQL_DB, charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
        )

    def _load_alarm_rules(self):
        """Load all alarm rules from MySQL into memory for fast evaluation."""
        try:
            with self._get_mysql_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT id, sensor_id, operator, threshold_value, message_template FROM alarm_rules")
                    self._alarm_rules = cur.fetchall()
            print(f"[db_handler] Loaded {len(self._alarm_rules)} alarm rules from MySQL")
        except Exception as e:
            print(f"[db_handler] WARNING: Failed to load alarm rules: {e}")

    def _load_sensor_meta(self):
        """Load sensor + asset names for message template rendering."""
        try:
            with self._get_mysql_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        SELECT s.sensor_id, s.sensor_name, a.element_name
                        FROM sensors s
                        LEFT JOIN assets a ON s.element_id = a.element_id
                    """)
                    for row in cur.fetchall():
                        self._sensor_meta[row["sensor_id"]] = row
            print(f"[db_handler] Loaded metadata for {len(self._sensor_meta)} sensors")
        except Exception as e:
            print(f"[db_handler] WARNING: Failed to load sensor metadata: {e}")

    # -----------------------------------------------------------------------
    # InfluxDB: Write every reading
    # -----------------------------------------------------------------------

    def write_reading(self, sensor_id: str, metric_type: str, value: float, unit: str, ts: float):
        """Write a single sensor reading to InfluxDB.
        ts is a UTC Unix timestamp from edge_mock; stored directly as UTC.
        """
        point = (
            Point("sensor_readings")
            .tag("sensor_id", sensor_id)
            .tag("metric_type", metric_type)
            .field("value", value)
            .field("unit", unit)
            .time(datetime.fromtimestamp(ts, tz=timezone.utc), WritePrecision.NS)
        )
        try:
            self._write_api.write(bucket=INFLUXDB_BUCKET, org=INFLUXDB_ORG, record=point)
        except Exception as e:
            print(f"[db_handler] InfluxDB write error: {e}")

    # -----------------------------------------------------------------------
    # MySQL: Alarm rule evaluation
    # -----------------------------------------------------------------------

    def check_alarms(self, sensor_id: str, value: float):
        """Evaluate all alarm rules for the given sensor. Insert alarm_log if triggered."""
        matching_rules = [r for r in self._alarm_rules if r["sensor_id"] == sensor_id]
        if not matching_rules:
            return

        for rule in matching_rules:
            triggered = self._evaluate(rule["operator"], value, rule["threshold_value"])
            if triggered:
                msg = self._render_message(rule["message_template"], sensor_id, value)
                self._insert_alarm_log(sensor_id, value, msg)

    @staticmethod
    def _evaluate(operator: str, value: float, threshold: float) -> bool:
        ops = {
            ">": lambda a, b: a > b,
            "<": lambda a, b: a < b,
            ">=": lambda a, b: a >= b,
            "<=": lambda a, b: a <= b,
            "=": lambda a, b: abs(a - b) < 1e-6,
        }
        fn = ops.get(operator)
        return fn(value, threshold) if fn else False

    def _render_message(self, template: str, sensor_id: str, value: float) -> str:
        meta = self._sensor_meta.get(sensor_id, {})
        return template.format(
            sensor_name=meta.get("sensor_name", sensor_id),
            element_name=meta.get("element_name", "Unknown"),
            value=value,
        )

    def _insert_alarm_log(self, sensor_id: str, value: float, message: str):
        """Insert a new alarm event into MySQL alarm_logs."""
        with self._mysql_lock:
            try:
                with self._get_mysql_conn() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "INSERT INTO alarm_logs (sensor_id, alarm_value, message) VALUES (%s, %s, %s)",
                            (sensor_id, value, message),
                        )
                    conn.commit()
                print(f"[db_handler] ALARM: {sensor_id} = {value} → {message}")
            except Exception as e:
                print(f"[db_handler] MySQL alarm insert error: {e}")

    # -----------------------------------------------------------------------
    # Query APIs (for FastAPI endpoints)
    # -----------------------------------------------------------------------

    def query_history(self, sensor_id: str, metric_type: str, duration: str = "1h") -> list[dict]:
        """Query InfluxDB for historical readings. duration e.g. '1h', '30m', '24h'.
        Returns UTC timestamps; frontend converts to local timezone via Date().
        """
        flux = f'''
            from(bucket: "{INFLUXDB_BUCKET}")
            |> range(start: -{duration})
            |> filter(fn: (r) => r["sensor_id"] == "{sensor_id}" and r["metric_type"] == "{metric_type}")
            |> filter(fn: (r) => r["_field"] == "value")
            |> sort(columns: ["_time"])
        '''
        try:
            result = self._query_api.query(flux)
            records = []
            for table in result:
                for record in table.records:
                    records.append({
                        "ts": record.get_time().timestamp(),
                        "value": record.get_value(),
                    })
            return records
        except Exception as e:
            print(f"[db_handler] InfluxDB query error: {e}")
            return []

    def get_sensors_with_assets(self) -> list[dict]:
        """Get all sensors joined with their asset element info."""
        try:
            with self._get_mysql_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        SELECT s.sensor_id, s.sensor_name, s.metric_type, s.unit, s.status,
                               s.element_id, a.element_name, a.element_type
                        FROM sensors s
                        LEFT JOIN assets a ON s.element_id = a.element_id
                        ORDER BY s.sensor_id
                    """)
                    return cur.fetchall()
        except Exception as e:
            print(f"[db_handler] MySQL query error: {e}")
            return []

    def get_alarm_logs(self, limit: int = 50) -> list[dict]:
        """Get recent alarm logs from MySQL."""
        try:
            with self._get_mysql_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        SELECT id, sensor_id, alarm_value, message, is_resolved, created_at
                        FROM alarm_logs
                        ORDER BY created_at DESC
                        LIMIT %s
                    """, (limit,))
                    rows = cur.fetchall()
                    # Convert datetime to ISO string for JSON serialization
                    for row in rows:
                        if row.get("created_at"):
                            row["created_at"] = row["created_at"].isoformat()
                    return rows
        except Exception as e:
            print(f"[db_handler] MySQL alarm_logs query error: {e}")
            return []

    def get_asset_tree(self) -> list[dict]:
        """Get the full asset topology tree (flat list)."""
        try:
            with self._get_mysql_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        SELECT element_id, element_name, element_type, parent_element_id
                        FROM assets ORDER BY element_id
                    """)
                    return cur.fetchall()
        except Exception as e:
            print(f"[db_handler] MySQL assets query error: {e}")
            return []

    def get_asset_tree_nested(self) -> list[dict]:
        """Get asset tree as nested structure for frontend direct rendering."""
        flat = self.get_asset_tree()
        lookup = {node["element_id"]: {
            "element_id": node["element_id"],
            "element_name": node["element_name"],
            "element_type": node["element_type"],
            "children": []
        } for node in flat}

        roots = []
        for node in flat:
            item = lookup[node["element_id"]]
            parent_id = node["parent_element_id"]
            if parent_id and parent_id in lookup:
                lookup[parent_id]["children"].append(item)
            else:
                roots.append(item)
        return roots

    def get_sensors_latest(self) -> list[dict]:
        """Get all sensors with their latest reading value (from InfluxDB or cache).
        Returns combined sensor metadata + latest value for frontend one-shot init.
        """
        sensors = self.get_sensors_with_assets()
        # Query InfluxDB for latest reading of each sensor
        latest_map = {}
        for s in sensors:
            sid = s["sensor_id"]
            try:
                flux = f'''
                    from(bucket: "{INFLUXDB_BUCKET}")
                    |> range(start: -1h)
                    |> filter(fn: (r) => r["sensor_id"] == "{sid}")
                    |> filter(fn: (r) => r["_field"] == "value")
                    |> last()
                '''
                result = self._query_api.query(flux)
                for table in result:
                    for record in table.records:
                        latest_map[sid] = {
                            "value": record.get_value(),
                            "ts": record.get_time().timestamp(),
                        }
            except Exception:
                pass
        # Merge
        for s in sensors:
            sid = s["sensor_id"]
            s["latest"] = latest_map.get(sid, None)
        return sensors

    def get_alarm_stats(self, hours: int = 24) -> list[dict]:
        """Get alarm count grouped by sensor_id for the past N hours."""
        try:
            with self._get_mysql_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        SELECT sensor_id, COUNT(*) as count
                        FROM alarm_logs
                        WHERE created_at >= DATE_SUB(NOW(), INTERVAL %s HOUR)
                        GROUP BY sensor_id
                        ORDER BY count DESC
                    """, (hours,))
                    return cur.fetchall()
        except Exception as e:
            print(f"[db_handler] MySQL alarm_stats query error: {e}")
            return []

    def resolve_alarm(self, alarm_id: int) -> bool:
        """Mark an alarm log as resolved (is_resolved=1)."""
        try:
            with self._get_mysql_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE alarm_logs SET is_resolved = 1 WHERE id = %s",
                        (alarm_id,)
                    )
                    conn.commit()
                    return cur.rowcount > 0
        except Exception as e:
            print(f"[db_handler] MySQL resolve_alarm error: {e}")
            return False

    def close(self):
        """Cleanup connections."""
        try:
            self._influx.close()
        except Exception:
            pass
