"""BI-витрина результатов из PostgreSQL. Запуск через Docker Compose."""
import pandas as pd
import psycopg
from psycopg.rows import dict_row
import streamlit as st

st.set_page_config(page_title='Прогноз оттока · BDA', page_icon='📊', layout='wide')
st.title('Прогноз оттока абонентов')
st.caption('Синтетические данные TDG · горизонт 30 дней · отложенный временной test')
st.button('Обновить витрину')

try:
    with psycopg.connect('', connect_timeout=10, row_factory=dict_row) as conn:
        runs = conn.execute('SELECT run_id, model, metrics FROM pipeline_runs ORDER BY published_at DESC').fetchall()
        if not runs:
            st.info('Запустите pipeline для заполнения витрины.')
            st.stop()
        selected = st.selectbox('Версия запуска', runs, format_func=lambda r: f"{r['run_id']} · {r['model']}")
        data = pd.DataFrame(conn.execute('''SELECT subscriber_key, cutoff, risk_score,
            predicted_churn, churned, outcome FROM predictions WHERE run_id=%s
            ORDER BY risk_score DESC, subscriber_key''', (selected['run_id'],)).fetchall())
except psycopg.Error:
    st.error('Витрина ещё не готова. Проверьте состояние сервисов db и pipeline.')
    st.stop()

if data.empty:
    st.info('В выбранном запуске нет прогнозов.')
    st.stop()
metrics = selected['metrics']['models'][selected['model']]['test']
for column, (label, value) in zip(st.columns(4), [
    ('ROC-AUC', f"{metrics['roc_auc']:.3f}"),
    ('Average precision', f"{metrics['average_precision']:.3f}"),
    ('Recall', f"{metrics['recall']:.1%}"),
    ('Абонентов в test', f'{len(data):,}'.replace(',', ' '))]):
    column.metric(label, value)

left, right = st.columns(2)
with left:
    st.subheader('Распределение риска')
    bins = pd.cut(data.risk_score, bins=[i / 10 for i in range(11)], include_lowest=True)
    counts = bins.value_counts(sort=False)
    counts.index = [f'{i*10}–{(i+1)*10}%' for i in range(10)]
    st.bar_chart(counts.rename('Абонентов'))
with right:
    st.subheader('Ошибки классификации')
    st.bar_chart(data.outcome.value_counts().reindex(['TP', 'FP', 'FN', 'TN'], fill_value=0))
    st.caption(f"Порог {metrics['threshold']:.3f} выбран на validation по цене FP + 15 × FN.")

st.subheader('Очередь клиентов по риску')
minimum = st.slider('Минимальный риск', 0.0, 1.0, 0.0, 0.01)
filtered = data.loc[data.risk_score >= minimum]
st.dataframe(filtered.head(100), hide_index=True, width='stretch')
st.download_button('Скачать отфильтрованные прогнозы CSV', filtered.to_csv(index=False).encode('utf-8'),
                   'predictions.csv', 'text/csv')
st.caption('Экономический эффект удержания на синтетических данных не измерялся; вероятности не калиброваны.')
