#!/usr/bin/env python3
"""
edge_mock/mock_machine_temp_01.py
传感器：machine_temp_01 | 指标：temperature | 单位：℃
所属：车间A - 产线1 (line_01) - 机器1 (machine_01)

数据逻辑：
  - 正常范围：32 ~ 48℃，基准温度 38℃
  - 模型：均值回归随机游走 + 偶发热失控尖峰
  - 尖峰概率：3%/秒，尖峰幅度：+14~22℃（飙升至 52~60℃）
  - 尖峰持续：10~25 秒后逐渐冷却回落
  - 发布间隔：1 秒
"""
import sys
import os
import time
import random

sys.path.insert(0, os.path.dirname(__file__))
from common import create_client, build_payload

# ── 传感器元信息 ──────────────────────────────────────────────────────────────
SENSOR_ID   = "machine_temp_01"
METRIC_TYPE = "temperature"
UNIT        = "℃"
TOPIC       = f"iot/sensor/{SENSOR_ID}"
INTERVAL    = 1.0   # 发布间隔（秒）


# ── 温度仿真模型 ───────────────────────────────────────────────────────────────
class MachineTempSim:
    """
    机器温度仿真：
      - 正常态：围绕基准温度做均值回归随机游走
      - 尖峰态：温度骤升后缓慢冷却，模拟摩擦/过载热失控
    """

    def __init__(self, base: float = 38.0, spike_prob: float = 0.03):
        self.temp       = base + random.uniform(-3, 3)  # 初始扰动
        self.base       = base
        self.spike_prob = spike_prob
        self.spiking    = False
        self.spike_ticks = 0

    def tick(self) -> float:
        if self.spiking:
            # 冷却阶段：缓慢下降，偶尔小幅回升（余热效应）
            self.temp += random.gauss(-0.8, 0.5)
            self.spike_ticks -= 1
            if self.spike_ticks <= 0:
                self.spiking = False
        else:
            if random.random() < self.spike_prob:
                # 触发尖峰：瞬间升温 14~22℃
                self.spiking = True
                self.spike_ticks = random.randint(10, 25)
                self.temp += random.uniform(14, 22)
            else:
                # 均值回归随机游走
                drift = (self.base - self.temp) * 0.06
                noise = random.gauss(0, 0.4)
                self.temp += drift + noise

        # 物理上下界保护
        self.temp = max(28.0, min(72.0, self.temp))
        return round(self.temp, 2)


# ── 主逻辑 ────────────────────────────────────────────────────────────────────
def main():
    client = create_client("edge_machine_temp_01")
    client.loop_start()
    sim = MachineTempSim(base=38.0)

    print(f"[{SENSOR_ID}] Started → topic={TOPIC}, interval={INTERVAL}s")
    try:
        while True:
            value   = sim.tick()
            payload = build_payload(SENSOR_ID, METRIC_TYPE, value, UNIT)
            client.publish(TOPIC, payload, qos=1)
            status = "⚠ SPIKE" if value > 50 else "  "
            print(f"  [{SENSOR_ID}] {value:>6.2f} {UNIT}  {status}")
            time.sleep(INTERVAL)
    except KeyboardInterrupt:
        print(f"\n[{SENSOR_ID}] Stopped.")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
