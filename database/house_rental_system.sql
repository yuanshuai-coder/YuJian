-- 基于AI智能体的房屋租赁系统数据库设计
-- Target: MySQL 8.0+. Alembic migrations live in migrations/.
-- Generated from the requirement definition and the supplied SQL template.
SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS `operation_log`;
DROP TABLE IF EXISTS `system_config`;
DROP TABLE IF EXISTS `complaint_report`;
DROP TABLE IF EXISTS `listing_review`;
DROP TABLE IF EXISTS `announcement`;
DROP TABLE IF EXISTS `agent_session`;
DROP TABLE IF EXISTS `move_in_handover`;
DROP TABLE IF EXISTS `payment_txn`;
DROP TABLE IF EXISTS `rental_bill`;
DROP TABLE IF EXISTS `lease_contract`;
DROP TABLE IF EXISTS `rental_intent`;
DROP TABLE IF EXISTS `viewing_appointment`;
DROP TABLE IF EXISTS `chat_message`;
DROP TABLE IF EXISTS `listing_audit`;
DROP TABLE IF EXISTS `listing_favorite`;
DROP TABLE IF EXISTS `listing_media`;
DROP TABLE IF EXISTS `house_listing`;
DROP TABLE IF EXISTS `landlord_profile`;
DROP TABLE IF EXISTS `tenant_profile`;
DROP TABLE IF EXISTS `sys_user`;

SET FOREIGN_KEY_CHECKS = 1;

-- ----------------------------
-- Table structure for sys_user (用户登录账号、角色与锁定状态)
-- ----------------------------
CREATE TABLE `sys_user` (
  `user_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '用户主键',
  `phone` VARCHAR(20) NOT NULL COMMENT '登录手机号，展示时脱敏',
  `password_hash` VARCHAR(128) NOT NULL COMMENT '加盐哈希后的密码',
  `role_code` VARCHAR(16) NOT NULL COMMENT '用户角色',
  `status` TINYINT NOT NULL DEFAULT 1 COMMENT '账号状态',
  `failed_login_count` TINYINT NOT NULL DEFAULT 0 COMMENT '连续登录失败次数',
  `locked_until` DATETIME NULL COMMENT '锁定截止时间',
  `last_login_at` DATETIME NULL COMMENT '最后登录时间',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`user_id`),
  UNIQUE KEY `uk_sys_user_phone` (`phone`),
  CONSTRAINT `chk1_sys_user` CHECK (status IN (0,1,2)),
  CONSTRAINT `chk2_sys_user` CHECK (failed_login_count >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='用户登录账号、角色与锁定状态';

-- ----------------------------
-- Table structure for tenant_profile (租客预算、区域、租期和宠物等求租条件)
-- ----------------------------
CREATE TABLE `tenant_profile` (
  `tenant_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '租客档案主键',
  `user_id` BIGINT NOT NULL COMMENT '关联登录账号',
  `budget_max` DECIMAL(10,2) NOT NULL COMMENT '月租预算上限',
  `district` VARCHAR(64) NULL COMMENT '期望区域',
  `lease_months` SMALLINT NULL COMMENT '期望租期，单位月',
  `allow_pet` TINYINT NOT NULL DEFAULT 0 COMMENT '是否需要可养宠物',
  `commute_location` VARCHAR(128) NULL COMMENT '通勤地点，可留空',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`tenant_id`),
  UNIQUE KEY `uk_tenant_profile_user_id` (`user_id`),
  CONSTRAINT `chk1_tenant_profile` CHECK (budget_max > 0),
  CONSTRAINT `chk2_tenant_profile` CHECK (lease_months IS NULL OR lease_months > 0),
  CONSTRAINT `chk3_tenant_profile` CHECK (allow_pet IN (0,1)),
  CONSTRAINT `fk_tenant_profile_user_id` FOREIGN KEY (`user_id`) REFERENCES `sys_user` (`user_id`) ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='租客预算、区域、租期和宠物等求租条件';

-- ----------------------------
-- Table structure for landlord_profile (房东身份认证状态和审核结果)
-- ----------------------------
CREATE TABLE `landlord_profile` (
  `landlord_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '房东档案主键',
  `user_id` BIGINT NOT NULL COMMENT '关联登录账号',
  `real_name` VARCHAR(32) NOT NULL COMMENT '房东姓名',
  `id_no_mask` VARCHAR(32) NOT NULL COMMENT '脱敏证件号',
  `cert_material_refs` TEXT NULL COMMENT '虚构认证材料对象引用',
  `cert_status` TINYINT NOT NULL DEFAULT 0 COMMENT '认证状态',
  `reject_reason` VARCHAR(255) NULL COMMENT '认证驳回原因',
  `certified_by` BIGINT NULL COMMENT '认证审核人',
  `certified_at` DATETIME NULL COMMENT '认证审核时间',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`landlord_id`),
  UNIQUE KEY `uk_landlord_profile_user_id` (`user_id`),
  CONSTRAINT `chk1_landlord_profile` CHECK (cert_status IN (0,1,2)),
  CONSTRAINT `fk_landlord_profile_user_id` FOREIGN KEY (`user_id`) REFERENCES `sys_user` (`user_id`) ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT `fk_landlord_profile_certified_by` FOREIGN KEY (`certified_by`) REFERENCES `sys_user` (`user_id`) ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='房东身份认证状态和审核结果';

-- ----------------------------
-- Table structure for house_listing (房源基本信息、分项费用和上架状态)
-- ----------------------------
CREATE TABLE `house_listing` (
  `listing_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '房源主键',
  `landlord_id` BIGINT NOT NULL COMMENT '发布房东',
  `district` VARCHAR(64) NOT NULL COMMENT '所在区域',
  `address_detail` VARCHAR(255) NOT NULL COMMENT '详细地址，登录后按权限展示',
  `layout` VARCHAR(32) NOT NULL COMMENT '户型',
  `area_sqm` DECIMAL(8,2) NOT NULL COMMENT '建筑面积，平方米',
  `orientation` VARCHAR(16) NULL COMMENT '朝向',
  `floor_info` VARCHAR(32) NULL COMMENT '楼层信息',
  `rent_monthly` DECIMAL(10,2) NOT NULL COMMENT '月租金',
  `deposit_months` TINYINT NOT NULL COMMENT '押金月数',
  `service_fee` DECIMAL(10,2) NOT NULL DEFAULT 0.00 COMMENT '服务费，可为0',
  `min_lease_months` SMALLINT NOT NULL DEFAULT 1 COMMENT '最短租期，单位月',
  `allow_pet` TINYINT NOT NULL DEFAULT 0 COMMENT '是否允许养宠物',
  `available_time_note` VARCHAR(255) NULL COMMENT '可看房时间说明',
  `description` TEXT NULL COMMENT '房源描述',
  `status` VARCHAR(16) NOT NULL DEFAULT 'draft' COMMENT '房源状态',
  `audit_reason` VARCHAR(255) NULL COMMENT '最近一次驳回或下架原因',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`listing_id`),
  KEY `idx_house_listing_landlord_id_status` (`landlord_id`, `status`),
  KEY `idx_house_listing_district_status` (`district`, `status`),
  KEY `idx_house_listing_rent_monthly_status` (`rent_monthly`, `status`),
  CONSTRAINT `chk1_house_listing` CHECK (area_sqm > 0),
  CONSTRAINT `chk2_house_listing` CHECK (rent_monthly >= 0),
  CONSTRAINT `chk3_house_listing` CHECK (deposit_months IN (0,1,2,3)),
  CONSTRAINT `chk4_house_listing` CHECK (service_fee >= 0),
  CONSTRAINT `chk5_house_listing` CHECK (min_lease_months > 0),
  CONSTRAINT `chk6_house_listing` CHECK (allow_pet IN (0,1)),
  CONSTRAINT `chk7_house_listing` CHECK (status IN ('draft','pending','listed','offline','rented')),
  CONSTRAINT `fk_house_listing_landlord_id` FOREIGN KEY (`landlord_id`) REFERENCES `landlord_profile` (`landlord_id`) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='房源基本信息、分项费用和上架状态';

-- ----------------------------
-- Table structure for listing_media (房源图片和视频等媒体资料)
-- ----------------------------
CREATE TABLE `listing_media` (
  `media_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '媒体主键',
  `listing_id` BIGINT NOT NULL COMMENT '所属房源',
  `media_type` VARCHAR(16) NOT NULL DEFAULT 'image' COMMENT '媒体类型',
  `object_url` VARCHAR(512) NOT NULL COMMENT 'MinIO对象地址',
  `thumbnail_url` VARCHAR(512) NULL COMMENT '缩略图地址',
  `sort_order` SMALLINT NOT NULL DEFAULT 0 COMMENT '展示顺序',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`media_id`),
  KEY `idx_listing_media_listing_id_sort_order` (`listing_id`, `sort_order`),
  CONSTRAINT `chk1_listing_media` CHECK (media_type IN ('image','video')),
  CONSTRAINT `chk2_listing_media` CHECK (sort_order >= 0),
  CONSTRAINT `fk_listing_media_listing_id` FOREIGN KEY (`listing_id`) REFERENCES `house_listing` (`listing_id`) ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='房源图片和视频等媒体资料';

-- ----------------------------
-- Table structure for listing_favorite (租客收藏房源的去重关系)
-- ----------------------------
CREATE TABLE `listing_favorite` (
  `favorite_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '收藏主键',
  `tenant_id` BIGINT NOT NULL COMMENT '收藏租客',
  `listing_id` BIGINT NOT NULL COMMENT '收藏房源',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '收藏时间',
  PRIMARY KEY (`favorite_id`),
  UNIQUE KEY `uk_listing_favorite_tenant_id_listing_id` (`tenant_id`, `listing_id`),
  KEY `idx_listing_favorite_listing_id` (`listing_id`),
  CONSTRAINT `fk_listing_favorite_tenant_id` FOREIGN KEY (`tenant_id`) REFERENCES `tenant_profile` (`tenant_id`) ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT `fk_listing_favorite_listing_id` FOREIGN KEY (`listing_id`) REFERENCES `house_listing` (`listing_id`) ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='租客收藏房源的去重关系';

-- ----------------------------
-- Table structure for listing_audit (房源提交审核、通过、驳回和下架记录)
-- ----------------------------
CREATE TABLE `listing_audit` (
  `audit_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '审核记录主键',
  `listing_id` BIGINT NOT NULL COMMENT '审核房源',
  `auditor_id` BIGINT NOT NULL COMMENT '运营审核人',
  `audit_action` VARCHAR(16) NOT NULL COMMENT '审核动作',
  `reason` VARCHAR(255) NULL COMMENT '驳回或下架原因',
  `snapshot_json` TEXT NULL COMMENT '审核时房源关键字段快照',
  `audited_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '审核操作时间',
  PRIMARY KEY (`audit_id`),
  KEY `idx_listing_audit_listing_id_audited_at` (`listing_id`, `audited_at`),
  KEY `idx_listing_audit_auditor_id_audited_at` (`auditor_id`, `audited_at`),
  CONSTRAINT `chk1_listing_audit` CHECK (audit_action IN ('submit','approve','reject','offline')),
  CONSTRAINT `fk_listing_audit_listing_id` FOREIGN KEY (`listing_id`) REFERENCES `house_listing` (`listing_id`) ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT `fk_listing_audit_auditor_id` FOREIGN KEY (`auditor_id`) REFERENCES `sys_user` (`user_id`) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='房源提交审核、通过、驳回和下架记录';

-- ----------------------------
-- Table structure for chat_message (租客与房东聊天、预约请求及业务通知)
-- ----------------------------
CREATE TABLE `chat_message` (
  `message_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '消息主键',
  `conversation_id` VARCHAR(64) NOT NULL COMMENT '同一房源下双方会话标识',
  `listing_id` BIGINT NULL COMMENT '关联房源，通用通知可空',
  `sender_id` BIGINT NULL COMMENT '用户发送者，系统消息为空',
  `sender_type` VARCHAR(16) NOT NULL COMMENT '发送者类型',
  `receiver_id` BIGINT NOT NULL COMMENT '接收用户',
  `type` VARCHAR(32) NOT NULL COMMENT '消息类型',
  `content` TEXT NOT NULL COMMENT '正文、请求说明、拒绝原因或通知摘要',
  `related_message_id` BIGINT NULL COMMENT '关联原请求消息',
  `related_type` VARCHAR(32) NULL COMMENT '关联业务类型',
  `related_id` BIGINT NULL COMMENT '关联业务单据编号',
  `start_time` DATETIME NULL COMMENT '预约或改期拟开始时间',
  `end_time` DATETIME NULL COMMENT '预约或改期拟结束时间',
  `sent_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '消息发送时间',
  `read_at` DATETIME NULL COMMENT '接收人阅读时间',
  PRIMARY KEY (`message_id`),
  KEY `idx_chat_message_conversation_id_sent_at` (`conversation_id`, `sent_at`),
  KEY `idx_chat_message_receiver_id_read_at` (`receiver_id`, `read_at`),
  KEY `idx_chat_message_listing_id_sent_at` (`listing_id`, `sent_at`),
  CONSTRAINT `chk1_chat_message` CHECK (sender_type IN ('user','system')),
  CONSTRAINT `chk2_chat_message` CHECK (type IN ('text','viewing_request','agree','reject','reschedule','cancel','checkout','notice')),
  CONSTRAINT `chk3_chat_message` CHECK (end_time IS NULL OR start_time IS NULL OR end_time > start_time),
  CONSTRAINT `fk_chat_message_listing_id` FOREIGN KEY (`listing_id`) REFERENCES `house_listing` (`listing_id`) ON UPDATE CASCADE ON DELETE SET NULL,
  CONSTRAINT `fk_chat_message_sender_id` FOREIGN KEY (`sender_id`) REFERENCES `sys_user` (`user_id`) ON UPDATE CASCADE ON DELETE SET NULL,
  CONSTRAINT `fk_chat_message_receiver_id` FOREIGN KEY (`receiver_id`) REFERENCES `sys_user` (`user_id`) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_chat_message_related_message_id` FOREIGN KEY (`related_message_id`) REFERENCES `chat_message` (`message_id`) ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='租客与房东聊天、预约请求及业务通知';

-- ----------------------------
-- Table structure for viewing_appointment (房东同意后的正式看房预约)
-- ----------------------------
CREATE TABLE `viewing_appointment` (
  `appt_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '预约主键',
  `request_message_id` BIGINT NOT NULL COMMENT '来源预约请求消息',
  `listing_id` BIGINT NOT NULL COMMENT '预约房源',
  `tenant_id` BIGINT NOT NULL COMMENT '预约租客',
  `start_time` DATETIME NOT NULL COMMENT '看房开始时间',
  `end_time` DATETIME NOT NULL COMMENT '看房结束时间',
  `status` VARCHAR(16) NOT NULL DEFAULT 'booked' COMMENT '预约状态',
  `cancel_reason` VARCHAR(255) NULL COMMENT '取消原因',
  `tenant_feedback` VARCHAR(500) NULL COMMENT '看房反馈',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`appt_id`),
  UNIQUE KEY `uk_viewing_appointment_request_message_id` (`request_message_id`),
  UNIQUE KEY `uk_viewing_appointment_listing_id_start_time_end_time` (`listing_id`, `start_time`, `end_time`),
  KEY `idx_viewing_appointment_tenant_id_start_time` (`tenant_id`, `start_time`),
  KEY `idx_viewing_appointment_listing_id_status` (`listing_id`, `status`),
  CONSTRAINT `chk1_viewing_appointment` CHECK (end_time > start_time),
  CONSTRAINT `chk2_viewing_appointment` CHECK (status IN ('booked','cancelled','late_cancel','completed')),
  CONSTRAINT `fk_viewing_appointment_request_message_id` FOREIGN KEY (`request_message_id`) REFERENCES `chat_message` (`message_id`) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_viewing_appointment_listing_id` FOREIGN KEY (`listing_id`) REFERENCES `house_listing` (`listing_id`) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_viewing_appointment_tenant_id` FOREIGN KEY (`tenant_id`) REFERENCES `tenant_profile` (`tenant_id`) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='房东同意后的正式看房预约';

-- ----------------------------
-- Table structure for rental_intent (租客拟租条件及房东确认结果)
-- ----------------------------
CREATE TABLE `rental_intent` (
  `intent_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '租赁意向主键',
  `listing_id` BIGINT NOT NULL COMMENT '意向房源',
  `tenant_id` BIGINT NOT NULL COMMENT '意向租客',
  `appt_id` BIGINT NULL COMMENT '来源看房预约，可空',
  `lease_months` SMALLINT NOT NULL COMMENT '拟租月数',
  `move_in_date` DATE NOT NULL COMMENT '拟入住日期',
  `status` VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT '意向状态',
  `reject_reason` VARCHAR(255) NULL COMMENT '拒绝原因',
  `confirmed_at` DATETIME NULL COMMENT '房东确认或拒绝时间',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`intent_id`),
  KEY `idx_rental_intent_listing_id_status` (`listing_id`, `status`),
  KEY `idx_rental_intent_tenant_id_status` (`tenant_id`, `status`),
  CONSTRAINT `chk1_rental_intent` CHECK (lease_months > 0),
  CONSTRAINT `chk2_rental_intent` CHECK (status IN ('pending','accepted','rejected','closed')),
  CONSTRAINT `fk_rental_intent_listing_id` FOREIGN KEY (`listing_id`) REFERENCES `house_listing` (`listing_id`) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_rental_intent_tenant_id` FOREIGN KEY (`tenant_id`) REFERENCES `tenant_profile` (`tenant_id`) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_rental_intent_appt_id` FOREIGN KEY (`appt_id`) REFERENCES `viewing_appointment` (`appt_id`) ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='租客拟租条件及房东确认结果';

-- ----------------------------
-- Table structure for lease_contract (租赁费用快照、条款正文和合同状态)
-- ----------------------------
CREATE TABLE `lease_contract` (
  `contract_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '合同主键',
  `intent_id` BIGINT NOT NULL COMMENT '来源租赁意向',
  `contract_no` VARCHAR(64) NOT NULL COMMENT '合同业务编号',
  `version_no` SMALLINT NOT NULL DEFAULT 1 COMMENT '同一意向下合同版本号',
  `rent_monthly` DECIMAL(10,2) NOT NULL COMMENT '月租金快照',
  `deposit_amount` DECIMAL(10,2) NOT NULL COMMENT '押金快照',
  `service_fee` DECIMAL(10,2) NOT NULL DEFAULT 0.00 COMMENT '服务费快照',
  `start_date` DATE NOT NULL COMMENT '租期开始日期',
  `end_date` DATE NOT NULL COMMENT '租期结束日期',
  `clause_text` TEXT NOT NULL COMMENT '合同条款正文，解读仅引用此字段',
  `tenant_confirmed_at` DATETIME NULL COMMENT '租客确认时间',
  `landlord_confirmed_at` DATETIME NULL COMMENT '房东确认时间',
  `status` VARCHAR(16) NOT NULL DEFAULT 'draft' COMMENT '合同状态',
  `invalid_reason` VARCHAR(255) NULL COMMENT '拒绝或作废原因',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`contract_id`),
  UNIQUE KEY `uk_lease_contract_contract_no` (`contract_no`),
  UNIQUE KEY `uk_lease_contract_intent_id_version_no` (`intent_id`, `version_no`),
  KEY `idx_lease_contract_intent_id_status` (`intent_id`, `status`),
  KEY `idx_lease_contract_status_start_date` (`status`, `start_date`),
  CONSTRAINT `chk1_lease_contract` CHECK (rent_monthly >= 0),
  CONSTRAINT `chk2_lease_contract` CHECK (deposit_amount >= 0),
  CONSTRAINT `chk3_lease_contract` CHECK (service_fee >= 0),
  CONSTRAINT `chk4_lease_contract` CHECK (end_date > start_date),
  CONSTRAINT `chk5_lease_contract` CHECK (version_no > 0),
  CONSTRAINT `chk6_lease_contract` CHECK (status IN ('draft','pending','unpaid','movein','active','ended','void')),
  CONSTRAINT `fk_lease_contract_intent_id` FOREIGN KEY (`intent_id`) REFERENCES `rental_intent` (`intent_id`) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='租赁费用快照、条款正文和合同状态';

-- ----------------------------
-- Table structure for rental_bill (合同租赁账单与退租结算账单)
-- ----------------------------
CREATE TABLE `rental_bill` (
  `bill_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '账单主键',
  `contract_id` BIGINT NOT NULL COMMENT '金额依据所在合同',
  `bill_no` VARCHAR(64) NOT NULL COMMENT '账单业务编号',
  `bill_type` VARCHAR(16) NOT NULL COMMENT '账单类型',
  `fee_detail` TEXT NOT NULL COMMENT '合同约定的费用名称与金额明细',
  `amount_due` DECIMAL(10,2) NOT NULL COMMENT '应付总额，等于明细合计',
  `due_date` DATE NOT NULL COMMENT '合同约定付款日期',
  `payment_status` VARCHAR(16) NOT NULL DEFAULT 'unpaid' COMMENT '结清状态',
  `requested_date` DATE NULL COMMENT '申请退租日期',
  `request_reason` TEXT NULL COMMENT '退租申请原因',
  `inspection_note` TEXT NULL COMMENT '退租验收结果',
  `inspected_at` DATETIME NULL COMMENT '退租验收完成时间',
  `deposit_original` DECIMAL(10,2) NULL COMMENT '退租账单中的原押金',
  `deduction_amount` DECIMAL(10,2) NULL COMMENT '退租扣款金额',
  `refund_amount` DECIMAL(10,2) NULL COMMENT '退租应退金额',
  `listing_action` VARCHAR(16) NULL COMMENT '退租完成后的房源动作',
  `completed_at` DATETIME NULL COMMENT '退租结算完成时间',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '账单生成时间',
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '账单更新时间',
  PRIMARY KEY (`bill_id`),
  UNIQUE KEY `uk_rental_bill_bill_no` (`bill_no`),
  UNIQUE KEY `uk_rental_bill_contract_id_bill_type` (`contract_id`, `bill_type`),
  KEY `idx_rental_bill_payment_status_due_date` (`payment_status`, `due_date`),
  CONSTRAINT `chk1_rental_bill` CHECK (bill_type IN ('rent','checkout')),
  CONSTRAINT `chk2_rental_bill` CHECK (amount_due >= 0),
  CONSTRAINT `chk3_rental_bill` CHECK (payment_status IN ('unpaid','paid')),
  CONSTRAINT `chk4_rental_bill` CHECK (deposit_original IS NULL OR deposit_original >= 0),
  CONSTRAINT `chk5_rental_bill` CHECK (deduction_amount IS NULL OR deduction_amount >= 0),
  CONSTRAINT `chk6_rental_bill` CHECK (refund_amount IS NULL OR refund_amount >= 0),
  CONSTRAINT `chk7_rental_bill` CHECK (listing_action IS NULL OR listing_action IN ('keep_offline','relist')),
  CONSTRAINT `fk_rental_bill_contract_id` FOREIGN KEY (`contract_id`) REFERENCES `lease_contract` (`contract_id`) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='合同租赁账单与退租结算账单';

-- ----------------------------
-- Table structure for payment_txn (平台实际发生的模拟收款和退款流水)
-- ----------------------------
CREATE TABLE `payment_txn` (
  `txn_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '流水主键',
  `contract_id` BIGINT NOT NULL COMMENT '关联合同',
  `bill_id` BIGINT NOT NULL COMMENT '关联账单',
  `txn_type` VARCHAR(16) NOT NULL COMMENT '平台收付方向',
  `amount` DECIMAL(10,2) NOT NULL COMMENT '实际模拟收付金额',
  `biz_no` VARCHAR(64) NOT NULL COMMENT '业务单号，防止重复入账',
  `reason` VARCHAR(255) NULL COMMENT '扣款或退款原因',
  `occurred_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '模拟收付发生时间',
  `created_by` BIGINT NULL COMMENT '操作用户或系统账号',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '记录创建时间',
  PRIMARY KEY (`txn_id`),
  UNIQUE KEY `uk_payment_txn_biz_no` (`biz_no`),
  KEY `idx_payment_txn_contract_id_occurred_at` (`contract_id`, `occurred_at`),
  KEY `idx_payment_txn_bill_id_occurred_at` (`bill_id`, `occurred_at`),
  CONSTRAINT `chk1_payment_txn` CHECK (txn_type IN ('receipt','refund')),
  CONSTRAINT `chk2_payment_txn` CHECK (amount > 0),
  CONSTRAINT `fk_payment_txn_contract_id` FOREIGN KEY (`contract_id`) REFERENCES `lease_contract` (`contract_id`) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_payment_txn_bill_id` FOREIGN KEY (`bill_id`) REFERENCES `rental_bill` (`bill_id`) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_payment_txn_created_by` FOREIGN KEY (`created_by`) REFERENCES `sys_user` (`user_id`) ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='平台实际发生的模拟收款和退款流水';

-- ----------------------------
-- Table structure for move_in_handover (入住设施、钥匙和照片交割确认)
-- ----------------------------
CREATE TABLE `move_in_handover` (
  `handover_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '交割主键',
  `contract_id` BIGINT NOT NULL COMMENT '对应合同',
  `checklist` TEXT NOT NULL COMMENT '设施、钥匙及房屋情况清单',
  `photo_refs` TEXT NULL COMMENT '交割照片对象引用',
  `tenant_confirmed_at` DATETIME NULL COMMENT '租客确认时间',
  `landlord_confirmed_at` DATETIME NULL COMMENT '房东确认时间',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`handover_id`),
  UNIQUE KEY `uk_move_in_handover_contract_id` (`contract_id`),
  CONSTRAINT `fk_move_in_handover_contract_id` FOREIGN KEY (`contract_id`) REFERENCES `lease_contract` (`contract_id`) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='入住设施、钥匙和照片交割确认';

-- ----------------------------
-- Table structure for agent_session (找房、解读、客服和审核辅助会话质检信息)
-- ----------------------------
CREATE TABLE `agent_session` (
  `session_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '智能体会话主键',
  `user_id` BIGINT NOT NULL COMMENT '所属用户',
  `agent_type` VARCHAR(16) NOT NULL COMMENT '智能体类型',
  `slot_json` TEXT NULL COMMENT '找房条件等结构化槽位',
  `tool_trace` TEXT NULL COMMENT '工具名称和返回的房源编号',
  `qc_flag` TINYINT NOT NULL DEFAULT 0 COMMENT '质检状态',
  `started_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '会话开始时间',
  `ended_at` DATETIME NULL COMMENT '会话结束时间',
  PRIMARY KEY (`session_id`),
  KEY `idx_agent_session_user_id_started_at` (`user_id`, `started_at`),
  KEY `idx_agent_session_agent_type_qc_flag` (`agent_type`, `qc_flag`),
  CONSTRAINT `chk1_agent_session` CHECK (agent_type IN ('search','explain','service','audit')),
  CONSTRAINT `chk2_agent_session` CHECK (qc_flag IN (0,1,2)),
  CONSTRAINT `fk_agent_session_user_id` FOREIGN KEY (`user_id`) REFERENCES `sys_user` (`user_id`) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='找房、解读、客服和审核辅助会话质检信息';

-- ----------------------------
-- Table structure for announcement (平台公告发布、置顶、到期和撤下记录)
-- ----------------------------
CREATE TABLE `announcement` (
  `announcement_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '公告主键',
  `title` VARCHAR(120) NOT NULL COMMENT '公告标题',
  `content` TEXT NOT NULL COMMENT '公告正文',
  `publisher_id` BIGINT NOT NULL COMMENT '发布管理员',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `published_at` DATETIME NULL COMMENT '发布时间',
  `expires_at` DATETIME NULL COMMENT '有效截止时间',
  `pin_order` SMALLINT NOT NULL DEFAULT 0 COMMENT '置顶顺序',
  `publish_status` VARCHAR(16) NOT NULL DEFAULT 'draft' COMMENT '发布状态',
  `updated_by` BIGINT NULL COMMENT '最近修改人',
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '最近修改时间',
  `withdrawn_at` DATETIME NULL COMMENT '撤下时间，记录不物理删除',
  PRIMARY KEY (`announcement_id`),
  KEY `idx_announcement_publish_status_published_at` (`publish_status`, `published_at`),
  KEY `idx_announcement_pin_order_expires_at` (`pin_order`, `expires_at`),
  CONSTRAINT `chk1_announcement` CHECK (pin_order BETWEEN 0 AND 3),
  CONSTRAINT `chk2_announcement` CHECK (publish_status IN ('draft','published','withdrawn')),
  CONSTRAINT `fk_announcement_publisher_id` FOREIGN KEY (`publisher_id`) REFERENCES `sys_user` (`user_id`) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_announcement_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `sys_user` (`user_id`) ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='平台公告发布、置顶、到期和撤下记录';

-- ----------------------------
-- Table structure for listing_review (已结束合同对应的房源评价和房东回复)
-- ----------------------------
CREATE TABLE `listing_review` (
  `review_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '评价主键',
  `listing_id` BIGINT NOT NULL COMMENT '被评价房源',
  `contract_id` BIGINT NOT NULL COMMENT '已结束合同，一合同一条评价',
  `tenant_id` BIGINT NOT NULL COMMENT '实际承租人',
  `rating` TINYINT NOT NULL COMMENT '房源评分',
  `content` TEXT NOT NULL COMMENT '租住体验及房源情况评价',
  `published_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '评价发布时间',
  `landlord_reply` TEXT NULL COMMENT '房东回复，不覆盖原评价',
  `replied_at` DATETIME NULL COMMENT '房东回复时间',
  `visibility` VARCHAR(16) NOT NULL DEFAULT 'published' COMMENT '评价可见状态',
  PRIMARY KEY (`review_id`),
  UNIQUE KEY `uk_listing_review_contract_id` (`contract_id`),
  KEY `idx_listing_review_listing_id_visibility_published_at` (`listing_id`, `visibility`, `published_at`),
  KEY `idx_listing_review_tenant_id_published_at` (`tenant_id`, `published_at`),
  CONSTRAINT `chk1_listing_review` CHECK (rating BETWEEN 1 AND 5),
  CONSTRAINT `chk2_listing_review` CHECK (visibility IN ('published','hidden')),
  CONSTRAINT `fk_listing_review_listing_id` FOREIGN KEY (`listing_id`) REFERENCES `house_listing` (`listing_id`) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_listing_review_contract_id` FOREIGN KEY (`contract_id`) REFERENCES `lease_contract` (`contract_id`) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_listing_review_tenant_id` FOREIGN KEY (`tenant_id`) REFERENCES `tenant_profile` (`tenant_id`) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='已结束合同对应的房源评价和房东回复';

-- ----------------------------
-- Table structure for complaint_report (虚假房源举报和投诉处理记录)
-- ----------------------------
CREATE TABLE `complaint_report` (
  `report_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '投诉举报主键',
  `reporter_id` BIGINT NOT NULL COMMENT '举报用户',
  `listing_id` BIGINT NULL COMMENT '被举报房源，可空',
  `reported_user_id` BIGINT NULL COMMENT '被举报用户，可空',
  `report_type` VARCHAR(32) NOT NULL COMMENT '投诉举报类型',
  `content` TEXT NOT NULL COMMENT '投诉举报内容',
  `status` VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT '处理状态',
  `handler_id` BIGINT NULL COMMENT '处理运营人员',
  `handle_result` TEXT NULL COMMENT '处理结论',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '提交时间',
  `handled_at` DATETIME NULL COMMENT '处理完成时间',
  PRIMARY KEY (`report_id`),
  KEY `idx_complaint_report_status_created_at` (`status`, `created_at`),
  KEY `idx_complaint_report_listing_id_created_at` (`listing_id`, `created_at`),
  CONSTRAINT `chk1_complaint_report` CHECK (status IN ('pending','processing','resolved','rejected')),
  CONSTRAINT `chk2_complaint_report` CHECK (listing_id IS NOT NULL OR reported_user_id IS NOT NULL),
  CONSTRAINT `fk_complaint_report_reporter_id` FOREIGN KEY (`reporter_id`) REFERENCES `sys_user` (`user_id`) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_complaint_report_listing_id` FOREIGN KEY (`listing_id`) REFERENCES `house_listing` (`listing_id`),
  CONSTRAINT `fk_complaint_report_reported_user_id` FOREIGN KEY (`reported_user_id`) REFERENCES `sys_user` (`user_id`),
  CONSTRAINT `fk_complaint_report_handler_id` FOREIGN KEY (`handler_id`) REFERENCES `sys_user` (`user_id`) ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='虚假房源举报和投诉处理记录';

-- ----------------------------
-- Table structure for system_config (取消时限、智能体超时等系统参数)
-- ----------------------------
CREATE TABLE `system_config` (
  `config_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '参数主键',
  `config_key` VARCHAR(64) NOT NULL COMMENT '参数键',
  `config_value` VARCHAR(512) NOT NULL COMMENT '参数值',
  `value_type` VARCHAR(16) NOT NULL COMMENT '参数值类型',
  `description` VARCHAR(255) NOT NULL COMMENT '参数说明',
  `min_value` DECIMAL(12,2) NULL COMMENT '允许最小值',
  `max_value` DECIMAL(12,2) NULL COMMENT '允许最大值',
  `updated_by` BIGINT NULL COMMENT '最近修改人',
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '最近修改时间',
  PRIMARY KEY (`config_id`),
  UNIQUE KEY `uk_system_config_config_key` (`config_key`),
  CONSTRAINT `chk1_system_config` CHECK (value_type IN ('string','integer','decimal','boolean')),
  CONSTRAINT `chk2_system_config` CHECK (min_value IS NULL OR max_value IS NULL OR min_value <= max_value),
  CONSTRAINT `fk_system_config_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `sys_user` (`user_id`) ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='取消时限、智能体超时等系统参数';

-- ----------------------------
-- Table structure for operation_log (登录、审核、参数修改等关键操作日志)
-- ----------------------------
CREATE TABLE `operation_log` (
  `log_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '操作日志主键',
  `operator_id` BIGINT NULL COMMENT '操作用户，可空表示系统',
  `action_type` VARCHAR(64) NOT NULL COMMENT '操作类型',
  `biz_type` VARCHAR(32) NULL COMMENT '业务对象类型',
  `biz_id` BIGINT NULL COMMENT '业务对象编号',
  `before_json` TEXT NULL COMMENT '修改前关键值',
  `after_json` TEXT NULL COMMENT '修改后关键值',
  `ip_address` VARCHAR(64) NULL COMMENT '客户端IP地址',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '操作时间',
  PRIMARY KEY (`log_id`),
  KEY `idx_operation_log_operator_id_created_at` (`operator_id`, `created_at`),
  KEY `idx_operation_log_biz_type_biz_id` (`biz_type`, `biz_id`),
  KEY `idx_operation_log_action_type_created_at` (`action_type`, `created_at`),
  CONSTRAINT `fk_operation_log_operator_id` FOREIGN KEY (`operator_id`) REFERENCES `sys_user` (`user_id`) ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='登录、审核、参数修改等关键操作日志';
