"""Экспорт версионируемых признаков и транзакционная публикация витрины BI."""
import os
from pathlib import Path

import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from .features import FEATURES
from .io import read_json, valid_run


def export_features(run, destination):
    run, destination = Path(run), Path(destination)
    if not valid_run(run):
        raise ValueError(f'Нет завершённого проверенного запуска: {run}')
    columns = ['subscriber_key', 'cutoff', 'churned'] + FEATURES
    frames = []
    for split in ['train', 'validation', 'test']:
        frame = pd.read_parquet(run / 'gold' / f'{split}.parquet', columns=columns)
        frames.append(frame.assign(split=split))
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix('.parquet.tmp')
    pd.concat(frames, ignore_index=True).to_parquet(temporary, index=False, coerce_timestamps='us')
    os.replace(temporary, destination)
    return destination


def publish_run(run, connection_string=''):
    """Повтор одного run_id заменяет строки; ошибка откатывает всю транзакцию."""
    run = Path(run)
    if not valid_run(run):
        raise ValueError(f'Нет завершённого проверенного запуска: {run}')
    run_id = read_json(run / 'run.json')['run_id']
    summary = read_json(run / 'models/metrics.json')
    predictions = pd.read_parquet(run / 'gold/test_predictions.parquet', columns=[
        'subscriber_key', 'cutoff', 'churned', 'risk_score', 'predicted_churn', 'group'])
    with psycopg.connect(connection_string, connect_timeout=15) as conn:
        with conn.cursor() as cur:
            cur.execute('''CREATE TABLE IF NOT EXISTS pipeline_runs (
                run_id TEXT PRIMARY KEY, model TEXT NOT NULL, metrics JSONB NOT NULL,
                published_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp())''')
            cur.execute('''CREATE TABLE IF NOT EXISTS predictions (
                run_id TEXT NOT NULL REFERENCES pipeline_runs(run_id),
                subscriber_key TEXT NOT NULL, cutoff DATE NOT NULL,
                churned SMALLINT NOT NULL, risk_score DOUBLE PRECISION NOT NULL,
                predicted_churn SMALLINT NOT NULL, outcome TEXT NOT NULL,
                PRIMARY KEY (run_id, subscriber_key, cutoff))''')
            cur.execute('''INSERT INTO pipeline_runs (run_id, model, metrics) VALUES (%s, %s, %s)
                ON CONFLICT (run_id) DO UPDATE SET model=EXCLUDED.model, metrics=EXCLUDED.metrics,
                published_at=clock_timestamp()''', (run_id, summary['winner'], Jsonb(summary)))
            cur.execute('DELETE FROM predictions WHERE run_id=%s', (run_id,))
            with cur.copy('''COPY predictions (run_id, subscriber_key, cutoff, churned,
                    risk_score, predicted_churn, outcome) FROM STDIN''') as copy:
                for subscriber, cutoff, churned, score, predicted, outcome in predictions.itertuples(index=False, name=None):
                    copy.write_row((run_id, subscriber, cutoff.date(), int(churned),
                                    float(score), int(predicted), outcome))
    return {'run_id': run_id, 'rows': len(predictions)}
