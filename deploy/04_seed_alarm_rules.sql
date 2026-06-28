-- ============================================================
-- IoT Demo: Alarm Rules Seed Data
-- Target: iot_demo_db.alarm_rules
-- Note:  Thresholds are calibrated against edge_mock simulation
--        models so that alarms trigger realistically during
--        spike / drift / disturbance events.
--        Production counters (prod_cnt_*) are cumulative values
--        and do not suit simple threshold rules; they will be
--        handled by rate-based logic in the backend instead.
-- ============================================================

USE iot_demo_db;

INSERT INTO alarm_rules (sensor_id, operator, threshold_value, message_template)
VALUES
  -- ── Machine 01 Temperature (normal 32-48C, spikes to 52-60C) ──
  ('machine_temp_01', '>', 50.0,
   'CRITICAL: {sensor_name} at {element_name} reports {value}C - overheat detected'),

  -- ── Machine 02 Temperature (normal 36-52C, spikes to 58-67C, prone to overheat) ──
  ('machine_temp_02', '>', 55.0,
   'CRITICAL: {sensor_name} at {element_name} reports {value}C - overheat detected'),

  -- ── Workshop A Environment Temperature (normal 19-25C) ──
  ('env_temp_01', '>', 30.0,
   'WARNING: {sensor_name} at {element_name} reports {value}C - environment too hot'),
  ('env_temp_01', '<', 16.0,
   'WARNING: {sensor_name} at {element_name} reports {value}C - environment too cold'),

  -- ── Workshop A Environment Humidity (normal 47-63%) ──
  ('env_humid_01', '>', 70.0,
   'WARNING: {sensor_name} at {element_name} reports {value}% - humidity too high'),
  ('env_humid_01', '<', 35.0,
   'WARNING: {sensor_name} at {element_name} reports {value}% - humidity too low')
ON DUPLICATE KEY UPDATE
  operator         = VALUES(operator),
  threshold_value  = VALUES(threshold_value),
  message_template = VALUES(message_template);
