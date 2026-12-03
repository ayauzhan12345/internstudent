# 14-зертханалық жұмыс: HTTP қауіпсіздік тақырыптары және DDoS әсерін шектеу

Жоба: **InternStudent**. Негізгі өзгерістер: `59dfdef security: add headers and nginx rate limits`.

## 1. Не өзгертілді

| Файл | Өзгеріс |
|---|---|
| `nginx/security_headers.conf` | Қауіпсіздік тақырыптары |
| `nginx/nginx.conf` | `server_tokens off`, сұраныс пен қосылым шегі, 429 коды |
| `compose.yml` | `security_headers.conf` файлы Nginx контейнеріне қосылды |

Шектеулер: бір IP-ге секундына 10 сұраныс (`burst=20 nodelay`), бір мезгілде 20 қосылым.

## 2. Тақырыптар

| Тақырып | Міндеті |
|---|---|
| `Strict-Transport-Security` | Браузерді тек HTTPS қолдануға міндеттейді |
| `Content-Security-Policy` | Ресурстарды рұқсат етілген көздерден ғана жүктейді |
| `X-Content-Type-Options` | MIME түрін болжауға тыйым салады |
| `X-Frame-Options` | Сайтты frame ішіне салуға тыйым салады (clickjacking) |
| `Referrer-Policy` | Сыртқы сайтқа берілетін мекенжай мәліметін шектейді |
| `Permissions-Policy` | Камера, микрофон, геолокацияны өшіреді |
| `Cross-Origin-Opener-Policy` | Бөтен терезелерден оқшаулайды |

## 3. Бұрын және кейін (`curl -k -I https://lab.local/`)

| Тақырып | Бұрын | Кейін |
|---|---|---|
| `Server` | `nginx/1.27.5` | `nginx` (нұсқа жасырылды) |
| `Strict-Transport-Security` | жоқ | `max-age=31536000; includeSubDomains` |
| `Content-Security-Policy` | жоқ | `default-src 'self'; ...` |
| `X-Content-Type-Options` | `nosniff` | `nosniff` |
| `X-Frame-Options` | `SAMEORIGIN` | `DENY` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | `strict-origin-when-cross-origin` |
| `Permissions-Policy` | жоқ | `camera=(), microphone=(), geolocation=()` |
| `Cross-Origin-Opener-Policy` | жоқ | `same-origin` |

## 4. Тексеру нәтижесі

- `nginx -t`: syntax is ok, test is successful.
- Nginx контейнерінің ішінен 80 қатар сұраныс: **200 — 20**, **429 — 60**.

```
127.0.0.1 127.0.0.1 "GET / HTTP/1.1" status=429 upstream=- response=-
```

- Сынақтан кейінгі қалыпты сұраныс: `status=200`.
- `/health`: `"status":"ok"`.
- Quick Tunnel арқылы да `HTTP/2 200` және жаңа тақырыптар қайтты.

## 5. Шектеулері

- Nginx шегі қолданбаға түсетін артық сұранысты азайтады, бірақ арнаны толтыратын үлкен DDoS шабуылынан қорғамайды.
- Quick Tunnel арқылы келген сұраныстардың бәрі Nginx-ке `cloudflared` контейнерінің мекенжайынан келеді.
  Сондықтан қазіргі баптауда интернеттегі барлық қолданушы бір шекті бөліседі.

## 6. Қайталап тексеру

```bash
docker compose up -d --build --wait
curl -k -sS -I https://lab.local/
```
