-- Six payouts waiting. Three are over 10,000, and ask for a step-up; two of those are over
-- 20,000, which Vantage's provider turns down (idp/api/idp.yaml: two approvers).
INSERT INTO payout (id, payee, amount) VALUES
  ('p-1', 'Bean Brothers',      4200),
  ('p-2', 'Roastworks GmbH',   18500),
  ('p-3', 'Kettle & Co',        9990),
  ('p-4', 'Harbour Freight',   26000),
  ('p-5', 'Milk Run Dairy',     1350),
  ('p-6', 'Green Bean Imports', 41000);
