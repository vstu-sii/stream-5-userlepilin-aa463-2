# Plantrace · БЗ28

Лепилин Александр Андреевич, ИВТ-463 · индивидуально, Product / AI / Delivery / Quality.

CPU-прототип строит черновую границу одной квартиры и выделяет штрихи стен. Помещения, двери, лоджии и размеры требуют проверки. Не использовать для обмеров.

## Публичный стенд

[Открыть Plantrace](https://plantrace-bz28.delightfulcustard5.chatgpt.site/) · [Версия и состояние](https://plantrace-bz28.delightfulcustard5.chatgpt.site/health.json)

На стенде можно сравнить прогноз с черновой разметкой восьми реальных фотографий без входа в аккаунт. На PT-015 видно, как в контур попал общий коридор. На PT-014 модель запрашивает пересъёмку. Прогнозы рассчитаны заранее на версии trace-real-1. Для восьми опубликованных входов статусы и IoU совпали с локальным запуском trace-real-1.1 без резервного классификатора. Для своего файла используйте локальный запуск ниже.

## Запуск из корня через Docker Compose

```sh
docker compose up -d
curl -fsS --retry 15 --retry-all-errors --retry-delay 2 --max-time 5 http://127.0.0.1:8874/health
docker compose down
```

Сервис готов, когда в ответе есть `"ready": true`. Локальная заглушка сообщает состояние сервиса и версию модели. Подробности в [инструкции по запуску](docs/deploy.md).

## Пилот на фотографиях

[21 снимок с черновой разметкой](docs/quality/pilot/labels.json) из 50 собранных планов. Десять использованы для обучения, десять для сравнения контуров и один для проверки отказа. На десяти контурах средний IoU составил 0,6816. Порог 0,85 прошли 3 из 10 при цели 8 из 10. Независимой проверки пока нет. [Замеры](docs/experiments/lab1.md) · [Вопросы к защите](docs/defense.md).

Команда `python evals.py` по умолчанию проверяет пилот. В [набор подтверждённых пар](docs/quality/golden-dataset/) черновики не входят.

Для просмотра всех 11 примеров разработки откройте в браузере файл `/tmp/plantrace-demo/index.html` после сборки через `demo.py`. Для проверки на новом снимке используйте команду `python -m plantrace` ниже.

## Запуск из корня на Python 3.12

При наличии uv первые три команды можно заменить на `uv venv --python 3.12 .venv`, `. .venv/bin/activate` и `uv pip install -r requirements.txt`.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m plantrace docs/quality/pilot/images/PT-002.webp /tmp/flat-result
python -m unittest discover -s tests -v
python evals.py
python diagnostics.py
python demo.py /tmp/plantrace-demo
```

Для своего файла укажите путь вместо docs/quality/pilot/images/PT-002.webp и новую пустую по имени папку, которой ещё нет. PNG, JPEG, WebP до 8 МиБ и 16 Мп. Время в plan.json включает декодирование и формирование файлов в памяти, исключает запись. Система координат после EXIF, начало слева сверху, X вправо, Y вниз. Маска в исходном разрешении, наложение до 1280 px. В SVG граница векторная, штрихи растровые. При retake SVG отсутствует. Не публикуйте результаты с частными планами.

## Навигация

- **plantrace/** — vision.py оценивает наклон и классифицирует штрихи, geometry.py собирает область, engine.py решает, можно ли её показать.
- **train.py** обучает классификатор. **pilot.py** воспроизводит обучение и сравнение на фотографиях. **diagnostics.py** показывает пропуски и лишнюю площадь. **examples.py** выбирает реальный WebP из пилота. **evals.py**, **tests/** и **docs/quality/** задают проверки.
- **benchmark.py** сравнивает модели на локальном снимке, **review.py** формирует частный HTML. Для обычного запуска снимок не требуется.
- **service.py**, **Dockerfile**, **compose.yaml**, **compose.dev.yml**, **.env.example** и **.github/workflows/ci.yml** отвечают за стенд и доставку.
- [Продукт](docs/prd.md) · [Бриф](docs/brief.md) · [Исследование](docs/research.md) · [Решение](docs/adr/001-recognition.md) · [Замеры](docs/experiments/lab1.md) · [Данные](docs/quality/golden-dataset-plan.md) · [Выкатка](docs/deploy.md). В notebooks/ — повторяемый опыт.
