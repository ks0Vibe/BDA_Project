"""Собрать data/features.parquet из текущего проверенного локального запуска."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from churn_project.delivery import export_features
from churn_project.io import read_json


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts', type=Path, default=ROOT / 'artifacts')
    parser.add_argument('--output', type=Path, default=ROOT / 'data/features.parquet')
    args = parser.parse_args()
    run = args.artifacts / read_json(args.artifacts / 'current.json')['path']
    print(export_features(run, args.output))
