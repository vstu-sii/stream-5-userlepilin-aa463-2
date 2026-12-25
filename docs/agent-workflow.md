# Как проверить MVP

[Локальное приложение](http://127.0.0.1:8874/) · [сквозной тест](../e2e.py) · [результат с трассами](experiments/e2e.json).

Публичный [стенд ЛР1](https://plantrace-bz28.delightfulcustard5.chatgpt.site/) показывает сохранённые результаты предыдущей модели. Публичного адреса загрузки для trace-real-2.1 пока нет. Для внешней приёмки нужны HTTPS, ограничение запросов, согласованный доступ и проверка с другого устройства. Порт журнала остаётся внутренним.

## Повторение на Mac или в CI

Из корня с Python 3.12 и Docker Compose выполняем

```sh
docker compose up -d --build --wait --wait-timeout 90
curl -fsS http://127.0.0.1:8874/health
python -m pip install playwright==1.52.0
python -m playwright install chromium --only-shell
python e2e.py --output e2e-local.json
```

Для установленного Chrome можно использовать `PT_BROWSER_CHANNEL=chrome python e2e.py`. Отдельный браузер загружает PT-002, PT-015, PT-014 и снова PT-002. В каждом случае проверяем переключение слоёв, результат запроса, текст причин, запись в базе и две записи трассировки. Проверяем разбор загруженного SVG для пригодного снимка, отсутствие ссылок экспорта при пересъёмке и замену предыдущего результата. В локальном прогоне все четыре цепочки завершились. Отклонение UC1 зафиксировано [в требованиях v2](use-cases/requirements-v2.md).

## Трассировка

В [service.py](../service.py) создаём идентификатор перед вызовом модели. Длительность engine.analyze включает предобработку, вызовы классификатора и сборку ответа модели. journal.record охватывает запись в отдельный сервис. Эти этапы имеют общий trace_id с идентификатором в UI, API и SQLite. Локальная модель компьютерного зрения не вызывает LLM, поэтому llm_calls и tokens равны нулю. Смотрим последние этапы в журнале

```sh
docker compose logs --no-log-prefix --tail 40 plantrace
docker compose exec -T journal python -c 'import sqlite3; print(sqlite3.connect("file:/journal/plantrace.sqlite3?mode=ro",uri=True).execute("SELECT id,model,status,elapsed_ms FROM run ORDER BY rowid DESC LIMIT 4").fetchall())'
```

База очищает записи старше семи суток при следующей записи. Сохранённый отчёт содержит только результаты и технические идентификаторы. Ошибка вычисления и сбой журнала дают 503 с разными сообщениями. [План работ](iteration-notes.md).
