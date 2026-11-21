"""Контрольные суммы, атомарная запись и проверяемый кэш."""
import hashlib
import json
import os
from pathlib import Path


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True,
                              allow_nan=False) + '\n', encoding='utf-8')
    os.replace(tmp, path)


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def manifest(root):
    return {p.relative_to(root).as_posix(): sha256(p)
            for p in sorted(Path(root).rglob('*')) if p.is_file()
            and p.name != 'checksums.json'}


def valid_run(path):
    path = Path(path)
    if not (path / 'checksums.json').is_file():
        return False
    expected = read_json(path / 'checksums.json')
    return bool(expected) and manifest(path) == expected
