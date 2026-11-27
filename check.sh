#!/bin/sh
# Есепке арналған тексерулер. Скриншотқа ыңғайлы болу үшін бөліктеп орындауға болады: sh check.sh
cd "$(dirname "$0")"
title() { printf '\n========== %s ==========\n' "$1"; }
psql_on() { docker compose exec -T "$1" psql -U appuser -d projectdb -c "$2"; }

title "Контейнерлер";            docker compose ps
title "Nginx конфигурациясы";    docker compose exec -T nginx nginx -t
title "HTTP -> HTTPS";           curl -sI http://lab.local | head -n 5
title "nginx-health";            curl -sk https://lab.local/nginx-health
title "Static файл (Nginx)";     curl -skI https://lab.local/static/style.css
title "Балансировка: /health 6 рет"
for i in 1 2 3 4 5 6; do curl -sk https://lab.local/health; echo; done
title "Primary: pg_is_in_recovery (f болуы керек)";  psql_on postgres_primary "SELECT pg_is_in_recovery();"
title "Standby: pg_is_in_recovery (t болуы керек)";  psql_on postgres_standby "SELECT pg_is_in_recovery();"
title "Репликация ағыны";        psql_on postgres_primary "SELECT client_addr, state, sync_state FROM pg_stat_replication;"
title "Standby-ге жазу (read-only қатесі шығуы керек)"
psql_on postgres_standby "INSERT INTO feedback(name,contact,message) VALUES('test','test','test');" || true
title "Сертификат SAN"
openssl x509 -in nginx/certs/lab.local.crt -noout -subject -issuer -dates
openssl x509 -in nginx/certs/lab.local.crt -noout -text | grep -A1 "Subject Alternative Name"
title "Nginx access log (upstream)"; docker compose logs --tail=15 nginx
title "Туннель сілтемесі"
docker compose logs cloudflared 2>/dev/null | grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' | tail -n 1
