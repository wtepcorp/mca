# Миграция Со Старой Админки

Эта инструкция для реального облачного сервера, где старая версия панели уже запущена до появления Git-репозитория.

Панель остается публичной read-only админкой. Публично открывается только `8765/tcp`. RCON `25575/tcp` наружу не открывать.

## Что Произойдет

Новый `install_systemd.sh` перезапишет systemd unit `mc-admin-dashboard.service` актуальным путем к новой папке, выполнит `systemctl daemon-reload` и сделает `systemctl restart`. Если старая версия была запущена этим же сервисом, она будет мягко остановлена и заменена новой.

Если старая версия была запущена вручную без systemd и уже держит порт `8765`, останови ее вручную перед запуском нового сервиса.

## Быстрая Миграция

1. Подключись к серверу по SSH и перейди в корень Minecraft-сервера:

```bash
cd <SERVER_ROOT>
```

2. Проверь, что это корень сервера:

```bash
ls server.properties
```

3. Посмотри текущий сервис:

```bash
sudo systemctl status mc-admin-dashboard.service
```

4. Переименуй старую папку, не удаляя ее сразу:

```bash
mv admin_dashboard admin_dashboard.legacy.$(date +%Y%m%d-%H%M%S)
```

5. Если `git` не установлен, поставь его:

```bash
sudo apt-get update
sudo apt-get install -y git
```

6. Склонируй публичный репозиторий:

```bash
git clone https://github.com/wtepcorp/mca.git admin_dashboard
```

7. Если в старой версии были локальные настройки, перенеси только локальный override и data:

```bash
cp admin_dashboard.legacy.*/config.local.json admin_dashboard/ 2>/dev/null || true
cp -r admin_dashboard.legacy.*/data admin_dashboard/ 2>/dev/null || true
```

8. Установи и перезапусти сервис:

```bash
sudo admin_dashboard/install_systemd.sh
```

9. Проверь локально:

```bash
curl http://127.0.0.1:8765/api/health
```

10. Проверь публично в браузере:

```text
http://<IP_СЕРВЕРА>:8765
```

## Если На Сервере Нет Node.js

Runtime панели не требует Node.js: Python backend отдает готовую папку `web/` из репозитория.

Node.js и npm нужны только если надо собрать frontend прямо на сервере. Скрипты умеют ставить `nodejs` и `npm` через `apt-get`, когда сборка действительно нужна.

Режимы сборки:

```bash
MC_ADMIN_BUILD_FRONTEND=auto sudo admin_dashboard/install_systemd.sh
MC_ADMIN_BUILD_FRONTEND=always admin_dashboard/update.sh
MC_ADMIN_BUILD_FRONTEND=never admin_dashboard/update.sh
```

Значения:

| Режим | Поведение |
|---|---|
| `auto` | Собрать frontend только если нет `web/index.html`. Это режим по умолчанию. |
| `always` | Всегда ставить/использовать Node.js и пересобирать frontend. |
| `never` | Никогда не собирать frontend на сервере, использовать готовый `web/`. |

Для сборки нужен Node.js `18+`. На Debian скрипты ставят `nodejs npm` через `apt-get`.

## Автообновление

После успешной миграции можно включить автообновление:

```bash
sudo admin_dashboard/install_auto_update.sh
```

По умолчанию timer запускается раз в час с небольшим случайным сдвигом. Он выполняет `admin_dashboard/update.sh`, подтягивает изменения из GitHub, проверяет Python и перезапускает сервис.

Проверить timer:

```bash
systemctl list-timers | grep mc-admin-dashboard
```

Запустить обновление вручную через systemd:

```bash
sudo systemctl start mc-admin-dashboard-update.service
```

Отключить автообновление:

```bash
sudo admin_dashboard/uninstall_auto_update.sh
```

## Ручное Обновление

Из корня сервера:

```bash
admin_dashboard/update.sh
```

Если нужна принудительная пересборка frontend на сервере:

```bash
MC_ADMIN_BUILD_FRONTEND=always admin_dashboard/update.sh
```

Если нужно обновлять только готовый `web/` из репозитория без Node.js:

```bash
MC_ADMIN_BUILD_FRONTEND=never admin_dashboard/update.sh
```

## Порты И Безопасность

Открыть публично:

```text
8765/tcp
```

Не открывать публично:

```text
25575/tcp
```

RCON должен быть доступен только локально через `127.0.0.1`. Пароль RCON хранится в `server.properties`, а не в публичном репозитории.

## Откат

Если новая версия не стартует:

1. Посмотри логи:

```bash
journalctl -u mc-admin-dashboard.service -n 200 --no-pager
```

2. Останови сервис:

```bash
sudo systemctl stop mc-admin-dashboard.service
```

3. Верни старую папку:

```bash
mv admin_dashboard admin_dashboard.failed.$(date +%Y%m%d-%H%M%S)
mv admin_dashboard.legacy.* admin_dashboard
```

4. Если в старой папке был свой `install_systemd.sh`, запусти его:

```bash
sudo admin_dashboard/install_systemd.sh
```

При установке новой версии старый service unit сохраняется рядом как `/etc/systemd/system/mc-admin-dashboard.service.bak.<timestamp>`.
