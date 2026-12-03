-- Демо кеңселердің мекенжайын жаңарту (бір рет орындалады). Админ өзгерткен деректерге тимейді.
UPDATE offices
   SET address = 'Астана қ., Есіл ауданы, Мәңгілік Ел даңғылы, 1-үй, 101-кеңсе (үлгі мекенжай)'
 WHERE name = 'InternStudent бас кеңсесі' AND address LIKE '%(демо мекенжай)';

UPDATE offices
   SET address = 'Алматы қ., Алмалы ауданы, Абай даңғылы, 1-үй, 202-кеңсе (үлгі мекенжай)'
 WHERE name = 'Алматы өкілдігі' AND address LIKE '%(демо мекенжай)';

INSERT INTO offices (name, address, latitude, longitude, phone, email)
SELECT 'Шымкент өкілдігі', 'Шымкент қ., Әл-Фараби ауданы, Тәуке хан даңғылы, 1-үй, 303-кеңсе (үлгі мекенжай)',
       42.341700, 69.590100, '+7 (700) 000-00-03', 'shymkent@internstudent.example'
 WHERE NOT EXISTS (SELECT 1 FROM offices WHERE name = 'Шымкент өкілдігі');
