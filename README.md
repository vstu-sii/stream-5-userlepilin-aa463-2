# Plantrace · БЗ28

Лепилин Александр, ИВТ-463 · индивидуально, Product / AI / Delivery / Quality.

CPU-прототип строит черновую границу одной квартиры и выделяет штрихи стен. Помещения, двери, лоджии и размеры требуют проверки. Не использовать для обмеров. Публичный стенд пока не развёрнут.

## Запуск из корня на Python 3.12

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python examples.py /tmp/flat.png
python -m plantrace /tmp/flat.png /tmp/flat-result
python -m unittest discover -s tests -v
python evals.py
docker compose up -d --wait
curl -f http://127.0.0.1:8874/health
docker compose down
```

Для своего файла укажите путь вместо /tmp/flat.png и новую пустую по имени папку, которой ещё нет. PNG, JPEG, WebP до 8 МиБ и 16 Мп. Время в plan.json включает декодирование и формирование файлов в памяти, исключает запись. Система координат после EXIF, начало слева сверху, X вправо, Y вниз. Маска в исходном разрешении, наложение до 1280 px. В SVG граница векторная, штрихи растровые. При retake SVG отсутствует. Не публикуйте результаты с частными планами.

## Навигация

- **plantrace/** — vision.py оценивает наклон и классифицирует штрихи, geometry.py собирает область, engine.py решает, можно ли её показать.
- **train.py** воспроизводит базовые коэффициенты на синтетике и поддерживает [обучение на проверенных фотографиях](docs/quality/golden-dataset-plan.md). **examples.py** строит проверочный план. **evals.py**, **tests/** и **docs/quality/** задают проверки.
- **benchmark.py** сравнивает модели на локальном снимке, **review.py** формирует частный HTML. Для обычного запуска снимок не требуется.
- **service.py**, **Dockerfile**, **compose.yaml**, **compose.dev.yml**, **.env.example** и **.github/workflows/ci.yml** отвечают за стенд и доставку.
- [Продукт](docs/prd.md) · [Бриф](docs/brief.md) · [Исследование](docs/research.md) · [Замеры](docs/experiments/lab1.md) · [Данные](docs/quality/golden-dataset-plan.md) · [Выкатка](docs/deploy.md). В notebooks/ — повторяемый опыт.

## Проектирование и демонстрация

Откройте http://127.0.0.1:8874 после запуска Compose. Выберите снимок, переключите исходник и наложение. При retake замените снимок. Вне Docker можно запустить `python service.py` на http://127.0.0.1:8000 с встроенным журналом SQLite. Для пакетной проверки используйте `python batch.py ../private/inbox ../private/run-01`, укажите новую папку результата. Дубликаты определяются по полному совпадению декодированных пикселей. Пересжатые и зеркальные варианты проверяются человеком.

- [UC](docs/use-cases/README.md) и [диаграмма](docs/use-cases/flow.puml), [границы MVP](docs/roadmap.md), [решения](docs/adr/).
- [Контекст](docs/architecture/context.puml) и [контейнеры](docs/architecture/container.puml). Из корня запустите `npx --yes aact@beta check`.
- [Обработка](docs/ai-pipeline.md), [OpenAPI](api/openapi.yaml), [новый эксперимент](docs/experiments/lab2.md), [прототип](frontend/prototype/index.html).
- [Схема SQLite](database/schema.sql), [ERD](database/erd.puml), [тест-план](docs/quality/test-plan.md), [угрозы](docs/quality/threat-model.md), [приёмка](docs/quality/dod.md), [защита](docs/defense.md).

### До приёмки

Собрано 24 снимка для разметки. Подтверждённых пар в репозитории пока нет. Синтетические проверки не измеряют качество на объявлениях. Внешнее прохождение UC и интервью не проведены. Нужны подтверждение запуска Compose после изменений, скриншоты интерфейса и внешний адрес стенда.
