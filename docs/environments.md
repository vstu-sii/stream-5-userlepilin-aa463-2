# Среды и выпуск

Общая конфигурация [compose.dev.yml](../compose.dev.yml) задаёт приложение, журнал, закрытую сеть проекта, проверки готовности и том history. Для разработки используем compose.yaml на 8874. Для каждой следующей среды Compose создаёт свою сеть и свой том. Приложение слушает только loopback хоста. Порт БД не опубликован.

## Staging на Mac или Linux

В корне проекта с Docker Compose и Python 3.12 выполняем в отдельном терминале

```sh
export COMPOSE_FILE=compose.dev.yml:compose.staging.yml PLANTRACE_PORT=8876
docker compose build plantrace
docker compose up --no-build -d --wait --wait-timeout 90
docker compose ps
start=$(date -u +%Y-%m-%dT%H:%M:%SZ)
python smoke_api.py
python e2e.py
docker compose logs --since "$start" --no-log-prefix plantrace | python monitoring/dashboard.py monitoring/staging.html --source "staging · 8876" --gate
```

Оба контейнера используют образ plantrace:staging. Для команд Python нужны requirements.txt и [браузер](agent-workflow.md). На Mac использовали `PT_BROWSER_CHANNEL=chrome python e2e.py --output docs/experiments/staging-e2e.json`. Завершение в том же терминале — `docker compose down`, без удаления тома.

## Как читать дашборд

В локальной разметке на 8875 значок графика возле справки открывает [/dashboard](http://127.0.0.1:8875/dashboard) в новой вкладке. Страница показывает последнюю выгрузку monitoring/staging.html. Для обновления выполняем команду выгрузки выше и перезагружаем вкладку. На сервер разметки не передаём управление Docker.

25.12.2026 на 8876 оба контейнера healthy. Сохранили [отдельный E2E-прогон](experiments/staging-e2e.json) с четырьмя загрузками. Для [нового снимка дашборда](../monitoring/staging.html) в 14:13 МСК повторили только smoke_api.py с начала нового окна. Время в журнале контейнера указано в UTC.

| Раздел | Источник | Наблюдение |
|---|---|---|
| Метрики HTTP | Считаем коды ответов сервера независимо от запуска модели | 3 загрузки, все 2xx. Две успешные проверки готовности, 5xx нет |
| Журнал HTTP | Отдельные строки доступа WSGI | POST /v1/plans в 11:13:31–33, код 200. Выводим время, маршрут, код и размер ответа, исключаем адрес клиента |
| Трассы приложения | Два JSON-события с общим trace_id | 3 цепочки engine.analyze → journal.record. p95 суммы этапов 326,6 мс. Сигналов нет |

При раннем отказе до вызова модели запрос остаётся в HTTP-журнале без спанов. Связать строку доступа с конкретным ID при параллельной работе по одному времени нельзя. Сумма этапов не включает сеть и кодирование ответа. Снимок показывает выбранное окно, долгосрочная доступность по нему неизвестна.

В CI запускаем [проверку](../monitoring/dashboard.py) с --gate. Отсутствие записей HTTP или трасс, HTTP 5xx, неполная цепочка, ошибка этапа, сумма свыше 2000 мс или ненулевые счётчики LLM приводят к ненулевому коду выхода. [Тесты](../tests/test_infrastructure.py) проверяют независимость счётчиков и отказ журнала.

## Production

[CI](../.github/workflows/ci.yml) проверяет архитектуру, [пороги dev](../.github/workflows/quality-gates.yml), API и UI на staging. На push в main сохраняет именно проверенный образ с тегом SHA. После успешных заданий [deploy](../.github/workflows/deploy.yml) загружает архив, проверяет тег и запускает Compose с compose.production.yml на 8877. Для отката загружаем архив предыдущего успешного main и задаём его SHA в RELEASE_TAG. Том сохраняем.

Сейчас выкладка отключена. Для включения нужен изолированный Linux x64 runner с меткой plantrace-production, доступом только к доверенному выпуску, Docker Compose, curl, средой production и переменной репозитория PLANTRACE_PRODUCTION=enabled. Публичный HTTPS, ограничения доступа и внешний тест не настроены. Выпуска на сервер не было. Конфигурацию проверяем без запуска

```sh
PLANTRACE_PORT=8877 RELEASE_TAG=ci docker compose -f compose.dev.yml -f compose.production.yml config --quiet
```
