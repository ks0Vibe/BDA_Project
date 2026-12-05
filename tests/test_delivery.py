"""Проверки snapshot, повторной публикации и отката транзакции PostgreSQL."""
import os

import pandas as pd
import psycopg
import pytest

from churn_project.delivery import export_features, publish_run
from churn_project.data import source_fingerprint
from churn_project.features import FEATURES
from churn_project.io import manifest, read_json, sha256, write_json


def test_source_integrity_ignores_finder_but_rejects_changed_or_extra_data(tmp_path):
    source = tmp_path / 'raw.csv'
    source.write_text('value\n1\n')
    pd.DataFrame([{'path': 'raw.csv', 'bytes': source.stat().st_size,
                   'sha256': sha256(source)}]).to_csv(tmp_path / 'MANIFEST.csv', index=False)
    (tmp_path / '.DS_Store').write_bytes(b'finder metadata')
    (tmp_path / '._raw.csv').write_bytes(b'apple double')
    assert source_fingerprint(tmp_path) == sha256(tmp_path / 'MANIFEST.csv')
    extra = tmp_path / 'unexpected.csv'
    extra.write_text('untracked data')
    with pytest.raises(ValueError, match='Незарегистрированные'):
        source_fingerprint(tmp_path)
    extra.unlink()
    source.write_text('value\n2\n')
    with pytest.raises(ValueError, match='целостность'):
        source_fingerprint(tmp_path)


@pytest.fixture
def run(tmp_path):
    path = tmp_path / 'run'
    (path / 'gold').mkdir(parents=True)
    (path / 'models').mkdir()
    write_json(path / 'run.json', {'run_id': 'integration-test'})
    write_json(path / 'models/metrics.json', {'winner': 'XGBoost', 'models': {}})
    for split in ['train', 'validation', 'test']:
        frame = pd.DataFrame({name: [1.0, 2.0] for name in FEATURES})
        frame['subscriber_key'] = ['SUB000000001', 'SUB000000002']
        frame['cutoff'] = pd.Timestamp('2025-11-28')
        frame['churned'] = [0, 1]
        frame['audit_retention_contact'] = [0, 1]
        frame.to_parquet(path / 'gold' / f'{split}.parquet', index=False)
    predictions = frame[['subscriber_key', 'cutoff', 'churned']].assign(
        risk_score=[0.1, 0.9], predicted_churn=[0, 1], group=['TN', 'TP'])
    predictions.to_parquet(path / 'gold/test_predictions.parquet', index=False)
    write_json(path / 'checksums.json', manifest(path))
    return path


def test_snapshot_contains_three_splits_and_no_audit_leakage(run, tmp_path):
    output = export_features(run, tmp_path / 'features.parquet')
    data = pd.read_parquet(output)
    assert set(data.split) == {'train', 'validation', 'test'}
    assert len(data) == 6
    assert list(data.columns) == ['subscriber_key', 'cutoff', 'churned'] + FEATURES + ['split']
    assert not data.duplicated(['subscriber_key', 'split']).any()
    original = output.read_bytes()
    export_features(run, output)
    assert output.read_bytes() == original


def test_corrupt_run_cannot_be_exported_or_published(run, tmp_path):
    (run / 'run.json').write_text('{}')
    with pytest.raises(ValueError, match='проверенного запуска'):
        export_features(run, tmp_path / 'features.parquet')
    with pytest.raises(ValueError, match='проверенного запуска'):
        publish_run(run)


def test_database_repeat_publish_and_failure_rollback(run):
    url = os.environ.get('TEST_DATABASE_URL')
    if not url:
        pytest.skip('Задайте TEST_DATABASE_URL для интеграционной проверки PostgreSQL')
    try:
        assert publish_run(run, url)['rows'] == 2
        publish_run(run, url)
        with psycopg.connect(url) as conn:
            assert conn.execute("SELECT count(*) FROM predictions WHERE run_id='integration-test'").fetchone()[0] == 2
            previous = conn.execute("SELECT published_at FROM pipeline_runs WHERE run_id='integration-test'").fetchone()[0]
        file = run / 'gold/test_predictions.parquet'
        broken = pd.read_parquet(file)
        broken.loc[0, 'group'] = None
        broken.to_parquet(file, index=False)
        changed = read_json(run / 'models/metrics.json')
        changed['winner'] = 'ShouldRollback'
        write_json(run / 'models/metrics.json', changed)
        write_json(run / 'checksums.json', manifest(run))
        with pytest.raises(psycopg.errors.NotNullViolation):
            publish_run(run, url)
        with psycopg.connect(url) as conn:
            assert conn.execute("SELECT count(*) FROM predictions WHERE run_id='integration-test'").fetchone()[0] == 2
            row = conn.execute("SELECT model, published_at FROM pipeline_runs WHERE run_id='integration-test'").fetchone()
            assert row == ('XGBoost', previous)
    finally:
        with psycopg.connect(url) as conn:
            # Удаляем только данные этого теста, остальные версии не затрагиваются.
            if conn.execute("SELECT to_regclass('pipeline_runs')").fetchone()[0]:
                conn.execute("DELETE FROM predictions WHERE run_id='integration-test'")
                conn.execute("DELETE FROM pipeline_runs WHERE run_id='integration-test'")
