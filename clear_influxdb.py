#!/usr/bin/env python3
"""
清空 InfluxDB 中当前配置的 bucket 数据。

用法:
    python3 clear_influxdb.py

说明:
  - 读取项目根目录 .env 中的 InfluxDB 配置。
  - 默认删除 bucket 内 1970-01-01 到 100 年后的全部数据（安全兜底）。
  - 不会删除 bucket 本身，也不会影响 MySQL 数据。
  - 如需确认，请在执行后运行 `python3 influxdb_inspect.py` 查看。
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from influxdb_client.client.influxdb_client import InfluxDBClient

PROJECT_ROOT = Path(__file__).resolve().parent


def parse_env() -> dict[str, str]:
    """从 .env 解析配置。"""
    cfg = {}
    env_path = PROJECT_ROOT / ".env"
    if not env_path.exists():
        print("错误：未找到 .env 文件，请确认位于项目根目录执行。")
        sys.exit(1)
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                v = v.split("#", 1)[0].strip()
                cfg[k.strip()] = v
    return cfg


def main():
    cfg = parse_env()

    host = cfg.get("INFLUXDB_HOST", "localhost")
    port = cfg.get("INFLUXDB_PORT", "8086")
    token = cfg.get("INFLUXDB_TOKEN", "")
    org = cfg.get("INFLUXDB_ORG", "my_iot_org")
    bucket = cfg.get("INFLUXDB_BUCKET", "iot_sensor_bucket")
    url = f"http://{host}:{port}"

    if not token:
        print("错误：INFLUXDB_TOKEN 未配置。")
        sys.exit(1)

    print(f"正在连接 InfluxDB: {url}")
    print(f"目标 bucket: {bucket}  (org: {org})")
    print("-" * 60)

    client = InfluxDBClient(url=url, token=token, org=org)
    try:
        # 先确认 bucket 存在
        buckets_api = client.buckets_api()
        buckets = [b.name for b in buckets_api.find_buckets().buckets]
        if bucket not in buckets:
            print(f"错误：bucket '{bucket}' 不存在，无需清理。")
            sys.exit(1)

        # 删除时间范围：1970-01-01 到当前时间 + 100 年
        start = datetime(1970, 1, 1, tzinfo=timezone.utc)
        stop = datetime.now(timezone.utc) + timedelta(days=365 * 100)

        delete_api = client.delete_api()
        delete_api.delete(
            start=start,
            stop=stop,
            bucket=bucket,
            predicate="",
            org=org,
        )

        print(f"✅ 已清空 bucket '{bucket}' 中的所有数据。")
        print("提示：可运行 `python3 influxdb_inspect.py` 确认数据已删除。")

    except Exception as e:
        print(f"❌ 清理失败: {e}")
        sys.exit(1)
    finally:
        client.close()


if __name__ == "__main__":
    main()
