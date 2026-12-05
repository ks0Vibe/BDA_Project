"""Одноразовый pipeline-сервис Compose: обучение → DVC snapshot → PostgreSQL."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from main import run_pipeline
from churn_project.delivery import export_features, publish_run


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=str(ROOT / 'config.json'))
    args = parser.parse_args()
    run = run_pipeline(args.config)
    export_features(run, Path(args.config).resolve().parent / 'data/features.parquet')
    print(publish_run(run))
