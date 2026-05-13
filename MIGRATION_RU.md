# Миграция На Новую Админку

Инструкция для облачного сервера, где старая админка уже запущена.

## Важно

Публично открыть: `8765/tcp`.

Не открывать наружу: `25575/tcp` RCON.

Админка read-only. История графиков хранится максимум `30` дней в `admin_dashboard/data/history.json`.

## Миграция

1. Перейти в корень Minecraft-сервера:

```bash
cd <SERVER_ROOT>
ls server.properties
```

2. Проверить старый сервис:

```bash
sudo systemctl status mc-admin-dashboard.service
```

Если старая админка запущена не через systemd и держит `8765`, останови старый процесс вручную.

3. Сохранить старую папку:

```bash
mv admin_dashboard admin_dashboard.legacy.$(date +%Y%m%d-%H%M%S)
```

4. Поставить `git`, если его нет:

```bash
sudo apt-get update
sudo apt-get install -y git
```

5. Скачать новую админку:

```bash
git clone https://github.com/wtepcorp/mca.git admin_dashboard
```

6. Перенести локальные данные, если они были:

```bash
cp admin_dashboard.legacy.*/config.local.json admin_dashboard/ 2>/dev/null || true
cp -r admin_dashboard.legacy.*/data admin_dashboard/ 2>/dev/null || true
```

Не копируй старый `config.json` целиком.

7. Установить новую админку:

```bash
sudo admin_dashboard/install_systemd.sh
```

`install_systemd.sh` сам:

1. Ставит `python3`, если его нет.
2. При необходимости ставит `nodejs npm` и собирает frontend.
3. Создает backup старого systemd unit.
4. Обновляет `mc-admin-dashboard.service`.
5. Перезапускает админку.
6. Включает автообновление по умолчанию.

Если автообновление нужно выключить при установке:

```bash
sudo MC_ADMIN_AUTO_UPDATE=0 admin_dashboard/install_systemd.sh
```

## Проверка После Миграции

```bash
curl http://127.0.0.1:8765/api/health
sudo systemctl status mc-admin-dashboard.service
systemctl list-timers | grep mc-admin-dashboard
```

Открыть публично:

```text
http://<IP_СЕРВЕРА>:8765
```

Если используешь `ufw`:

```bash
sudo ufw allow 8765/tcp
sudo ufw deny 25575/tcp
```

В cloud security group тоже открыть только `8765/tcp` для админки.

## Как Работает Автообновление

`install_systemd.sh` включает timer `mc-admin-dashboard-update.timer`.

Timer запускает `mc-admin-dashboard-update.service`, а service выполняет:

```bash
admin_dashboard/update.sh
```

По умолчанию проверка идет через 10 минут после boot и дальше примерно раз в час.

`update.sh` делает:

1. Проверяет `python3` и `git`, ставит через `apt-get`, если нужно.
2. Делает `git pull --ff-only` из `https://github.com/wtepcorp/mca`.
3. Если нужно собрать frontend, ставит `nodejs npm`, выполняет `npm ci` и `npm run build`.
4. Проверяет Python-код через `py_compile`.
5. Перезапускает `mc-admin-dashboard.service`, только если был скачан новый commit или frontend был пересобран.

Если обновлений нет, сервис не перезапускается.

Если скачивание, сборка или проверка кода падают, сервис не перезапускается на битую версию.

## Команды Обновления

Проверить timer:

```bash
systemctl list-timers | grep mc-admin-dashboard
```

Запустить update сейчас:

```bash
sudo systemctl start mc-admin-dashboard-update.service
```

Посмотреть лог update:

```bash
journalctl -u mc-admin-dashboard-update.service -n 100 --no-pager
```

Выключить автообновление:

```bash
sudo admin_dashboard/uninstall_auto_update.sh
```

## Frontend Build

По умолчанию `MC_ADMIN_BUILD_FRONTEND=auto`: Node.js не нужен, если в репозитории уже есть готовый `web/`.

Принудительно собрать frontend на сервере:

```bash
MC_ADMIN_BUILD_FRONTEND=always admin_dashboard/update.sh
```

Запретить сборку на сервере:

```bash
MC_ADMIN_BUILD_FRONTEND=never admin_dashboard/update.sh
```

## Откат

```bash
journalctl -u mc-admin-dashboard.service -n 200 --no-pager
sudo systemctl stop mc-admin-dashboard.service
mv admin_dashboard admin_dashboard.failed.$(date +%Y%m%d-%H%M%S)
mv admin_dashboard.legacy.* admin_dashboard
sudo admin_dashboard/install_systemd.sh
```

Backup systemd unit сохраняется как:

```text
/etc/systemd/system/mc-admin-dashboard.service.bak.<timestamp>
```
