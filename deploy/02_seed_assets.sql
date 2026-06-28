-- ============================================================
-- IoT Demo: 工业资产拓扑树初始化
-- 目标：iot_demo_db.assets
-- 说明：构建 车间 → 区域/产线 → 设备 的树状层级
-- ============================================================

USE iot_demo_db;

INSERT INTO assets (element_id, element_name, element_type, parent_element_id)
VALUES
  ('ws_A',        'Workshop A',             'WORKSHOP', NULL),        -- 车间A
  ('zone_env_A',  'Workshop A - Env Zone',  'ZONE',     'ws_A'),     -- 车间A-环境区域
  ('line_01',     'Line 01',                'LINE',     'ws_A'),     -- 1号产线
  ('line_02',     'Line 02',                'LINE',     'ws_A'),     -- 2号产线
  ('machine_01',  'Machine 01',             'DEVICE',   'line_01'),  -- 机器1
  ('machine_02',  'Machine 02',             'DEVICE',   'line_02')   -- 机器2
ON DUPLICATE KEY UPDATE
  element_name      = VALUES(element_name),
  element_type      = VALUES(element_type),
  parent_element_id = VALUES(parent_element_id);
