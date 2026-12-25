# Plantrace
2026, 4 курс · userlepilin_aa463

БЗ28 · обработка фотографий планировок

## Тестирование и метрики · работа 5

[Релиз и запуск](docs/ml-documentation.md) · [Качество](docs/quality/final-quality-report.md) · [Метрики](docs/ml-final-metrics.md) · [Эксперименты](docs/experiments/lab5.md) · [Надёжность](docs/reliability.md) · [Нагрузка](docs/load-testing.md) · [Отказы](docs/failure-scenarios.md) · [Риски](docs/quality/final-security-report.md).

[North Star](docs/north-star.md) · [Оценка по PRD](docs/acceptance.md) · [Показ](docs/demo-narrative.md) · [Проверяемые факты](docs/quality/trust-facts.md).

На теге v2.1.0-lab5 обработали 30 реальных снимков, включая 19 ранее отложенных. Порог IoU 0,85 прошли 16 из 29 контуров при цели 24. p95 составил 472,5 мс. Исправление v2.1.0-lab5.1 сохранило реализацию модели и устранило конфликт имён в тестах. Нужна ручная сверка.

## Инфраструктура · работа 4

[Staging и выпуск](docs/environments.md) · [Дашборд](monitoring/staging.html) · [A/B](docs/experiments/lab4.md) · [Стоимость](docs/ml-cost.md) · [Модель](docs/ml-changes.md) · [Требования v3](docs/use-cases/requirements-v3.md) · [MVP](docs/mvp-scope.md) · [Остаток](docs/burndown.md) · [Приёмки](docs/acceptance.md).

Локальный staging прошёл три API-запроса и четыре браузерных сценария. CI проверяет все 11 dev, 19 blind в ЛР4 исключены из CI. Выкладка на сервер ещё не включена.

## MVP · работа 3

[Запуск и сквозной тест](docs/agent-workflow.md) · [измерения](docs/experiments/lab3.md) · [ошибки](docs/quality/eval-report-1.md) · [требования v2](docs/use-cases/requirements-v2.md) · [следующий спринт](docs/iteration-notes.md).

В Compose проверили UI → API → локальная модель → журнал SQLite. Публичный API ещё не развёрнут. На 11 эталонах dev совпали 10 статусов, пять из десяти контуров достигли IoU 0,85. Проверка регрессий — `python baseline.py --gate`. [Трассы и сценарии](docs/experiments/e2e.json) получены локально.


Лепилин Александр Андреевич, ИВТ-463 · индивидуально, Product / AI / Delivery / Quality.

CPU-прототип строит черновую границу одной квартиры и выделяет штрихи стен. Помещения, двери, лоджии и размеры требуют проверки. Не использовать для обмеров.

[Публичный стенд ЛР1](https://plantrace-bz28.delightfulcustard5.chatgpt.site/) · [Статус публикации](https://plantrace-bz28.delightfulcustard5.chatgpt.site/health.json). Сайт показывает восемь заранее рассчитанных примеров trace-real-1. Локально в ЛР2 запускаем trace-real-2.1 с обработкой нового файла и журналом SQLite.

## Локальный запуск ЛР2

```sh
docker compose up -d --build --wait --wait-timeout 90
curl -fsS http://127.0.0.1:8874/health
```

Открываем [прототип](http://127.0.0.1:8874/). Проверяем выбор файла и переключение слоёв. Ожидаем два healthy в `docker compose ps`, ready=true и trace-real-2.1. Завершаем командой `docker compose down`. Для воспроизведения на реальных планах используем [PT-002](docs/quality/pilot/images/PT-002.webp) и [PT-015](docs/quality/pilot/images/PT-015.webp) для сверки и [PT-014](docs/quality/pilot/images/PT-014.webp) для пересъёмки. Ранние макеты интерфейса в frontend/prototype в оценку не входят.

## Запуск из корня на Python 3.12

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m plantrace docs/quality/pilot/images/PT-002.webp /tmp/flat-result
python -m unittest discover -s tests -v
python evals.py
python diagnostics.py
```

Для своего файла укажите путь вместо docs/quality/pilot/images/PT-002.webp и новую пустую по имени папку, которой ещё нет. PNG, JPEG, WebP до 8 МиБ и 16 Мп. Время в plan.json включает декодирование и формирование файлов в памяти, исключает запись. Система координат после EXIF, начало слева сверху, X вправо, Y вниз. Маска в исходном разрешении, наложение до 1280 px. В SVG граница векторная, штрихи растровые. При retake SVG отсутствует. Не публикуйте результаты с частными планами.

## Навигация

- **plantrace/** — vision.py оценивает наклон и классифицирует штрихи, geometry.py собирает область, engine.py решает, можно ли её показать.
- **train.py** поддерживает [обучение на проверенных фотографиях](docs/quality/golden-dataset-plan.md). **examples.py** выбирает реальный WebP из пилота. **evals.py**, **tests/** и **docs/quality/** задают проверки.
- **benchmark.py** сравнивает модели на локальном снимке, **review.py** формирует частный HTML. Для обычного запуска снимок не требуется.
- **service.py**, **Dockerfile**, **compose.yaml**, **compose.dev.yml**, **.env.example** и **.github/workflows/ci.yml** отвечают за стенд и доставку.
- [Продукт](docs/prd.md) · [Бриф](docs/brief.md) · [Исследование](docs/research.md) · [Замеры](docs/experiments/lab1.md) · [Данные](docs/quality/golden-dataset-plan.md) · [Выкатка](docs/deploy.md). В notebooks/ — повторяемый опыт.

## Проектирование и демонстрация

Откройте http://127.0.0.1:8874 после запуска Compose. Выберите снимок, переключите исходник и наложение. При retake замените снимок. Вне Docker можно запустить `python service.py` на http://127.0.0.1:8000 с встроенным журналом SQLite. Для пакетной проверки используйте `python batch.py ../private/inbox ../private/run-01`, укажите новую папку результата. Дубликаты определяются по полному совпадению декодированных пикселей. Пересжатые и зеркальные варианты проверяются человеком.

- [UC](docs/use-cases/README.md) и [диаграмма](docs/use-cases/flow.puml), [границы MVP](docs/roadmap.md), [решения](docs/adr/).
- [Контекст](docs/architecture/context.puml) и [контейнеры](docs/architecture/container.puml). Из корня запустите `npx --yes aact@beta check`.
- [Обработка](docs/ai-pipeline.md), [OpenAPI](api/openapi.yaml), [новый эксперимент](docs/experiments/lab2.md), [прототип](frontend/prototype/index.html).
- [Схема SQLite](database/schema.sql), [ERD](database/erd.puml), [тест-план](docs/quality/test-plan.md), [угрозы](docs/quality/threat-model.md), [приёмка](docs/quality/dod.md), [защита](docs/defense.md).

## Качество и приёмка

Обучение, обработка и замеры используют только реальные фото и сканы. `python evals.py` без параметров воспроизводит пилот. Для [проверенных пар](docs/quality/golden-dataset/) явно указываем путь и раздел. [Пилот](docs/quality/pilot/labels.json) включает 10 train и 11 dev. На десяти черновых контурах получили IoU 0,7808 и 5/10 при пороге 0,85. Цель 8/10 пока не достигнута. [Сравнение и ошибки](docs/experiments/lab2.md#пилот-на-фотографиях).

В [golden dataset](docs/quality/golden-dataset/README.md) собрали [30 подтверждённых пар](docs/quality/golden-dataset/cases.json) из 50 реальных снимков. UC1 — 7, UC2 — 22, UC3 — 1. Одиннадцать вошли в dev, 19 отложили для blind. Проверка состава в CI и локально

```sh
python -m annotation.bundle --check docs/quality/golden-dataset/cases.json
```

[Путь запроса с вызовом классификатора](docs/ai-pipeline.md) · [Порядок отбора](docs/quality/golden-dataset-plan.md). Оценку на blind, интервью и [внешнее прохождение UC](docs/use-cases/protocol.md) пока не проводили.
