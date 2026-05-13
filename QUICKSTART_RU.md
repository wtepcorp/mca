# Быстрый Запуск

1. Скопируй папку `admin_dashboard` в корень Minecraft-сервера или скачай ее из GitHub:

```bash
git clone https://github.com/wtepcorp/mca.git admin_dashboard
```

Должно быть так:

```text
<SERVER_ROOT>/
  server.properties
  world_beyond_depth/
  mods/
  config/
  admin_dashboard/
```

2. На Debian открой порт веб-панели:

```bash
sudo ufw allow 8765/tcp
```

Если сервер на VPS, открой `8765/tcp` еще и в панели хостинга/security group.

3. Проверь RCON в `server.properties`:

```properties
enable-rcon=true
rcon.port=25575
rcon.password=СЛОЖНЫЙ_ПАРОЛЬ_ЗДЕСЬ
```

Пароль должен быть новым и сложным. Панель сама прочитает его из `server.properties`.

`25575/tcp` наружу не открывай.

4. Перейди в корень сервера:

```bash
cd <SERVER_ROOT>
```

5. Установи и запусти сервис:

```bash
sudo admin_dashboard/install_systemd.sh
```

Скрипт сам поставит `python3`, если его нет.

Если готовой папки `web/` нет и frontend нужно собрать на сервере, скрипт поставит `nodejs npm` через `apt-get`.

Автообновление включается сразу, отдельный запуск `install_auto_update.sh` не нужен.

6. Открой в браузере:

```text
http://<IP_СЕРВЕРА>:8765
```

Готово.

## Проверка

Статус сервиса:

```bash
sudo systemctl status mc-admin-dashboard.service
```

Логи:

```bash
journalctl -u mc-admin-dashboard.service -f
```

Локальная проверка:

```bash
curl http://127.0.0.1:8765/api/health
```

## Важно По Портам

Открыть публично:

```text
8765/tcp
```

Не открывать публично:

```text
25575/tcp
```

`25575/tcp` это RCON. Панель использует его только локально через `127.0.0.1`.

## RCON

В `server.properties` должно быть:

```properties
enable-rcon=true
rcon.port=25575
rcon.password=СЛОЖНЫЙ_ПАРОЛЬ_ЗДЕСЬ
```

Если меняешь пароль, перезапусти Minecraft-сервер, затем панель:

```bash
sudo systemctl restart mc-admin-dashboard.service
```

RCON-порт `25575/tcp` не открывать в firewall/роутере/VPS security group.

## Если Без Systemd

Можно запустить вручную:

```bash
cd <SERVER_ROOT>
admin_dashboard/run_dashboard.sh
```

Этот скрипт тоже попробует поставить `python3`, если его нет.

## Обновление

Из корня сервера:

```bash
admin_dashboard/update.sh
```

Скрипт сделает `git pull --ff-only`, при необходимости соберет frontend, проверит Python-код и перезапустит systemd-сервис только если обновление реально установлено.

По умолчанию Node.js не нужен, если в репозитории уже есть готовая папка `web/`. Для принудительной сборки frontend:

```bash
MC_ADMIN_BUILD_FRONTEND=always admin_dashboard/update.sh
```

Если старая панель уже запущена через systemd, повторный запуск установки тоже безопасен:

```bash
sudo admin_dashboard/install_systemd.sh
```

## Миграция Со Старой Версии

Если на сервере уже запущена старая админка до Git-репозитория, используй `MIGRATION_RU.md`.

Коротко: переименуй старую папку, склонируй репозиторий как `admin_dashboard`, затем запусти `sudo admin_dashboard/install_systemd.sh`. Скрипт перезапишет systemd unit, мягко перезапустит сервис и включит auto-update timer.

## Автообновление

```bash
systemctl list-timers | grep mc-admin-dashboard
```
