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
docker compose -f compose.dev.yml up --build --wait
curl -f http://127.0.0.1:8874/health
docker compose -f compose.dev.yml down
```

Для своего файла укажите путь вместо /tmp/flat.png и новую пустую по имени папку, которой ещё нет. PNG, JPEG, WebP до 8 МиБ и 16 Мп. Время в plan.json включает декодирование и формирование файлов в памяти, исключает запись. Система координат после EXIF, начало слева сверху, X вправо, Y вниз. Маска в исходном разрешении, наложение до 1280 px. В SVG граница векторная, штрихи растровые. При retake SVG отсутствует. Не публикуйте результаты с частными планами.

## Навигация

- **plantrace/** — vision.py оценивает наклон и классифицирует штрихи, geometry.py собирает область, engine.py решает, можно ли её показать.
- **train.py** воспроизводит коэффициенты на синтетике. **examples.py** строит проверочный план. **evals.py**, **tests/** и **docs/quality/** задают проверки.
- **benchmark.py** сравнивает модели на локальном снимке, **review.py** формирует частный HTML. Для обычного запуска снимок не требуется.
- **service.py**, **Dockerfile**, **compose.dev.yml**, **.env.example** и **.github/workflows/ci.yml** отвечают за стенд и доставку.
- [Продукт](docs/prd.md) · [Бриф](docs/brief.md) · [Исследование](docs/research.md) · [Замеры](docs/experiments/lab1.md) · [Данные](docs/quality/golden-dataset-plan.md) · [Выкатка](docs/deploy.md). В notebooks/ — повторяемый опыт.
