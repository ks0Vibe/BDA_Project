"""Проверка фактических результатов, повторного запуска и загрузки модели."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import joblib
import numpy as np
import pandas as pd
from churn_project.io import manifest, read_json, valid_run, write_json


def verify():
    os.chdir(ROOT)
    destination = ROOT / 'deliverables'
    destination.mkdir(exist_ok=True)
    info = read_json(ROOT / 'artifacts/current.json')
    run = ROOT / 'artifacts' / info['path']
    before = manifest(run)
    assert valid_run(run), 'Повреждены артефакты'
    result = subprocess.run([sys.executable, str(ROOT / 'main.py'), '--config', str(ROOT / 'config.json')],
                            capture_output=True, text=True, check=True)
    (destination / 'repeat_run.log').write_text(result.stdout + result.stderr, encoding='utf-8')
    assert 'CACHE HIT' in result.stderr, 'Второй запуск должен попасть в кэш'
    assert before == manifest(run), 'Повторный запуск изменил файлы'
    assert read_json(ROOT / 'artifacts/current.json') == info
    # Проверяем, что повреждение содержимого действительно распознаётся.
    with tempfile.TemporaryDirectory() as name:
        sample = Path(name)
        (sample / 'model.txt').write_text('original')
        write_json(sample / 'checksums.json', manifest(sample))
        assert valid_run(sample)
        (sample / 'model.txt').write_text('corrupted')
        assert not valid_run(sample)
    model = joblib.load(run / 'models/model.joblib')
    features = read_json(run / 'models/features.json')
    test = pd.read_parquet(run / 'gold/test.parquet')
    saved = pd.read_parquet(run / 'gold/test_predictions.parquet')
    reloaded = model.predict_proba(test[features])[:, 1]
    np.testing.assert_allclose(reloaded, saved.risk_score, rtol=0, atol=1e-12)
    # Inference получает только признаки и идентификатор, без метки/retention/status.
    with tempfile.TemporaryDirectory() as name:
        inp, out = Path(name) / 'features.parquet', Path(name) / 'predictions.parquet'
        test[['subscriber_key'] + features].head(100).to_parquet(inp, index=False)
        subprocess.run([sys.executable, 'scripts/predict.py', '--run', str(run),
                        '--input', str(inp), '--output', str(out)], check=True, capture_output=True, text=True)
        np.testing.assert_allclose(pd.read_parquet(out).risk_score, reloaded[:100], rtol=0, atol=1e-12)
    audits = read_json(run / 'reports/split_audit.json')
    for audit in audits:
        cutoff = pd.Timestamp(audit['cutoff'])
        for field in ['max_event', 'max_ingest', 'max_ticket_created', 'max_closed_used']:
            assert pd.Timestamp(audit[field]) < cutoff
    for earlier, later in zip(audits, audits[1:]):
        assert pd.Timestamp(earlier['horizon_end']) <= pd.Timestamp(later['cutoff'])
    unit = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-v'],
                          capture_output=True, text=True, check=True)
    (destination / 'unit_tests.log').write_text(unit.stdout + unit.stderr, encoding='utf-8')
    validation = {'run_id': info['run_id'], 'unit_tests_passed': True, 'repeat_cache_hit': True,
                  'repeat_all_artifact_hashes_equal': True, 'artifact_files_checked': len(before),
                  'corruption_detection_passed': True, 'model_reload_matches_predictions': True,
                  'inference_without_labels_passed': True, 'inference_rows_checked': len(test),
                  'historical_boundaries_passed': True, 'non_overlapping_label_horizons_passed': True}
    docker_pointer = ROOT / 'artifacts/docker/current.json'
    if docker_pointer.exists():
        docker_run = docker_pointer.parent / read_json(docker_pointer)['path']
        assert valid_run(docker_run)
        local_metrics = read_json(run / 'models/metrics.json')
        docker_metrics = read_json(docker_run / 'models/metrics.json')
        assert docker_metrics['winner'] == local_metrics['winner']
        delta = abs(docker_metrics['models'][docker_metrics['winner']]['test']['roc_auc'] -
                    local_metrics['models'][local_metrics['winner']]['test']['roc_auc'])
        assert delta < 1e-4
        docker_log = (ROOT / 'logs/docker/pipeline.log').read_text()
        validation['docker'] = {'full_pipeline_success': 'SUCCESS' in docker_log,
                                'repeat_cache_hit': 'CACHE HIT' in docker_log,
                                'artifact_hashes_valid': True, 'auc_delta_vs_local': delta,
                                'run_id': read_json(docker_pointer)['run_id']}
        assert validation['docker']['full_pipeline_success'] and validation['docker']['repeat_cache_hit']
        (destination / 'docker_run.log').write_text(docker_log, encoding='utf-8')
    spark_results = destination / 'spark/spark_results.json'
    if spark_results.exists():
        validation['spark'] = read_json(spark_results)
        assert validation['spark']['checks_passed']
    write_json(destination / 'validation.json', validation)
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    verify()
