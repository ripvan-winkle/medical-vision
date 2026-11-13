\set ON_ERROR_STOP on
CREATE TABLE IF NOT EXISTS v00_probe (marker text PRIMARY KEY);
INSERT INTO v00_probe (marker) VALUES ('vision-v00-isolation-probe') ON CONFLICT DO NOTHING;
SELECT marker FROM v00_probe WHERE marker = 'vision-v00-isolation-probe';
