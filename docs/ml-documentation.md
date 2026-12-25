# Передача модели

Релиз измерений v2.1.0-lab5, коммит be228e3. Для сборки используем исправленный тег v2.1.0-lab5.1, коммит 5a0ac32. Для проверки из отдельной чистой копии используем Python 3.12 и Docker Compose. В корне тега выполняем

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements.lock
.venv/bin/python -m annotation.bundle --check docs/quality/golden-dataset/cases.json
.venv/bin/python baseline.py --gate
.venv/bin/python -m unittest discover -s tests -t .
docker build -t plantrace:v2.1.0-lab5.1 .
```

Базовый образ закреплён по digest. Зависимости сверяются по SHA-256. Цель воспроизводимости — одинаковые версии, статусы и геометрия. Время и digest результирующего образа могут различаться между платформами.

[Вход](../plantrace/engine.py) — один PNG, JPEG или WebP до 8 МиБ, 16 Мп и 8192 px на сторону. После поворота по EXIF и нормализации длинной стороны [vision.py](../plantrace/vision.py) выделяет штрихи. Коэффициенты BETA лежат там же. [Геометрия](../plantrace/geometry.py) замыкает контур. analyze возвращает отчёт и файлы. При retake отдаём маску и наложение без SVG. Пример вызова — [smoke_api.py](../smoke_api.py).

[Обучение](../train.py) отделено от оценки. Десять train не входят в эталон. Ветки и CI используют 11 dev для регрессии. [Протокол](../tests/evals/README.md) фиксирует отдельный замер на теге. Его [результат](experiments/release.json) и отчёты добавлены в ветку следующим коммитом. 19 отложенных снимков уже вскрыты. Для следующей независимой приёмки нужен новый набор. У контрольных примеров неизвестны группы квартир и серий. Уверенность в независимости ограничена.

## Контракт распознавания trace-real-2.1

Вызывающая сторона — [service.app](../service.py). В [POST /v1/plans](../api/openapi.yaml) передаём тело изображения без multipart. Приложение вызывает [analyze(raw)](../plantrace/engine.py) и получает пару из словаря отчёта и словаря файлов. Технические параметры задаёт приложение.

| Поле | Тип и правило |
|---|---|
| raw | bytes, PNG/JPEG/WebP, 1–8 388 608 байт, один кадр |
| report.source_px и report.contour | [ширина, высота] и список [x,y] от верхнего левого угла после поворота EXIF. При retake контур пуст |
| report.status, reasons, elapsed_ms | ok, review или retake, список причин и вычислительное время в мс |
| files | mask.png и overlay.png как bytes. plan.svg есть при наличии контура. HTTP кодирует файлы в base64 |
| id | 32 шестнадцатеричных символа. Создаёт приложение. Запись БД подтверждается перед ответом 200 |

400 означает отсутствие длины или пустой файл, 413 — превышение лимита, 415 — неподдерживаемый тип, 422 — ошибка декодирования. Сбой модели или журнала даёт 503 без экспорта. При retake возвращаем 200 и запрашиваем новый снимок. Пример запроса к dev

```sh
curl -fsS -H 'Content-Type: image/png' --data-binary @docs/quality/golden-dataset/images/PT-035.png http://127.0.0.1:8874/v1/plans | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["report"]["status"],sorted(d["files"]))'
```

Контрольный результат — review и три файла. Проверки описаны в [сценариях отказов](failure-scenarios.md).

Параметры модели версионируются в [vision.BETA](../plantrace/vision.py), длинная сторона 768 px, порог линейной оценки −1, seed выборки обучения 42. Промпты, temperature, токены и инструменты языкового агента отсутствуют. Python вызывает модель и журнал сам. Для воспроизведения весов служит `python pilot.py` на предварительно размеченных штрихах, для проверки качества — `python baseline.py --gate` на подтверждённых контурах dev.
