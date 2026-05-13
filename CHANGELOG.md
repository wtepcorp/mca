# Changelog

## [0.2.1](https://github.com/wtepcorp/mca/compare/v0.2.0...v0.2.1) (2026-05-13)


### Bug Fixes

* prune dashboard history retention ([306556b](https://github.com/wtepcorp/mca/commit/306556bb2fa33cbd6432c931e1d5670443875ad0))
* update release version marker ([144e0fd](https://github.com/wtepcorp/mca/commit/144e0fdd7443d3c2558869ab28e1be5fd97325cb))

## 0.2.0

- Добавлен Vue 3/TypeScript/PrimeVue интерфейс с разделами, графиками и отдельной тепловой картой.
- Backend разделен на модули, добавлены `/api/summary`, `/api/map`, `/api/history` и `/api/health`.
- Добавлены versioning/update flow, systemd install и публичная read-only конфигурация.
