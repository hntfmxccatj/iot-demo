-- ============================================================
-- IoT Demo Database Schema Definition
-- Target: MySQL 8.0+
-- ============================================================

CREATE DATABASE IF NOT EXISTS iot_demo_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE iot_demo_db;

-- ------------------------------------------------------------
-- 1. 工业资产与位置拓扑表 (assets)
--    构建工厂物理空间与工业资产的树状层级拓扑
--    （车间 → 区域/产线 → 设备），空间与设备统一管理
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS assets (
  element_id        VARCHAR(50)  NOT NULL PRIMARY KEY   COMMENT '要素唯一标识，如 ws_A, line_01, machine_01',
  element_name      VARCHAR(100) NOT NULL                COMMENT '要素名称，如 车间A, 1号产线, 机器1',
  element_type      VARCHAR(20)  NOT NULL                COMMENT '要素类型: WORKSHOP / ZONE / LINE / DEVICE',
  parent_element_id VARCHAR(50)  DEFAULT NULL            COMMENT '上级要素ID，顶层车间为 NULL'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------
-- 2. 传感器资产表 (sensors)
--    大屏初始化加载传感器列表及基础状态展示，作为最小监控单元。
--    通过 element_id 关联 assets 表，统一绑定产线/设备/环境区域
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sensors (
  sensor_id   VARCHAR(50)  NOT NULL  PRIMARY KEY  COMMENT '传感器唯一标识',
  sensor_name VARCHAR(100) NOT NULL                COMMENT '传感器名称',
  metric_type VARCHAR(50)  NOT NULL                COMMENT '监控指标类型，如 temperature/humidity/prod_count',
  unit        VARCHAR(20)  NOT NULL                COMMENT '物理单位，如 ℃/%%/pcs',
  status      VARCHAR(20)  DEFAULT 'online'        COMMENT '传感器状态: online/offline/fault',
  element_id  VARCHAR(50)  NOT NULL                COMMENT '归属资产要素ID，关联 assets.element_id'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------
-- 3. 报警规则配置表 (alarm_rules)
--    定义各传感器的报警触发条件，供后端检测逻辑读取阈值
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alarm_rules (
  id               INT          NOT NULL AUTO_INCREMENT PRIMARY KEY COMMENT '规则唯一ID',
  sensor_id        VARCHAR(50)  NOT NULL                COMMENT '关联传感器ID',
  operator         VARCHAR(2)   NOT NULL                COMMENT '比较运算符: > / < / >= / <= / =',
  threshold_value  FLOAT        NOT NULL                COMMENT '报警触发阈值',
  message_template VARCHAR(255) NOT NULL                COMMENT '报警消息模板，支持 {sensor_name}/{element_name}/{value} 占位符'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------
-- 4. 异常报警日志表 (alarm_logs)
--    记录超阈值报警事件供历史查询与追溯
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alarm_logs (
  id          INT          NOT NULL AUTO_INCREMENT PRIMARY KEY COMMENT '自增ID',
  sensor_id   VARCHAR(50)  NOT NULL                COMMENT '关联传感器ID',
  alarm_value FLOAT        NOT NULL                COMMENT '触发报警的物理数值',
  message     VARCHAR(255) DEFAULT NULL            COMMENT '报警文本描述',
  is_resolved TINYINT(1)   DEFAULT 0               COMMENT '解决状态: 0-未解决/1-已解决',
  created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP COMMENT '报警时间'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
