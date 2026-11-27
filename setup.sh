#!/bin/sh
# Бір рет орындалады: .env (кездейсоқ құпиясөздер) және lab.local сертификатын жасайды.
set -e
cd "$(dirname "$0")"

if [ -f .env ]; then
  echo ".env бұрыннан бар, өзгертілмеді."
else
  (
    umask 077
    cat > .env <<ENV
POSTGRES_PASSWORD=$(openssl rand -hex 16)
REPL_PASSWORD=$(openssl rand -hex 16)
SECRET_KEY=$(openssl rand -hex 32)
ADMIN_EMAIL=admin@lab.local
ADMIN_PASSWORD=$(openssl rand -hex 6)
GITHUB_URL=
ENV
  )
  echo ".env жасалды."
fi

mkdir -p nginx/certs
if [ -f nginx/certs/lab.local.crt ]; then
  echo "Сертификат бұрыннан бар."
else
  openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
    -keyout nginx/certs/lab.local.key -out nginx/certs/lab.local.crt \
    -subj "/CN=lab.local" -addext "subjectAltName=DNS:lab.local,DNS:localhost" 2>/dev/null
  echo "lab.local сертификаты жасалды."
fi

echo
echo "----- Админ кіру деректері (скриншотқа түсірмеңіз) -----"
grep -E '^ADMIN_(EMAIL|PASSWORD)=' .env
echo "--------------------------------------------------------"
if ! grep -q "lab.local" /etc/hosts 2>/dev/null; then
  echo
  echo "lab.local доменін қосыңыз (Mac құпиясөзін сұрайды):"
  echo '  echo "127.0.0.1 lab.local" | sudo tee -a /etc/hosts'
fi
