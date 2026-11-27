# InternStudent

Студенттер мен компанияларды байланыстыратын тәжірибе платформасы (10–13 зертханалық жұмыстар).

```
Интернет → trycloudflare.com → cloudflared ─┐
Браузер  → https://lab.local ───────────────┴→ Nginx → web / web_replica → PostgreSQL primary ⇒ standby
```

## 1. Іске қосу (Mac)

1. Ескі туннель терминалында `Ctrl+C` басыңыз.
2. Ескі жоба папкасында `docker compose down` орындаңыз (`-v` жазбаңыз, сонда ескі деректер өшпейді).
3. Осы папкада:

```bash
sh setup.sh                      # .env және сертификат жасайды, админ құпиясөзін көрсетеді
echo "127.0.0.1 lab.local" | sudo tee -a /etc/hosts
docker compose up -d --build
docker compose ps                # барлығы healthy болуы керек (cloudflared-та healthcheck жоқ)
```

4. `https://lab.local` ашыңыз. Self-signed сертификат ескертуі қалыпты: Safari-де
   "Show Details → visit this website", Chrome-да "Advanced → Proceed".
5. Интернет сілтемесі:

```bash
docker compose logs cloudflared | grep trycloudflare
```

Cloudflared-ты бөлек іске қосудың қажеті жоқ. Mac ұйықтап кетсе немесе контейнер тоқтаса, сілтеме өшеді не өзгереді.

## 2. Аккаунттар

| Рөл | Қалай жасалады |
|---|---|
| Әкімші | `.env` ішіндегі `ADMIN_EMAIL`, `ADMIN_PASSWORD` (`grep ADMIN .env`) |
| Студент | «Тіркелу» |
| Компания | «Тіркелу → Компания» |

Компания вакансиясы **Админ панелі → Вакансиялар → Жариялау** басылғаннан кейін көрінеді.

## 3. Өзіңіз толтыратын деректер

- **Телефон мен мекенжай** демо түрінде: Админ → Кеңселер → Өңдеу.
- **GitHub сілтемесі:** `.env` ішіне `GITHUB_URL=https://github.com/...` жазып,
  `docker compose up -d && docker compose restart nginx`.
- **Жоба паспорты:** Админ → Жоба паспорты. «Сұхбат нәтижесі» бөлімін нақты 5 адаммен
  сөйлескеннен кейін жазыңыз. TAM/SAM/SOM ішіндегі 40% және 1% жорамал.
- Демо компаниялар мен вакансиялар ойдан алынған, "(демо)" деп белгіленген.

## 4. Тексеру және скриншоттар

`sh check.sh` негізгі тексерулердің бәрін бірден шығарады.

### 10-лаба: primary / standby

```bash
docker compose -f compose.yml -f compose.dev.yml up -d   # http://localhost:8082 ашылады
docker compose restart nginx
```

- Сайт арқылы кемінде 3 жазба қосыңыз (басты беттегі форма немесе вакансия).
- `docker compose exec postgres_primary psql -U appuser -d projectdb -c "SELECT pg_is_in_recovery();"` → `f`
- `docker compose exec postgres_standby psql -U appuser -d projectdb -c "SELECT pg_is_in_recovery();"` → `t`
- `docker compose exec postgres_primary psql -U appuser -d projectdb -c "SELECT client_addr,state,sync_state FROM pg_stat_replication;"` → `streaming`
- `docker compose exec postgres_standby psql -U appuser -d projectdb -c "SELECT id,name FROM feedback;"`
- Read-only: `docker compose exec postgres_standby psql -U appuser -d projectdb -c "INSERT INTO feedback(name,contact,message) VALUES('a','b','c');"` → қате шығуы керек

**Ақау сынағы**

```bash
docker compose stop postgres_standby
# сайттан тағы 2 жазба қосыңыз, primary-ден SELECT жасаңыз
docker compose start postgres_standby
# standby-ден SELECT: жаңа жазбалар көрінеді
```

Standby тоқтағанда сайт primary-ден оқиды және оны бет астында жазады. `/health` бұл кезде 503 қайтарады.

Тексеру біткен соң қосымша порттарды жабу: `docker compose up -d && docker compose restart nginx`.

### 11-лаба: пайдаланушы және админ

Скриншоттар: басты бет, тіркелу, каталог, вакансия беті, сауалнама, байланыс пен карта, админ бөлімдері.
Студент аккаунтымен `/admin` ашсаңыз, 403 шығады.

```bash
docker compose exec postgres_primary psql -U appuser -d projectdb -c "SELECT email, role, left(password_hash,30) FROM users;"
```

Қосымша балл: бағыт пен іздеу, сауалнаманы CSV-ге экспорттау, репликация кідірісі (Админ → Шолу), `/health`.

### 12-лаба: Nginx, HTTPS, масштабтау

```bash
docker compose exec nginx nginx -t
curl -I http://lab.local                       # 301
curl -kI https://lab.local/static/style.css    # 200, Server: nginx, Cache-Control
curl -k https://lab.local/nginx-health
for i in 1 2 3 4 5 6; do curl -sk https://lab.local/health; echo; done   # web және web-replica
docker compose logs --tail=20 nginx            # upstream мекенжайлары
```

Nginx логы Docker-дің стандартты шығысына жазылады, сондықтан `docker compose logs nginx` қолданылады.

**Failover:** `docker compose stop web` → сайт ашылып тұрады → `docker compose start web`.

Mac-та `localhost:5000` портында AirPlay жауап беруі мүмкін. Web портының жабық екенін `docker compose ps` арқылы көрсетіңіз.

### 13-лаба: интернетке жариялау

- `docker compose ps`, `docker compose logs cloudflared --tail=50`
- Телефоннан мобильді интернетпен сілтемені және `/health` бетін ашыңыз
- `curl -I https://СІЗДІҢ-СІЛТЕМЕ.trycloudflare.com`
- `docker compose stop web` → curl қайта 200 → `docker compose start web`
- Админ → Жоба паспорты скриншоты, мобильді көрініс, `git log --oneline`

Тапсырма мәтінінде GitHub сілтемесі туралы қайшылық бар (бір жерде "көрсетілмейді", екі жерде "қосыңыз").
Бұл жобада сілтеме Байланыс бетінде көрсетіледі. Оқытушыдан нақтылап алыңыз.

## 5. GitHub

```bash
git init -b main
git add .gitignore .env.example compose.yml compose.dev.yml setup.sh check.sh primary-init standby
git commit -m "feat: add PostgreSQL primary-standby with Docker Compose"
git add app
git commit -m "feat: add InternStudent web application"
git add nginx/nginx.conf
git commit -m "feat: add Nginx HTTPS, load balancing and tunnel origin"
git add README.md
git commit -m "docs: add run and test guide"
git status        # .env және *.key тізімде болмауы керек
git remote add origin https://github.com/USERNAME/REPOSITORY.git
git push -u origin main
```

Репозиторийіңіз бұрыннан бар болса, `git init` жасамай, файлдарды соған көшіріп commit жасаңыз.

## 6. Қате шықса

| Белгі | Не істеу керек |
|---|---|
| `port is already allocated` | Ескі жоба папкасында `docker compose down` |
| 502 Bad Gateway | `docker compose restart nginx` |
| Контейнер `unhealthy` | `docker compose logs --tail=50 СЕРВИС` |
| Кодты өзгерттіңіз | `docker compose up -d --build && docker compose restart nginx` |
| Дерекқорды басынан бастау (**барлық дерек өшеді**) | `docker compose down -v && docker compose up -d --build` |

## Шектеулер

Чат дайын сұрақ-жауаптар бойынша жұмыс істейді (ЖИ емес). Email жіберу жоқ. Quick Tunnel уақытша,
тек оқу демонстрациясына арналған. Репликация асинхронды және backup немесе автоматты failover емес.
