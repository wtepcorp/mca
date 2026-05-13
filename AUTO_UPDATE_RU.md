# Автообновление

Автообновление сделано через systemd timer. Оно подходит для публичного GitHub-репозитория и уже запущенной панели на сервере.

## Установка

Из корня Minecraft-сервера:

```bash
sudo admin_dashboard/install_auto_update.sh
```

Будут созданы:

```text
/etc/systemd/system/mc-admin-dashboard-update.service
/etc/systemd/system/mc-admin-dashboard-update.timer
```

Timer по умолчанию запускается раз в час:

```text
OnBootSec=10min
OnUnitActiveSec=1h
RandomizedDelaySec=10min
Persistent=true
```

## Что Делает Обновление

`update.sh` выполняет:

1. Проверку `python3`, установку через `apt-get` при необходимости.
2. Проверку `git`, установку через `apt-get` при необходимости.
3. `git pull --ff-only` из текущего публичного репозитория.
4. Сборку frontend только если она нужна по `MC_ADMIN_BUILD_FRONTEND`.
5. Проверку Python через `py_compile`.
6. Перезапуск `mc-admin-dashboard.service`.

## Node.js И Frontend Build

По умолчанию:

```text
MC_ADMIN_BUILD_FRONTEND=auto
```

Это значит: если `web/index.html` уже есть, Node.js не нужен и сборка пропускается. Если `web/` отсутствует, скрипт поставит `nodejs npm` через `apt-get` и выполнит `npm ci && npm run build`.

Для принудительной сборки:

```bash
sudo MC_ADMIN_BUILD_FRONTEND=always admin_dashboard/install_auto_update.sh
```

Для запрета сборки на сервере:

```bash
sudo MC_ADMIN_BUILD_FRONTEND=never admin_dashboard/install_auto_update.sh
```

## Команды

Проверить timer:

```bash
systemctl list-timers | grep mc-admin-dashboard
```

Запустить обновление прямо сейчас:

```bash
sudo systemctl start mc-admin-dashboard-update.service
```

Посмотреть логи обновления:

```bash
journalctl -u mc-admin-dashboard-update.service -n 200 --no-pager
```

Отключить автообновление:

```bash
sudo admin_dashboard/uninstall_auto_update.sh
```
