#!/bin/sh
# Lab 14. Жоба папкасында:  sh lab14/lab14.sh before   (скриншот)   sh lab14/lab14.sh after
cd "$(dirname "$0")/.." || exit 1
OUT=lab14/report
mkdir -p "$OUT"

title() { printf '\n========== %s ==========\n' "$1"; }
run()   { printf '\n$ %s\n' "$*"; "$@" 2>&1; }
tunnel_url() { docker compose logs cloudflared 2>/dev/null | grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' | grep -v '//api\.' | tail -n 1; }

show_tunnel() {
  title "Quick Tunnel және SecurityHeaders"
  U=""; n=0
  while [ -z "$U" ] && [ $n -lt 15 ]; do U=$(tunnel_url); [ -n "$U" ] || sleep 2; n=$((n+1)); done
  if [ -z "$U" ]; then echo "Туннель сілтемесі табылмады: docker compose logs cloudflared --tail=100"; return; fi
  echo "URL: $U"
  sleep 5
  if ! run curl -sS -I "$U/"; then
    echo "Сілтеме ашылмады. Cloudflare DNS арқылы тексеру:"
    run nslookup "${U#https://}" 1.1.1.1
    echo "Жаңа сілтеме алу: sh lab14/lab14.sh url"
    return
  fi
  command -v open >/dev/null && open "https://securityheaders.com/?q=$U&hide=on&followRedirects=on"
}

before() {
  if [ -f nginx/security_headers.conf ]; then
    echo "Өзгерістер енгізіліп қойған, бұл енді бастапқы күй емес."; return 1
  fi
  chmod -R a+rX app
  title "1-тапсырма: бастапқы күй"
  # -q: толық config құпиясөздерді экранға шығарады, сондықтан тек тексереміз
  run docker compose config -q && echo "compose.yml дұрыс" || return 1
  run docker compose up -d --build --wait || return 1
  run docker compose restart nginx
  sleep 3
  run docker compose ps
  run curl -k -sS -I https://lab.local/
  show_tunnel
}

after() {
  if git apply --reverse --check lab14/lab14.patch 2>/dev/null; then
    echo "Өзгерістер бұрыннан енгізілген."
  else
    run git apply lab14/lab14.patch || return 1
  fi
  chmod -R a+rX app nginx/security_headers.conf

  title "4-тапсырма: алдымен конфигурацияны тексеру"
  run docker compose build web web_replica || return 1
  if ! run docker compose run --rm --no-deps -T nginx nginx -t; then
    echo "nginx -t қатемен аяқталды, контейнер қайта құрылмады."; return 1
  fi
  run docker compose up -d --wait || return 1
  run docker compose restart nginx
  sleep 5
  run docker compose exec -T nginx nginx -t
  run docker compose ps
  run curl -k -sS -I https://lab.local/
  run curl -k -sS https://lab.local/health; echo
  run curl -k -sS -I https://lab.local/static/style.css

  title "5-тапсырма: 80 сұраныс (тек Nginx контейнерінің ішінде)"
  docker compose exec -T nginx sh -c 'for i in $(seq 1 80); do wget -qO /dev/null http://127.0.0.1:8080/ 2>/dev/null & done; wait'
  sleep 2
  LOG=$(docker compose logs nginx --since=1m 2>&1 | grep '127.0.0.1 127.0.0.1 "GET / ')
  echo "200 саны: $(printf '%s\n' "$LOG" | grep -c 'status=200')"
  echo "429 саны: $(printf '%s\n' "$LOG" | grep -c 'status=429')"
  echo "429 мысалдары:"; printf '%s\n' "$LOG" | grep 'status=429' | head -n 5
  sleep 3
  echo "Сынақтан кейінгі қалыпты сұраныс:"
  curl -k -sS -o /dev/null -w 'status=%{http_code}\n' https://lab.local/

  show_tunnel
}

new_tunnel() {
  title "Туннельді жаңарту"
  run docker compose up -d --force-recreate --no-deps cloudflared || return 1
  echo "DNS жазбасы тарағанша 30 секунд күтеміз..."
  sleep 30
  show_tunnel
}

case "$1" in
  url)    new_tunnel 2>&1 | tee "$OUT/tunnel.txt" ;;
  before) before 2>&1 | tee "$OUT/before.txt" ;;
  after)  after  2>&1 | tee "$OUT/after.txt" ;;
  *) echo "Қолдану: sh lab14/lab14.sh before | after | url" ;;
esac
