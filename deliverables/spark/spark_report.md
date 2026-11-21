# Проверка Spark-конвейера

Spark 4.0.1, local[2], 8 shuffle partitions, AQE/skewJoin включены.
Все значения измерены; локальные измерения не являются SLA кластера.
Категория для фильтра — quality: technical в TDG отсутствует.

CDR: 5,668,176; tickets: 85,104.
RDD и DataFrame дали одинаковый count: 44,759.
Salting в 8 корзин дал 0 расхождений с обычным groupBy.
Посчитаны и сохранены Parquet-агрегаты по абоненту для CDR и tickets.
Планы Exchange, BroadcastHashJoin и AQE сохранены в *_plan.txt.
Lineage RDD — rdd_lineage.txt. Потерянные партиции Spark может пересчитать по lineage;
при потере исходных файлов нужен повторный ingest из Bronze.

Cache имеет цену материализации; ускорение зависит от объёма и прогрева JVM.
Salting устраняет перекос ценой второго groupBy, поэтому его не нужно включать для всех ключей без измерения.
Для 1 ТБ нужны кластерные замеры, подбор числа executor/partition по размеру shuffle,
а не перенос значений local[2]. Малые справочники соединяются через broadcast.

Измеренные времена (секунды):
```json
{
  "dataframe_quality": 0.594026332999988,
  "rdd_quality": 0.774131667000006,
  "aggregation_uncached": 0.4128090000000384,
  "cache_materialization": 0.6564342920000854,
  "aggregation_cached": 0.10893387499993423,
  "cdr_aggregation": 0.9233155420000685,
  "salting_equivalence": 3.518462793000026
}
```
