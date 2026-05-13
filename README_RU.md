# Beyond Depth Admin Heatmap

Публичная read-only веб-панель мониторинга Minecraft-сервера.

Короткая инструкция: `QUICKSTART_RU.md`.

Миграция со старой версии: `MIGRATION_RU.md`.

Автообновление: `AUTO_UPDATE_RU.md`.

Релизы и версионирование: `RELEASE_RU.md`.

## Самое Важное

Папку `admin_dashboard` нужно положить в корень Minecraft-сервера:

```text
<SERVER_ROOT>/
  server.properties
  world_beyond_depth/
  logs/
  mods/
  config/
  admin_dashboard/
```

В таком варианте ничего в путях менять не нужно. В `admin_dashboard/config.json` уже стоит:

```json
"server_root": ".."
```

Это значит: корень сервера находится на один уровень выше папки `admin_dashboard`.

## Быстрый Запуск

Из корня сервера:

```bash
sudo admin_dashboard/install_systemd.sh
```

Скрипт сам:

1. Проверит `python3`.
2. На Debian поставит `python3` через `apt-get`, если его нет.
3. Если `web/` отсутствует и нужна сборка frontend, поставит `nodejs npm` через `apt-get`.
4. Создаст или обновит systemd-сервис `mc-admin-dashboard.service`.
5. Перезапустит веб-панель, если старая версия уже работала.
6. Включит systemd timer автообновления.

Открыть:

```text
http://<IP_СЕРВЕРА>:8765
```

## Установка Из GitHub

Если папки `admin_dashboard` еще нет, из корня сервера:

```bash
git clone https://github.com/wtepcorp/mca.git admin_dashboard
sudo admin_dashboard/install_systemd.sh
```

Если уже лежит старая копия без git, сохрани ее рядом и поставь новую:

```bash
mv admin_dashboard admin_dashboard.backup.$(date +%Y%m%d-%H%M%S)
git clone https://github.com/wtepcorp/mca.git admin_dashboard
sudo admin_dashboard/install_systemd.sh
```

Если в старой копии были локальные настройки, перенеси только безопасные локальные файлы:

```bash
cp admin_dashboard.backup.*/config.local.json admin_dashboard/ 2>/dev/null || true
cp -r admin_dashboard.backup.*/data admin_dashboard/ 2>/dev/null || true
```

`config.json` лучше не переносить целиком, чтобы не потерять новые настройки. Для локальных отличий используй `config.local.json`.

## Порты

Открыть публично для веба:

```text
8765/tcp
```

Не открывать публично:

```text
25575/tcp
```

Таблица:

| Порт | Для чего | Публично |
|---|---|---|
| `8765/tcp` | Веб-панель | Да |
| `31854/tcp` | Minecraft, если такой порт указан в `server.properties` | Да, если нужен игрокам |
| `25575/tcp` | RCON | Нет |

Для `ufw`:

```bash
sudo ufw allow 8765/tcp
sudo ufw deny 25575/tcp
```

Если сервер на VPS, открой `8765/tcp` в панели хостинга/security group.

Если сервер за домашним роутером, сделай port forwarding:

```text
WAN 8765/tcp -> LAN IP сервера 8765/tcp
```

## RCON И Пароль

TPS, онлайн и позиции игроков берутся через RCON. Для этого в `server.properties` должно быть:

```properties
enable-rcon=true
rcon.port=25575
rcon.password=СЛОЖНЫЙ_ПАРОЛЬ_ЗДЕСЬ
```

Что сделать:

1. Открой `server.properties`.
2. Поставь `enable-rcon=true`.
3. Поставь `rcon.port=25575` или оставь свой порт, если он уже задан.
4. Задай новый сложный пароль в `rcon.password`.
5. Перезапусти Minecraft-сервер.
6. Перезапусти dashboard, если он уже был запущен.

Перезапуск dashboard:

```bash
sudo systemctl restart mc-admin-dashboard.service
```

Пароль RCON не нужно копировать в `admin_dashboard/config.json`. По умолчанию панель читает его сама:

```json
"rcon": {
  "host": "127.0.0.1",
  "port": null,
  "password": null,
  "read_from_server_properties": true
}
```

Если `read_from_server_properties=true`, то:

| Поле | Что происходит |
|---|---|
| `port: null` | Порт берется из `server.properties`: `rcon.port`. |
| `password: null` | Пароль берется из `server.properties`: `rcon.password`. |
| `host: "127.0.0.1"` | Dashboard подключается к RCON только локально. |

Критично: не открывай `25575/tcp` в интернет, firewall, роутере или VPS security group. Для публичного веба нужен только `8765/tcp`.

## Публичный Доступ

Веб настроен публично:

```json
"bind_host": "0.0.0.0",
"bind_port": 8765,
"auth": {
  "enabled": false
}
```

Любой, у кого есть ссылка/IP и порт, сможет открыть страницу.

Если позже нужна авторизация, включи Basic Auth:

```json
"auth": {
  "enabled": true,
  "username": "admin",
  "password": "CHANGE_ME"
}
```

После изменения:

```bash
sudo systemctl restart mc-admin-dashboard.service
```

## Конфиг

Файл:

```text
admin_dashboard/config.json
```

Главные настройки:

```json
{
  "server_root": "..",
  "world_name": "world_beyond_depth",
  "bind_host": "0.0.0.0",
  "bind_port": 8765,
  "world_scan_interval_seconds": 300,
  "rcon_interval_seconds": 15,
  "history": {
    "interval_seconds": 60,
    "retention_days": 30,
    "max_points": 43200
  },
  "rcon": {
    "host": "127.0.0.1",
    "read_from_server_properties": true
  }
}
```

Если папка мира называется иначе, поменяй:

```json
"world_name": "имя_папки_мира"
```

Если ты все-таки держишь `admin_dashboard` не в корне сервера, укажи абсолютный путь:

```json
"server_root": "/path/to/minecraft/server"
```

Но рекомендуемый вариант: `admin_dashboard` в корне сервера и `"server_root": ".."`.

## Управление Сервисом

Статус:

```bash
sudo systemctl status mc-admin-dashboard.service
```

Логи:

```bash
journalctl -u mc-admin-dashboard.service -f
```

Перезапуск:

```bash
sudo systemctl restart mc-admin-dashboard.service
```

Остановка:

```bash
sudo systemctl stop mc-admin-dashboard.service
```

Если нужно запускать сервис от конкретного Linux-пользователя:

```bash
sudo MC_ADMIN_USER=<USER> admin_dashboard/install_systemd.sh
```

Повторный запуск `install_systemd.sh` безопасен: service unit будет перезаписан актуальным путем, `systemctl daemon-reload` выполнится, а уже работающая старая версия будет перезапущена.

## Обновление

Из корня сервера:

```bash
admin_dashboard/update.sh
```

Что делает скрипт:

1. Проверяет `python3` и на Debian ставит его через `apt-get`, если нужно.
2. Проверяет `git` и на Debian ставит его через `apt-get`, если нужно.
3. Делает `git pull --ff-only`, если папка является git-репозиторием.
4. В режиме `MC_ADMIN_BUILD_FRONTEND=auto` использует готовый `web/`; если `web/` отсутствует, ставит `nodejs npm` и собирает frontend.
5. Проверяет Python-код через `py_compile`.
6. Перезапускает `mc-admin-dashboard.service`, только если был скачан новый commit или frontend был пересобран.

Если обновлений нет, `update.sh` ничего не устанавливает и не перезапускает работающую админку.

Режимы сборки frontend:

| Значение | Поведение |
|---|---|
| `auto` | По умолчанию. Собирать только если нет `web/index.html`. |
| `always` | Всегда ставить/использовать Node.js и пересобирать frontend. |
| `never` | Не собирать frontend на сервере, использовать готовый `web/`. |

Локальная проверка после обновления:

```bash
curl http://127.0.0.1:8765/api/health
```

## Автообновление

`install_systemd.sh` включает systemd timer автоматически.

Timer сам проверяет GitHub, скачивает новые commits, устанавливает их, проверяет backend/frontend и перезапускает админку после успешного обновления.

Проверить:

```bash
systemctl list-timers | grep mc-admin-dashboard
```

Запустить обновление вручную через timer service:

```bash
sudo systemctl start mc-admin-dashboard-update.service
```

Отключить:

```bash
sudo admin_dashboard/uninstall_auto_update.sh
```

Подробно: `AUTO_UPDATE_RU.md`.

Если нужно установить сервис без автообновления:

```bash
sudo MC_ADMIN_AUTO_UPDATE=0 admin_dashboard/install_systemd.sh
```

## Запуск Без Systemd

Из корня сервера:

```bash
admin_dashboard/run_dashboard.sh
```

Скрипт тоже попробует поставить `python3`, если его нет.

## Частота Обновления

По умолчанию:

```json
"world_scan_interval_seconds": 300,
"rcon_interval_seconds": 15
```

Это значит:

| Данные | Частота |
|---|---:|
| Heatmap мира | раз в 5 минут |
| TPS/онлайн/позиции | раз в 15 секунд |
| History графиков | запись раз в 60 секунд, хранение максимум 30 дней |

Не ставить scan ниже `60` секунд на SATA SSD без необходимости.

`history.retention_days` принудительно ограничен максимумом `30`, даже если в config поставить больше. `max_points` остается вторичным защитным лимитом размера файла.

## Нагрузка

Панель не является Forge-модом и не работает внутри tick loop Minecraft.

Heatmap строится отдельным Python-процессом read-only по файлам мира. Есть кэш по `mtime/size`, поэтому неизменившиеся `.mca` файлы не парсятся заново.

RCON-запросы легкие:

```text
list
forge tps
spark tps
data get entity <player> Pos
```

## Проверка Если Не Открывается

Проверить сервис:

```bash
sudo systemctl status mc-admin-dashboard.service
```

Проверить порт:

```bash
ss -ltnp | grep 8765
```

Ожидаемо:

```text
0.0.0.0:8765
```

Проверить локально:

```bash
curl http://127.0.0.1:8765/api/health
```

## Что Показывает Score

Score не является точным CPU-профилем. Это оценка риска по сохраненным данным мира:

```text
items + falling_blocks + mobs + villagers + corpses + block_entities + Create block_entities
```

Красные чанки означают, что там много объектов, которые часто становятся причиной TPS-просадки.

Для точного ответа, что именно тратит CPU, нужен Spark-профиль во время лага.
