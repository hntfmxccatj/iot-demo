#!/usr/bin/env python3
"""
Connect to Docker MySQL (iot_demo_db) by reading .env in the project root,
then print all tables, their structures, and sample rows.
"""

import os
import pymysql


def parse_env(env_path: str) -> dict[str, str]:
    """Parse key=value pairs from .env, ignoring comments and blanks."""
    config = {}
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, value = line.split("=", 1)
                config[key.strip()] = value.strip()
    return config


def main():
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    cfg = parse_env(env_path)

    conn = pymysql.connect(
        host=cfg.get("DB_HOST", "localhost"),
        port=int(cfg.get("MYSQL_PORT", 3306)),
        user=cfg.get("MYSQL_USER", "root"),
        password=cfg.get("MYSQL_ROOT_PASSWORD", ""),
        database=cfg.get("DB_NAME", "iot_demo_db"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )

    try:
        with conn.cursor() as cur:
            # 1. List all tables
            cur.execute("SHOW TABLES")
            tables = [list(row.values())[0] for row in cur.fetchall()]
            db_name = cfg.get("DB_NAME", "iot_demo_db")
            print(f"Database: {db_name}  |  Tables: {tables}\n")

            for table in tables:
                # 2. Table structure
                print(f"{'='*60}")
                print(f"Table: {table}")
                print(f"{'='*60}")

                cur.execute(f"DESCRIBE `{table}`")
                cols = cur.fetchall()
                print(f"{'Field':<25} {'Type':<25} {'Null':<6} {'Key':<5} {'Default':<12} {'Extra'}")
                print("-" * 90)
                for c in cols:
                    print(
                        f"{c['Field']:<25} {c['Type']:<25} {c['Null']:<6} "
                        f"{c['Key']:<5} {str(c['Default']):<12} {c['Extra']}"
                    )

                # 3. Sample rows (up to 5)
                cur.execute(f"SELECT * FROM `{table}` LIMIT 5")
                rows = cur.fetchall()
                print(f"\nSample data ({len(rows)} rows):")
                if rows:
                    for row in rows:
                        print(f"  {row}")
                else:
                    print("  (empty)")
                print()

            # 4. Summary: row count per table
            print(f"{'='*60}")
            print(f"Database Summary: {db_name}")
            print(f"{'='*60}")
            print(f"{'Table':<25} {'Rows':>12}")
            print("-" * 40)
            total_rows = 0
            for table in tables:
                cur.execute(f"SELECT COUNT(*) AS cnt FROM `{table}`")
                row = cur.fetchone()
                cnt = row["cnt"] if row else 0
                total_rows += cnt
                print(f"{table:<25} {cnt:>12,}")
            print("-" * 40)
            print(f"{'TOTAL':<25} {total_rows:>12,}")
            print()

    finally:
        conn.close()


if __name__ == "__main__":
    main()
