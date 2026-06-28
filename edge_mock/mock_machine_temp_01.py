#!/usr/bin/env python3
"""
edge_mock/mock_machine_temp_01.py
传感器：machine_temp_01 | 指标：temperature | 单位：℃
所属要素：machine_01（机器1，1号产线，车间A）

数据逻辑：
  - 正常范围：32 ~ 48℃，基准温度 38℃
  - 模型：围绕基准温度做小幅随机波动，偶尔出现超温尖峰
  - 尖峰概率：0.5%/秒，尖峰幅度：+8~12℃（短暂上升至 46~50℃）
  - 尖峰持续：5~10 秒后逐渐回落
  - 发布间隔：1 秒
"""
import sys
import os
import time
import random

sys.path.insert(0, os.path.dirname(__file__))
from common import create_client, build_payload

SENSOR_ID   = "machine_temp_01"
METRIC_TYPE = "temperature"
UNIT        = "C"
TOPIC       = f"iot/sensor/{SENSOR_ID}"
INTERVAL    = 1.0


class MachineTempSim:
    """机器温度仿真：小幅波动 + 偶尔超温。"""

    def __init__(self, base: float = 38.0, spike_prob: float = 0.005):
        self.temp = base + random.uniform(-2, 2)
        self.base = base
        self.spike_prob = spike_prob
        self.spiking = False
        self.spike_ticks = 0

    def tick(self) -> float:
        if self.spiking:
            # 缓慢回落到基准
            self.temp += (self.base - self.temp) * 0.15 + random.gauss(0, 0.3)
            self.spike_ticks -= 1
            if self.spike_ticks <= 0:
                self.spiking = False
        else:
            if random.random() < self.spike_prob:
                self.spiking = True
                self.spike_ticks = random.randint(5, 10)
                self.temp += random.uniform(8, 12)
            else:
                # 正常小幅波动
                drift = (self.base - self.temp) * 0.05
                noise = random.gauss(0, 0.3)
                self.temp += drift + noise

        self.temp = max(30.0, min(60.0, self.temp))
        return round(self.temp, 2)


def main():
    client = create_client("edge_machine_temp_01")
    client.loop_start()
    sim = MachineTempSim(base=38.0)

    print(f"[{SENSOR_ID}] Started → topic={TOPIC}, interval={INTERVAL}s")
    try:
        while True:
            value = sim.tick()
            payload = build_payload(SENSOR_ID, METRIC_TYPE, value, UNIT)
            client.publish(TOPIC, payload, qos=1)
            status = "⚠ HIGH" if value > 50 else "  "
            print(f"  [{SENSOR_ID}] {value:>6.2f} {UNIT}  {status}")
            time.sleep(INTERVAL)
    except KeyboardInterrupt:
        print(f"\n[{SENSOR_ID}] Stopped.")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
