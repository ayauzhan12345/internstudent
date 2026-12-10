#!/bin/sh
# Lab 15: MVP жариялау және алғашқы клиенттер. Жоба папкасында іске қосыңыз:
#   sh lab15/lab15.sh deploy    жаңа кодты жинап, іске қосу (дерекқор сақталады)
#   sh lab15/lab15.sh check     жинау алдындағы тексеру: құпиясөз, порт, HTTPS, беттер, кезең
#   sh lab15/lab15.sh url       қазіргі ашық HTTPS сілтеме;  url new — жаңа туннель сілтемесі
#   sh lab15/lab15.sh count     PostgreSQL primary-де санау (тек оқу, жеке дерексіз)
#   sh lab15/lab15.sh awake     жинау кезінде Mac ұйықтап қалмауы үшін
# Ескерту: "docker compose down -v" орындамаңыз, ол дерекқор томдарын өшіреді.
cd "$(dirname "$0")/.." || exit 1
OUT=lab15/report
mkdir -p "$OUT"

title() { printf '\n========== %s ==========\n' "$1"; }
ok()    { printf '  [OK]   %s\n' "$1"; }
bad()   { printf '  [ЖОҚ]  %s\n' "$1"; FAILED=1; }
sql()   { docker compose exec -T "$1" psql -U appuser -d projectdb -X -q -At -c "$2" 2>/dev/null; }
tunnel_url() { docker compose logs cloudflared 2>/dev/null | grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' | grep -v '//api\.' | tail -n 1; }

wait_url() {
  U=""; n=0
  while [ -z "$U" ] && [ $n -lt 20 ]; do U=$(tunnel_url); [ -n "$U" ] || sleep 2; n=$((n+1)); done
}

deploy() {
  title "Жаңа кодты жинау және іске қосу"
  chmod -R a+rX app nginx/security_headers.conf
  docker compose up -d --build --wait || return 1
  docker compose ps
  if [ "$(sql postgres_primary "SELECT count(*) FROM schema_migrations WHERE name = '003-lab15.sql'")" = "1" ]; then
    ok "003-lab15.sql миграциясы орындалды (lab15_campaign, lab15_excluded, көріністер)"
  else
    bad "003-lab15.sql миграциясы табылмады: docker compose logs web --tail=50"
  fi
  wait_url
  echo "Ашық сілтеме: ${U:-әлі жоқ, бір минуттан кейін: sh lab15/lab15.sh url}"
}

check() {
  FAILED=0
  title "1. Әкімші құпиясөзі (.env)"
  PASS=$(grep -E '^ADMIN_PASSWORD=' .env 2>/dev/null | cut -d= -f2-)
  case "$PASS" in
    ""|change-me|admin|password|12345678) bad "ADMIN_PASSWORD әдепкі немесе бос. .env ішінде ауыстырып, deploy орындаңыз" ;;
    *) if [ ${#PASS} -ge 10 ]; then ok "ADMIN_PASSWORD әдепкі емес (${#PASS} таңба, мәні көрсетілмейді)"
       else bad "ADMIN_PASSWORD тым қысқа (${#PASS} таңба), кемінде 10 таңба болсын"; fi ;;
  esac
  git check-ignore -q .env && ok ".env GitHub-қа жіберілмейді (.gitignore)" || bad ".env .gitignore ішінде жоқ"

  title "2. Дерекқор порты интернетке ашылмаған"
  PORTS=$(docker compose ps --format '{{.Service}} {{.Ports}}' | grep -E '^postgres')
  printf '%s\n' "$PORTS"
  if printf '%s' "$PORTS" | grep -q -- '->'; then bad "PostgreSQL порты хостқа шығарылған (compose.yml ішінен ports жолын алыңыз)"
  else ok "PostgreSQL тек Docker желісінде (5432 сыртқа ашылмаған)"; fi
  printf '%s' "$(grep -A3 'cloudflared:' compose.yml | grep -- '--url')" | grep -q 'nginx' \
    && ok "Туннель тек Nginx-ке бағытталған (дерекқорға емес)" || bad "cloudflared --url Nginx-ке бағытталмаған"

  title "3. Primary / standby"
  [ "$(sql postgres_primary 'SELECT pg_is_in_recovery()')" = "f" ] && ok "primary: pg_is_in_recovery = f" || bad "primary жауап бермеді"
  [ "$(sql postgres_standby 'SELECT pg_is_in_recovery()')" = "t" ] && ok "standby: pg_is_in_recovery = t" || bad "standby жауап бермеді"
  [ "$(sql postgres_primary "SELECT count(*) FROM schema_migrations WHERE name = '003-lab15.sql'")" = "1" ] \
    && ok "Lab 15 миграциясы бар" || bad "Lab 15 миграциясы жоқ: sh lab15/lab15.sh deploy"

  title "4. Ашық HTTPS сілтеме және беттер"
  wait_url
  if [ -z "$U" ]; then
    bad "Туннель сілтемесі табылмады: sh lab15/lab15.sh url new"
  else
    echo "URL: $U"
    # Провайдер DNS-і жаңа trycloudflare доменін кешігіп таниды. Сондай болса, Cloudflare DNS арқылы тексереміз.
    DOH=""
    if ! curl -sS -o /dev/null --max-time 10 "$U/health" 2>/dev/null; then
      if curl -sS -o /dev/null --max-time 15 --doh-url https://cloudflare-dns.com/dns-query "$U/health" 2>/dev/null; then
        DOH="--doh-url https://cloudflare-dns.com/dns-query"
        echo "  [!]    Mac-тағы DNS бұл доменді әлі таппайды, сондықтан тексеру Cloudflare DNS (1.1.1.1) арқылы жүрді."
        echo "         Сайт интернетте ашылады. Safari-де ашу үшін lab15/README.md ішіндегі «DNS» бөлімін қараңыз."
      fi
    fi
    for path in / /register /register/company /login /products /survey /health; do
      code=$(curl $DOH -sS -o /dev/null -w '%{http_code}' --max-time 15 "$U$path" 2>/dev/null)
      case "$path:$code" in
        /survey:302) ok "$path → 302 (алдымен кіру сұралады, дұрыс)" ;;
        *:200)       ok "$path → 200" ;;
        *)           bad "$path → ${code:-жауап жоқ}" ;;
      esac
    done
    curl $DOH -sS -I --max-time 15 "$U/" 2>/dev/null | grep -qi '^strict-transport-security' \
      && ok "HSTS тақырыбы бар (HTTPS)" || bad "HSTS тақырыбы көрінбеді"
    command -v qrencode >/dev/null && { echo "Телефонмен (мобильді интернет арқылы) ашуға:"; qrencode -t ANSIUTF8 "$U"; }
  fi

  title "5. Жинау кезеңі (UTC+05:00)"
  P=$(sql postgres_primary "SET TIME ZONE INTERVAL '+05:00' HOUR TO MINUTE; SELECT variant || ' нұсқасы: ' || to_char(starts_at, 'DD.MM.YYYY HH24:MI') || ' — ' || to_char(ends_at, 'DD.MM.YYYY HH24:MI') || ' (+05:00)' FROM lab15_campaign")
  if [ -n "$P" ]; then ok "$P"; else bad "Кезең тіркелмеген: админ → Lab 15 → «Кезеңді сақтау»"; fi

  title "Қорытынды"
  if [ "$FAILED" = "0" ]; then
    echo "Бәрі дайын. Енді сілтемені телефоннан (Wi-Fi өшірулі) ашып, басты бетті, тіркелуді және пікір формасын тексеріңіз."
    echo "Тест аккаунттарын осы кезең басталғанға дейін жасаңыз, кейін оларды пайдаланбаңыз."
  else
    echo "[ЖОҚ] деп белгіленген тармақтарды түзетіп, тексеруді қайталаңыз."
  fi
}

url() {
  if [ "$1" = "new" ]; then
    title "Жаңа туннель сілтемесі"
    docker compose up -d --force-recreate --no-deps cloudflared || return 1
    echo "DNS жазбасы тарағанша 30 секунд күтеміз..."; sleep 30
    wait_url
    printf '%s  жаңа сілтеме: %s\n' "$(date '+%Y-%m-%d %H:%M:%S%z')" "${U:-табылмады}" >> "$OUT/tunnel-changes.txt"
    echo "Жаңа сілтемені қатысушыларға және оқытушыға жіберіңіз (lab15/report/tunnel-changes.txt ішінде жазылды)."
  fi
  wait_url
  echo "${U:-Туннель сілтемесі табылмады: sh lab15/lab15.sh url new}"
}

count() {
  printf 'Тексерілген уақыты: %s\n' "$(date '+%Y-%m-%d %H:%M:%S%z')"
  docker compose exec -T postgres_primary psql -U appuser -d projectdb -X -v ON_ERROR_STOP=1 -f - < lab15/count.sql
}

awake() {
  echo "Mac ұйықтамайды, осы терминалды жаппаңыз (Ctrl+C тоқтатады)."
  echo "Ноутбук зарядқа қосулы және қақпағы ашық болсын: қақпақ жабылса, туннель үзіледі."
  exec caffeinate -dims
}

case "$1" in
  deploy) deploy 2>&1 | tee "$OUT/deploy.txt" ;;
  check)  check  2>&1 | tee "$OUT/check.txt" ;;
  url)    url "$2" ;;
  count)  count  2>&1 | tee "$OUT/count.txt" ;;
  awake)  awake ;;
  *) sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//' ;;
esac
