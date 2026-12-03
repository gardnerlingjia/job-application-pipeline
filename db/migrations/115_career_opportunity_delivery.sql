-- Additive evidence and review records; legacy assessments/operator decisions untouched.
CREATE TABLE IF NOT EXISTS career_detail_observations (
 id BIGSERIAL PRIMARY KEY,
 vacancy_id BIGINT NOT NULL REFERENCES career_discovery_vacancies(id),
 observed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 status TEXT NOT NULL,
 source_url TEXT,
 description TEXT NOT NULL DEFAULT '',
 content_hash TEXT,
 evidence JSONB NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS career_detail_latest ON career_detail_observations(vacancy_id,id DESC);
CREATE TABLE IF NOT EXISTS career_opportunity_reviews (
 id BIGSERIAL PRIMARY KEY,
 vacancy_id BIGINT NOT NULL REFERENCES career_discovery_vacancies(id),
 detail_id BIGINT REFERENCES career_detail_observations(id),
 fingerprint TEXT NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 payload JSONB NOT NULL
);
-- Preview upgrade: a genuine return to earlier content is a new revision, while
-- repeated unchanged runs are suppressed by comparing the latest fingerprint.
ALTER TABLE career_opportunity_reviews
 DROP CONSTRAINT IF EXISTS career_opportunity_reviews_vacancy_id_fingerprint_key;
CREATE TABLE IF NOT EXISTS career_opportunity_actions (
 id BIGSERIAL PRIMARY KEY,
 review_id BIGINT NOT NULL REFERENCES career_opportunity_reviews(id),
 action TEXT NOT NULL CHECK(action IN ('reviewed','investigating','dismissed','applied')),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS career_delivery_runs (
 id BIGSERIAL PRIMARY KEY,
 started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 completed_at TIMESTAMPTZ,
 payload JSONB NOT NULL DEFAULT '{}'
);
