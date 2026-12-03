-- Компанияның «Жұмыс орны» беті: мәліметтер мен фотолар.
-- Қолданба іске қосылғанда бір рет қана орындалады (db.migrate), қолмен ештеңе істеудің керегі жоқ.

CREATE TABLE IF NOT EXISTS companies (
    id         BIGSERIAL PRIMARY KEY,
    slug       VARCHAR(140) UNIQUE NOT NULL,
    name       VARCHAR(160) NOT NULL,
    -- бос болса: демо компания; әр компания аккаунтына бір ғана бет
    owner_id   BIGINT UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    city       VARCHAR(80)   NOT NULL DEFAULT '',
    address    VARCHAR(240)  NOT NULL DEFAULT '',
    hours      VARCHAR(120)  NOT NULL DEFAULT '',
    about      VARCHAR(2000) NOT NULL DEFAULT '',
    amenities  VARCHAR(800)  NOT NULL DEFAULT '',
    moderation VARCHAR(12)   NOT NULL DEFAULT 'pending'
               CHECK (moderation IN ('pending', 'approved', 'rejected')),
    created_at TIMESTAMPTZ   NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS companies_demo_name_idx ON companies (name) WHERE owner_id IS NULL;

-- Жүктелген фото data бағанында (екі web контейнері де, standby де көреді); үлгі фото url сілтемесімен.
CREATE TABLE IF NOT EXISTS company_photos (
    id         BIGSERIAL PRIMARY KEY,
    company_id BIGINT NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    kind       VARCHAR(10)  NOT NULL CHECK (kind IN ('outside', 'inside', 'workplace')),
    caption    VARCHAR(200) NOT NULL,
    url        TEXT,
    data       BYTEA,
    is_sample  BOOLEAN NOT NULL DEFAULT false,
    moderation VARCHAR(12)  NOT NULL DEFAULT 'pending'
               CHECK (moderation IN ('pending', 'approved', 'rejected')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK ((url IS NULL) <> (data IS NULL))
);
CREATE INDEX IF NOT EXISTS company_photos_company_idx ON company_photos (company_id, moderation);

-- Демо компаниялар (ойдан алынған)
INSERT INTO companies (slug, name, city, address, hours, about, amenities, moderation) VALUES
('qadam-soft', 'Qadam Soft (демо)', 'Астана', 'Астана қ., Нұра ауданы, Тұран даңғылы, 1-үй (үлгі мекенжай)', 'Дүйсенбі–жұма, 09:00–18:00', 'Қазақстандық бизнеске веб-сервистер жасайтын шағын әзірлеу командасы. Стажёрлар нақты жобаның бір бөлігін тәлімгермен бірге орындайды.', E'Әр стажёрға жеке тәлімгер\nНоутбук пен монитор беріледі\nАс үй және демалыс бұрышы\nАпта сайынғы код талқылау', 'approved'),
('dala-analytics', 'Dala Analytics (демо)', 'Алматы', 'Алматы қ., Бостандық ауданы, Сәтпаев көшесі, 1-үй (үлгі мекенжай)', 'Дүйсенбі–жұма, 10:00–19:00', 'Сату және клиент деректерін талдап, компанияларға есеп дайындайтын топ. Стажёрлар көбіне қашықтан жұмыс істейді, кеңсеге кездесуге келеді.', E'Қашықтан жұмыс істеуге болады\nSQL бойынша ішкі сабақтар\nКездесу бөлмелері\nИкемді кесте', 'approved'),
('boyau-studio', 'Boyau Studio (демо)', 'Алматы', 'Алматы қ., Медеу ауданы, Достық даңғылы, 1-үй (үлгі мекенжай)', 'Дүйсенбі–жұма, 10:00–18:00', 'Мобильді қосымшалар мен брендтердің дизайнымен айналысатын студия. Стажёр пайдаланушы зерттеуінен прототипке дейінгі жолға қатысады.', E'Лофт стиліндегі ашық студия\nАптасына екі рет дизайн-шолу\nКофе-бұрыш\nПортфолиоға арналған кейс', 'approved'),
('samal-media', 'Samal Media (демо)', 'Шымкент', 'Шымкент қ., Еңбекші ауданы, Төле би көшесі, 1-үй (үлгі мекенжай)', 'Дүйсенбі–жұма, 09:00–18:00', 'Әлеуметтік желілердегі контент пен жарнаманы жүргізетін агенттік. Стажёрлар контент-жоспар жасап, жарнама нәтижесін талдайды.', E'Контент түсіруге арналған аймақ\nНақты жарнама бюджетімен жұмыс\nДемалыс аймағы\nТәжірибе соңында сертификат', 'approved'),
('orda-finance', 'Orda Finance (демо)', 'Қарағанды', 'Қарағанды қ., Қазыбек би ауданы, Бұқар жырау даңғылы, 1-үй (үлгі мекенжай)', 'Дүйсенбі–жұма, 09:00–18:00', 'Шағын және орта бизнеске бухгалтерлік қызмет көрсететін компания. Стажёрлар құжаттармен жұмыс істеуді және бюджет есебін үйренеді.', E'Өндірістік практикаға жарайды\nЖетекшінің жазбаша пікірі\nКездесу бөлмесі\nАс үй', 'approved')
ON CONFLICT DO NOTHING;

-- Үлгі фотолар: Unsplash (тегін лицензия), сайтта «үлгі фото» деп белгіленеді
INSERT INTO company_photos (company_id, kind, caption, url, is_sample, moderation)
SELECT c.id, v.kind, v.caption, v.url, true, 'approved'
FROM (VALUES
('qadam-soft', 'outside', 'Кеңсе орналасқан бизнес-орталық', 'https://images.unsplash.com/photo-1621831337128-35676ca30868'),
('qadam-soft', 'inside', 'Ашық кеңсе: жұмыс аймағы мен демалыс бұрышы', 'https://images.unsplash.com/photo-1556761175-4b46a572b786'),
('qadam-soft', 'workplace', 'Әзірлеушілер тапсырманы бір үстелде талқылайды', 'https://images.unsplash.com/photo-1556761175-b413da4baf72'),
('dala-analytics', 'outside', 'Кеңсе орналасқан ғимарат', 'https://images.unsplash.com/photo-1709497197725-2e97c76b31d0'),
('dala-analytics', 'inside', 'Дәліз және шыны қабырғалы бөлмелер', 'https://images.unsplash.com/photo-1497366754035-f200968a6e72'),
('dala-analytics', 'workplace', 'Талдаушылардың жұмыс орындары', 'https://images.unsplash.com/photo-1577412647305-991150c7d163'),
('boyau-studio', 'outside', 'Студия орналасқан ғимарат', 'https://images.unsplash.com/photo-1543892607-04657ef3a279'),
('boyau-studio', 'inside', 'Лофт стиліндегі студияның ішкі көрінісі', 'https://images.unsplash.com/photo-1559136555-9303baea8ebd'),
('boyau-studio', 'workplace', 'Дизайнерлердің жұмыс үстелдері', 'https://images.unsplash.com/photo-1498409785966-ab341407de6e'),
('samal-media', 'outside', 'Бизнес-орталықтың сыртқы көрінісі', 'https://images.unsplash.com/photo-1624213012413-fda54df1810f'),
('samal-media', 'inside', 'Демалыс және кездесу аймағы', 'https://images.unsplash.com/photo-1774953037913-af0cf688491a'),
('samal-media', 'workplace', 'Контент командасының жұмыс аймағы', 'https://images.unsplash.com/photo-1606857521015-7f9fcf423740'),
('orda-finance', 'outside', 'Кеңсе ғимараты, кешкі көрініс', 'https://images.unsplash.com/photo-1760246964044-1384f71665b9'),
('orda-finance', 'inside', 'Кездесу бөлмесі', 'https://images.unsplash.com/photo-1497366811353-6870744d04b2'),
('orda-finance', 'workplace', 'Бухгалтерия бөлімінің жұмыс орындары', 'https://images.unsplash.com/photo-1631193816258-28b44b21e78b')
) AS v(slug, kind, caption, url)
JOIN companies c ON c.slug = v.slug AND c.owner_id IS NULL
WHERE NOT EXISTS (SELECT 1 FROM company_photos p WHERE p.company_id = c.id);

-- Вакансия суреттері: тек бастапқы сызбалар ауыстырылады, өзіңіз қойған суретке тимейді
UPDATE products SET image_url = 'https://images.unsplash.com/photo-1551434678-e076c223a692' WHERE slug = 'python-backend-intern' AND image_url LIKE '/static/img/%';
UPDATE products SET image_url = 'https://images.unsplash.com/photo-1580894908361-967195033215' WHERE slug = 'frontend-intern' AND image_url LIKE '/static/img/%';
UPDATE products SET image_url = 'https://images.unsplash.com/photo-1763038311036-6d18805537e5' WHERE slug = 'data-analyst-intern' AND image_url LIKE '/static/img/%';
UPDATE products SET image_url = 'https://images.unsplash.com/photo-1532619675605-1ede6c2ed2b0' WHERE slug = 'ux-design-intern' AND image_url LIKE '/static/img/%';
UPDATE products SET image_url = 'https://images.unsplash.com/photo-1572021335469-31706a17aaef' WHERE slug = 'digital-marketing-intern' AND image_url LIKE '/static/img/%';
UPDATE products SET image_url = 'https://images.unsplash.com/photo-1664575603992-0f17b771dd91' WHERE slug = 'finance-intern' AND image_url LIKE '/static/img/%';
UPDATE products SET image_url = CASE category
    WHEN 'it' THEN 'https://images.unsplash.com/photo-1602992708529-c9fdb12905c9'
    WHEN 'data' THEN 'https://images.unsplash.com/photo-1551288049-bebda4e38f71'
    WHEN 'design' THEN 'https://images.unsplash.com/photo-1494707861893-db7ffafa91af'
    WHEN 'marketing' THEN 'https://images.unsplash.com/photo-1758691736934-e5d6d0c7f875'
    WHEN 'finance' THEN 'https://images.unsplash.com/photo-1626266061368-46a8f578ddd6'
    WHEN 'hr' THEN 'https://images.unsplash.com/photo-1698047682091-782b1e5c6536'
    ELSE image_url END
 WHERE image_url LIKE '/static/img/%' OR image_url IS NULL;
