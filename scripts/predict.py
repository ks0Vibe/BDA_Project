"""Batch inference: только признаки, метки не требуются."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import joblib
import pandas as pd
from churn_project.io import read_json


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    parser.add_argument('--input', required=True, help='Parquet, subscriber_key и признаки')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    run = Path(args.run)
    features = read_json(run / 'models/features.json')
    threshold = read_json(run / 'models/threshold.json')['threshold']
    frame = pd.read_parquet(args.input)
    model = joblib.load(run / 'models/model.joblib')
    result = frame[['subscriber_key']].copy()
    result['risk_score'] = model.predict_proba(frame[features])[:, 1]
    result['predicted_churn'] = (result.risk_score >= threshold).astype(int)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    result.to_parquet(args.output, index=False)
    print(f'Предсказаний: {len(result)}; {args.output}')
