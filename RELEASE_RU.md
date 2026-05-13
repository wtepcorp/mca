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

Backend читает SemVer из `VERSION`, поэтому в Python-коде нет hardcoded версии релиза. В строке `VERSION` есть marker `x-release-please-version`; он нужен, чтобы release-please обновлял этот файл.

## Нормальный Flow

1. Создай рабочую ветку от `main`:

```bash
git switch -c docs/example-change
```

2. Сделай изменение и commit в стиле Conventional Commits:

```text
feat: add auto update timer
fix: handle missing nodejs on Debian
docs: document legacy migration
```

3. Push ветки и открой обычный PR в `main`.

4. Дождись CI и merge обычного PR.

5. После merge в `main` запускается `.github/workflows/release-please.yml`.

6. release-please создаст или обновит release PR.

7. Release PR обновляет:

```text
CHANGELOG.md
VERSION
package.json
package-lock.json
.release-please-manifest.json
```

8. После merge release PR будет создан GitHub Release и tag вида `v0.2.1`.

## Важные Правила

- Не выпускать обычные feature/docs/fix изменения прямым push в `main`, если нужно проверить полный PR flow.
- Не править версию вручную в обычном PR. Версию меняет release-please release PR.
- Для релизных изменений использовать Conventional Commits: `feat:`, `fix:`, `docs:`, `chore:`.
- `docs:` изменения тоже могут попасть в release PR, если release-please считает их user-facing изменением.
- Первый базовый релиз `v0.2.0` был создан вручную; следующие релизы должны идти через release PR.

## Проверка Release PR

После merge обычного PR проверь:

```bash
gh pr list --repo wtepcorp/mca --state open
gh run list --repo wtepcorp/mca --branch main --limit 5
```

Ожидаемо: CI успешен, release-please workflow успешен, открыт PR с названием вида `chore(main): release 0.2.1`.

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
