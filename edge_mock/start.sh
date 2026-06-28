#!/bin/bash
# edge_mock/start.sh
# 同时启动所有边缘模拟传感器脚本

set -e

cd "$(dirname "$0")"

echo "=== Starting edge_mock sensors ==="

python3 mock_machine_temp_01.py  &
python3 mock_machine_temp_02.py  &
python3 mock_env_th.py           &
python3 mock_prod_counter_01.py  &
python3 mock_prod_counter_02.py  &

echo "All 5 mock scripts launched. Press Ctrl+C to stop all."

wait
