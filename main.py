"""Точка входа: python main.py --config config.json."""
import argparse
import fcntl
import hashlib
import importlib.metadata
import logging
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

from churn_project.data import ensure_data, load_data, source_fingerprint
from churn_project.features import build_features
from churn_project.io import manifest, read_json, sha256, valid_run, write_json
from churn_project.modeling import train_model


def run_pipeline(config_path='config.json', no_cache=False):
    config_path = Path(config_path).resolve()
    config = read_json(config_path)
    # Пути интерпретируются относительно JSON, запуск из другой cwd тоже работает.
    for section, key in [('data', 'root'), ('artifacts', 'root'), ('logging', 'file')]:
        config[section][key] = str((config_path.parent / config[section][key]).resolve())
    logpath = Path(config['logging']['file'])
    logpath.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=getattr(logging, config['logging']['level']),
                        format=config['logging']['format'], force=True,
                        handlers=[logging.FileHandler(logpath, encoding='utf-8'), logging.StreamHandler()])
    log = logging.getLogger('pipeline')
    artifact_root = Path(config['artifacts']['root'])
    artifact_root.mkdir(parents=True, exist_ok=True)
    stage = None
    with (artifact_root / '.lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError('Другой конвейер использует тот же artifacts.root') from exc
        try:
            root = ensure_data(config, config_path)
            fingerprint = source_fingerprint(root)
            repo_root = Path(__file__).resolve().parent
            versions = {p: importlib.metadata.version(p) for p in ['numpy', 'pandas', 'scikit-learn', 'pyarrow', 'xgboost', 'joblib']}
            identity = {'config_sha256': sha256(config_path), 'data_manifest_sha256': fingerprint,
                        'python': sys.version.split()[0], 'packages': versions,
                        'code': {p.relative_to(repo_root).as_posix(): sha256(p)
                                 for p in [repo_root / 'main.py', *sorted((repo_root / 'churn_project').glob('*.py'))]}}
            import json
            run_id = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:16]
            target = artifact_root / 'runs' / run_id
            if not no_cache and valid_run(target):
                log.info('CACHE HIT %s: контрольные суммы всех артефактов совпадают', run_id)
                write_json(artifact_root / 'current.json', {'run_id': run_id, 'path': 'runs/' + run_id})
                return target
            stage = Path(tempfile.mkdtemp(prefix='.staging-', dir=artifact_root))
            started = time.perf_counter()
            log.info('START run=%s; staging=%s', run_id, stage)
            write_json(stage / 'config.json', read_json(config_path))
            sources, passport = load_data(config, stage)
            splits = build_features(sources, passport, config, stage)
            models, summary, probabilities, predictions = train_model(splits, config, stage)
            from churn_project.reporting import create_reports
            create_reports(splits, models, summary, probabilities, predictions, config, passport, stage)
            write_json(stage / 'run.json', {'run_id': run_id, 'identity': identity,
                       'elapsed_seconds': time.perf_counter() - started, 'source_passport': passport})
            write_json(stage / 'checksums.json', manifest(stage))
            target.parent.mkdir(parents=True, exist_ok=True)
            backup = None
            if target.exists():
                backup = target.with_name(target.name + '.previous')
                if backup.exists():
                    shutil.rmtree(backup)
                os.replace(target, backup)
            try:
                os.replace(stage, target)
            except BaseException:
                if backup:
                    os.replace(backup, target)
                raise
            stage = None
            write_json(artifact_root / 'current.json', {'run_id': run_id, 'path': 'runs/' + run_id})
            if backup:
                shutil.rmtree(backup)
            log.info('SUCCESS %s; test ROC-AUC %.4f; %.1f сек', target,
                     summary['models'][summary['winner']]['test']['roc_auc'], time.perf_counter() - started)
            return target
        except Exception:
            log.exception('FAILED; предыдущий успешный запуск сохранён; staging=%s', stage)
            raise
        finally:
            # Оставляем staging при ошибке для диагностики, в current.json он не попадёт.
            fcntl.flock(lock, fcntl.LOCK_UN)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=str(Path(__file__).with_name('config.json')))
    parser.add_argument('--no-cache', action='store_true', help='Пересчитать текущую версию вместо кэша')
    args = parser.parse_args()
    try:
        print(run_pipeline(args.config, args.no_cache))
    except Exception as exc:
        print(f'Конвейер завершился с ошибкой: {exc}', file=sys.stderr)
        raise SystemExit(1)
