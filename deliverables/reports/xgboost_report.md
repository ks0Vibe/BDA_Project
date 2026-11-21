# Random Search и сравнение моделей

| Модель | Validation ROC-AUC | Test ROC-AUC | Test AP | F1 | Precision | Recall | Порог | Обучение, с |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LogisticRegression | 0.8180 | 0.8632 | 0.3833 | 0.3025 | 0.1998 | 0.6227 | 0.7200 | 0.1559 |
| RandomForest | 0.8187 | 0.8517 | 0.3596 | 0.3290 | 0.2291 | 0.5838 | 0.4950 | 2.4227 |
| XGBoost | 0.8275 | 0.8672 | 0.4226 | 0.3018 | 0.1957 | 0.6591 | 0.0450 | 0.2204 |

RandomizedSearchCV: 6 комбинаций,
3 стратифицированных CV-fold только внутри исторического train.
Импутация обучается отдельно в каждом fold. Лимит поиска: 30000 строк.
Лучшие параметры: `{'classifier__n_estimators': 150, 'classifier__min_child_weight': 5, 'classifier__max_depth': 2, 'classifier__learning_rate': 0.05}`. Время поиска: 2.09 с.
После поиска XGBoost заново обучен на полном train. Выбор модели по validation ROC-AUC: **XGBoost**.
Показатели test приведены после фиксации выбора; по test модель не выбирали.
