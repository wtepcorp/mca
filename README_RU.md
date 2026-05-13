# Beyond Depth Admin Heatmap

Публичная веб-панель для администрирования Minecraft-сервера.

Короткая инструкция: `QUICKSTART_RU.md`.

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
3. Создаст systemd-сервис `mc-admin-dashboard.service`.
4. Запустит веб-панель.

Открыть:

```text
http://<IP_СЕРВЕРА>:8765
```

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

Не ставить scan ниже `60` секунд на SATA SSD без необходимости.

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
