# Архитектура конвейера

```mermaid
flowchart TD
    CFG[config.json: генерация, окна, модели, порог, пути] --> MAIN[main.py: lock и идентификатор версии]
    TDG[Локальный TDG Generator] --> BRONZE[Bronze: data/tdg/raw CSV и JSONL]
    TDG --> TRUTH[reference/churn_truth.csv]
    TDG --> LATE[late_delivery: исключён по умолчанию]
    BRONZE --> HASH[Проверка MANIFEST и SHA-256]
    HASH --> MAIN
    MAIN --> LOAD[load_data: посуточная загрузка и очистка]
    LOAD --> SILVER[Silver: runs/id/silver/dataset/dt/part.parquet]
    LOAD --> BAD[runs/id/quarantine: дефектные строки]
    LOAD --> DQ[runs/id/reports: DQ и полнота]
    SILVER --> FE[build_features: фильтр по cutoff и ingest_ts]
    SILVER --> SPARK[Spark: RDD/DataFrame, broadcast, AQE, salting]
    SPARK --> SA[deliverables/spark: Parquet-агрегаты и планы]
    TRUTH --> LABEL[Ушедшие до cutoff исключены; метка на 30 суток]
    LABEL --> GOLD[Gold: train, validation, test Parquet]
    FE --> GOLD
    GOLD --> PRE[preprocess: imputer, log1p, scaler только внутри train]
    PRE --> FIT[train_model: LR, RF, XGB и train-only CV]
    FIT --> VAL[Validation: выбор модели и бизнес-порога]
    VAL --> TEST[evaluate: один отложенный временной test]
    TEST --> MODEL[runs/id/models: Pipeline, features, threshold, metrics]
    TEST --> REPORT[runs/id/reports и figures]
    MODEL --> CHECK[Контрольные суммы всех артефактов]
    REPORT --> CHECK
    CHECK --> COMMIT[Публикация завершённого каталога и current.json]
    COMMIT --> INF[predict.py: пакетный прогноз без меток]
    REPORT --> DECK[presentation.pptx и PDF: 5 слайдов]
    MAIN --> LOG[logs/pipeline.log]
```

Raw не модифицируется. Память загрузки ограничена одной суточной партицией.
Телеметрия агрегируется по node_id перед many-to-one JOIN с CDR.
Справочник churn_truth доступен только этапу разметки и не входит в FEATURES.
Идентификатор запуска включает конфиг, входные контрольные суммы, код, Python
и версии библиотек. Файлы сначала создаются в `artifacts/.staging-*`;
`current.json` меняется после завершения и проверки контрольных сумм.
Проверенный кэш не пересчитывается. При сбое предыдущая успешная версия сохраняется.

Основной воспроизводимый локальный ETL работает на pandas; отдельный Spark-этап
реально исполняет распределимые агрегаты и сохраняет планы и замеры.
Docker изолирует среду. Оркестратор — последовательный DAG в main.py;
Airflow и распределённый production-кластер в проект не входят.
