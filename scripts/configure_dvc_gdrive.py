"""Подключить реальную папку Google Drive к DVC без сохранения секретов в Git."""
import argparse
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]


def folder_id(value):
    if value.startswith('gdrive://'):
        value = value.removeprefix('gdrive://').rstrip('/')
    elif value.startswith('https://drive.google.com/'):
        path = urlparse(value).path
        if '/folders/' not in path:
            raise ValueError('Нужна ссылка на папку Google Drive, а не на файл.')
        value = path.split('/folders/', 1)[1].strip('/')
    if not re.fullmatch(r'[A-Za-z0-9_-]{10,}', value):
        raise ValueError('Укажите ID папки или ссылку https://drive.google.com/drive/folders/ID.')
    return value


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', help='Ссылка или ID реальной папки Google Drive')
    parser.add_argument('--service-account', type=Path, help='Локальный JSON-ключ; не добавляется в Git')
    args = parser.parse_args()
    try:
        ident = folder_id(args.folder)
        if args.service_account and not args.service_account.is_file():
            raise ValueError('Файл ключа сервисного аккаунта не найден.')
    except ValueError as exc:
        parser.error(str(exc))

    def dvc(*parts):
        subprocess.run([sys.executable, '-m', 'dvc', *parts], cwd=ROOT, check=True)

    dvc('remote', 'add', '--force', '--default', 'gdrive', f'gdrive://{ident}')
    if args.service_account:
        dvc('remote', 'modify', '--local', 'gdrive', 'gdrive_use_service_account', 'true')
        dvc('remote', 'modify', '--local', 'gdrive', 'gdrive_service_account_json_file_path',
            str(args.service_account.resolve()))
    print('Remote gdrive настроен. Выполните dvc push, затем git add .dvc/config и git commit.')
