"""Архив для сдачи без сырых данных, venv и дублирующих Silver-слоёв."""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
names = ['main.py', 'config.json', 'requirements.txt', 'requirements-spark.txt',
         'README.md', 'Dockerfile', 'Dockerfile.spark', '.dockerignore', '.gitignore',
         'architecture.md', 'architecture.png', 'refactoring_report.md',
         'presentation.pptx', 'presentation.pdf', 'Churn_Project.ipynb']
files = [ROOT / name for name in names]
for folder in ['churn_project', 'scripts', 'tests', 'docs', 'deliverables', 'tdg_generator']:
    files += [p for p in (ROOT / folder).rglob('*') if p.is_file()
              and '__pycache__' not in p.parts and not p.name.startswith('.')]
destination = ROOT / 'dist/BDA_Churn_Project.zip'
destination.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(destination, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
    for path in sorted(set(files)):
        archive.write(path, Path('BDA_Churn_Project') / path.relative_to(ROOT))
print(f'{destination}: {destination.stat().st_size / 1024**2:.1f} MB, {len(set(files))} файлов')
