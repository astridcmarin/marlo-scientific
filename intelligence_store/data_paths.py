"""Where the platform's large data lives outside the repository (decision 0009, amended 10 December 2026).

The DailyMed downloads, label manifests and label databases are kept on the owner's MarloData volume, not in
git. Code that needs them asks for the folder here, which reads the MARLO_DATA_DIR setting, for example

    export MARLO_DATA_DIR=/Volumes/MarloData/marlo

There is no default: if the setting is missing or the folder is not there (the drive is unplugged), the code
stops with a message rather than writing somewhere else.
"""
import os
from pathlib import Path

ENV = 'MARLO_DATA_DIR'
SUBFOLDERS = {
    'full_rx': ('dailymed', 'full-rx'),
    'openfda': ('dailymed', 'openfda'),
    'manifests': ('manifests',),
    'label_db': ('label-db',),
    'label_pages': ('label-pages',),
}


class DataDirError(RuntimeError):
    pass


def data_dir(environ=None):
    value = (environ if environ is not None else os.environ).get(ENV, '').strip()
    if not value:
        raise DataDirError(f'{ENV} is not set; set it to the Marlo data folder, for example /Volumes/MarloData/marlo.')
    path = Path(value).expanduser()
    if not path.is_dir():
        raise DataDirError(f'{ENV} points to {path}, which is not there (is the MarloData drive connected?).')
    return path


def subfolder(name, environ=None):
    if name not in SUBFOLDERS:
        raise KeyError(f'Unknown data subfolder {name!r}; known: {sorted(SUBFOLDERS)}.')
    path = data_dir(environ).joinpath(*SUBFOLDERS[name])
    if not path.is_dir():
        raise DataDirError(f'{path} is missing from the Marlo data folder.')
    return path
