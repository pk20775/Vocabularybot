# Сайт на GitHub Pages + сервер отдельно

Схема: интерфейс (`static/miniapp/`) лежит на GitHub Pages, а Python-сервер
(`webapp.py` + бот) работает на любом хостинге с Python и HTTPS.

## 1. Сервер (Render / Railway / VPS)

Команда запуска: `python run_all.py` (она же в `Procfile`).
Переменные окружения на сервере:

```
BOT_TOKEN=...                       # токен от @BotFather
WEBAPP_HOST=0.0.0.0
WEBAPP_DEV=0
WEBAPP_AUTO_OPEN=0
WEBAPP_GUEST=1                      # вход гостем из обычного браузера
WEBAPP_CORS_ORIGINS=https://USERNAME.github.io
WEBAPP_URL=https://USERNAME.github.io/REPO   # адрес сайта для кнопки в боте
```

Порт берётся из `PORT` (его выдаёт хостинг). Проверка: `https://СЕРВЕР/healthz`.

**База данных** — файл `data/bot.sqlite3`. На бесплатных тарифах диск часто
стирается при перезапуске: подключи persistent disk/volume и укажи путь в
`DB_PATH` (например `/data/bot.sqlite3`), иначе прогресс пропадёт.

## 2. GitHub

1. Залей проект в репозиторий (ветка `main`).
2. Settings → Pages → Source: **GitHub Actions**.
3. Settings → Secrets and variables → Actions → **Variables** → New variable:
   `API_BASE_URL` = `https://СЕРВЕР` (без `/` на конце).
4. Запусти workflow *Deploy site to GitHub Pages* (или сделай push).

Сайт откроется на `https://USERNAME.github.io/REPO/`.

## Как работает вход

- Внутри Telegram: как раньше, по подписи `initData`, прогресс общий с ботом.
- В обычном браузере: сайт создаёт случайный ключ в `localStorage`, сервер
  делает из него гостевой профиль. Прогресс привязан к этому браузеру;
  с ботом он не общий. Очистка данных сайта = потеря гостевого прогресса.
