#!/usr/bin/env python3
"""
edge_mock/mock_prod_counter_01.py
传感器：prod_cnt_01 | 指标：prod_count | 单位：pcs
所属：车间A - 产线1 (line_01) - 计数器1 (counter_01)

数据逻辑（触发式）：
  - 每件产品产出时触发一次发布（事件驱动，非固定频率）
  - 产线1（高速线）：名义产速 90 件/分钟 = 1.5 件/秒
  - 节拍变异：高斯分布，标准差 25%，模拟生产节拍波动
  - 停线模型：2% 概率触发停线，停线持续 5~20 秒后自动恢复
  - 换班重置：每 3600 秒计数器清零（模拟换班交接）
  - 发布内容：累计计数（当前班次）
"""
import sys
import os
import time
import random

sys.path.insert(0, os.path.dirname(__file__))
from common import create_client, build_payload

# ── 传感器元信息 ──────────────────────────────────────────────────────────────
SENSOR_ID    = "prod_cnt_01"
METRIC_TYPE  = "prod_count"
UNIT         = "pcs"
TOPIC        = f"iot/sensor/{SENSOR_ID}"
NOMINAL_IPM  = 90       # 名义产速（件/分钟）
SHIFT_SECS   = 3600     # 换班周期（秒），计数器清零


# ── 生产计数仿真模型 ───────────────────────────────────────────────────────────
class ProdCounterSim:
    """
    触发式生产计数仿真：
      - 每次 next_event() 返回（累计计数, 距下次事件的等待秒数）
      - 停线时返回 None（不发布），等待停线结束
    """

    def __init__(self, nominal_ipm: float = 90.0):
        self.count           = 0
        self.nominal_ipm     = nominal_ipm
        self.paused          = False
        self.pause_remaining = 0.0
        self.shift_elapsed   = 0.0   # 当前班次已运行秒数

    def next_event(self) -> tuple:
        """返回 (count_or_None, sleep_seconds)。"""
        base_interval = 60.0 / self.nominal_ipm   # 约 0.667 秒/件

        if self.paused:
            self.pause_remaining -= base_interval
            if self.pause_remaining <= 0:
                self.paused = False
                print(f"[{SENSOR_ID}] Line resumed. count={self.count}")
            return None, base_interval

        # 2% 概率触发停线
        if random.random() < 0.02:
            stop_secs = random.uniform(5, 20)
            self.paused = True
            self.pause_remaining = stop_secs
            print(f"[{SENSOR_ID}] ⛔ Line stopped for ~{stop_secs:.1f}s ...")
            return None, base_interval

        # 产出一件：间隔 = 高斯分布，σ=25%
        interval = max(0.1, random.gauss(base_interval, base_interval * 0.25))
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
    client = create_client("edge_prod_cnt_01")
    client.loop_start()
    sim = ProdCounterSim(nominal_ipm=NOMINAL_IPM)

    print(f"[{SENSOR_ID}] Started (event-driven) → topic={TOPIC}, nominal={NOMINAL_IPM} pcs/min")
    try:
        while True:
            count, sleep = sim.next_event()
            if count is not None:
                payload = build_payload(SENSOR_ID, METRIC_TYPE, float(count), UNIT)
                client.publish(TOPIC, payload, qos=1)
                print(f"  [{SENSOR_ID}] count={count:>5} pcs")
            time.sleep(sleep)
    except KeyboardInterrupt:
        print(f"\n[{SENSOR_ID}] Stopped.")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
