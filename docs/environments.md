# Среды и выпуск

Общая конфигурация [compose.dev.yml](../compose.dev.yml) задаёт приложение, журнал, закрытую сеть проекта, проверки готовности и том history. Для разработки используем compose.yaml на 8874. Для каждой следующей среды Compose создаёт свою сеть и свой том. Приложение слушает только loopback хоста. Порт БД не опубликован.

## Staging на Mac или Linux

В корне проекта с Docker Compose и Python 3.12 выполняем в отдельном терминале

```sh
export COMPOSE_FILE=compose.dev.yml:compose.staging.yml PLANTRACE_PORT=8876
docker compose build plantrace
docker compose up --no-build -d --wait --wait-timeout 90
docker compose ps
python smoke_api.py
python e2e.py
docker compose logs --no-log-prefix plantrace | python monitoring/dashboard.py staging.html --gate
```

Оба контейнера используют образ plantrace:staging. Для команд Python нужны requirements.txt и [браузер](agent-workflow.md). На Mac использовали `PT_BROWSER_CHANNEL=chrome python e2e.py --output docs/experiments/staging-e2e.json`. Завершение в том же терминале — `docker compose down`, без удаления тома.

25.12.2026 на 8876 оба контейнера healthy. Прошли три запроса smoke_api и [четыре браузерных прогона](experiments/staging-e2e.json). В [снимке дашборда](../monitoring/staging.html) семь цепочек, p95 суммы этапов 401 мс, ноль сигналов. Это локальное окно измерений. Для обновления повторяем последнюю команду. Контроль возвращает код 1 при незавершённой цепочке, ошибке, сумме свыше 2000 мс или ненулевом числе LLM-вызовов и токенов. Логи без спанов не включены в знаменатель.

## Production

[CI](../.github/workflows/ci.yml) проверяет архитектуру, [пороги dev](../.github/workflows/quality-gates.yml), API и UI на staging. На push в main сохраняет именно проверенный образ с тегом SHA. После успешных заданий [deploy](../.github/workflows/deploy.yml) загружает архив, проверяет тег и запускает Compose с compose.production.yml на 8877. Для отката загружаем архив предыдущего успешного main и задаём его SHA в RELEASE_TAG. Том сохраняем.

Сейчас выкладка отключена. Для включения нужен изолированный Linux x64 runner с меткой plantrace-production, доступом только к доверенному выпуску, Docker Compose, curl, средой production и переменной репозитория PLANTRACE_PRODUCTION=enabled. Публичный HTTPS, ограничения доступа и внешний тест не настроены. Выпуска на сервер не было. Конфигурацию проверяем без запуска

```sh
PLANTRACE_PORT=8877 RELEASE_TAG=ci docker compose -f compose.dev.yml -f compose.production.yml config --quiet
```
