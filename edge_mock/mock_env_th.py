#!/usr/bin/env python3
"""
edge_mock/mock_env_th.py
传感器组：车间A 环境温湿度
所属要素：zone_env_A（车间A-环境区域）
  - env_temp_01  | 指标：env_temperature | 单位：℃
  - env_humid_01 | 指标：humidity        | 单位：%

数据逻辑：
  - 温度基准 22℃，正弦漂移 ±3℃（模拟昼夜/生产节律），叠加高斯噪声
  - 湿度基准 55%，正弦漂移 ±8%，与温度呈弱负相关（温度高→湿度略降）
  - 偶发扰动（5%/次）：模拟开关门/人员进出导致短暂温湿度波动
  - 发布间隔：2 秒（两个传感器同步发布，各自独立消息）
"""
import sys
import os
import time
import random
import math

sys.path.insert(0, os.path.dirname(__file__))
from common import create_client, build_payload

# ── 传感器元信息 ──────────────────────────────────────────────────────────────
SENSOR_TEMP  = "env_temp_01"
SENSOR_HUMID = "env_humid_01"
TOPIC_TEMP   = f"iot/sensor/{SENSOR_TEMP}"
TOPIC_HUMID  = f"iot/sensor/{SENSOR_HUMID}"
INTERVAL     = 2.0   # 发布间隔（秒）


# ── 环境仿真模型 ───────────────────────────────────────────────────────────────
class EnvSim:
    """
    车间环境温湿度仿真：
      - 慢周期正弦漂移（模拟室内温度随生产节拍/时间缓变）
      - 弱温湿度负相关
      - 偶发短暂扰动（开门通风/人员聚集）
    """

    DRIFT_PERIOD = 3600   # 漂移周期（秒）：1 小时完成一次完整正弦

    def __init__(self):
        self.tick_count = 0
        # 初始扰动
        self.temp  = 22.0 + random.uniform(-1.5, 1.5)
        self.humid = 55.0 + random.uniform(-4, 4)

    def tick(self):
        self.tick_count += 1
        phase = (self.tick_count % self.DRIFT_PERIOD) / self.DRIFT_PERIOD * 2 * math.pi

        # 基准漂移
        temp_base  = 22.0 + 3.0 * math.sin(phase)
        humid_base = 55.0 - 4.0 * math.sin(phase)   # 弱负相关

        # 均值回归 + 高斯噪声
        self.temp  += (temp_base  - self.temp)  * 0.04 + random.gauss(0, 0.15)
        self.humid += (humid_base - self.humid) * 0.04 + random.gauss(0, 0.4)

        # 偶发扰动（5%，模拟开门/人员进出）
        if random.random() < 0.05:
            self.temp  += random.uniform(-1.5, 1.5)
            self.humid += random.uniform(-5.0, 8.0)   # 开门通常带来湿度上升

        # 物理边界
        self.temp  = max(10.0, min(40.0, self.temp))
        self.humid = max(20.0, min(95.0, self.humid))

        return round(self.temp, 2), round(self.humid, 2)


# ── 主逻辑 ────────────────────────────────────────────────────────────────────
def main():
    client = create_client("edge_env_th_01")
    client.loop_start()
    sim = EnvSim()

    print(f"[env_th] Started → temp={TOPIC_TEMP}, humid={TOPIC_HUMID}, interval={INTERVAL}s")
    try:
        while True:
            temp, humid = sim.tick()

            # 分别发布温度和湿度
            client.publish(TOPIC_TEMP,  build_payload(SENSOR_TEMP,  "env_temperature", temp,  "C"), qos=1)
            client.publish(TOPIC_HUMID, build_payload(SENSOR_HUMID, "humidity",        humid, "%"), qos=1)

            temp_warn  = "⚠" if temp  > 32 or temp  < 15 else " "
            humid_warn = "⚠" if humid > 75 or humid < 35 else " "
            print(f"  [env_temp]  {temp:>6.2f} ℃  {temp_warn}   "
                  f"[env_humid]  {humid:>5.2f} %  {humid_warn}")
            time.sleep(INTERVAL)
    except KeyboardInterrupt:
        print("\n[env_th] Stopped.")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
