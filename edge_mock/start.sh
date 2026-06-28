#!/bin/bash
# edge_mock/start.sh
# 同时启动所有边缘模拟传感器脚本

set -e

echo "=== Starting edge_mock sensors ==="

python mock_machine_temp_01.py  &
python mock_machine_temp_02.py  &
python mock_env_th.py           &
python mock_prod_counter_01.py  &
python mock_prod_counter_02.py  &

echo "All 5 mock scripts launched. Press Ctrl+C to stop all."

# 等待所有子进程，任一退出则整体退出
wait
