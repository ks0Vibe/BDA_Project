"""Выполняемый Spark-этап: RDD/DataFrame, cache, broadcast, AQE, salting."""
import argparse
import contextlib
import io
import json
import time
from pathlib import Path

from pyspark.sql import SparkSession, functions as F


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    parser.add_argument('--data', required=True)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    output = Path(args.out)
    output.mkdir(parents=True, exist_ok=True)
    spark = (SparkSession.builder.master('local[2]').appName('BDA-Churn-Spark')
             .config('spark.sql.shuffle.partitions', '8')
             .config('spark.sql.adaptive.enabled', 'true')
             .config('spark.sql.adaptive.skewJoin.enabled', 'true')
             .config('spark.driver.memory', '2g').getOrCreate())
    spark.sparkContext.setLogLevel('ERROR')
    results = {'spark_version': spark.version, 'mode': 'local[2]', 'timings_seconds': {}}
    def timed(name, action):
        started = time.perf_counter()
        value = action()
        results['timings_seconds'][name] = time.perf_counter() - started
        return value
    def plan(df, name):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            df.explain(True)
        (output / name).write_text(buf.getvalue(), encoding='utf-8')
    try:
        run = Path(args.run)
        tickets = spark.read.parquet(str(run / 'silver/tickets'))
        results['tickets_rows'] = tickets.count()
        results['quality_dataframe_count'] = timed('dataframe_quality', lambda: tickets.filter(F.col('category') == 'quality').count())
        rdd = tickets.select('category').rdd.map(lambda row: row.category)
        results['quality_rdd_count'] = timed('rdd_quality', lambda: rdd.filter(lambda category: category == 'quality').count())
        assert results['quality_dataframe_count'] == results['quality_rdd_count']
        (output / 'rdd_lineage.txt').write_text(rdd.toDebugString().decode('utf-8'), encoding='utf-8')
        timed('aggregation_uncached', lambda: tickets.groupBy('category').count().collect())
        tickets.cache()
        timed('cache_materialization', tickets.count)
        categories = timed('aggregation_cached', lambda: tickets.groupBy('category').count().collect())
        results['categories'] = [row.asDict() for row in categories]
        plan(tickets.groupBy('category', 'channel').count(), 'tickets_shuffle_plan.txt')
        tickets.groupBy('subscriber_key').agg(F.count('*').alias('tickets_total')).write.mode('overwrite').parquet(str(output / 'tickets_by_subscriber.parquet'))
        cdr = spark.read.parquet(str(run / 'silver/cdr'))
        tariffs = spark.read.option('header', True).csv(str(Path(args.data) / 'raw/dictionaries/tariffs.csv'))
        broadcast_join = cdr.join(F.broadcast(tariffs), 'tariff_id', 'left')
        plan(broadcast_join, 'broadcast_join_plan.txt')
        counts = cdr.groupBy('subscriber_key').count().cache()
        total = timed('cdr_aggregation', lambda: counts.agg(F.sum('count').alias('total'), F.max('count').alias('max_count')).first())
        results['cdr_rows'] = int(total.total)
        results['largest_subscriber_events'] = int(total.max_count)
        salted = (cdr.withColumn('salt', F.pmod('record_id', F.lit(8)))
                  .groupBy('subscriber_key', 'salt').count()
                  .groupBy('subscriber_key').agg(F.sum('count').alias('count')))
        results['salting_mismatches'] = timed('salting_equivalence', lambda: salted.exceptAll(counts).count() + counts.exceptAll(salted).count())
        assert results['salting_mismatches'] == 0
        plan(salted, 'salting_plan.txt')
        spark.conf.set('spark.sql.adaptive.enabled', 'false')
        plan(cdr.groupBy('region_id').count(), 'aqe_off_plan.txt')
        spark.conf.set('spark.sql.adaptive.enabled', 'true')
        plan(cdr.groupBy('region_id').count(), 'aqe_on_plan.txt')
        counts.write.mode('overwrite').parquet(str(output / 'cdr_by_subscriber.parquet'))
        results['checks_passed'] = True
        (output / 'spark_results.json').write_text(json.dumps(results, indent=2, ensure_ascii=False) + '\n')
        (output / 'spark_report.md').write_text(f'''# Проверка Spark-конвейера

Spark {spark.version}, local[2], 8 shuffle partitions, AQE/skewJoin включены.
Все значения измерены; локальные измерения не являются SLA кластера.
Категория для фильтра — quality: technical в TDG отсутствует.

CDR: {results['cdr_rows']:,}; tickets: {results['tickets_rows']:,}.
RDD и DataFrame дали одинаковый count: {results['quality_dataframe_count']:,}.
Salting в 8 корзин дал {results['salting_mismatches']} расхождений с обычным groupBy.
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
{json.dumps(results['timings_seconds'], indent=2)}
```
''', encoding='utf-8')
        print(json.dumps(results, ensure_ascii=False, indent=2))
    finally:
        spark.stop()


if __name__ == '__main__':
    main()
