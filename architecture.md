# Архитектура прогнозирования оттока

[PNG-версия схемы](architecture.png) · [Запуск проекта](README.md)

```mermaid
flowchart TD
    CFG[config.json: seed, окна, срезы, модели, пути] --> MAIN[main.py: lock и идентификатор версии]
    TDG[Локальный TDG Generator] --> RAW[Bronze: CDR, tickets, telemetry CSV / JSONL]
    TDG --> TRUTH[reference/churn_truth.csv]
    RAW --> HASH[MANIFEST и SHA-256 исходных файлов]
    HASH --> MAIN
    MAIN --> CLEAN[Очистка по дневным партициям]
    CLEAN --> SILVER[Silver: Snappy Parquet]
    CLEAN --> DQ[Карантин, качество и полнота данных]
    SILVER --> FE[24 признака до cutoff; фильтр ingest_ts]
    TRUTH --> LABEL[Метка: уход в следующие 30 суток]
    FE --> GOLD[Gold: train / validation / test]
    LABEL --> GOLD
    GOLD --> TRAIN[LR / RF / XGBoost; преобразования и CV только на train]
    TRAIN --> VAL[Validation: выбор модели и порога по цене ошибок]
    VAL --> TEST[Оценка на отложенном временном test]
    TEST --> MODEL[model.joblib: полный Pipeline, features, threshold, metrics]
    TEST --> PRED[Gold: test_predictions.parquet]
    TEST --> REPORT[Отчёты и графики]
    MODEL --> CHECK[SHA-256 артефактов и публикация из staging]
    PRED --> CHECK
    REPORT --> CHECK
    CHECK --> CURRENT[artifacts/current.json]
    CURRENT --> INF[predict.py: прогноз без меток]
    CURRENT --> EXPORT[Экспорт snapshot трёх срезов]
    EXPORT --> FEATURES[data/features.parquet]
    FEATURES --> DVC[DVC: указатель в Git и данные в remote]
    DVC --> LOCAL[Локальный remote .dvc-storage: проверен push / pull]
    DVC --> DRIVE[Google Drive: remote по умолчанию, push / pull проверены]
    CURRENT --> DB[PostgreSQL: pipeline_runs и predictions]
    DB --> BI[Streamlit BI: метрики, риски, CSV]
    REPORT --> DEL[deliverables: финальная модель и материалы защиты]
    DEL --> SLIDES[Презентация: 6 слайдов PPTX / PDF]
    SILVER --> SPARK[Дополнительный Spark: RDD, broadcast, AQE, salting]
    SPARK --> PLANS[Планы и отчёт Spark]
    COMPOSE[Docker Compose] --> MAIN
    COMPOSE --> DB
    COMPOSE --> BI
    GIT[GitHub: push / pull_request] --> CI[Actions: pytest с PostgreSQL и сборка двух образов]
```

`pipeline` ждёт готовности PostgreSQL; `bi` ждёт успешного завершения `pipeline`.
Публикация прогнозов в БД выполняется транзакцией: повтор одного `run_id` заменяет
его строки, ошибка сохраняет предыдущие данные. PostgreSQL хранит версии в volume.

Raw не изменяется. Телеметрия агрегируется по `node_id` перед many-to-one JOIN,
чтобы не размножать CDR. `churn_truth` не входит в признаки; идентификатор,
`retention_contact`, `status` и будущие события не передаются рабочей модели.

Кэш учитывает конфиг, источники, код и версии библиотек. Незавершённый staging
не становится текущим запуском. SHA-256 проверяется перед экспортом и публикацией.
DVC snapshot не включает экспериментальный признак утечки. Основной remote —
Google Drive; загрузка и скачивание с пустым кэшем проверены по SHA-256.
OAuth-клиент и токены хранятся локально. Дополнительный локальный remote доступен
только на текущей машине.

Основной ETL работает на pandas. Spark исполняется отдельной командой; замеры
на локальной машине не подтверждают кластерный SLA. CI проверяет тесты и сборку,
автоматического развёртывания нет.
