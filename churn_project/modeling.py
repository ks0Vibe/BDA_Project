"""Раздельные preprocess, train_model, evaluate; test не выбирает модель."""
import logging
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score,
                             precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import RandomizedSearchCV, StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler
from xgboost import XGBClassifier

from .features import FEATURES
from .io import write_json

LOG = logging.getLogger(__name__)


def signed_log1p(values):
    return np.sign(values) * np.log1p(np.abs(values))


def preprocess(estimator, logarithmic=False):
    """fit импутации/масштабирования выполняется внутри train/CV, не на val/test."""
    steps = [('imputer', SimpleImputer(strategy='median', add_indicator=True, keep_empty_features=True))]
    if logarithmic:
        steps += [('log1p', FunctionTransformer(signed_log1p)), ('scaler', StandardScaler())]
    return Pipeline(steps + [('classifier', estimator)])


def choose_threshold(y, probability, config):
    th = config['threshold']
    rows = []
    for threshold in np.linspace(0, 1, th['grid_points']):
        pred = probability >= threshold
        tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
        rows.append({'threshold': float(threshold), 'f1': float(f1_score(y, pred, zero_division=0)),
                     'cost': float(fp * th['false_positive_cost'] + fn * th['false_negative_cost']),
                     'fp': int(fp), 'fn': int(fn), 'tp': int(tp), 'tn': int(tn)})
    if th['objective'] == 'cost':
        best = min(rows, key=lambda r: (r['cost'], -r['f1'], -r['threshold']))
    elif th['objective'] == 'f1':
        best = max(rows, key=lambda r: (r['f1'], -r['cost'], r['threshold']))
    else:
        raise ValueError('threshold.objective: cost или f1')
    return best['threshold'], pd.DataFrame(rows)


def evaluate(model, frame, threshold):
    probability = model.predict_proba(frame[FEATURES])[:, 1]
    y, pred = frame.churned.to_numpy(), probability >= threshold
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {'roc_auc': float(roc_auc_score(y, probability)),
            'average_precision': float(average_precision_score(y, probability)),
            'f1': float(f1_score(y, pred, zero_division=0)),
            'precision': float(precision_score(y, pred, zero_division=0)),
            'recall': float(recall_score(y, pred, zero_division=0)),
            'threshold': float(threshold), 'tn': int(tn), 'fp': int(fp), 'fn': int(fn), 'tp': int(tp)}, probability


def train_model(splits, config, output):
    train, validation, test = (splits[k] for k in ['train', 'validation', 'test'])
    for name, frame in splits.items():
        if frame.churned.nunique() != 2:
            raise ValueError(f'В {name} нет двух классов; увеличьте объём генерации.')
    seed = config['seed']
    models = {
        'LogisticRegression': preprocess(LogisticRegression(**config['models']['logistic'], random_state=seed), True),
        'RandomForest': preprocess(RandomForestClassifier(**config['models']['random_forest'], random_state=seed)),
    }
    params = config['models']['search']
    base_xgb = XGBClassifier(**config['models']['xgboost'], random_state=seed, eval_metric='logloss')
    cv_train = train
    if len(cv_train) > params['max_rows']:
        cv_train, _ = train_test_split(cv_train, train_size=params['max_rows'], stratify=cv_train.churned, random_state=seed)
    cv = StratifiedKFold(n_splits=params['n_splits'], shuffle=True, random_state=seed)
    search = RandomizedSearchCV(preprocess(base_xgb),
        {'classifier__' + k: v for k, v in params['parameters'].items()},
        n_iter=params['n_iter'], scoring='roc_auc', cv=cv, random_state=seed,
        n_jobs=1, error_score='raise', refit=False)
    LOG.info('XGBoost Random Search: только train, %d комбинаций', params['n_iter'])
    t0 = time.perf_counter()
    search.fit(cv_train[FEATURES], cv_train.churned)
    search_seconds = time.perf_counter() - t0
    pd.DataFrame(search.cv_results_).to_csv(output / 'reports/xgboost_cv.csv', index=False)
    models['XGBoost'] = preprocess(XGBClassifier(**config['models']['xgboost'], random_state=seed, eval_metric='logloss'))
    models['XGBoost'].set_params(**search.best_params_)
    metrics, val_probabilities, threshold_curves = {}, {}, {}
    for name, model in models.items():
        LOG.info('Обучение %s', name)
        t0 = time.perf_counter()
        model.fit(train[FEATURES], train.churned)
        seconds = time.perf_counter() - t0
        p = model.predict_proba(validation[FEATURES])[:, 1]
        threshold, curve = choose_threshold(validation.churned, p, config)
        val_metrics, _ = evaluate(model, validation, threshold)
        metrics[name] = {'validation': val_metrics, 'train_seconds': seconds}
        val_probabilities[name] = p
        threshold_curves[name] = curve
    winner = max(models, key=lambda name: (metrics[name]['validation']['roc_auc'], metrics[name]['validation']['average_precision']))
    LOG.info('Модель выбрана по validation: %s; только теперь оцениваем test', winner)
    probabilities = {}
    for name, model in models.items():
        metrics[name]['test'], probabilities[name] = evaluate(model, test, metrics[name]['validation']['threshold'])
        joblib.dump(model, output / 'models' / (name + '.joblib'))
    model = models[winner]
    threshold = metrics[winner]['validation']['threshold']
    joblib.dump(model, output / 'models/model.joblib')
    joblib.dump(model.named_steps['imputer'], output / 'models/imputer.joblib')
    # Скейлер относится к baseline и отдельно подписан; inference использует Pipeline целиком.
    joblib.dump(models['LogisticRegression'].named_steps['scaler'], output / 'models/baseline_scaler.joblib')
    write_json(output / 'models/threshold.json', {'model': winner, 'threshold': threshold,
               'selected_on': 'validation', **config['threshold']})
    threshold_curves[winner].to_csv(output / 'reports/threshold_curve.csv', index=False)
    # Отдельная абляция tickets: показывает их вклад на том же train/validation/test.
    cdr_features = FEATURES[:10]
    cdr_baseline = preprocess(LogisticRegression(**config['models']['logistic'], random_state=seed), True)
    cdr_baseline.fit(train[cdr_features], train.churned)
    ablation = {'cdr_only_test_auc': float(roc_auc_score(test.churned, cdr_baseline.predict_proba(test[cdr_features])[:, 1])),
                'cdr_tickets_telemetry_test_auc': metrics['LogisticRegression']['test']['roc_auc']}
    # Ловушка исследуется отдельно и никогда не сохраняется в рабочую модель.
    leak_features = FEATURES + ['audit_retention_contact']
    leaky = preprocess(LogisticRegression(**config['models']['logistic'], random_state=seed), True)
    leaky.fit(train[leak_features], train.churned)
    leakage = {'honest_auc': metrics['LogisticRegression']['test']['roc_auc'],
               'with_retention_contact_auc': float(roc_auc_score(test.churned, leaky.predict_proba(test[leak_features])[:, 1])),
               'deployed_features_contain_leak': False}
    summary = {'winner': winner, 'selected_on': 'validation', 'models': metrics,
               'search_seconds': search_seconds, 'search_best_params': search.best_params_,
               'ablation': ablation, 'leakage_experiment': leakage,
               'n_features': len(FEATURES), 'seed': seed}
    write_json(output / 'models/metrics.json', summary)
    pred = test[['subscriber_key', 'cutoff', 'churned'] + FEATURES].copy()
    pred['risk_score'] = probabilities[winner]
    pred['predicted_churn'] = (pred.risk_score >= threshold).astype(int)
    pred['group'] = np.select([(pred.churned == 1) & (pred.predicted_churn == 1),
                             (pred.churned == 0) & (pred.predicted_churn == 0),
                             (pred.churned == 0) & (pred.predicted_churn == 1)], ['TP', 'TN', 'FP'], default='FN')
    pred.to_parquet(output / 'gold/test_predictions.parquet', index=False, coerce_timestamps='us')
    return models, summary, probabilities, pred
