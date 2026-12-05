"""Bronze → Silver: посуточное чтение, профилирование, очистка, Parquet."""
import io
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from .io import read_json, sha256, write_json

LOG = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]


def ensure_data(config, config_path):
    """Генерирует новый источник во временную папку; чужие данные не удаляет."""
    root = Path(config['data']['root'])
    passport = root / 'reference/passport.json'
    if passport.exists():
        info = read_json(passport)
        expected = config['generator']
        if info['seed'] != expected['seed'] or info['level'] != expected['level']:
            raise ValueError('Источник не соответствует seed/level config.json. Укажите другой data.root.')
        if expected['level'] == 'PROJECT' and (info['period_days'] != expected['profile']['days']
                or info['period_start'] != expected['profile']['start']
                or info['subscribers'] != expected['profile']['subs']):
            raise ValueError('Профиль источника не совпадает с config.json.')
        marker = root / 'generation_config.json'
        if marker.exists() and read_json(marker) != expected:
            raise ValueError('Параметры генерации изменились. Используйте новый data.root.')
        return root
    if not config['data']['generate_if_missing']:
        raise FileNotFoundError(passport)
    if root.exists() and any(root.iterdir()):
        raise ValueError(f'Непустой каталог без паспорта: {root}')
    root.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='.tdg-', dir=root.parent))
    LOG.info('Генерация TDG в %s', stage)
    result = subprocess.run([sys.executable, str(ROOT / 'scripts/generate_data.py'),
                             '--config', str(config_path), '--out', str(stage)],
                            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    LOG.info('TDG:\n%s', result.stdout)
    if result.returncode:
        raise RuntimeError(f'TDG завершился с кодом {result.returncode}; диагностика: {stage}')
    write_json(stage / 'generation_config.json', config['generator'])
    if root.exists():
        root.rmdir()
    os.replace(stage, root)
    return root


def source_fingerprint(root):
    """Проверяет реальные байты по MANIFEST; подмена данных не скрыта кэшем."""
    manifest = pd.read_csv(root / 'MANIFEST.csv')
    for row in manifest.itertuples(index=False):
        path = root / row.path
        if not path.is_file() or path.stat().st_size != row.bytes or sha256(path) != row.sha256:
            raise ValueError(f'Нарушена целостность TDG: {path}')
    # Finder создаёт метаданные даже при обычном просмотре папки на macOS.
    actual = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()
              and p.name != '.DS_Store' and not p.name.startswith('._')}
    expected = set(manifest.path) | {'MANIFEST.csv', 'generation_config.json'}
    if actual - expected:
        raise ValueError(f'Незарегистрированные исходные файлы: {sorted(actual - expected)}')
    return sha256(root / 'MANIFEST.csv')


def parse_dates(series):
    """Два явных формата, без неоднозначного month/day inference."""
    iso = pd.to_datetime(series, format='ISO8601', errors='coerce')
    other = pd.to_datetime(series.where(iso.isna()), format='%d.%m.%Y %H:%M:%S', errors='coerce')
    return iso.fillna(other)


def read_cdr(path, quarantine):
    """Проверка длины строки необходима: C parser не отвергает короткие строки."""
    raw = path.read_bytes().splitlines(keepends=True)
    header = raw[0].decode('utf-8')
    expected = header.count(',')
    good, rejected = [raw[0]], []
    for i, line in enumerate(raw[1:], start=2):
        try:
            decoded = line.decode('utf-8')
            if decoded.count(',') != expected or not line.endswith(b'\n'):
                raise ValueError('wrong_field_count_or_truncated_line')
            good.append(line)
        except (UnicodeDecodeError, ValueError) as exc:
            rejected.append({'file': path.as_posix(), 'line': i, 'reason': str(exc),
                             'raw_hex': line.hex()})
    if rejected:
        quarantine.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rejected).to_json(quarantine, orient='records', lines=True, force_ascii=False)
    return pd.read_csv(io.BytesIO(b''.join(good)), low_memory=False), len(rejected)


def clean_frame(frame, kind, config):
    """Возвращает очищенные данные и фактические счётчики дефектов."""
    df = frame.copy()
    stats = {'input_rows': len(df), 'null_subscriber': 0, 'duplicate_keys': 0}
    key = {'cdr': 'record_id', 'tickets': 'ticket_id'}.get(kind)
    if kind != 'telemetry':
        stats['null_subscriber'] = int(df.subscriber_key.isna().sum())
        df = df[df.subscriber_key.astype('string').str.fullmatch(r'SUB\d{9}', na=False)].copy()
        df[key] = pd.to_numeric(df[key], errors='coerce')
        df = df[df[key].notna()].copy()
        df[key] = df[key].astype('int64')
    timestamps = {'cdr': ['event_ts', 'ingest_ts'], 'tickets': ['created_ts', 'closed_ts'],
                  'telemetry': ['ts']}[kind]
    for col in timestamps:
        df[col] = parse_dates(df[col].astype('string'))
    main_ts = timestamps[0]
    stats['invalid_timestamp'] = int(df[main_ts].isna().sum())
    df = df.dropna(subset=[main_ts])
    if kind == 'cdr':
        df['service_type'] = df.service_type.astype('string').str.strip().str.lower()
        stats['normalized_enum'] = int((frame.service_type.astype(str).str.strip().str.lower() != frame.service_type).sum())
        for col, upper in [('duration_sec', config['quality']['max_duration_sec']),
                           ('bytes_up', config['quality']['max_bytes']),
                           ('bytes_down', config['quality']['max_bytes']),
                           ('charge', config['quality']['max_charge'])]:
            df[col] = pd.to_numeric(df[col], errors='coerce')
            invalid = (df[col] < 0) | (df[col] > upper)
            stats['invalid_' + col] = int(invalid.sum())
            df.loc[invalid, col] = np.nan
        stats['invalid_ingest_order'] = int((df.ingest_ts < df.event_ts).sum())
        df = df[df.ingest_ts.notna() & (df.ingest_ts >= df.event_ts)].copy()
        df['roaming_flag'] = df.roaming_flag.astype(str).str.lower().isin(['true', '1'])
    elif kind == 'tickets':
        for col in ['channel', 'category']:
            df[col] = df[col].astype('string').str.strip().str.lower()
        stats['closed_before_created'] = int((df.closed_ts < df.created_ts).sum())
        df.loc[df.closed_ts < df.created_ts, 'closed_ts'] = pd.NaT
        # Conflicting versions lack a reliable update_ts. Prefer original business record
        # (RC1..RC5) over injected RC9, never use a future closed_ts as tie-breaker.
        df['_conflict'] = df.resolution_code.eq('RC9').astype(int)
        df = df.sort_values([key, '_conflict'], kind='stable').drop(columns='_conflict')
        df['retention_contact'] = df.retention_contact.astype(str).str.lower().isin(['true', '1'])
    else:
        df['level'] = df.level.astype('string').str.strip().str.lower()
        for col in ['load_pct', 'error_rate', 'latency_ms', 'temperature_c', 'active_sessions']:
            df[col] = pd.to_numeric(df[col], errors='coerce')
        df.loc[~df.load_pct.between(0, 100), 'load_pct'] = np.nan
        df.loc[~df.error_rate.between(0, 1), 'error_rate'] = np.nan
        df.loc[df.latency_ms < 0, 'latency_ms'] = np.nan
    before = len(df)
    df = df.drop_duplicates(subset=[key] if key else None, keep='first')
    stats['duplicate_keys'] = before - len(df)
    stats['output_rows'] = len(df)
    return df.reset_index(drop=True), stats


def load_data(config, output):
    """Читает все партиции трёх источников по одной, сохраняет Silver и DQ."""
    root = Path(config['data']['root'])
    roots = [root / 'raw']
    if config['data']['include_late_delivery']:
        roots.append(root / 'late_delivery')
    stats, sources = [], {}
    for kind, filename in [('cdr', 'cdr.csv'), ('tickets', 'tickets.csv'), ('telemetry', 'telemetry.jsonl')]:
        paths = sorted(p for r in roots for p in r.glob(f'{kind}/dt=*/{filename}'))
        if not paths:
            raise FileNotFoundError(f'Нет партиций {kind} в {roots}')
        sources[kind] = []
        for n, path in enumerate(paths):
            date = path.parent.name[3:]
            if kind == 'cdr':
                frame, rejected = read_cdr(path, output / 'quarantine' / f'cdr-{date}.jsonl')
            else:
                rejected = 0
                frame = pd.read_json(path, lines=True, convert_dates=False) if kind == 'telemetry' else pd.read_csv(path)
            cleaned, quality = clean_frame(frame, kind, config)
            part = output / 'silver' / kind / f'dt={date}' / 'part.parquet'
            part.parent.mkdir(parents=True, exist_ok=True)
            # Spark принимает микросекунды; pandas/Arrow по умолчанию пишут nanos.
            # Источник имеет точность до секунды, поэтому потери информации нет.
            cleaned.to_parquet(part, index=False, compression='snappy', coerce_timestamps='us')
            stats.append({'source': kind, 'date': date, 'malformed_lines': rejected, **quality})
            sources[kind].append(part)
            if (n + 1) % 45 == 0:
                LOG.info('Silver %s: %d/%d партиций', kind, n + 1, len(paths))
    report = pd.DataFrame(stats).fillna(0)
    (output / 'reports').mkdir(exist_ok=True)
    report.to_csv(output / 'reports/data_quality.csv', index=False)
    passport = read_json(root / 'reference/passport.json')
    start = pd.Timestamp(passport['period_start'])
    expected_days = {str((start + pd.Timedelta(days=i)).date()) for i in range(passport['period_days'])}
    completeness = {kind: sorted(expected_days - {p.parent.name[3:] for p in paths}) for kind, paths in sources.items()}
    write_json(output / 'reports/source_completeness.json', completeness)
    return sources, passport
