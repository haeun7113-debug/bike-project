CREATE DATABASE IF NOT EXISTS bike_db CHARACTER SET utf8mb4;
USE bike_db;
CREATE TABLE IF NOT EXISTS station_hourly (
 period_start DATETIME NOT NULL, period_end DATETIME NOT NULL,
 region_id VARCHAR(80) NOT NULL, region_name VARCHAR(80) NOT NULL,
 station_id VARCHAR(40) NOT NULL, station_name VARCHAR(255) NOT NULL,
 hour_start DATETIME NOT NULL, checkout_count INT NOT NULL, return_count INT NOT NULL,
 net_outflow_count INT NOT NULL, capacity INT NOT NULL,
 PRIMARY KEY(period_start,period_end,station_id,hour_start)
);
