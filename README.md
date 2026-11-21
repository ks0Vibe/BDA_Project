# Прогноз оттока абонентов — Big Data Analytics

Проект прогнозирует отток на **30 дней вперёд** по CDR, обращениям в поддержку
и качеству сети. Источник — локальный **TDG Generator**, без скачивания чужих данных.
Исходные 16 ноутбуков и 18 презентаций изучены; их соответствие реализации описано
в [docs/sources_review.md](docs/sources_review.md).

Учебные презентации и исходные домашние работы хранятся локально в
`course_materials/presentations/` и `course_materials/notebooks/`.
Каталог `course_materials/` исключён из Git, Docker-контекста и архива проекта.
В репозитории остаётся итоговый ноутбук `Churn_Project.ipynb`.

Начните с [итогового ноутбука](Churn_Project.ipynb),
[презентации на 5 слайдов](presentation.pptx) или
[итогового отчёта](deliverables/reports/modeling_report.md).

## Результат

Рабочая модель выбирается по validation ROC-AUC из Logistic Regression, Random Forest
и XGBoost с Random Search. Последующий временной test не участвует в выборе модели
и порога. Метрики выполненного запуска находятся в `deliverables/models/metrics.json`.
Сохранённая модель включает импутацию и все необходимые преобразования.

Профиль TDG `PROJECT`: 180 суток с 01.07.2025, 50 000 абонентов, целевой бюджет
6 млн CDR до отсева ушедших клиентов; фактически получено 5 800 304 CDR.
Это дополнительный профиль через адаптер, исходники генератора не изменены.
XS даёт только 30 дней и не позволяет честно проверить 30-дневный прогноз.
В `config.json` доступны как этот профиль, так и стандартные уровни TDG; для другого
периода нужно согласовать даты срезов и использовать отдельный `data.root`.

## Установка

Python 3.11. Команды выполняются из BDA:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py --config config.json
```

На macOS XGBoost требует OpenMP. Если `libomp` отсутствует, скрипт использует
OpenMP из установленного wheel scikit-learn, без изменения системных библиотек:

```bash
sh scripts/run_local.sh --config config.json
```

Для Linux достаточно `python main.py`. В Docker среда уже подготовлена.
Первый запуск генерирует около 0,9 ГБ сырого слоя и выполняет все этапы.
Рекомендуется минимум 4 ГБ свободной RAM и 3 ГБ диска, для Docker — дополнительно место под образ.
Java нужна только дополнительному Spark-этапу.

## Запуск и артефакты

```bash
python main.py --config config.json
python main.py --config config.json --no-cache
```

`--no-cache` повторно рассчитывает текущую версию, сохраняя предыдущий успешный
результат до завершения. Пути считаются относительно расположения config.json.
Параметры генератора, окон, временных срезов, качества, моделей, Random Search,
стоимости ошибок, путей и логирования собраны в конфиге.

| Путь | Назначение |
| --- | --- |
| `data/tdg/raw/` | Неизменённый Bronze: CDR, tickets, telemetry и справочники |
| `data/tdg/late_delivery/` | Поздние поставки, исключены по умолчанию |
| `data/tdg/reference/churn_truth.csv` | Только формирование целевой переменной |
| `artifacts/current.json` | Ссылка на завершённую версию запуска |
| `artifacts/runs/<id>/silver/` | Очищенные посуточные Snappy Parquet |
| `artifacts/runs/<id>/gold/` | Train, validation, test и test predictions |
| `artifacts/runs/<id>/quarantine/` | Повреждённые строки с номером и причиной |
| `artifacts/runs/<id>/models/` | Pipeline, модели сравнения, imputer, baseline scaler, признаки, метрики, порог |
| `artifacts/runs/<id>/reports/` | Паспорт, DQ, split audit, моделирование, ошибки, интерпретация |
| `artifacts/runs/<id>/figures/` | EDA, важность, ROC/PR, confusion matrix и цена ошибок |
| `artifacts/runs/<id>/checksums.json` | SHA-256 всех файлов завершённого запуска |
| `logs/pipeline.log` | Этапы, ошибки, cache hit, время выполнения |
| `deliverables/` | Компактные копии отчётов, моделей и проверок для сдачи |
| `presentation.pptx`, `presentation.pdf` | Пять слайдов, PowerPoint редактируемый |
| `architecture.md`, `architecture.png` | Архитектурная схема |
| `refactoring_report.md` | Обоснование рефакторинга и обнаруженные сложности |

Идемпотентность: ключ запуска зависит от конфигурации, фактического MANIFEST,
кода и версий библиотек. На входе проверяются байты всех исходных файлов.
Готовый кэш переиспользуется только при совпадении всех контрольных сумм.
Незавершённый каталог не становится текущим; параллельная запись блокируется.
`logs/` — журнал событий, в нём новые записи при каждом запуске ожидаемы.

## Docker

```bash
docker build -t bda-churn:local .
mkdir -p data artifacts/docker logs/docker
docker run --rm \
  --mount "type=bind,source=$PWD/data,target=/app/data" \
  --mount "type=bind,source=$PWD/artifacts/docker,target=/app/artifacts" \
  --mount "type=bind,source=$PWD/logs/docker,target=/app/logs" \
  bda-churn:local
```

Если `data/tdg` отсутствует, генерация выполняется внутри контейнера.
Если данные уже готовы, mount источника можно сделать `readonly`.
Повтор той же команды проверяет cache hit. Результаты контейнера хранятся отдельно
от локальных; Python и платформа могут отличаться, поэтому ID запусков различаются.
Фактическая проверка Docker документируется в `deliverables/validation.json`.

## Spark

Отдельный исполняемый этап демонстрирует перенос подготовки в Spark:
чтение всего Silver, агрегаты по абоненту, RDD/DataFrame, cache, lineage,
broadcast малого справочника, AQE и проверка эквивалентности salting.
Результаты — `deliverables/spark/`, включая реальные планы и время.
Модель основного локального конвейера обучается scikit-learn/XGBoost на Gold.

```bash
docker build -f Dockerfile.spark -t bda-churn-spark:local .
RUN_PATH=$(python -c 'import json; print("artifacts/"+json.load(open("artifacts/current.json"))["path"])')
docker run --rm --mount "type=bind,source=$PWD,target=/work" \
  bda-churn-spark:local --run "/work/$RUN_PATH" \
  --data /work/data/tdg --out /work/deliverables/spark
```

Без Docker: JDK 17/21, `pip install -r requirements-spark.txt`, затем
`python scripts/spark_analysis.py --run "$RUN_PATH" --data data/tdg --out deliverables/spark`.
Скорость на 1 ТБ и SLA 5 минут на 10 млн абонентов требуют отдельных кластерных замеров.

## Проверки и inference

```bash
python -m unittest discover -s tests -v
python scripts/verify_project.py
python scripts/predict.py --run "$RUN_PATH" \
  --input "$RUN_PATH/gold/test.parquet" --output artifacts/predictions.parquet
python scripts/build_presentation.py
```

На macOS эти команды запускаются с OpenMP-путём, если libomp не установлен:

```bash
export DYLD_LIBRARY_PATH="$(.venv/bin/python -c 'import sklearn; from pathlib import Path; print(Path(sklearn.__file__).parent / ".dylibs")')"
```

Inference не требует меток: достаточно `subscriber_key` и колонок `models/features.json`.
Полный преобразователь загружается из `model.joblib`, отдельно применять scaler не нужно.
Jupyter: выберите ядро установленного окружения и выполните `Churn_Project.ipynb` целиком.

## Ограничения

Данные полностью синтетические. `retention_contact`, будущий `closed_ts`, `status`
и дата оттока не используются в признаках. Метка — фактический уход в следующие
30 суток, не случайная разметка и не отсутствие активности в прошлом.
Одни абоненты могут присутствовать в разных временных срезах; идентификатор модели не передаётся.
Цены FP/FN условные, оценки риска не откалиброваны. Эффект удержания надо проверять
на реальной CRM и в A/B-тесте. Это учебный прототип, промышленная готовность не заявляется.

Проект сохранён в локальном Git-репозитории. Удалённый репозиторий не задан.
