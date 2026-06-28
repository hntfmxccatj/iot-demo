-- ============================================================
-- IoT Demo: 传感器资产数据初始化
-- 目标：iot_demo_db.sensors
-- 说明：与 edge_mock/ 中各脚本的 sensor_id 严格对应
-- ============================================================

USE iot_demo_db;

INSERT INTO sensors (sensor_id, sensor_name, metric_type, unit, status, line_id, device_id, location)
VALUES
  ('machine_temp_01', '机器1温度传感器',   'temperature',    '℃',  'online', 'line_01', 'machine_01', '车间A - 产线1'),
  ('machine_temp_02', '机器2温度传感器',   'temperature',    '℃',  'online', 'line_02', 'machine_02', '车间A - 产线2'),
  ('env_temp_01',     '车间A环境温度传感器', 'env_temperature', '℃',  'online', NULL,    NULL,         '车间A - 环境'),
  ('env_humid_01',    '车间A环境湿度传感器', 'humidity',      '%',  'online', NULL,    NULL,         '车间A - 环境'),
  ('prod_cnt_01',     '产线1生产计数器',   'prod_count',     'pcs', 'online', 'line_01', 'counter_01', '车间A - 产线1'),
  ('prod_cnt_02',     '产线2生产计数器',   'prod_count',     'pcs', 'online', 'line_02', 'counter_02', '车间A - 产线2')
ON DUPLICATE KEY UPDATE
  sensor_name  = VALUES(sensor_name),
  metric_type  = VALUES(metric_type),
  unit         = VALUES(unit),
  status       = VALUES(status),
  line_id      = VALUES(line_id),
  device_id    = VALUES(device_id),
  location     = VALUES(location);
