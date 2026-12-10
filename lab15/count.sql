-- Lab 15: нәтижені PostgreSQL primary дерекқорында тексеру.
-- READ ONLY транзакция: ештеңе өзгертпейді. Жеке дерек (аты-жөні, email, телефон, пікір мәтіні) шықпайды.
-- Іске қосу:  sh lab15/lab15.sh count
\pset footer off
\pset null '—'
BEGIN TRANSACTION READ ONLY;
SET LOCAL TIME ZONE INTERVAL '+05:00' HOUR TO MINUTE;

\echo '== 1. Сервер: primary болуы керек (in_recovery = f) =='
SELECT current_database() AS db, pg_is_in_recovery() AS in_recovery,
       date_trunc('second', now()) AS checked_at_utc_plus_5;

\echo '== 2. Жинау кезеңі (уақыт UTC+05:00) =='
SELECT variant, starts_at, ends_at, audience, channel, date_trunc('second', updated_at) AS updated_at
  FROM lab15_campaign;

\echo '== 3. А нұсқасы: кезең ішінде сайт арқылы алғаш тіркелген жарамды аккаунттар =='
SELECT count(*) AS valid_signups, count(*) FILTER (WHERE u.role = 'user') AS students,
       count(*) FILTER (WHERE u.role = 'employer') AS companies
  FROM users u
  JOIN lab15_campaign c ON u.created_at >= c.starts_at AND u.created_at < c.ends_at
 WHERE u.role <> 'admin'                                   -- әкімші санға кірмейді
   AND u.via_site                                          -- тек сайттағы тіркелу формасы арқылы
   AND u.email !~* '(@lab\.local|\.example|\.test|\.invalid|\.localhost)$'   -- тест поштасы
   AND NOT EXISTS (SELECT 1 FROM lab15_excluded x WHERE x.user_id = u.id);  -- топ мүшесі, тест, қайталанған

\echo '== 4. Б нұсқасы: кезең ішіндегі бос емес пікірлер, клиент идентификаторы бойынша бірегей =='
SELECT count(DISTINCT s.user_id) AS valid_feedback_users
  FROM survey_responses s
  JOIN lab15_campaign c ON s.created_at >= c.starts_at AND s.created_at < c.ends_at
  JOIN users u ON u.id = s.user_id                         -- қонақ пікірі (user_id бос) кірмейді
              AND u.created_at >= c.starts_at AND u.created_at < c.ends_at
 WHERE s.via_site AND u.via_site AND u.role <> 'admin'
   AND u.email !~* '(@lab\.local|\.example|\.test|\.invalid|\.localhost)$'
   AND NOT EXISTS (SELECT 1 FROM lab15_excluded x WHERE x.user_id = u.id)
   AND greatest(char_length(btrim(coalesce(s.useful, ''))),
                char_length(btrim(coalesce(s.unclear, '')))) >= 10;  -- бос/мазмұнсыз пікір кірмейді

\echo '== 5. Кезеңде тіркелген аккаунттар: есептелгені және шығарылғаны (себебі бойынша) =='
SELECT coalesce(skip_reason, 'counted') AS status, count(*) AS accounts
  FROM lab15_candidates GROUP BY 1 ORDER BY 1;

\echo '== 6. Кезеңдегі пікірлер: есептелгені және шығарылғаны (себебі бойынша) =='
SELECT status, count(*) AS responses FROM (
  SELECT CASE
           WHEN s.user_id IS NULL THEN 'guest'
           WHEN NOT s.via_site THEN 'manual'
           WHEN NOT EXISTS (SELECT 1 FROM lab15_valid_signups v WHERE v.user_id = s.user_id) THEN 'account_not_counted'
           WHEN greatest(char_length(btrim(coalesce(s.useful, ''))),
                         char_length(btrim(coalesce(s.unclear, '')))) < 10 THEN 'empty_or_short'
           WHEN EXISTS (SELECT 1 FROM lab15_valid_feedback f WHERE f.response_id = s.id) THEN 'counted'
           ELSE 'repeat_same_account'
         END AS status
    FROM survey_responses s
    JOIN lab15_campaign c ON s.created_at >= c.starts_at AND s.created_at < c.ends_at) t
 GROUP BY 1 ORDER BY 1;

\echo '== 7. Аты-жөні немесе телефоны бірдей жарамды аккаунттар (қайталануы мүмкін, тексеру керек) =='
SELECT count(*) AS possible_duplicates FROM (
  SELECT count(*) OVER (PARTITION BY lower(regexp_replace(btrim(u.full_name), '\s+', ' ', 'g'))) AS same_name,
         count(*) OVER (PARTITION BY right(regexp_replace(coalesce(u.phone, ''), '\D', '', 'g'), 10)) AS same_phone,
         char_length(right(regexp_replace(coalesce(u.phone, ''), '\D', '', 'g'), 10)) AS phone_len
    FROM lab15_valid_signups v JOIN users u ON u.id = v.user_id) t
 WHERE same_name > 1 OR (phone_len = 10 AND same_phone > 1);

\echo '== 8. Қайта тексеру: дерекқор көріністері 3 және 4-тармақпен бірдей сан беруі керек =='
SELECT (SELECT count(*) FROM lab15_valid_signups) AS signups_view,
       (SELECT count(*) FROM lab15_valid_feedback) AS feedback_view;
COMMIT;
