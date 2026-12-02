CREATE TABLE IF NOT EXISTS indicators (
    id VARCHAR(64) PRIMARY KEY,
    code VARCHAR(128) NOT NULL,
    name VARCHAR(255) NOT NULL,
    program_area VARCHAR(100) NOT NULL DEFAULT 'Other'
);

CREATE TABLE IF NOT EXISTS org_units (
    id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    level INTEGER NOT NULL,
    parent_id VARCHAR(64)
);

CREATE TABLE IF NOT EXISTS data_values (
    indicator_id VARCHAR(64) NOT NULL REFERENCES indicators(id),
    org_unit_id VARCHAR(64) NOT NULL REFERENCES org_units(id),
    period VARCHAR(6) NOT NULL,
    value DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (indicator_id, org_unit_id, period)
);

CREATE TABLE IF NOT EXISTS flags (
    id SERIAL PRIMARY KEY,
    org_unit_id VARCHAR(64) NOT NULL REFERENCES org_units(id),
    indicator_id VARCHAR(64) NOT NULL REFERENCES indicators(id),
    period VARCHAR(6) NOT NULL,
    reason TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
