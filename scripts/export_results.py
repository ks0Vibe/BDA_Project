"""Экспорт компактного набора модели/отчётов текущего завершённого запуска."""
import json
import shutil
from pathlib import Path


def export_results(root=None):
    root = Path(root) if root else Path(__file__).resolve().parents[1]
    pointer = json.loads((root / 'artifacts/current.json').read_text())
    run = root / 'artifacts' / pointer['path']
    destination = root / 'deliverables'
    destination.mkdir(exist_ok=True)
    # В сдаче хранится только рабочий Pipeline: остальные модели доступны в runs/.
    models = destination / 'models'
    models.mkdir(exist_ok=True)
    for name in ['model.joblib', 'metrics.json', 'features.json', 'threshold.json']:
        shutil.copy2(run / 'models' / name, models / name)
    for name in ['reports', 'figures']:
        shutil.copytree(run / name, destination / name, dirs_exist_ok=True)
    for name in ['run.json', 'config.json']:
        shutil.copy2(run / name, destination / name)
    return run


if __name__ == '__main__':
    print(export_results())
