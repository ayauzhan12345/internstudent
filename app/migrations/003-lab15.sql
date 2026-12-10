-- 15-лаба: MVP-ді жариялау және алғашқы клиенттерді тарту.
-- Қолданба іске қосылғанда бір рет орындалады (db.migrate). Бұрынғы деректерге тимейді.

-- Жинау кезеңі (бір ғана жол). Админ панеліндегі «Lab 15» бетінде толтырылады.
CREATE TABLE IF NOT EXISTS lab15_campaign (
    id         SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    variant    CHAR(1)      NOT NULL CHECK (variant IN ('A', 'B')),
    starts_at  TIMESTAMPTZ  NOT NULL,
    ends_at    TIMESTAMPTZ  NOT NULL,
    audience   VARCHAR(300) NOT NULL DEFAULT '',
    channel    VARCHAR(300) NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CHECK (ends_at > starts_at)
);

-- Есепке кірмейтін аккаунттар: топ мүшесі, тест, қайталанған, бот, жасанды.
CREATE TABLE IF NOT EXISTS lab15_excluded (
    user_id    BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    reason     VARCHAR(12) NOT NULL CHECK (reason IN ('team', 'test', 'duplicate', 'bot', 'fake')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Жазба сайт формасы арқылы жасалғанын белгілейді. Бұрынғы жолдар және psql арқылы
-- қолмен енгізілген жолдар false болып қалады, сондықтан санға кірмейді.
ALTER TABLE users            ADD COLUMN IF NOT EXISTS via_site BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE survey_responses ADD COLUMN IF NOT EXISTS via_site BOOLEAN NOT NULL DEFAULT false;

-- Б нұсқасы: MVP туралы нақты сұрақтар.
ALTER TABLE survey_responses ADD COLUMN IF NOT EXISTS useful  TEXT;
ALTER TABLE survey_responses ADD COLUMN IF NOT EXISTS unclear TEXT;
ALTER TABLE survey_responses ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS survey_responses_user_idx ON survey_responses (user_id);

-- Кезең ішінде тіркелген аккаунттар және әрқайсысы неге санға кірмейтіні (skip_reason).
-- skip_reason бос болса, аккаунт А нұсқасы бойынша жарамды.
CREATE OR REPLACE VIEW lab15_candidates AS
SELECT u.id AS user_id, u.role, u.created_at,
       CASE
           WHEN u.role = 'admin'      THEN 'admin'
           WHEN x.reason IS NOT NULL  THEN x.reason
           WHEN NOT u.via_site        THEN 'manual'
           WHEN u.email ~* '(@lab\.local|\.example|\.test|\.invalid|\.localhost)$' THEN 'test'
       END AS skip_reason
  FROM users u
  JOIN lab15_campaign c ON u.created_at >= c.starts_at AND u.created_at < c.ends_at
  LEFT JOIN lab15_excluded x ON x.user_id = u.id;

-- А нұсқасы: кезең ішінде сайт арқылы алғаш тіркелген жарамды аккаунттар.
CREATE OR REPLACE VIEW lab15_valid_signups AS
SELECT user_id, role, created_at
  FROM lab15_candidates
 WHERE skip_reason IS NULL;

-- Б нұсқасы: жарамды аккаунттың кезең ішінде сайт арқылы жіберген мазмұнды пікірі.
-- Бір аккаунт бір рет қана есептеледі (DISTINCT ON user_id).
CREATE OR REPLACE VIEW lab15_valid_feedback AS
SELECT DISTINCT ON (s.user_id) s.user_id, s.id AS response_id, s.created_at
  FROM survey_responses s
  JOIN lab15_campaign c ON s.created_at >= c.starts_at AND s.created_at < c.ends_at
  JOIN lab15_valid_signups v ON v.user_id = s.user_id
 WHERE s.via_site
   AND greatest(char_length(btrim(coalesce(s.useful, ''))),
                char_length(btrim(coalesce(s.unclear, '')))) >= 10
 ORDER BY s.user_id, s.created_at;
