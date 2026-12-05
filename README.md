# Прогноз оттока абонентов · Big Data Analytics

**Статус CI:** [workflow подготовлен](docs/ci.yml), активация в GitHub Actions ожидает
разрешения `workflow` у токена публикации. Остальные изменения загружены в `main`.

Модель оценивает уход абонента **в следующие 30 дней** по истории CDR,
обращениям в поддержку и качеству сети. Данные синтетические: локальный TDG
Generator создаёт 180 суток наблюдений для 50 000 абонентов. Получено
5 800 304 CDR, 86 561 обращение и 1 154 230 записей телеметрии.

**Репозиторий для сдачи:** https://github.com/ks0Vibe/BDA_Project

Материалы защиты: [6 слайдов PPTX](presentation.pptx), [PDF](presentation.pdf),
[заметки докладчика](docs/defense_notes.md), [архитектура Mermaid](architecture.md),
[схема PNG](architecture.png), [итоговый ноутбук](Churn_Project.ipynb).
Презентация использует единое фиолетовое оформление; официальный мастер РТК ИТ
не предоставлен. Структура: титул → задача → архитектура → демо и результаты →
надёжность → улучшения и выводы.

## Быстрый запуск: Docker Compose

Нужны Git и Docker с Compose v2. Рекомендуется от 4 ГБ RAM и 5 ГБ свободного
диска с учётом образов. Выполняйте команды из корня проекта.

```bash
git clone https://github.com/ks0Vibe/BDA_Project.git
cd BDA_Project
docker compose up --build
```

Compose запускает три сервиса:

| Сервис | Назначение |
| --- | --- |
| `pipeline` | Генерация данных, очистка, признаки, обучение, snapshot DVC, публикация прогнозов |
| `db` | PostgreSQL 16: таблицы `pipeline_runs` и `predictions`, данные в Docker volume |
| `bi` | Streamlit: метрики моделей, распределение риска, очередь клиентов и экспорт CSV |

После успешного завершения `pipeline` откройте **http://localhost:8501**.
Первый запуск генерирует около 0,9 ГБ исходных данных; время зависит от машины.
`pipeline` — одноразовый сервис, код завершения `0` ожидаем. BI запускается
после него, БД должна пройти healthcheck. Внешний доступ к PostgreSQL не нужен.

```bash
docker compose ps -a
docker compose logs pipeline
docker compose up -d              # повторный запуск; обучение использует проверенный кэш
docker compose down               # остановка с сохранением данных БД
```

Исходные данные находятся в `data/tdg`, контейнерные артефакты —
`artifacts/compose`, логи — `logs/compose`. Они сохраняются на хосте.
Необязательные параметры БД и порт BI задаются через `.env` по образцу
[.env.example](.env.example). Значения по умолчанию предназначены для локального демо.
Повторная публикация одного `run_id` заменяет его прогнозы внутри транзакции:
дубли не появляются, ошибка откатывает изменения.

## Локальная установка

Python 3.11. Основной pipeline работает на pandas / scikit-learn / XGBoost;
Java нужна только дополнительному Spark-этапу.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python main.py --config config.json
python scripts/export_results.py
python scripts/export_features.py
```

На macOS при отсутствии `libomp` используйте `sh scripts/run_local.sh --config config.json`.
Этот скрипт выбирает OpenMP из установленного scikit-learn. Для проверок или inference
в том же терминале можно задать:

```bash
export DYLD_LIBRARY_PATH="$(.venv/bin/python -c 'import sklearn; from pathlib import Path; print(Path(sklearn.__file__).parent / ".dylibs")')"
```

`config.json` задаёт генератор, окна, временные срезы, модели, поиск параметров,
стоимость ошибок и пути. Пути считаются относительно конфига.
`--no-cache` принудительно пересчитывает запуск, сохраняя предыдущий успешный
результат до завершения. Локальный запуск без Compose не требует PostgreSQL.

## Версионирование данных: DVC

DVC и `dvc-gdrive` включены в `requirements-dev.txt`; `dvc init` уже выполнен.
Git хранит [data/features.parquet.dvc](data/features.parquet.dvc), сам Parquet —
в DVC. Snapshot содержит `train`, `validation`, `test`, метки, идентификатор,
дату среза и 24 разрешённых признака; экспериментальный признак утечки исключён.

**Remote по умолчанию — `gdrive`: [папка Google Drive](https://drive.google.com/drive/folders/1WlomcBsQxksvH7DfieTUCsDB9fErJtsp).**
Snapshot признаков загружен через `dvc push`. Проверен `dvc pull` в отдельном
репозитории с пустым кэшем: SHA-256 скачанного файла совпал с исходным.
Результат проверки записан в [deliverables/validation.json](deliverables/validation.json).

Авторизация выполнена через собственный OAuth-клиент Google типа Desktop app.
Настройки клиента и токены хранятся локально и не входят в Git. На другой машине
нужен Google-аккаунт с доступом к папке и локальная настройка OAuth по инструкции
ниже, затем `dvc pull`. Без подключения Drive исходные данные и snapshot можно
воспроизвести локально из TDG. Дополнительный remote `local` указывает на
`.dvc-storage/` текущей машины; для него тоже проверены push и восстановление.

```bash
# После локального обучения:
python scripts/export_features.py
# После Compose вместо этого: python scripts/export_features.py --artifacts artifacts/compose

dvc add data/features.parquet
dvc push
git add data/features.parquet.dvc
git commit -m "Update feature snapshot"
```

Для новой папки Google Drive скопируйте её ссылку и выполните:

```bash
python scripts/configure_dvc_gdrive.py 'https://drive.google.com/drive/folders/YOUR_FOLDER_ID'
dvc push                         # авторизация Google при первом обращении
git add .dvc/config
git commit -m "Configure Google Drive DVC remote"
git push
```

Если Google показывает «Это приложение заблокировано», в Google Cloud создайте
собственный проект, включите Google Drive API, настройте Google Auth Platform
(External, ваш аккаунт в Test users) и создайте OAuth-клиент типа Desktop app.
Скачайте JSON клиента и передайте его локальный путь:

```bash
python scripts/configure_dvc_gdrive.py \
  'https://drive.google.com/drive/folders/1WlomcBsQxksvH7DfieTUCsDB9fErJtsp' \
  --oauth-client '/absolute/path/to/client_secret.json'
dvc push -r gdrive
```

Скрипт сохраняет ID и секрет клиента только в игнорируемом `.dvc/config.local`.
JSON и OAuth-токены не добавляются в Git. Для скачивания существующего snapshot
после настройки выполните `dvc pull -r gdrive`. Для сохранения новой версии —
`dvc add data/features.parquet`, затем `dvc push -r gdrive`.

Можно передать `--service-account /absolute/path/to/key.json`, предварительно
предоставив этому аккаунту доступ к папке. Путь к ключу хранится только
в игнорируемом `.dvc/config.local`. Детали авторизации:
[официальная инструкция DVC](https://dvc.org/doc/user-guide/data-management/remote-storage/google-drive).
После подключения и загрузки snapshot другой участник выполняет `dvc pull`.

## Результаты

Рабочая модель выбирается **по validation ROC-AUC**. Порог минимизирует
`FP + 15 × FN` на validation; цены ошибок условные. Затем используется
отложенный временной test. Срезы: 29.09, 29.10 и 28.11.2025; горизонты меток
по 30 дней не пересекаются.

| Модель | Validation ROC-AUC | Test ROC-AUC |
| --- | ---: | ---: |
| Logistic Regression | 0,818 | 0,863 |
| Random Forest | 0,819 | 0,852 |
| **XGBoost** | **0,828** | **0,867** |

Для XGBoost: AP **0,423**, recall **0,659**, precision **0,196**.
Полные значения: [metrics.json](deliverables/models/metrics.json).
Сохранённый `model.joblib` содержит весь Pipeline с импутацией и преобразованиями.
BI показывает результаты выбранной версии из БД, включая отличия платформы.

## Артефакты и структура

| Путь | Содержимое |
| --- | --- |
| `main.py`, `churn_project/` | Конвейер, признаки, модели, отчёты, экспорт в БД |
| `tdg_generator/` | Исходный учебный генератор данных |
| `config.json` | Параметры воспроизводимого полного запуска |
| `data/features.parquet.dvc`, `.dvc/` | Версия набора признаков и настройки DVC |
| `Dockerfile`, `Dockerfile.bi`, `docker-compose.yml`, `bi/` | Контейнеры и BI |
| `docs/ci.yml`, `tests/` | Готовый workflow CI и тесты; активация workflow ожидает прав GitHub |
| `deliverables/models/` | Финальный Pipeline, список признаков, порог, метрики |
| `deliverables/reports/`, `deliverables/figures/` | Анализ качества данных, модели, ошибок и графики |
| `deliverables/run.json`, `deliverables/validation.json` | Происхождение результатов и протокол проверок |
| `deliverables/spark/` | Планы, замеры и отчёт дополнительного Spark-этапа |
| `scripts/`, `docs/` | Запуск, inference, экспорт, генерация слайдов и пояснения |

Создаваемые при запуске файлы в Git не хранятся:
`data/tdg`, `data/features.parquet`, `.dvc/cache`, `.dvc-storage`, `logs`, `artifacts`.
В `artifacts/runs/<id>` (или `artifacts/compose/runs/<id>`) находятся Silver,
Gold, карантин, все обученные модели, отчёты и `checksums.json`.
Старые логи, копии моделей сравнения, PNG-превью слайдов, промежуточные Spark Parquet
и архив сборки удалены из финальной версии репозитория.

## Проверки и GitHub Actions

Подготовленный [workflow CI](docs/ci.yml) запускает `pytest` на каждый `push`
и `pull_request` после активации в `.github/workflows/ci.yml`. Сейчас GitHub
отклоняет загрузку в этот путь: у токена нет разрешения `workflow`. Готовый
файл сохранён в `docs/ci.yml` для просмотра и ручного переноса; локально
`.github/workflows/ci.yml` находится в отдельном коммите для последующей отправки.

Workflow запускает тесты
с отдельной PostgreSQL, проверяет Compose и DVC-метаданные, собирает образы
pipeline и BI и проверяет импорты в контейнере. Секреты Google Drive для CI не нужны.
Workflow проверяет сборку; автоматического развёртывания или публикации образов нет.

```bash
python -m pytest -q
python scripts/verify_project.py   # после полного локального запуска
python scripts/build_presentation.py
```

Для интеграционного теста БД задайте `TEST_DATABASE_URL` — строку подключения
к тестовой PostgreSQL. Без неё только тест публикации БД пропускается.
Проверяются границы временных окон, очистка, запрет утечки, стоимость порога,
состав snapshot, повторная запись в БД и откат при ошибке.
`verify_project.py` проверяет кэш, хеши, загрузку модели и прогноз без меток.

Ключ кэша учитывает конфиг, MANIFEST источников, код, Python и версии библиотек.
Публикуется только завершённый каталог; запись блокируется через lock.
Текущий запуск задаётся `artifacts/current.json`.

## Inference и Spark

```bash
RUN_PATH=$(python -c 'import json; print("artifacts/" + json.load(open("artifacts/current.json"))["path"])')
python scripts/predict.py --run "$RUN_PATH" \
  --input "$RUN_PATH/gold/test.parquet" --output artifacts/predictions.parquet
```

Входу нужны `subscriber_key` и колонки `models/features.json`; метки не требуются.
Ноутбук `Churn_Project.ipynb` содержит разбор полного выполненного запуска.

Дополнительный Spark-этап демонстрирует RDD/DataFrame, cache, broadcast, AQE,
lineage и salting; обучение основной модели выполняется локальным конвейером.

```bash
docker build -f Dockerfile.spark -t bda-churn-spark:local .
docker run --rm --mount "type=bind,source=$PWD,target=/work" \
  bda-churn-spark:local --run "/work/$RUN_PATH" \
  --data /work/data/tdg --out /work/deliverables/spark
```

## Ограничения

Синтетические данные не подтверждают экономический эффект удержания.
`retention_contact`, `status`, ID и будущие события исключены из признаков;
`churn_truth` применяется только для разметки. Одни абоненты могут присутствовать
в разных временных срезах. Риски не калиброваны. Следующие шаги: реальные CRM-метки,
дополнительные backtests, мониторинг дрейфа, A/B-тест и кластерные замеры Spark.

Разбор исходных учебных материалов: [docs/sources_review.md](docs/sources_review.md).
Описание рефакторинга: [refactoring_report.md](refactoring_report.md).
