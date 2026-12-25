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
