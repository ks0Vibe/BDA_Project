"""Silver → Gold: признаки, доступные на момент прогноза, и честные метки."""
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from .io import write_json

LOG = logging.getLogger(__name__)
FEATURES = [
    'events_previous_30d', 'events_30d', 'activity_ratio', 'events_7d',
    'data_mb_30d', 'voice_minutes_30d', 'charge_30d', 'roaming_share_30d',
    'active_days_30d', 'days_since_last_event', 'tickets_60d', 'tickets_30d',
    'tickets_14d', 'quality_tickets_30d', 'billing_tickets_30d',
    'phone_tickets_30d', 'ticket_growth', 'open_tickets_30d',
    'resolution_hours_30d', 'quality_share_30d', 'node_error_rate_30d',
    'node_latency_30d', 'node_load_30d', 'telemetry_coverage_30d',
]
FORBIDDEN = {'churned', 'churn_day_index', 'retention_contact', 'status',
             'subscriber_key', 'label', 'closed_ts', 'cutoff'}


def historical(frame, timestamp, cutoff, lookback, ingestion=None):
    mask = (frame[timestamp] >= cutoff - pd.Timedelta(days=lookback)) & (frame[timestamp] < cutoff)
    if ingestion:
        mask &= frame[ingestion] < cutoff
    return frame.loc[mask].copy()


def label_at_cutoff(truth, cutoff_day, horizon):
    """Ранее ушедшие исключены; правосторонняя граница горизонта открытая."""
    result = truth[(truth.churn_day_index < 0) | (truth.churn_day_index >= cutoff_day)].copy()
    result['churned'] = result.churn_day_index.between(cutoff_day, cutoff_day + horizon - 1).astype('int8')
    return result[['subscriber_key', 'churned']]


def _parts(paths, lo, hi):
    return [p for p in paths if lo <= pd.Timestamp(p.parent.name[3:]) < hi]


def build_features(sources, passport, config, output):
    root = Path(config['data']['root'])
    truth = pd.read_csv(root / 'reference/churn_truth.csv')
    if truth.subscriber_key.duplicated().any():
        raise ValueError('Повторные ключи в churn_truth')
    w = config['windows']
    start = pd.Timestamp(passport['period_start'])
    period_end = start + pd.Timedelta(days=passport['period_days'])
    cutoffs = [pd.Timestamp(config['split'][k]) for k in ['train_cutoff', 'validation_cutoff', 'test_cutoff']]
    horizon = pd.Timedelta(days=w['horizon_days'])
    if not (start + pd.Timedelta(days=w['lookback_days']) <= cutoffs[0]
            and cutoffs[0] + horizon <= cutoffs[1] and cutoffs[1] + horizon <= cutoffs[2]
            and cutoffs[2] + horizon <= period_end):
        raise ValueError('Нужны полная история, непересекающиеся горизонты и полностью наблюдаемый test.')
    if w['lookback_days'] != 2 * w['recent_days']:
        raise ValueError('lookback_days должен быть равен 2 * recent_days для сравнения окон.')
    if set(FEATURES) & FORBIDDEN:
        raise ValueError('Запрещённый признак')
    audit = []
    for split, cutoff in zip(['train', 'validation', 'test'], cutoffs):
        LOG.info('Признаки %s на %s', split, cutoff.date())
        lookback = cutoff - pd.Timedelta(days=w['lookback_days'])
        recent = cutoff - pd.Timedelta(days=w['recent_days'])
        short = cutoff - pd.Timedelta(days=w['short_days'])
        ticket_start = cutoff - pd.Timedelta(days=w['tickets_days'])
        # Агрегация по node_id перед JOIN исключает размножение CDR × telemetry.
        telemetry = []
        for path in _parts(sources['telemetry'], recent, cutoff):
            df = historical(pd.read_parquet(path), 'ts', cutoff, w['recent_days'])
            telemetry.append(df[['node_id', 'error_rate', 'latency_ms', 'load_pct']])
        tel = pd.concat(telemetry, ignore_index=True).groupby('node_id')[['error_rate', 'latency_ms', 'load_pct']].mean()
        daily, max_event, max_ingest = [], None, None
        for path in _parts(sources['cdr'], lookback, cutoff):
            df = historical(pd.read_parquet(path), 'event_ts', cutoff, w['lookback_days'], 'ingest_ts')
            if df.empty:
                continue
            max_event = max(max_event or df.event_ts.max(), df.event_ts.max())
            max_ingest = max(max_ingest or df.ingest_ts.max(), df.ingest_ts.max())
            is_recent = df.event_ts >= recent
            df['events_previous_30d'] = (~is_recent).astype(int)
            df['events_30d'] = is_recent.astype(int)
            df['events_7d'] = (df.event_ts >= short).astype(int)
            for col, source, scale, service in [
                ('data_mb_30d', 'bytes_down', 1e6, 'data'),
                ('voice_minutes_30d', 'duration_sec', 60, 'voice'),
                ('charge_30d', 'charge', 1, None)]:
                values = (df.bytes_down + df.bytes_up) if col == 'data_mb_30d' else df[source]
                eligible = is_recent & (df.service_type.eq(service) if service else True)
                df[col] = values.where(eligible, 0) / scale
            df['roaming_sum'] = (is_recent & df.roaming_flag).astype(int)
            recent_df = df.loc[is_recent, ['subscriber_key', 'node_id']].copy()
            recent_df = recent_df.join(tel, on='node_id', validate='many_to_one')
            for source, col in [('error_rate', 'node_error_rate_30d'), ('latency_ms', 'node_latency_30d'), ('load_pct', 'node_load_30d')]:
                df[col] = np.nan
                df.loc[is_recent, col] = recent_df[source].to_numpy()
            sum_cols = ['events_previous_30d', 'events_30d', 'events_7d', 'data_mb_30d',
                        'voice_minutes_30d', 'charge_30d', 'roaming_sum']
            g = df.groupby('subscriber_key', sort=False)
            agg = g[sum_cols].sum(min_count=1)
            agg['last_event'] = g.event_ts.max()
            agg['active_days_30d'] = g.events_30d.max()
            for col in ['node_error_rate_30d', 'node_latency_30d', 'node_load_30d']:
                agg[col + '_sum'] = g[col].sum(min_count=1)
            agg['matched_telemetry'] = g.node_error_rate_30d.count()
            daily.append(agg)
        rows = pd.concat(daily)
        g = rows.groupby(level=0, sort=True)
        features = g[[c for c in rows if c != 'last_event']].sum(min_count=1)
        features['days_since_last_event'] = (cutoff - g.last_event.max()).dt.total_seconds() / 86400
        features['activity_ratio'] = (features.events_30d + 1) / (features.events_previous_30d + 1)
        features['roaming_share_30d'] = features.roaming_sum / features.events_30d.replace(0, np.nan)
        for col in ['node_error_rate_30d', 'node_latency_30d', 'node_load_30d']:
            features[col] = features[col + '_sum'] / features.matched_telemetry.replace(0, np.nan)
        features['telemetry_coverage_30d'] = features.matched_telemetry / features.events_30d.replace(0, np.nan)
        ticket_frames = [historical(pd.read_parquet(p), 'created_ts', cutoff, w['lookback_days'])
                         for p in _parts(sources['tickets'], lookback, cutoff)]
        tickets = pd.concat(ticket_frames, ignore_index=True).drop_duplicates('ticket_id')
        is_recent = tickets.created_ts >= recent
        tickets['tickets_60d'] = 1
        tickets['tickets_30d'] = is_recent.astype(int)
        tickets['tickets_14d'] = (tickets.created_ts >= ticket_start).astype(int)
        for category in ['quality', 'billing']:
            tickets[category + '_tickets_30d'] = (is_recent & tickets.category.eq(category)).astype(int)
        tickets['phone_tickets_30d'] = (is_recent & tickets.channel.eq('phone')).astype(int)
        known_closed = tickets.closed_ts.notna() & (tickets.closed_ts < cutoff)
        tickets['open_tickets_30d'] = (is_recent & ~known_closed).astype(int)
        tickets['resolution_hours_30d'] = ((tickets.closed_ts - tickets.created_ts).dt.total_seconds() / 3600).where(is_recent & known_closed)
        tg = tickets.groupby('subscriber_key')
        ticket_cols = ['tickets_60d', 'tickets_30d', 'tickets_14d', 'quality_tickets_30d',
                       'billing_tickets_30d', 'phone_tickets_30d', 'open_tickets_30d']
        ticket_features = tg[ticket_cols].sum()
        ticket_features['resolution_hours_30d'] = tg.resolution_hours_30d.mean()
        # Только диагностический столбец: никогда не входит в FEATURES.
        ticket_features['audit_retention_contact'] = tg.retention_contact.max().astype(float)
        features = features.join(ticket_features, how='outer', validate='one_to_one')
        labels = label_at_cutoff(truth, (cutoff - start).days, w['horizon_days'])
        frame = labels.merge(features, on='subscriber_key', how='left', validate='one_to_one')
        zero_cols = ['events_previous_30d', 'events_30d', 'events_7d', 'active_days_30d'] + ticket_cols
        frame[zero_cols] = frame[zero_cols].fillna(0)
        frame['activity_ratio'] = (frame.events_30d + 1) / (frame.events_previous_30d + 1)
        frame['days_since_last_event'] = frame.days_since_last_event.fillna(w['lookback_days'])
        frame['ticket_growth'] = (frame.tickets_30d + 1) / (frame.tickets_60d - frame.tickets_30d + 1)
        frame['quality_share_30d'] = frame.quality_tickets_30d / frame.tickets_30d.replace(0, np.nan)
        frame['audit_retention_contact'] = frame.audit_retention_contact.fillna(0)
        frame['cutoff'] = cutoff
        frame = frame[['subscriber_key', 'cutoff', 'churned'] + FEATURES + ['audit_retention_contact']]
        frame = frame.sort_values('subscriber_key').reset_index(drop=True)
        target = output / 'gold' / (split + '.parquet')
        target.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(target, index=False, coerce_timestamps='us')
        audit.append({'split': split, 'cutoff': str(cutoff.date()), 'horizon_end': str((cutoff + horizon).date()),
                      'n_rows': len(frame), 'n_positive': int(frame.churned.sum()),
                      'positive_rate': float(frame.churned.mean()), 'max_event': str(max_event),
                      'max_ingest': str(max_ingest), 'max_ticket_created': str(tickets.created_ts.max()),
                      'max_closed_used': str(tickets.loc[is_recent & known_closed, 'closed_ts'].max())})
    write_json(output / 'reports/split_audit.json', audit)
    write_json(output / 'models/features.json', FEATURES)
    return {name: pd.read_parquet(output / 'gold' / (name + '.parquet')) for name in ['train', 'validation', 'test']}
