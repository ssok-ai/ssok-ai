-- 구독 플랜 데이터 삽입 SQL
-- 기존 데이터가 있으면 업데이트, 없으면 삽입 (UPSERT)

-- 1. 원고만 플랜 30건
INSERT INTO `subscription_plans` (
    `plan_code`, `plan_type`, `plan_name`, `description`, 
    `amount`, `credits`, `trial_price`, `msrp_price`, `per_unit_price`, 
    `features`, `display_order`, `is_active`
) VALUES (
    'text_only_30',
    'text_only',
    '원고만 플랜 30건',
    '블로그 포스팅에 집중한 기본 플랜',
    79000,
    30,
    450000,
    225000,
    2633,
    JSON_ARRAY('월 30건 원고 작성', 'SEO 최적화', '기본 스타일 템플릿', '이메일 지원', '무제한 수정 요청'),
    1,
    1
) ON DUPLICATE KEY UPDATE
    `plan_type` = VALUES(`plan_type`),
    `plan_name` = VALUES(`plan_name`),
    `description` = VALUES(`description`),
    `amount` = VALUES(`amount`),
    `credits` = VALUES(`credits`),
    `trial_price` = VALUES(`trial_price`),
    `msrp_price` = VALUES(`msrp_price`),
    `per_unit_price` = VALUES(`per_unit_price`),
    `features` = VALUES(`features`),
    `display_order` = VALUES(`display_order`),
    `is_active` = VALUES(`is_active`),
    `updated_at` = CURRENT_TIMESTAMP;

-- 2. 원고만 플랜 60건
INSERT INTO `subscription_plans` (
    `plan_code`, `plan_type`, `plan_name`, `description`, 
    `amount`, `credits`, `trial_price`, `msrp_price`, `per_unit_price`, 
    `features`, `display_order`, `is_active`
) VALUES (
    'text_only_60',
    'text_only',
    '원고만 플랜 60건',
    '블로그 포스팅에 집중한 기본 플랜',
    129000,
    60,
    900000,
    450000,
    2150,
    JSON_ARRAY('월 60건 원고 작성', 'SEO 최적화', '기본 스타일 템플릿', '이메일 지원', '무제한 수정 요청'),
    2,
    1
) ON DUPLICATE KEY UPDATE
    `plan_type` = VALUES(`plan_type`),
    `plan_name` = VALUES(`plan_name`),
    `description` = VALUES(`description`),
    `amount` = VALUES(`amount`),
    `credits` = VALUES(`credits`),
    `trial_price` = VALUES(`trial_price`),
    `msrp_price` = VALUES(`msrp_price`),
    `per_unit_price` = VALUES(`per_unit_price`),
    `features` = VALUES(`features`),
    `display_order` = VALUES(`display_order`),
    `is_active` = VALUES(`is_active`),
    `updated_at` = CURRENT_TIMESTAMP;

-- 3. 원고만 플랜 90건
INSERT INTO `subscription_plans` (
    `plan_code`, `plan_type`, `plan_name`, `description`, 
    `amount`, `credits`, `trial_price`, `msrp_price`, `per_unit_price`, 
    `features`, `display_order`, `is_active`
) VALUES (
    'text_only_90',
    'text_only',
    '원고만 플랜 90건',
    '블로그 포스팅에 집중한 기본 플랜',
    159000,
    90,
    1350000,
    675000,
    1767,
    JSON_ARRAY('월 90건 원고 작성', 'SEO 최적화', '기본 스타일 템플릿', '이메일 지원', '무제한 수정 요청'),
    3,
    1
) ON DUPLICATE KEY UPDATE
    `plan_type` = VALUES(`plan_type`),
    `plan_name` = VALUES(`plan_name`),
    `description` = VALUES(`description`),
    `amount` = VALUES(`amount`),
    `credits` = VALUES(`credits`),
    `trial_price` = VALUES(`trial_price`),
    `msrp_price` = VALUES(`msrp_price`),
    `per_unit_price` = VALUES(`per_unit_price`),
    `features` = VALUES(`features`),
    `display_order` = VALUES(`display_order`),
    `is_active` = VALUES(`is_active`),
    `updated_at` = CURRENT_TIMESTAMP;

-- 4. 프리미엄 플랜 30건
INSERT INTO `subscription_plans` (
    `plan_code`, `plan_type`, `plan_name`, `description`, 
    `amount`, `credits`, `trial_price`, `msrp_price`, `per_unit_price`, 
    `features`, `display_order`, `is_active`
) VALUES (
    'premium_30',
    'premium',
    '프리미엄 플랜 30건',
    '원고 + 이미지 + 유튜브 + GIF까지!',
    129000,
    30,
    600000,
    300000,
    4300,
    JSON_ARRAY('월 30건 원고 작성', 'AI 이미지 생성 (건당 5장)', '유튜브 콘텐츠 추출', 'GIF 애니메이션 생성', '고급 SEO 최적화', '우선 고객 지원', '무제한 수정 요청'),
    4,
    1
) ON DUPLICATE KEY UPDATE
    `plan_type` = VALUES(`plan_type`),
    `plan_name` = VALUES(`plan_name`),
    `description` = VALUES(`description`),
    `amount` = VALUES(`amount`),
    `credits` = VALUES(`credits`),
    `trial_price` = VALUES(`trial_price`),
    `msrp_price` = VALUES(`msrp_price`),
    `per_unit_price` = VALUES(`per_unit_price`),
    `features` = VALUES(`features`),
    `display_order` = VALUES(`display_order`),
    `is_active` = VALUES(`is_active`),
    `updated_at` = CURRENT_TIMESTAMP;

-- 5. 프리미엄 플랜 60건
INSERT INTO `subscription_plans` (
    `plan_code`, `plan_type`, `plan_name`, `description`, 
    `amount`, `credits`, `trial_price`, `msrp_price`, `per_unit_price`, 
    `features`, `display_order`, `is_active`
) VALUES (
    'premium_60',
    'premium',
    '프리미엄 플랜 60건',
    '원고 + 이미지 + 유튜브 + GIF까지!',
    159000,
    60,
    1200000,
    600000,
    2650,
    JSON_ARRAY('월 60건 원고 작성', 'AI 이미지 생성 (건당 5장)', '유튜브 콘텐츠 추출', 'GIF 애니메이션 생성', '고급 SEO 최적화', '우선 고객 지원', '무제한 수정 요청'),
    5,
    1
) ON DUPLICATE KEY UPDATE
    `plan_type` = VALUES(`plan_type`),
    `plan_name` = VALUES(`plan_name`),
    `description` = VALUES(`description`),
    `amount` = VALUES(`amount`),
    `credits` = VALUES(`credits`),
    `trial_price` = VALUES(`trial_price`),
    `msrp_price` = VALUES(`msrp_price`),
    `per_unit_price` = VALUES(`per_unit_price`),
    `features` = VALUES(`features`),
    `display_order` = VALUES(`display_order`),
    `is_active` = VALUES(`is_active`),
    `updated_at` = CURRENT_TIMESTAMP;

-- 6. 프리미엄 플랜 90건
INSERT INTO `subscription_plans` (
    `plan_code`, `plan_type`, `plan_name`, `description`, 
    `amount`, `credits`, `trial_price`, `msrp_price`, `per_unit_price`, 
    `features`, `display_order`, `is_active`
) VALUES (
    'premium_90',
    'premium',
    '프리미엄 플랜 90건',
    '원고 + 이미지 + 유튜브 + GIF까지!',
    199000,
    90,
    1800000,
    900000,
    2211,
    JSON_ARRAY('월 90건 원고 작성', 'AI 이미지 생성 (건당 5장)', '유튜브 콘텐츠 추출', 'GIF 애니메이션 생성', '고급 SEO 최적화', '우선 고객 지원', '무제한 수정 요청'),
    6,
    1
) ON DUPLICATE KEY UPDATE
    `plan_type` = VALUES(`plan_type`),
    `plan_name` = VALUES(`plan_name`),
    `description` = VALUES(`description`),
    `amount` = VALUES(`amount`),
    `credits` = VALUES(`credits`),
    `trial_price` = VALUES(`trial_price`),
    `msrp_price` = VALUES(`msrp_price`),
    `per_unit_price` = VALUES(`per_unit_price`),
    `features` = VALUES(`features`),
    `display_order` = VALUES(`display_order`),
    `is_active` = VALUES(`is_active`),
    `updated_at` = CURRENT_TIMESTAMP;

-- 삽입 결과 확인
SELECT 
    plan_code,
    plan_name,
    amount,
    credits,
    is_active,
    display_order
FROM subscription_plans
ORDER BY display_order;

