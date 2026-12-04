USE bike_db;

ALTER TABLE users
    ADD COLUMN manager_id BIGINT UNSIGNED NULL AFTER role,
    ADD CONSTRAINT fk_users_manager
        FOREIGN KEY (manager_id) REFERENCES users(id) ON DELETE SET NULL;

CREATE TABLE admin_guard (
    id TINYINT UNSIGNED PRIMARY KEY
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO admin_guard (id) VALUES (1);

CREATE TABLE menus (
    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    code VARCHAR(60) NOT NULL UNIQUE,
    name VARCHAR(100) NOT NULL,
    sort_order INT NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE role_menu_permissions (
    role_code VARCHAR(30) NOT NULL,
    menu_id INT UNSIGNED NOT NULL,
    can_access BOOLEAN NOT NULL DEFAULT FALSE,
    can_read BOOLEAN NOT NULL DEFAULT FALSE,
    can_create BOOLEAN NOT NULL DEFAULT FALSE,
    can_update BOOLEAN NOT NULL DEFAULT FALSE,
    can_download BOOLEAN NOT NULL DEFAULT FALSE,
    can_apply_file BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (role_code, menu_id),
    CONSTRAINT fk_role_menu_permissions_menu
        FOREIGN KEY (menu_id) REFERENCES menus(id) ON DELETE CASCADE,
    INDEX ix_role_menu_permissions_menu (menu_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE admin_audit_log (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    actor_id BIGINT UNSIGNED NULL,
    target_user_id BIGINT UNSIGNED NULL,
    action VARCHAR(40) NOT NULL,
    target_role VARCHAR(30) NULL,
    menu_code VARCHAR(60) NULL,
    function_code VARCHAR(30) NULL,
    old_value TEXT NULL,
    new_value TEXT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_admin_audit_actor
        FOREIGN KEY (actor_id) REFERENCES users(id) ON DELETE SET NULL,
    CONSTRAINT fk_admin_audit_target
        FOREIGN KEY (target_user_id) REFERENCES users(id) ON DELETE SET NULL,
    INDEX ix_admin_audit_created_at (created_at),
    INDEX ix_admin_audit_target (target_user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT IGNORE INTO menus (id, code, name, sort_order, active) VALUES
    (1, 'dashboard', '대시보드', 10, TRUE),
    (2, 'stations', '대여소 조회', 20, TRUE),
    (3, 'comparison', '기간 비교', 30, TRUE),
    (4, 'admin_members', '회원 관리', 40, TRUE),
    (5, 'admin_permissions', '권한·메뉴 관리', 50, TRUE),
    (6, 'data_upload', '집계 결과 업로드', 60, FALSE),
    (7, 'source_data', '원본 데이터 관리', 70, FALSE),
    (8, 'reallocation_requests', '점검 요청 관리', 80, FALSE),
    (9, 'favorites', '관심 대여소', 90, FALSE),
    (10, 'saved_conditions', '저장된 조회 조건', 100, FALSE),
    (11, 'error_download', '오류 CSV 다운로드', 110, FALSE),
    (12, 'faq', 'FAQ', 120, FALSE);

INSERT IGNORE INTO role_menu_permissions
    (role_code, menu_id, can_access, can_read, can_create, can_update, can_download, can_apply_file)
SELECT role_codes.role_code,
       menus.id,
       CASE
           WHEN role_codes.role_code = 'super_admin' THEN TRUE
           WHEN menus.code IN ('dashboard', 'stations', 'comparison') THEN TRUE
           WHEN role_codes.role_code IN ('middle_admin', 'admin') AND menus.code = 'admin_members' THEN TRUE
           ELSE FALSE
       END,
       CASE
           WHEN role_codes.role_code = 'super_admin' THEN TRUE
           WHEN menus.code IN ('dashboard', 'stations', 'comparison') THEN TRUE
           WHEN role_codes.role_code IN ('middle_admin', 'admin') AND menus.code = 'admin_members' THEN TRUE
           ELSE FALSE
       END,
       CASE WHEN role_codes.role_code = 'super_admin' THEN TRUE
            WHEN role_codes.role_code IN ('middle_admin', 'admin') AND menus.code = 'admin_members' THEN TRUE
            ELSE FALSE END,
       CASE WHEN role_codes.role_code = 'super_admin' THEN TRUE
            WHEN role_codes.role_code IN ('middle_admin', 'admin') AND menus.code = 'admin_members' THEN TRUE
            ELSE FALSE END,
       CASE WHEN role_codes.role_code = 'super_admin' THEN TRUE
            WHEN role_codes.role_code IN ('middle_admin', 'admin') AND menus.code = 'admin_members' THEN TRUE
            ELSE FALSE END,
       CASE WHEN role_codes.role_code = 'super_admin' THEN TRUE ELSE FALSE END
FROM (
    SELECT 'super_admin' AS role_code
    UNION ALL SELECT 'middle_admin'
    UNION ALL SELECT 'admin'
    UNION ALL SELECT 'user'
) AS role_codes
CROSS JOIN menus;
