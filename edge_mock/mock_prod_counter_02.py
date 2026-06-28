#!/usr/bin/env python3
"""
edge_mock/mock_prod_counter_02.py
传感器：prod_cnt_02 | 指标：prod_count | 单位：pcs
所属：车间A - 产线2 (line_02) - 计数器2 (counter_02)

数据逻辑（差异化于产线1）：
  - 产线2（中速线/加工线）：名义产速 55 件/分钟 ≈ 0.92 件/秒
  - 生产节拍变异更大（σ=35%），模拟复杂工序的时间不均匀性
  - 停线概率更高（4%），停线时间更长（10~40 秒），模拟更多人工干预工序
  - 批次生产模型：偶发"连续快产"（模拟补单冲量），10% 概率进入快速模式
  - 快速模式持续 15~30 件后自动回归正常
  - 换班重置：每 3600 秒清零
"""
import sys
import os
import time
import random

sys.path.insert(0, os.path.dirname(__file__))
from common import create_client, build_payload

# ── 传感器元信息 ──────────────────────────────────────────────────────────────
SENSOR_ID   = "prod_cnt_02"
METRIC_TYPE = "prod_count"
UNIT        = "pcs"
TOPIC       = f"iot/sensor/{SENSOR_ID}"
NOMINAL_IPM = 55        # 名义产速（件/分钟）
BURST_IPM   = 85        # 快速模式产速（补单冲量）
SHIFT_SECS  = 3600      # 换班周期


# ── 生产计数仿真模型 ───────────────────────────────────────────────────────────
class ProdCounterSim:
    """
    触发式生产计数仿真（产线2差异化）：
      - 正常模式：中速，高变异
      - 快速模式：冲量补产，持续一段时间后自动退出
      - 停线：更频繁，持续更久
    """

    def __init__(self, nominal_ipm: float = 55.0):
        self.count           = 0
        self.nominal_ipm     = nominal_ipm
        self.paused          = False
        self.pause_remaining = 0.0
        self.burst_mode      = False
        self.burst_remaining = 0
        self.shift_elapsed   = 0.0

    def next_event(self) -> tuple:
        """返回 (count_or_None, sleep_seconds)。"""
        # 当前有效产速
        ipm = BURST_IPM if self.burst_mode else self.nominal_ipm
        base_interval = 60.0 / ipm

        # 停线状态
        if self.paused:
            self.pause_remaining -= base_interval
            if self.pause_remaining <= 0:
                self.paused = False
                print(f"[{SENSOR_ID}] Line resumed. count={self.count}")
            return None, base_interval

        # 4% 概率触发停线
        if random.random() < 0.04:
            stop_secs = random.uniform(10, 40)
            self.paused = True
            self.pause_remaining = stop_secs
            print(f"[{SENSOR_ID}] ⛔ Line stopped for ~{stop_secs:.1f}s ...")
            return None, base_interval

        # 快速模式处理
        if self.burst_mode:
            self.burst_remaining -= 1
            if self.burst_remaining <= 0:
                self.burst_mode = False
                print(f"[{SENSOR_ID}] Burst mode ended.")
        else:
            # 10% 概率进入快速补产模式
            if random.random() < 0.10:
                self.burst_mode = True
                self.burst_remaining = random.randint(15, 30)
                print(f"[{SENSOR_ID}] ⚡ Burst mode! +{self.burst_remaining} pcs at {BURST_IPM} pcs/min")

        # 产出一件，节拍变异σ=35%（比产线1更大）
        interval = max(0.1, random.gauss(base_interval, base_interval * 0.35))
        self.shift_elapsed += interval

        # 换班重置
        if self.shift_elapsed >= SHIFT_SECS:
            self.shift_elapsed = 0.0
            self.count = 0
            print(f"[{SENSOR_ID}] 🔄 Shift reset. count restarted.")

        self.count += 1
        return self.count, interval


# ── 主逻辑 ────────────────────────────────────────────────────────────────────
def main():
    client = create_client("edge_prod_cnt_02")
    client.loop_start()
    sim = ProdCounterSim(nominal_ipm=NOMINAL_IPM)

    print(f"[{SENSOR_ID}] Started (event-driven) → topic={TOPIC}, nominal={NOMINAL_IPM} pcs/min")
    try:
        while True:
            count, sleep = sim.next_event()
            if count is not None:
                payload = build_payload(SENSOR_ID, METRIC_TYPE, float(count), UNIT)
                client.publish(TOPIC, payload, qos=1)
                mode = " BURST" if sim.burst_mode else ""
                print(f"  [{SENSOR_ID}] count={count:>5} pcs{mode}")
            time.sleep(sleep)
    except KeyboardInterrupt:
        print(f"\n[{SENSOR_ID}] Stopped.")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
