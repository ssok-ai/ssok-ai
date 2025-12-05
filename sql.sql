CREATE TABLE `ai_generated_contents` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `session_id` int(11) DEFAULT NULL,
  `user_id` int(11) NOT NULL,
  `request_data` longtext DEFAULT NULL CHECK (json_valid(`request_data`)),
  `titles` longtext DEFAULT NULL CHECK (json_valid(`titles`)),
  `selected_title` varchar(200) DEFAULT NULL,
  `content` text DEFAULT NULL,
  `images` longtext DEFAULT NULL CHECK (json_valid(`images`)),
  `status` varchar(50) NOT NULL,
  `error_message` text DEFAULT NULL,
  `generation_time` float DEFAULT NULL,
  `task_id` varchar(100) DEFAULT NULL,
  `created_at` datetime NOT NULL,
  `completed_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ix_ai_generated_contents_task_id` (`task_id`),
  KEY `ix_ai_generated_contents_user_id` (`user_id`),
  KEY `ix_ai_generated_contents_session_id` (`session_id`),
  KEY `ix_ai_generated_contents_status` (`status`),
  CONSTRAINT `ai_generated_contents_ibfk_1` FOREIGN KEY (`session_id`) REFERENCES `ai_writer_sessions` (`id`),
  CONSTRAINT `ai_generated_contents_ibfk_2` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=0 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


CREATE TABLE `ai_writer_prompts` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `name` varchar(100) NOT NULL,
  `type` varchar(50) NOT NULL,
  `template` text NOT NULL,
  `variables` longtext DEFAULT NULL CHECK (json_valid(`variables`)),
  `is_active` tinyint(1) NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=0 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `ai_writer_sessions` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `name` varchar(200) DEFAULT NULL,
  `step1_data` longtext DEFAULT NULL CHECK (json_valid(`step1_data`)),
  `step2_data` longtext DEFAULT NULL CHECK (json_valid(`step2_data`)),
  `step3_data` longtext DEFAULT NULL CHECK (json_valid(`step3_data`)),
  `is_completed` tinyint(1) NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  `step0_data` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin DEFAULT NULL CHECK (json_valid(`step0_data`)),
  PRIMARY KEY (`id`),
  KEY `ix_ai_writer_sessions_user_id` (`user_id`),
  CONSTRAINT `ai_writer_sessions_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=216 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `alembic_version` (
  `version_num` varchar(32) NOT NULL,
  PRIMARY KEY (`version_num`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `billing_profiles` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `provider` varchar(50) NOT NULL,
  `channel_key` varchar(200) NOT NULL,
  `mid` varchar(100) DEFAULT NULL,
  `customer_id` varchar(100) DEFAULT NULL,
  `billing_key` varchar(255) NOT NULL,
  `status` varchar(30) NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ix_billing_profiles_billing_key` (`billing_key`),
  KEY `ix_billing_profiles_status` (`status`),
  KEY `ix_billing_profiles_user_id` (`user_id`),
  CONSTRAINT `billing_profiles_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=20 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `categories` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `name` varchar(100) NOT NULL,
  `description` text DEFAULT NULL,
  `slug` varchar(100) NOT NULL,
  `is_active` tinyint(1) NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ix_categories_name` (`name`),
  UNIQUE KEY `ix_categories_slug` (`slug`)
) ENGINE=InnoDB AUTO_INCREMENT=6 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `comments` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `content` text NOT NULL,
  `is_approved` tinyint(1) NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  `post_id` int(11) NOT NULL,
  `author_id` int(11) NOT NULL,
  `parent_id` int(11) DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_comments_is_approved` (`is_approved`),
  KEY `ix_comments_parent_id` (`parent_id`),
  KEY `ix_comments_post_id` (`post_id`),
  KEY `ix_comments_author_id` (`author_id`),
  CONSTRAINT `comments_ibfk_1` FOREIGN KEY (`post_id`) REFERENCES `posts` (`id`),
  CONSTRAINT `comments_ibfk_2` FOREIGN KEY (`author_id`) REFERENCES `users` (`id`),
  CONSTRAINT `comments_ibfk_3` FOREIGN KEY (`parent_id`) REFERENCES `comments` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=10 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `credit_buckets` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `source` varchar(50) NOT NULL,
  `reference_id` varchar(100) DEFAULT NULL,
  `amount_total` decimal(10,3) NOT NULL,
  `amount_used` decimal(10,3) NOT NULL DEFAULT 0.000,
  `expires_at` datetime NOT NULL,
  `status` varchar(20) NOT NULL DEFAULT 'active',
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  PRIMARY KEY (`id`),
  KEY `idx_credit_buckets_user_id` (`user_id`),
  KEY `idx_credit_buckets_status` (`status`),
  KEY `idx_credit_buckets_expires_at` (`expires_at`),
  CONSTRAINT `fk_credit_buckets_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=346 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `credit_transactions` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `amount` int(11) NOT NULL,
  `reason` varchar(100) NOT NULL,
  `details` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin DEFAULT NULL CHECK (json_valid(`details`)),
  `admin_id` int(11) DEFAULT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_credit_transactions_admin_id` (`admin_id`),
  KEY `ix_credit_transactions_user_id` (`user_id`),
  CONSTRAINT `credit_transactions_ibfk_1` FOREIGN KEY (`admin_id`) REFERENCES `users` (`id`),
  CONSTRAINT `credit_transactions_ibfk_2` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=1381 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `email_verification_tokens` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `token` varchar(128) NOT NULL,
  `expires_at` datetime NOT NULL,
  `created_at` timestamp NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_evt_token` (`token`),
  KEY `idx_evt_user` (`user_id`),
  KEY `idx_evt_expires` (`expires_at`),
  CONSTRAINT `fk_evt_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=674 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `password_reset_tokens` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `token` varchar(128) NOT NULL,
  `expires_at` datetime NOT NULL,
  `created_at` timestamp NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_prt_token` (`token`),
  KEY `idx_prt_user` (`user_id`),
  KEY `idx_prt_expires` (`expires_at`),
  CONSTRAINT `fk_prt_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `popup_notices` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `title` varchar(150) NOT NULL,
  `content` mediumtext DEFAULT NULL,
  `image_url` varchar(255) DEFAULT NULL,
  `is_active` tinyint(1) NOT NULL DEFAULT 1,
  `priority` int(11) NOT NULL DEFAULT 0,
  `start_at` datetime DEFAULT NULL,
  `end_at` datetime DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  PRIMARY KEY (`id`),
  KEY `idx_popup_notices_active` (`is_active`),
  KEY `idx_popup_notices_priority` (`priority`),
  KEY `idx_popup_notices_start` (`start_at`),
  KEY `idx_popup_notices_end` (`end_at`),
  KEY `idx_popup_notices_title` (`title`)
) ENGINE=InnoDB AUTO_INCREMENT=3 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `post_tags` (
  `post_id` int(11) NOT NULL,
  `tag_id` int(11) NOT NULL,
  `created_at` datetime DEFAULT NULL,
  PRIMARY KEY (`post_id`,`tag_id`),
  KEY `tag_id` (`tag_id`),
  CONSTRAINT `post_tags_ibfk_1` FOREIGN KEY (`post_id`) REFERENCES `posts` (`id`),
  CONSTRAINT `post_tags_ibfk_2` FOREIGN KEY (`tag_id`) REFERENCES `tags` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `posts` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `title` varchar(200) NOT NULL,
  `slug` varchar(200) NOT NULL,
  `content` text NOT NULL,
  `excerpt` text DEFAULT NULL,
  `featured_image` varchar(255) DEFAULT NULL,
  `is_published` tinyint(1) NOT NULL,
  `is_featured` tinyint(1) NOT NULL,
  `view_count` int(11) NOT NULL,
  `published_at` datetime DEFAULT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  `author_id` int(11) NOT NULL,
  `category_id` int(11) DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ix_posts_slug` (`slug`),
  KEY `ix_posts_category_id` (`category_id`),
  KEY `ix_posts_published_at` (`published_at`),
  KEY `ix_posts_author_id` (`author_id`),
  KEY `ix_posts_title` (`title`),
  KEY `ix_posts_is_published` (`is_published`),
  CONSTRAINT `posts_ibfk_1` FOREIGN KEY (`author_id`) REFERENCES `users` (`id`),
  CONSTRAINT `posts_ibfk_2` FOREIGN KEY (`category_id`) REFERENCES `categories` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=10 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `subscriptions` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `billing_profile_id` int(11) NOT NULL,
  `plan_code` varchar(50) NOT NULL,
  `plan_name` varchar(100) NOT NULL,
  `amount` int(11) NOT NULL,
  `currency` varchar(10) NOT NULL,
  `payment_id` varchar(100) DEFAULT NULL,
  `order_name` varchar(200) DEFAULT NULL,
  `status` varchar(30) NOT NULL,
  `next_billing_at` datetime DEFAULT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_subscriptions_billing_profile_id` (`billing_profile_id`),
  KEY `ix_subscriptions_payment_id` (`payment_id`),
  KEY `ix_subscriptions_status` (`status`),
  KEY `ix_subscriptions_user_id` (`user_id`),
  CONSTRAINT `subscriptions_ibfk_1` FOREIGN KEY (`billing_profile_id`) REFERENCES `billing_profiles` (`id`),
  CONSTRAINT `subscriptions_ibfk_2` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=13 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `support_articles` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `title` varchar(200) NOT NULL,
  `slug` varchar(220) NOT NULL,
  `content` text NOT NULL,
  `is_published` tinyint(1) NOT NULL DEFAULT 1,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_support_articles_slug` (`slug`),
  KEY `idx_support_articles_title` (`title`),
  KEY `idx_support_articles_is_published` (`is_published`)
) ENGINE=InnoDB AUTO_INCREMENT=4 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `support_ticket_comments` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `ticket_id` int(11) NOT NULL,
  `author_id` int(11) NOT NULL,
  `content` text NOT NULL,
  `is_admin` tinyint(1) NOT NULL DEFAULT 0,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  KEY `idx_stc_ticket_id` (`ticket_id`),
  KEY `idx_stc_author_id` (`author_id`),
  KEY `idx_stc_is_admin` (`is_admin`),
  CONSTRAINT `fk_stc_author_id` FOREIGN KEY (`author_id`) REFERENCES `users` (`id`),
  CONSTRAINT `fk_stc_ticket_id` FOREIGN KEY (`ticket_id`) REFERENCES `support_tickets` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=21 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `support_tickets` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `subject` varchar(200) NOT NULL,
  `message` text NOT NULL,
  `status` varchar(20) NOT NULL DEFAULT 'open',
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  PRIMARY KEY (`id`),
  KEY `idx_support_tickets_user_id` (`user_id`),
  KEY `idx_support_tickets_status` (`status`),
  KEY `idx_support_tickets_subject` (`subject`),
  CONSTRAINT `fk_support_tickets_user_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=17 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `system_settings` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `key` varchar(100) NOT NULL,
  `value` text NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ix_system_settings_key` (`key`)
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `tags` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `name` varchar(50) NOT NULL,
  `slug` varchar(50) NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ix_tags_name` (`name`),
  UNIQUE KEY `ix_tags_slug` (`slug`)
) ENGINE=InnoDB AUTO_INCREMENT=32 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `users` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `username` varchar(80) NOT NULL,
  `email` varchar(120) NOT NULL,
  `password_hash` varchar(255) NOT NULL,
  `full_name` varchar(100) DEFAULT NULL,
  `bio` text DEFAULT NULL,
  `is_active` tinyint(1) NOT NULL,
  `is_admin` tinyint(1) NOT NULL,
  `is_email_verified` tinyint(1) NOT NULL DEFAULT 0,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  `credits` int(11) NOT NULL,
  `approval_status` varchar(20) NOT NULL DEFAULT 'pending',
  `business_card_path` varchar(255) DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ix_users_username` (`username`),
  UNIQUE KEY `ix_users_email` (`email`)
) ENGINE=InnoDB AUTO_INCREMENT=266 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 프로모션 관련 컬럼 추가 (users 테이블에 unlimited_until 컬럼 추가)
ALTER TABLE `users` 
ADD COLUMN `unlimited_until` DATETIME NULL COMMENT '프로모션 무제한 이용권 만료일' AFTER `business_card_path`,
ADD INDEX `idx_users_unlimited_until` (`unlimited_until`);

-- 프로모션 마스터 (한국어/영문 코드 지원)
CREATE TABLE `promotions` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `code` VARCHAR(64) NOT NULL COMMENT '프로모션 코드 (한국어/영문 모두 지원)',
  `name` VARCHAR(100) NOT NULL COMMENT '프로모션 이름',
  `description` TEXT NULL COMMENT '설명',
  `active` TINYINT(1) NOT NULL DEFAULT 1 COMMENT '활성화 여부',
  `start_at` DATETIME NULL COMMENT '시작일',
  `end_at` DATETIME NULL COMMENT '종료일',
  `usage_limit` INT NULL  COMMENT '사용 한도 (NULL=무제한)',
  -- 코드 적용 시 즉시 혜택
  `immediate_credits` INT NOT NULL DEFAULT 0 COMMENT '즉시 혜택 크레딧',
  `immediate_unlimited_days` INT NOT NULL DEFAULT 0 COMMENT '즉시 혜택 무제한 일수',
  -- 배수 정책
  `double_initial_credits` TINYINT(1) NOT NULL DEFAULT 0 COMMENT '첫 결제 2배 여부 | 0=미적용, 1=적용',   -- 첫 결제 크레딧 *2
  `double_initial_period` TINYINT(1) NOT NULL DEFAULT 0 COMMENT '첫 결제 크레딧 기간 2배 | 0=미적용, 1=적용',   -- 첫 결제 크레딧 기간 *2 (30일→60일)
  `double_monthly_credits` TINYINT(1) NOT NULL DEFAULT 0 COMMENT '월 충전 2배 여부 | 0=미적용, 1=적용',   -- 월 충전 *2
  `double_months` INT NULL COMMENT '월간 2배 적용 횟수 | NULL=무제한, 3=3회 제한',  -- 월 충전 *2 적용 개월 수. NULL이면 무제한
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_promotions_code` (`code`),
  KEY `idx_promotions_active_period` (`active`, `start_at`, `end_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- 사용자별 프로모션 할당/사용 이력
CREATE TABLE `user_promotions` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `user_id` INT NOT NULL,
  `promotion_id` INT NOT NULL,
  `code` VARCHAR(64) NOT NULL,
  `status` ENUM('active','expired','revoked') NOT NULL DEFAULT 'active',
  `assigned_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `initial_bonus_applied` TINYINT(1) NOT NULL DEFAULT 0 COMMENT '첫 결제 배수 사용 완료 | 0=미사용, 1=사용완료', -- 첫 결제 배수 사용 여부
  `monthly_bonus_applied_count` INT NOT NULL DEFAULT 0 COMMENT '월간 배수 사용 횟수 | 0, 1, 2, 3...', -- 월 배수 사용 누적
  `last_billing_bonus_at` DATETIME NULL COMMENT '마지막 월간 배수 적용 일시',
  PRIMARY KEY (`id`),
  KEY `idx_user_promotions_user` (`user_id`),
  KEY `idx_user_promotions_promotion` (`promotion_id`),
  CONSTRAINT `fk_user_promotions_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_user_promotions_promotion` FOREIGN KEY (`promotion_id`) REFERENCES `promotions` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- 구독 플랜 마스터 테이블
CREATE TABLE `subscription_plans` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `plan_code` VARCHAR(50) NOT NULL COMMENT '플랜 코드 (예: text_only_30, premium_60)',
  `plan_type` VARCHAR(20) NOT NULL COMMENT '플랜 타입 (text_only, premium, custom)',
  `plan_name` VARCHAR(100) NOT NULL COMMENT '플랜 이름',
  `description` TEXT NULL COMMENT '플랜 설명',
  `amount` INT NOT NULL COMMENT '월 구독 금액 (원)',
  `credits` INT NOT NULL COMMENT '월 지급 크레딧 수',
  `trial_price` INT NULL COMMENT '체험단 비교 가격 (원)',
  `msrp_price` INT NULL COMMENT '정가 (원)',
  `per_unit_price` INT NULL COMMENT '건당 단가 (원)',
  `features` JSON NULL COMMENT '플랜 기능 목록 (JSON 배열)',
  `display_order` INT NOT NULL DEFAULT 0 COMMENT '표시 순서',
  `is_active` TINYINT(1) NOT NULL DEFAULT 1 COMMENT '활성화 여부',
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_subscription_plans_code` (`plan_code`),
  KEY `idx_subscription_plans_active` (`is_active`),
  KEY `idx_subscription_plans_display_order` (`display_order`),
  KEY `idx_subscription_plans_type` (`plan_type`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='구독 플랜 마스터 테이블';