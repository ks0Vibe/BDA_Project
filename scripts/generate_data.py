"""Адаптер TDG: профиль задаётся в JSON, исходный генератор не изменяется."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tdg_generator'))
from tdg import config as tdg_config
from tdg.__main__ import main

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', default=str(ROOT / 'config.json'))
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    cfg = json.loads(Path(args.config).read_text())['generator']
    if cfg['level'] == 'PROJECT':
        tdg_config.LEVELS['PROJECT'] = cfg['profile']
    raise SystemExit(main(['--level', cfg['level'], '--seed', str(cfg['seed']),
                           '--out', args.out]))
