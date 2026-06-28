#!/usr/bin/env python3
"""
edge_mock/mock_machine_temp_02.py
传感器：machine_temp_02 | 指标：temperature | 单位：C
所属要素：machine_02（机器2，2号产线，车间A）

数据逻辑：
  - 正常范围：36 ~ 48C，基准温度 42C
  - 模型：围绕基准温度做小幅随机波动，偶尔超温尖峰
  - 尖峰概率：1%/秒，尖峰幅度：+6~10C（短暂上升至 48~52C）
  - 尖峰持续：4~8 秒后逐渐回落
  - 发布间隔：1 秒
"""
import sys
import os
import time
import random

sys.path.insert(0, os.path.dirname(__file__))
from common import create_client, build_payload

SENSOR_ID   = "machine_temp_02"
METRIC_TYPE = "temperature"
UNIT        = "C"
TOPIC       = f"iot/sensor/{SENSOR_ID}"
INTERVAL    = 1.0


class MachineTempSim:
    """机器2温度仿真：小幅波动 + 偶尔超温。"""

    def __init__(self, base: float = 42.0, spike_prob: float = 0.01):
        self.temp = base + random.uniform(-1.5, 1.5)
        self.base = base
        self.spike_prob = spike_prob
        self.spiking = False
        self.spike_ticks = 0

    def tick(self) -> float:
        if self.spiking:
            self.temp += (self.base - self.temp) * 0.15 + random.gauss(0, 0.3)
            self.spike_ticks -= 1
            if self.spike_ticks <= 0:
                self.spiking = False
        else:
            if random.random() < self.spike_prob:
                self.spiking = True
                self.spike_ticks = random.randint(4, 8)
                self.temp += random.uniform(6, 10)
            else:
                drift = (self.base - self.temp) * 0.05
                noise = random.gauss(0, 0.3)
                self.temp += drift + noise

        self.temp = max(34.0, min(58.0, self.temp))
        return round(self.temp, 2)


def main():
    client = create_client("edge_machine_temp_02")
    client.loop_start()
    sim = MachineTempSim(base=42.0)

    print(f"[{SENSOR_ID}] Started → topic={TOPIC}, interval={INTERVAL}s")
    try:
        while True:
            value = sim.tick()
            payload = build_payload(SENSOR_ID, METRIC_TYPE, value, UNIT)
            client.publish(TOPIC, payload, qos=1)
            status = "⚠ HIGH" if value > 55 else "  "
            print(f"  [{SENSOR_ID}] {value:>6.2f} {UNIT}  {status}")
            time.sleep(INTERVAL)
    except KeyboardInterrupt:
        print(f"\n[{SENSOR_ID}] Stopped.")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
