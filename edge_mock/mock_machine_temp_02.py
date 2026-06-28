#!/usr/bin/env python3
"""
edge_mock/mock_machine_temp_02.py
传感器：machine_temp_02 | 指标：temperature | 单位：℃
所属：车间A - 产线2 (line_02) - 机器2 (machine_02)

数据逻辑（与机器1的差异化设计）：
  - 正常范围：36 ~ 52℃，基准温度 42℃（该机器负荷更高，运行温度更高）
  - 尖峰概率：4%/秒（老旧设备，故障率略高）
  - 尖峰幅度：+16~25℃（飙升至 58~67℃）
  - 尖峰持续：15~35 秒（散热能力弱，冷却慢）
  - 加入"缓慢漂移"模型：每小时模拟机器热积累效应，温度基准缓慢上升后突然降温（重启/换班）
  - 发布间隔：1 秒
"""
import sys
import os
import time
import random
import math

sys.path.insert(0, os.path.dirname(__file__))
from common import create_client, build_payload

# ── 传感器元信息 ──────────────────────────────────────────────────────────────
SENSOR_ID   = "machine_temp_02"
METRIC_TYPE = "temperature"
UNIT        = "℃"
TOPIC       = f"iot/sensor/{SENSOR_ID}"
INTERVAL    = 1.0


# ── 温度仿真模型 ───────────────────────────────────────────────────────────────
class MachineTempSim:
    """
    机器2温度仿真（差异化特征）：
      - 更高基准温度（42℃）
      - 热积累漂移：运行一段时间后基准缓慢上爬，模拟热积累
      - 更高尖峰概率 & 更慢冷却，模拟老旧设备特征
    """

    DRIFT_PERIOD = 1800   # 热积累周期（秒）：每 30 分钟完成一次缓升-骤降循环

    def __init__(self, base: float = 42.0, spike_prob: float = 0.04):
        self.temp        = base + random.uniform(-2, 2)
        self.base_origin = base
        self.spike_prob  = spike_prob
        self.spiking     = False
        self.spike_ticks = 0
        self.tick_count  = 0   # 总 tick 计数，用于计算漂移

    def _drifted_base(self) -> float:
        """热积累漂移：基准温度随时间缓慢升高 0~4℃，周期性重置（模拟换班停机）。"""
        phase = (self.tick_count % self.DRIFT_PERIOD) / self.DRIFT_PERIOD
        drift = 4.0 * math.sin(phase * math.pi)   # 0 → 4 → 0
        return self.base_origin + drift

    def tick(self) -> float:
        self.tick_count += 1
        base = self._drifted_base()

        if self.spiking:
            # 冷却比机器1更慢（散热差）
            self.temp += random.gauss(-0.5, 0.4)
            self.spike_ticks -= 1
            if self.spike_ticks <= 0:
                self.spiking = False
        else:
            if random.random() < self.spike_prob:
                self.spiking = True
                self.spike_ticks = random.randint(15, 35)
                self.temp += random.uniform(16, 25)
            else:
                drift = (base - self.temp) * 0.05
                noise = random.gauss(0, 0.5)
                self.temp += drift + noise

        self.temp = max(30.0, min(78.0, self.temp))
        return round(self.temp, 2)


# ── 主逻辑 ────────────────────────────────────────────────────────────────────
def main():
    client = create_client("edge_machine_temp_02")
    client.loop_start()
    sim = MachineTempSim(base=42.0)

    print(f"[{SENSOR_ID}] Started → topic={TOPIC}, interval={INTERVAL}s")
    try:
        while True:
            value   = sim.tick()
            payload = build_payload(SENSOR_ID, METRIC_TYPE, value, UNIT)
            client.publish(TOPIC, payload, qos=1)
            status = "⚠ SPIKE" if value > 55 else "  "
            print(f"  [{SENSOR_ID}] {value:>6.2f} {UNIT}  {status}")
            time.sleep(INTERVAL)
    except KeyboardInterrupt:
        print(f"\n[{SENSOR_ID}] Stopped.")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
