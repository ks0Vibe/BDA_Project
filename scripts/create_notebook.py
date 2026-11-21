"""Создаёт итоговый ноутбук; код конвейера не дублируется по ячейкам."""
from pathlib import Path
import nbformat as nbf

ROOT = Path(__file__).resolve().parents[1]
nb = nbf.v4.new_notebook()
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
nb.cells = [
    md('''# Прогноз оттока абонентов на 30 дней

Итоговый проект BDA на CDR, **тикетах TDG Generator** и телеметрии.
Ноутбук запускает общий модульный конвейер, затем показывает фактические результаты.
Установка: `pip install -r requirements.txt`; выберите Python из `.venv`.
На macOS launcher использует OpenMP из scikit-learn. Исходные учебные ноутбуки не изменены.
Полное объяснение: README.md, architecture.md, refactoring_report.md.
'''),
    code('''from pathlib import Path
import os, sys, json, subprocess
import pandas as pd
from IPython.display import display, Markdown, Image
ROOT = Path.cwd()
if not (ROOT / 'main.py').exists():
    ROOT = ROOT.parent
assert (ROOT / 'config.json').exists(), 'Откройте notebook из директории BDA'
os.chdir(ROOT)
print('Проект:', ROOT)
config = json.loads((ROOT / 'config.json').read_text())
display(Markdown('**Горизонт:** 30 дней. **Источники:** CDR, tickets, telemetry. Данные синтетические.'))
display(pd.DataFrame([config['generator']['profile']]))'''),
    md('''## 1. Полный воспроизводимый запуск

Загрузка и очистка → Silver Parquet → исторические признаки → train/validation/test →
LR/RF/XGB → выбор на validation → test → модель, отчёты и контрольные суммы.
При повторе готовая версия проверяется и используется из кэша.
'''),
    code('''if sys.platform == 'darwin':
    env = dict(os.environ, BDA_PYTHON=sys.executable)
    command = ['sh', str(ROOT / 'scripts/run_local.sh'), '--config', str(ROOT / 'config.json')]
else:
    env = os.environ.copy()
    command = [sys.executable, str(ROOT / 'main.py'), '--config', str(ROOT / 'config.json')]
completed = subprocess.run(command, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
print(completed.stdout)
pointer = json.loads((ROOT / 'artifacts/current.json').read_text())
RUN = ROOT / 'artifacts' / pointer['path']
metrics = json.loads((RUN / 'models/metrics.json').read_text())
print('Успешный запуск:', pointer['run_id'])'''),
    md('''## 2. Качество и полнота исходных данных

Некорректные строки изолируются, категории и даты нормализуются, дубли удаляются.
Поздние партиции по умолчанию не подмешиваются, отсутствие дат показано явно.
'''),
    code('''dq = pd.read_csv(RUN / 'reports/data_quality.csv')
display(dq.groupby('source').sum(numeric_only=True))
display(Markdown((RUN / 'reports/data_passport.md').read_text()))
print('Отсутствующие даты:', json.loads((RUN / 'reports/source_completeness.json').read_text()))'''),
    md('''## 3. Временное разделение и защита от утечки

Метка: уход в `[cutoff, cutoff + 30 дней)`. Ранее ушедшие исключены.
`retention_contact`, `status`, `churn_day_index` и ID не входят в признаки.
Будущая дата закрытия обращения скрыта. Импутация и масштабирование обучаются только на train.
'''),
    code('''audit = pd.DataFrame(json.loads((RUN / 'reports/split_audit.json').read_text()))
display(audit[['split','cutoff','horizon_end','n_rows','n_positive','positive_rate']])
features = json.loads((RUN / 'models/features.json').read_text())
display(pd.DataFrame({'Признак': features}))
display(Image(filename=str(RUN / 'figures/eda_distributions.png')))'''),
    md('''## 4. Сравнение моделей

XGBoost настраивается Random Search только внутри train. Модель и порог фиксируются по validation.
Test показывает прогноз на следующий временной период. AP учитывает редкость класса оттока.
'''),
    code('''display(pd.read_csv(RUN / 'reports/model_comparison.csv'))
print('Выбрана по validation:', metrics['winner'])
display(Image(filename=str(RUN / 'figures/model_curves.png')))
print('Абляция блока tickets+telemetry:', metrics['ablation'])
print('Отдельный эксперимент с ловушкой (не рабочая модель):', metrics['leakage_experiment'])'''),
    md('''## 5. Ошибки, важные признаки и удержание

Порог выбирается по условной стоимости FP + 15×FN на validation.
Объяснения пяти клиентов получены заменой признака медианой train: это чувствительность, не SHAP.
'''),
    code('''display(Image(filename=str(RUN / 'figures/feature_importance.png')))
display(Image(filename=str(RUN / 'figures/confusion_matrix.png')))
display(pd.read_csv(RUN / 'reports/top5_clients.csv'))
display(Markdown((RUN / 'reports/interpretation.md').read_text()))'''),
    md('''## 6. Эксплуатационные проверки и выводы

Модель, метрики, имена признаков и порог сохранены; контрольные суммы проверяют кэш.
Тесты, Docker и Spark выполняются отдельно, их протоколы находятся в deliverables.
Результаты на синтетике не доказывают промышленную готовность или экономический эффект.
'''),
    code('''validation = ROOT / 'deliverables/validation.json'
if validation.exists():
    print(validation.read_text())
spark = ROOT / 'deliverables/spark/spark_results.json'
if spark.exists():
    print('Spark:', spark.read_text())
display(Markdown((RUN / 'reports/modeling_report.md').read_text()))
print('Презентация: presentation.pptx; документация: README.md')'''),
]
nb.metadata['kernelspec'] = {'display_name': 'Python 3 (BDA)', 'language': 'python', 'name': 'python3'}
nb.metadata['language_info'] = {'name': 'python', 'version': '3.11'}
nbf.write(nb, ROOT / 'Churn_Project.ipynb')
print('Churn_Project.ipynb создан')
