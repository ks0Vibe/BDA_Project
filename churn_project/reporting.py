"""Отчёты и графики только из результатов выполненного конвейера."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import ConfusionMatrixDisplay, precision_recall_curve, roc_curve

from .features import FEATURES
from .io import read_json


def table(frame):
    cols = list(frame.columns)
    def cell(value):
        if isinstance(value, (float, np.floating)):
            return f'{value:.4f}' if np.isfinite(value) else '—'
        return str(value).replace('|', '/').replace('\n', ' ')
    return '\n'.join(['| ' + ' | '.join(map(str, cols)) + ' |',
                       '| ' + ' | '.join(['---'] * len(cols)) + ' |'] +
                      ['| ' + ' | '.join(cell(v) for v in row) + ' |'
                       for row in frame.itertuples(index=False, name=None)])


def create_reports(splits, models, summary, probabilities, predictions, config, passport, output):
    figures = output / 'figures'
    figures.mkdir(exist_ok=True)
    reports = output / 'reports'
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10,
                         'axes.spines.top': False, 'axes.spines.right': False})
    def save(name):
        plt.tight_layout()
        plt.savefig(figures / name, dpi=180, bbox_inches='tight', facecolor='white')
        plt.close()
    def md(name, text):
        (reports / name).write_text(text.strip() + '\n', encoding='utf-8')
    winner = summary['winner']
    test, train = splits['test'], splits['train']
    met = summary['models'][winner]['test']
    score_table = pd.DataFrame([{'Модель': name, 'Validation ROC-AUC': m['validation']['roc_auc'],
                                'Test ROC-AUC': m['test']['roc_auc'], 'Test AP': m['test']['average_precision'],
                                'F1': m['test']['f1'], 'Precision': m['test']['precision'],
                                'Recall': m['test']['recall'], 'Порог': m['test']['threshold'],
                                'Обучение, с': m['train_seconds']}
                               for name, m in summary['models'].items()])
    score_table.to_csv(reports / 'model_comparison.csv', index=False)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    for name, p in probabilities.items():
        fpr, tpr, _ = roc_curve(test.churned, p)
        axes[0].plot(fpr, tpr, label=f"{name}: {summary['models'][name]['test']['roc_auc']:.3f}")
        precision, recall, _ = precision_recall_curve(test.churned, p)
        axes[1].plot(recall, precision, label=name)
    axes[0].plot([0, 1], [0, 1], '--', color='#aaa')
    axes[0].set(xlabel='False positive rate', ylabel='True positive rate', title='ROC — test')
    axes[1].axhline(test.churned.mean(), color='#aaa', linestyle='--')
    axes[1].set(xlabel='Recall', ylabel='Precision', title='Precision–Recall — test')
    for ax in axes:
        ax.legend(fontsize=8)
    save('model_curves.png')
    fig, ax = plt.subplots(figsize=(5, 4))
    ConfusionMatrixDisplay(np.array([[met['tn'], met['fp']], [met['fn'], met['tp']]]),
                           display_labels=['Остался', 'Ушёл']).plot(ax=ax, cmap='Blues', colorbar=False)
    ax.set_title(f'{winner}, порог {met["threshold"]:.3f}')
    save('confusion_matrix.png')
    rf = models['RandomForest']
    feature_names = rf.named_steps['imputer'].get_feature_names_out(FEATURES)
    importance = pd.DataFrame({'Признак': feature_names,
                               'Важность RF': rf.named_steps['classifier'].feature_importances_})
    importance['Признак'] = importance['Признак'].str.replace('missingindicator_', '', regex=False)
    importance = importance.groupby('Признак', as_index=False)['Важность RF'].sum()
    importance['Корреляция train'] = importance['Признак'].map(train[FEATURES].corrwith(train.churned))
    importance = importance.sort_values('Важность RF', ascending=False)
    importance.to_csv(reports / 'feature_importance.csv', index=False)
    fig, ax = plt.subplots(figsize=(9, 5))
    imp = importance.head(10).iloc[::-1]
    ax.barh(imp['Признак'], imp['Важность RF'], color='#15a99a')
    ax.set(xlabel='Важность Random Forest (MDI)', title='Топ-10 признаков; индикаторы пропусков объединены')
    save('feature_importance.png')
    fig, axes = plt.subplots(2, 2, figsize=(11, 7))
    for ax, feature in zip(axes.flat, importance['Признак'].head(4)):
        for group in ['TP', 'TN', 'FP', 'FN']:
            vals = predictions.loc[predictions.group == group, feature].dropna().to_numpy()
            if len(vals):
                vals = np.sign(vals) * np.log1p(np.abs(vals))
                ax.hist(vals, bins=25, alpha=.4, density=True, label=group)
        ax.set_title(feature + ' [signed log1p]')
        ax.legend(fontsize=8)
    save('error_distributions.png')
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.5))
    for ax, feature in zip(axes, ['activity_ratio', 'tickets_30d', 'data_mb_30d']):
        for y, label in [(0, 'Остался'), (1, 'Ушёл')]:
            vals = train.loc[train.churned == y, feature].dropna()
            ax.hist(np.log1p(vals.clip(lower=0)), bins=35, alpha=.5, density=True, label=label)
        ax.set(title=feature, xlabel='log1p', ylabel='Плотность')
        ax.legend(fontsize=8)
    save('eda_distributions.png')
    fig, ax = plt.subplots(figsize=(10, 8))
    corr = train[FEATURES[:18]].corr()
    im = ax.imshow(corr, cmap='coolwarm', vmin=-1, vmax=1)
    ax.set_xticks(range(len(corr)), corr.columns, rotation=90, fontsize=7)
    ax.set_yticks(range(len(corr)), corr.columns, fontsize=7)
    fig.colorbar(im, ax=ax, shrink=.7)
    ax.set_title('Корреляции признаков — только train')
    save('feature_correlations.png')
    threshold_curve = pd.read_csv(reports / 'threshold_curve.csv')
    fig, ax = plt.subplots(figsize=(7, 3.5))
    ax.plot(threshold_curve.threshold, threshold_curve.cost, color='#183563')
    ax.axvline(met['threshold'], color='#15a99a', linestyle='--')
    ax.set(xlabel='Порог', ylabel='Условная стоимость FP + 15 × FN', title='Выбор порога — только validation')
    save('threshold_cost.png')
    medians = train[FEATURES].median().fillna(0)
    explanation_rows, client_rows = [], []
    for _, row in predictions.nlargest(5, 'risk_score').iterrows():
        x = row[FEATURES].to_frame().T.astype(float)
        deltas = []
        for feature in FEATURES:
            alternate = x.copy()
            alternate[feature] = medians[feature]
            delta = row.risk_score - models[winner].predict_proba(alternate)[:, 1][0]
            deltas.append((feature, delta))
        positive = sorted([(f, d) for f, d in deltas if d > 0], key=lambda pair: -pair[1])[:3]
        for feature, delta in positive:
            explanation_rows.append({'subscriber_key': row.subscriber_key, 'feature': feature,
                                     'value': row[feature], 'train_median': medians[feature], 'delta_score': delta})
        names = [f for f, _ in positive]
        actions = []
        if any('ticket' in f or 'resolution' in f for f in names):
            actions.append('Проверить решение недавних обращений и сроки ответа')
        if any(f.startswith('node_') for f in names):
            actions.append('Проверить качество сети и открытые инциденты')
        if any(f in ['activity_ratio', 'events_30d', 'events_7d', 'days_since_last_event'] for f in names):
            actions.append('Уточнить причины изменения активности')
        if not actions:
            actions.append('Провести диагностику клиентского опыта перед персональным предложением')
        client_rows.append({'Абонент': row.subscriber_key, 'Оценка риска': row.risk_score,
                            'Факторы': ', '.join(names), 'Действие': '; '.join(actions)})
    pd.DataFrame(explanation_rows).to_csv(reports / 'local_explanations.csv', index=False)
    pd.DataFrame(client_rows).to_csv(reports / 'top5_clients.csv', index=False)
    md('features_importance.md', f'''# Важность признаков

{table(importance.head(10))}

![Топ признаков](../figures/feature_importance.png)

MDI измеряет вклад в расщепления RF, корреляция — линейную связь с меткой только в train.
Индикаторы пропусков включены в соответствующий исходный признак. Это не причинная интерпретация.
''')
    md('xgboost_report.md', f'''# Random Search и сравнение моделей

{table(score_table)}

RandomizedSearchCV: {config['models']['search']['n_iter']} комбинаций,
{config['models']['search']['n_splits']} стратифицированных CV-fold только внутри исторического train.
Импутация обучается отдельно в каждом fold. Лимит поиска: {config['models']['search']['max_rows']} строк.
Лучшие параметры: `{summary['search_best_params']}`. Время поиска: {summary['search_seconds']:.2f} с.
После поиска XGBoost заново обучен на полном train. Выбор модели по validation ROC-AUC: **{winner}**.
Показатели test приведены после фиксации выбора; по test модель не выбирали.
''')
    groups = predictions.groupby('group')[FEATURES].median().T.reset_index(names='Признак')
    md('error_analysis.md', f'''# Ошибки {winner}

TN={met['tn']}, FP={met['fp']}, FN={met['fn']}, TP={met['tp']}; порог {met['threshold']:.3f}.

![Матрица ошибок](../figures/confusion_matrix.png)

![Распределения ошибок](../figures/error_distributions.png)

Медианы признаков по группам (FP сравнивать с TN, FN — с TP):

{table(groups)}

FP означает лишний контакт, FN — пропущенный отток. Пересечение распределений показывает,
что одинаковое поведение встречается и у остающихся, и у уходящих абонентов.
Снижение FP требует проверки причин жалоб, качества разметки и цены контакта; изменение порога проверяют на validation.
''')
    md('interpretation.md', f'''# Пять абонентов с наибольшей оценкой риска

{table(pd.DataFrame(client_rows))}

Каждый признак по одному заменён медианой train; delta_score — уменьшение оценки риска после замены.
Показаны положительные изменения, которые нельзя суммировать. Это анализ чувствительности,
не SHAP и не доказательство причинности. Метки test не использованы для выбора клиентов.
Рекомендации — гипотезы для оператора, эффект нужно измерять A/B-тестом.
Оценки моделей не откалиброваны и не гарантируют точную вероятность ухода.
''')
    audit = pd.DataFrame(read_json(reports / 'split_audit.json'))
    md('modeling_report.md', f'''# Прогноз оттока на 30 дней

Источник: TDG {passport['generator_version']}, профиль {passport['level']}, seed {passport['seed']}.
Все данные синтетические. Сгенерировано CDR: {passport['rows']['cdr']:,};
тикетов: {passport['rows']['tickets']:,}; telemetry: {passport['rows']['telemetry']:,}.
Профиль PROJECT — 180 дней и 50 000 абонентов, исходная логика TDG сохранена.

## Постановка и разделение

Метка 1: churn_day_index находится в [cutoff_day, cutoff_day + 30).
Ушедшие раньше cutoff исключены. Все горизонты полностью наблюдаемы.
Между cutoff 30 дней: train-метки известны к validation, validation-метки — к test.
Одни и те же активные абоненты могут встречаться в разных временных срезах, ID в признаки не входит.
Это оценка прогноза будущего поведения действующей базы, не проверка на новых клиентах.

{table(audit[['split', 'cutoff', 'horizon_end', 'n_rows', 'n_positive', 'positive_rate']])}

## Признаки и защита от утечки

{len(FEATURES)} признака: CDR за 60/30/7 дней, изменение активности; обращения за 60/30/14 дней,
категории quality/billing, phone, незакрытые обращения и время решения;
средние сетевые метрики узлов, взвешенные по CDR-событиям абонента.
Телеметрия сначала агрегирована по node_id, JOIN many-to-one не размножает события.
CDR: event_ts < cutoff и ingest_ts < cutoff. Tickets: created_ts < cutoff;
длительность решения только closed_ts < cutoff. У future closed_ts значение скрыто.
Запрещены retention_contact, status, churn_day_index и subscriber_key.
Silver сохраняет служебные поля для аудита; модель получает только явный список FEATURES.

## Модели

{table(score_table)}

Выбрана **{winner}** по validation ROC-AUC. Test ROC-AUC **{met['roc_auc']:.4f}**,
F1 **{met['f1']:.4f}**, AP **{met['average_precision']:.4f}**.
AP сравнивать с долей оттока test {test.churned.mean():.4f}.
Все трансформации обучены только на train; параметры XGBoost — train CV.

![ROC и PR](../figures/model_curves.png)

## Тикеты и ловушка

Baseline CDR-only test ROC-AUC: {summary['ablation']['cdr_only_test_auc']:.4f}.
Тот же LogisticRegression с CDR+tickets+telemetry: {summary['ablation']['cdr_tickets_telemetry_test_auc']:.4f}.
Добавление запрещённого retention_contact в отдельном диагностическом эксперименте:
{summary['leakage_experiment']['with_retention_contact_auc']:.4f} против честных
{summary['leakage_experiment']['honest_auc']:.4f}. Такая модель не сохраняется и не используется.
Разность абляции относится ко всему добавленному блоку tickets+telemetry.

## Порог и ограничения

Порог {met['threshold']:.3f} минимизирует на validation FP×{config['threshold']['false_positive_cost']}
+ FN×{config['threshold']['false_negative_cost']}. Это условные цены, не рублёвая оценка эффекта.
Тестовая стоимость: {met['fp'] * config['threshold']['false_positive_cost'] + met['fn'] * config['threshold']['false_negative_cost']:.0f} усл. ед.
Промышленная готовность и SLA <5 минут на 10 млн абонентов здесь не подтверждаются:
это локальный воспроизводимый прототип. Цель курса AUC >0.80 — ориентир, не повод включать утечки.
Нужны реальные CRM-метки, более длинные временные backtests, калибровка вероятностей,
мониторинг drift/пропусков и A/B-тест удержания.
Поздние партиции по умолчанию не подмешаны: неизвестен точный момент их фактической доставки.
Недостающие даты и повреждённые строки отражены в DQ-отчётах, молчаливого пропуска файлов нет.
''')
    dq = pd.read_csv(reports / 'data_quality.csv')
    totals = dq.groupby('source').sum(numeric_only=True).reset_index()
    md('data_passport.md', f'''# Паспорт и качество данных

Период {passport['period_start']}, {passport['period_days']} суток.
Синтетический условный оператор, 50 000 абонентов. Raw — CSV/JSONL,
Silver — посуточный Snappy Parquet, Gold — таблицы абонент × cutoff.
В raw сохранены исходные дефекты генератора; контроль целостности — MANIFEST.csv/SHA-256.

{table(totals)}

Строки с неправильным числом CSV-полей, неверной кодировкой или обрывом — quarantine/*.jsonl.
Смешанные даты распознаются по двум явным форматам. Категории нормализованы.
Дубли CDR по record_id, tickets по ticket_id удалены. В конфликтных тикетах RC9
приоритет у исходной записи; сортировки по будущему closed_ts нет.
Недопустимые длительности, трафик и начисления заменены NaN, а не правдоподобными значениями.
Сетевые пропуски сохраняются; медианы и индикаторы пропусков обучает модель на train.
Подробности по дням: data_quality.csv; отсутствующие даты: source_completeness.json.
''')
    md('eda.md', '''# Исследовательский анализ

![Распределения train](../figures/eda_distributions.png)

![Корреляции train](../figures/feature_correlations.png)

Распределения показаны по классам с одинаковой нормировкой плотности, а не численности.
Объёмы сильно неоднородны, поэтому использована шкала log1p. Количественные
связи с меткой и важность приведены в feature_importance.csv; корреляции рассчитаны только на train.
''')
