-- ============================================================
-- IoT Demo: 传感器资产数据初始化
-- 目标：iot_demo_db.sensors
-- 说明：与 edge_mock/ 中各脚本的 sensor_id 严格对应
--       每个传感器通过 element_id 关联 assets 表中的资产要素
-- ============================================================

USE iot_demo_db;

INSERT INTO sensors (sensor_id, sensor_name, metric_type, unit, status, element_id)
VALUES
  ('machine_temp_01', 'Machine 01 Temp Sensor',      'temperature',     'C',   'online', 'machine_01'),   -- 机器1温度传感器
  ('machine_temp_02', 'Machine 02 Temp Sensor',      'temperature',     'C',   'online', 'machine_02'),   -- 机器2温度传感器
  ('env_temp_01',     'Workshop A Env Temp Sensor',  'env_temperature', 'C',   'online', 'zone_env_A'),   -- 车间A环境温度传感器
  ('env_humid_01',    'Workshop A Env Humid Sensor', 'humidity',        '%',   'online', 'zone_env_A'),   -- 车间A环境湿度传感器
  ('prod_cnt_01',     'Line 01 Prod Counter',        'prod_count',      'pcs', 'online', 'line_01'),      -- 产线1生产计数器
  ('prod_cnt_02',     'Line 02 Prod Counter',        'prod_count',      'pcs', 'online', 'line_02')       -- 产线2生产计数器
ON DUPLICATE KEY UPDATE
  sensor_name = VALUES(sensor_name),
  metric_type = VALUES(metric_type),
  unit        = VALUES(unit),
  status      = VALUES(status),
  element_id  = VALUES(element_id);
