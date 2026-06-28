#!/usr/bin/env python3
"""
Connect to InfluxDB 2.x by reading .env in the project root,
then print buckets, measurements, tag/field keys, sample rows,
and a row-count summary per measurement.

Usage:
    python3 influxdb_inspect.py
"""

import os
from datetime import timezone, timedelta

from influxdb_client import InfluxDBClient

# 北京时区
BEIJING_TZ = timezone(timedelta(hours=8))


def parse_env(env_path: str) -> dict:
    """Parse key=value pairs from .env, ignoring comments and blanks."""
    config = {}
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, value = line.split("=", 1)
                # Strip inline comments
                value = value.split("#", 1)[0].strip()
                config[key.strip()] = value
    return config


def run_flux(client: InfluxDBClient, flux: str) -> list:
    """Execute a Flux query and return flattened records as list[dict]."""
    query_api = client.query_api()
    tables = query_api.query(flux)
    records = []
    for table in tables:
        for record in table.records:
            values = dict(record.values)
            # 只提取常用字段，其余放入 values 中
            rec = {
                "time": values.pop("_time", None),
                "measurement": values.pop("_measurement", None),
                "field": values.pop("_field", None),
                "value": values.pop("_value", None),
                **values,
            }
            records.append(rec)
    return records


def main():
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    cfg = parse_env(env_path)

    host = cfg.get("INFLUXDB_HOST", "localhost")
    port = cfg.get("INFLUXDB_PORT", "8086")
    token = cfg.get("INFLUXDB_TOKEN", "")
    org = cfg.get("INFLUXDB_ORG", "my_iot_org")
    bucket = cfg.get("INFLUXDB_BUCKET", "iot_sensor_bucket")
    url = f"http://{host}:{port}"

    print(f"Connecting to InfluxDB: {url}  (org={org}, bucket={bucket})\n")

    client = InfluxDBClient(url=url, token=token, org=org)

    try:
        # ── 1. List all buckets ──────────────────────────────────────────
        print("=" * 60)
        print("1. Buckets")
        print("=" * 60)
        buckets = client.buckets_api().find_buckets()
        bucket_names = [b.name for b in buckets.buckets]
        for b in buckets.buckets:
            print(f"  - {b.name:<30} (retention: {b.retention_rules or 'infinite'})")
        print()

        if bucket not in bucket_names:
            print(f"ERROR: Configured bucket '{bucket}' not found!")
            return

        # ── 2. List measurements in the target bucket ────────────────────
        print("=" * 60)
        print(f"2. Measurements in '{bucket}'")
        print("=" * 60)
        flux_meas = f'''
            import "influxdata/influxdb/schema"
            schema.measurements(bucket: "{bucket}")
        '''
        measurements = [r["value"] for r in run_flux(client, flux_meas)]
        for m in measurements:
            print(f"  - {m}")
        print()

        # ── 3. For each measurement: tag keys, field keys, sample data ───
        for meas in measurements:
            print("=" * 60)
            print(f"Measurement: {meas}")
            print("=" * 60)

            # Tag keys (filter out InfluxDB reserved pseudo-tags)
            flux_tags = f'''
                import "influxdata/influxdb/schema"
                schema.tagKeys(bucket: "{bucket}")
                |> filter(fn: (r) => r._value != "_start"
                                  and r._value != "_stop"
                                  and r._value != "_measurement"
                                  and r._value != "_field")
            '''
            tag_keys = sorted({r["value"] for r in run_flux(client, flux_tags)})
            print(f"Tag keys: {tag_keys if tag_keys else '(none)'}")

            # Field keys
            flux_fields = f'''
                import "influxdata/influxdb/schema"
                schema.fieldKeys(bucket: "{bucket}")
                |> filter(fn: (r) => r._value != "_start" and r._value != "_stop")
            '''
            field_keys = sorted({r["value"] for r in run_flux(client, flux_fields)})
            print(f"Field keys: {field_keys}")

            # Sample rows (latest 5 across all series, wider time range)
            flux_sample = f'''
                from(bucket: "{bucket}")
                |> range(start: -30d)
                |> filter(fn: (r) => r._measurement == "{meas}" and r._field == "value")
                |> group()
                |> sort(columns: ["_time"], desc: true)
                |> limit(n: 5)
            '''
            samples = run_flux(client, flux_sample)
            print(f"\nSample data (latest {len(samples)} rows, last 30d):")
            if samples:
                for s in samples:
                    ts_raw = s.get("time")
                    ts = ts_raw.astimezone(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S CST") if ts_raw else "N/A"
                    tags_str = " ".join(f"{k}={v}" for k, v in s.items()
                                        if k not in ("time", "measurement", "field", "value",
                                                     "result", "table", "_start", "_stop"))
                    print(f"  [{ts}] {s.get('field')}={s.get('value')}  {tags_str}")
            else:
                print("  (no data in last 30d)")
            print()

        # ── 4. Summary: row count per measurement (last 1h) ─────────────
        print("=" * 60)
        print(f"Summary: row counts per measurement (last 30d)")
        print("=" * 60)
        print(f"{'Measurement':<30} {'Rows':>12}")
        print("-" * 44)
        grand_total = 0
        for meas in measurements:
            flux_count = f'''
                from(bucket: "{bucket}")
                |> range(start: -30d)
                |> filter(fn: (r) => r._measurement == "{meas}")
                |> count()
            '''
            count_records = run_flux(client, flux_count)
            # count() returns one record per field; sum them up
            cnt = sum(int(r["value"]) for r in count_records if r.get("value") is not None)
            grand_total += cnt
            print(f"{meas:<30} {cnt:>12,}")
        print("-" * 44)
        print(f"{'TOTAL (30d)':<30} {grand_total:>12,}")
        print()

        # ── 5. Time range of stored data ─────────────────────────────────
        print("=" * 60)
        print("Data time range (last 30 days)")
        print("=" * 60)
        # Query all rows with _time only, then compute min/max in Python
        # (avoids Flux min()/first() quirks with mixed column types)
        flux_times = f'''
            from(bucket: "{bucket}")
                |> range(start: -30d)
                |> keep(columns: ["_time"])
        '''
        time_records = run_flux(client, flux_times)
        times = [r["time"] for r in time_records if r.get("time") is not None]

        if times:
            t_min = min(times).astimezone(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S CST")
            t_max = max(times).astimezone(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S CST")
            print(f"  Earliest: {t_min}")
            print(f"  Latest:   {t_max}")
            print(f"  Total time points queried: {len(times):,}")
        else:
            print("  (no data found in last 30 days)")
        print()

    finally:
        client.close()


if __name__ == "__main__":
    main()
