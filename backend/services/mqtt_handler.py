"""
backend/services/mqtt_handler.py
MQTT subscriber: receives sensor data from edge_mock and routes to:
  1. InfluxDB (every reading → time-series)
  2. MySQL alarm_logs (when threshold exceeded)
  3. WebSocket broadcaster (real-time push to frontend)
"""
import json
import asyncio
import threading
import time
import paho.mqtt.client as mqtt

from backend.config import MQTT_HOST, MQTT_PORT


class MQTTHandler:
    """Subscribes to iot/sensor/# and dispatches messages."""

    TOPIC = "iot/sensor/#"

    def __init__(self, db_handler, broadcast_func=None):
        """
        Args:
            db_handler: DBHandler instance for InfluxDB + MySQL writes.
            broadcast_func: async callable(data: dict) for WebSocket push.
                            Called from a background thread, must be thread-safe.
        """
        self.db = db_handler
        self._broadcast = broadcast_func
        self._loop: asyncio.AbstractEventLoop | None = None
        self._client: mqtt.Client | None = None
        self._stats = {"received": 0, "errors": 0, "alarms": 0}

    # -----------------------------------------------------------------------
    # Lifecycle
    # -----------------------------------------------------------------------

    def start(self, loop: asyncio.AbstractEventLoop):
        """Start the MQTT subscriber in a background thread."""
        self._loop = loop
        self._client = mqtt.Client(client_id="backend_subscriber", clean_session=True)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

        print(f"[mqtt] Connecting to {MQTT_HOST}:{MQTT_PORT} ...")
        self._client.connect(MQTT_HOST, MQTT_PORT, keepalive=60)
        self._client.loop_start()

    def stop(self):
        """Gracefully disconnect."""
        if self._client:
            self._client.loop_stop()
            self._client.disconnect()
            print("[mqtt] Disconnected")

    @property
    def stats(self) -> dict:
        return {**self._stats}

    # -----------------------------------------------------------------------
    # Callbacks
    # -----------------------------------------------------------------------

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            print(f"[mqtt] Connected to broker (rc=0)")
            client.subscribe(self.TOPIC, qos=1)
            print(f"[mqtt] Subscribed to {self.TOPIC}")
        else:
            print(f"[mqtt] Connection FAILED (rc={rc})")

    def _on_disconnect(self, client, userdata, rc):
        if rc != 0:
            print(f"[mqtt] Unexpected disconnect (rc={rc}), will auto-reconnect ...")

    def _on_message(self, client, userdata, msg: mqtt.MQTTMessage):
        """Parse incoming sensor payload and route to handlers."""
        try:
            data = json.loads(msg.payload.decode("utf-8"))
            sensor_id = data["sensor_id"]
            metric_type = data["metric_type"]
            value = float(data["value"])
            unit = data["unit"]
            ts = float(data["ts"])

            self._stats["received"] += 1

            # 1. Write to InfluxDB (every reading)
            self.db.write_reading(sensor_id, metric_type, value, unit, ts)

            # 2. Check alarm rules (condition-triggered)
            self.db.check_alarms(sensor_id, value)

            # 3. Broadcast to WebSocket (real-time push)
            if self._broadcast and self._loop and self._loop.is_running():
                asyncio.run_coroutine_threadsafe(
                    self._broadcast(data), self._loop
                )

        except (json.JSONDecodeError, KeyError, TypeError) as e:
            self._stats["errors"] += 1
            print(f"[mqtt] Parse error on {msg.topic}: {e}")
        except Exception as e:
            self._stats["errors"] += 1
            print(f"[mqtt] Handler error on {msg.topic}: {e}")
