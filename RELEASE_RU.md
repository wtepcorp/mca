# Релизы И Версионирование

Версионирование настроено через release-please.

## Где Хранится Версия

Основные файлы версии:

```text
VERSION
package.json
package-lock.json
.release-please-manifest.json
```

Backend читает версию из `VERSION`, поэтому в Python-коде нет hardcoded версии релиза.

## Как Выпускать Релиз

1. Делай изменения через обычные commit messages в стиле Conventional Commits:

```text
feat: add auto update timer
fix: handle missing nodejs on Debian
docs: document legacy migration
```

2. Push в `main` запускает `.github/workflows/release-please.yml`.

3. release-please создаст или обновит release PR.

4. После merge release PR будет создан GitHub Release и tag вида `v0.2.1`.

## CI

`.github/workflows/ci.yml` проверяет:

```text
python -m py_compile bin/mc_admin_dashboard.py app/*.py
npm ci
npm run build
```

## Что Попадает На Сервер

Сервер обновляется из публичного GitHub-репозитория через `admin_dashboard/update.sh` или systemd timer.

Runtime не требует Node.js, если в репозитории есть готовая папка `web/`. Если нужно собрать frontend на сервере, `update.sh` поставит `nodejs npm` через `apt-get` и выполнит сборку.
