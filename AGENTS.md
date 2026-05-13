# AGENTS.md

Правила для разработки и эксплуатации MCA Monitor.

## Назначение Проекта

MCA Monitor — публичная read-only панель мониторинга Minecraft-сервера. Она не должна управлять сервером, менять мир, выполнять административные Minecraft-команды или показывать секреты.

## Непереговорные Ограничения

- Репозиторий публичный. Не коммитить пароли, токены, private keys, `.env`, реальные RCON-пароли, приватные IP/домены, дампы с чувствительными данными.
- Запущенная админка публичная. Любой, у кого есть ссылка/IP и порт, может открыть веб-интерфейс.
- Публично открывать только `8765/tcp` для веб-панели.
- RCON `25575/tcp` не открывать наружу. Backend подключается к RCON только локально через `127.0.0.1`.
- Проект переносимый. Папка `admin_dashboard` должна работать из корня любого Minecraft-сервера с `server_root: ".."`.
- Runtime должен работать на Python 3. Node.js нужен только для сборки frontend.
- Не добавлять write/control actions. Только мониторинг, графики, heatmap, health/status и read-only статистика.
- Не делать один огромный файл. Backend держать модульным в `app/`, frontend держать компонентным во `frontend/src/`.

## Архитектура

- Backend: Python stdlib HTTP server и read-only scanners в `app/`.
- Frontend: Vue 3, TypeScript, Vite, PrimeVue в `frontend/`.
- Production static output: `web/`. Эта папка коммитится, чтобы сервер мог работать без Node.js.
- Легкие API: `/api/summary`, `/api/history`, `/api/health`.
- Тяжелый API heatmap: `/api/map`. Не грузить полный массив chunks на каждой странице.
- История хранится локально в `data/history.json`, не коммитится и должна храниться не дольше 30 дней.
- Local overrides должны идти в `config.local.json`, он не коммитится.

## UI/UX Правила

- Интерфейс и описания метрик писать на русском.
- Термины `TPS`, `MSPT`, `RCON`, `Web RPS`, `chunk` допустимы, но с русским пояснением.
- Layout на весь экран без общего scroll страницы. Scroll только внутри контентных панелей.
- Heatmap должна быть отдельным разделом и грузить `/api/map` только там.
- Показывать online/offline статус игроков, координаты, статистику и исторические графики без функций управления.

## Install/Update Flow

- Основная установка: `sudo admin_dashboard/install_systemd.sh`.
- Миграция со старой версии: см. `MIGRATION_RU.md`.
- Ручное обновление: `admin_dashboard/update.sh`.
- Автообновление включается по умолчанию внутри `sudo admin_dashboard/install_systemd.sh` для git clone.
- Ручная переустановка timer: `sudo admin_dashboard/install_auto_update.sh`.
- Отключение автообновления: `sudo admin_dashboard/uninstall_auto_update.sh`.
- `install_systemd.sh` должен быть идемпотентным: повторный запуск обновляет unit, делает `daemon-reload` и перезапускает сервис.
- `update.sh` должен быть безопасным для публичного сервера: `git pull --ff-only`, проверка Python, опциональная frontend-сборка, restart сервиса только после реально установленного обновления или frontend rebuild.
- Если `nodejs/npm` отсутствуют, скрипты ставят их через `apt-get` только когда frontend build действительно нужен.
- По умолчанию `MC_ADMIN_BUILD_FRONTEND=auto`: использовать готовый `web/`, а собирать только если `web/index.html` отсутствует.
- Auto-update обязан сам проверять GitHub, скачивать изменения, устанавливать их, проверять код и перезапускать админку без ручных действий.
- Если обновлений нет, auto-update не должен перезапускать сервис без необходимости.

## Версионирование И Релизы

- Версия хранится в `VERSION`, `package.json`, `package-lock.json`, `.release-please-manifest.json`.
- Backend читает SemVer из `VERSION`. Строка `VERSION` содержит marker `x-release-please-version`, чтобы release-please обновлял файл.
- Не хардкодить версию релиза в Python-коде.
- Релизы выпускаются через release-please.
- Commit messages для release-please: Conventional Commits.
- Примеры: `feat: add auto update timer`, `fix: handle missing nodejs`, `docs: document legacy migration`.
- Нормальный flow: создать рабочую ветку, открыть обычный PR, дождаться CI, merge PR в `main`.
- После merge обычного PR в `main` запускается release-please и открывает или обновляет release PR.
- Release PR от release-please обновляет `CHANGELOG.md`, `VERSION`, `package.json`, `package-lock.json` и `.release-please-manifest.json`.
- Только merge release PR должен создавать новый GitHub Release и tag вида `v0.2.1`.
- Если обычный PR содержит только `docs:` commit, release-please может сделать patch/minor release согласно своей стратегии; это допустимо для проверки release-flow.

## Проверки Перед Commit/Push

Выполнять из корня `admin_dashboard`:

```bash
python3 -m py_compile bin/mc_admin_dashboard.py app/*.py
python3 bin/mc_admin_dashboard.py --config config.json --once
npm ci
npm run build
sh -n run_dashboard.sh install_systemd.sh update.sh install_auto_update.sh uninstall_auto_update.sh
```

Если проверяется API локально, использовать временный порт, чтобы не конфликтовать с production `8765`.

## GitHub И Публичность

- Репозиторий: `https://github.com/wtepcorp/mca`.
- Не коммитить `data/*.json`, `config.local.json`, `.env*`, `node_modules/`, cache или секреты.
- Коммитить `web/` после успешного `npm run build`, чтобы сервер мог обновляться без Node.js.
- Не force-push в `main`.
- Не amend опубликованных коммитов.
