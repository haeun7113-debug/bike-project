-- Standalone setup for databases that already have users. member_schema.sql also creates sessions.
USE bike_db;

CREATE TABLE IF NOT EXISTS sessions (
    token_hash CHAR(64) PRIMARY KEY,
    user_id BIGINT UNSIGNED NOT NULL,
    csrf_token VARCHAR(100) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at DATETIME NOT NULL,
    revoked_at DATETIME NULL,

    FOREIGN KEY (user_id) REFERENCES users(id),
    INDEX (user_id)
) ENGINE=InnoDB
DEFAULT CHARSET=utf8mb4;