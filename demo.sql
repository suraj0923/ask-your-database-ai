CREATE TABLE activity(site text, payer text, visits integer, early integer);
INSERT INTO activity VALUES ('North','Public',100,11), ('North','Private',200,15),
('South','Public',150,18), ('South','Private',75,9);
CREATE ROLE portfolio_reader LOGIN;
GRANT SELECT ON activity TO portfolio_reader;
