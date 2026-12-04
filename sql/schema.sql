-- Smart Agriculture Decision Support System - MySQL Schema (MySQL 8.0+)
-- No login or user-credential tables required (direct farmer access).

CREATE DATABASE IF NOT EXISTS smart_agriculture
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE smart_agriculture;

CREATE TABLE IF NOT EXISTS location_directory (
    id INT AUTO_INCREMENT PRIMARY KEY,
    state VARCHAR(80) NOT NULL,
    district VARCHAR(80) NOT NULL,
    town_or_village VARCHAR(120) NOT NULL,
    pincode VARCHAR(10) NOT NULL,
    latitude DECIMAL(9, 6) NOT NULL,
    longitude DECIMAL(9, 6) NOT NULL,
    typical_soil_type VARCHAR(40) DEFAULT 'loamy',
    INDEX idx_loc_state_district (state, district),
    INDEX idx_loc_pincode (pincode),
    INDEX idx_loc_town (town_or_village)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS mandis (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    state VARCHAR(80) NOT NULL,
    district VARCHAR(80) NOT NULL,
    town_or_village VARCHAR(120) NOT NULL,
    pincode VARCHAR(10) NOT NULL,
    address VARCHAR(255) NOT NULL,
    latitude DECIMAL(9, 6) NOT NULL,
    longitude DECIMAL(9, 6) NOT NULL,
    market_type VARCHAR(60) DEFAULT 'APMC Regulated Mandi',
    contact_phone VARCHAR(30) DEFAULT '',
    UNIQUE KEY uq_mandi_name_dist (name, district, state),
    INDEX idx_mandi_state_dist (state, district)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS mandi_prices (
    id INT AUTO_INCREMENT PRIMARY KEY,
    mandi_id INT NOT NULL,
    commodity VARCHAR(80) NOT NULL,
    price_date DATE NOT NULL,
    observed_at DATETIME NOT NULL,
    min_price DECIMAL(10, 2) NOT NULL,
    max_price DECIMAL(10, 2) NOT NULL,
    modal_price DECIMAL(10, 2) NOT NULL,
    unit VARCHAR(30) NOT NULL DEFAULT 'INR/quintal',
    data_source VARCHAR(100) NOT NULL DEFAULT 'mysql_stored',
    is_live TINYINT(1) NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_mandi_prices_mandi
        FOREIGN KEY (mandi_id) REFERENCES mandis(id) ON DELETE CASCADE,
    INDEX idx_mp_commodity_date (commodity, price_date),
    INDEX idx_mp_mandi_commodity (mandi_id, commodity)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS historical_prices (
    id INT AUTO_INCREMENT PRIMARY KEY,
    price_date DATE NOT NULL,
    crop VARCHAR(80) NOT NULL,
    state VARCHAR(80) NOT NULL,
    district VARCHAR(80) NOT NULL,
    market VARCHAR(150) NOT NULL,
    min_price DECIMAL(10, 2) NOT NULL,
    max_price DECIMAL(10, 2) NOT NULL,
    modal_price DECIMAL(10, 2) NOT NULL,
    unit VARCHAR(30) NOT NULL DEFAULT 'INR/quintal',
    data_source VARCHAR(100) NOT NULL DEFAULT 'mysql_stored',
    INDEX idx_hp_crop_state_date (crop, state, price_date),
    INDEX idx_hp_district (district)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS fertilizer_shops (
    id INT AUTO_INCREMENT PRIMARY KEY,
    shop_name VARCHAR(160) NOT NULL,
    shop_type VARCHAR(80) NOT NULL,
    state VARCHAR(80) NOT NULL,
    district VARCHAR(80) NOT NULL,
    town_or_village VARCHAR(120) NOT NULL,
    pincode VARCHAR(10) NOT NULL,
    address VARCHAR(255) NOT NULL,
    latitude DECIMAL(9, 6) NOT NULL,
    longitude DECIMAL(9, 6) NOT NULL,
    phone VARCHAR(30) DEFAULT '',
    timings VARCHAR(100) DEFAULT '9:00 AM - 6:00 PM (Mon-Sat)',
    available_fertilizers TEXT NOT NULL,
    supports_organic TINYINT(1) NOT NULL DEFAULT 1,
    UNIQUE KEY uq_shop_name_pin (shop_name, pincode),
    INDEX idx_fs_state_dist (state, district)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS prediction_history (
    id INT AUTO_INCREMENT PRIMARY KEY,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    state VARCHAR(80) DEFAULT '',
    district VARCHAR(80) DEFAULT '',
    village_or_pin VARCHAR(120) DEFAULT '',
    soil_type VARCHAR(40) DEFAULT 'loamy',
    N DECIMAL(8, 2) NOT NULL,
    P DECIMAL(8, 2) NOT NULL,
    K DECIMAL(8, 2) NOT NULL,
    ph DECIMAL(4, 2) NOT NULL,
    temperature DECIMAL(6, 2) NOT NULL,
    humidity DECIMAL(6, 2) NOT NULL,
    rainfall DECIMAL(8, 2) NOT NULL,
    land_area_ha DECIMAL(8, 2) DEFAULT 1.0,
    recommended_crop VARCHAR(80) NOT NULL,
    confidence DECIMAL(6, 4) NOT NULL,
    reliable TINYINT(1) NOT NULL DEFAULT 1,
    top3_json TEXT NOT NULL,
    estimated_cost_inr DECIMAL(12, 2) DEFAULT NULL,
    estimated_profit_inr DECIMAL(12, 2) DEFAULT NULL,
    notes VARCHAR(255) DEFAULT ''
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
