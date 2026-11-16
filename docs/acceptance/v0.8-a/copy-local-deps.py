"""Offline fallback, copy missing local dependencies without modifying the source."""
from importlib.metadata import version
from pathlib import Path
import shutil

source = Path('storage/envs/api/lib/python3.12/site-packages')
target = Path('storage/local/v08-a/api-env/lib/python3.12/site-packages')
if not source.is_dir() or not target.is_dir():
    raise SystemExit('Source or A-only target environment missing')
def copy_missing(src, dst):
    if not Path(dst).exists(): shutil.copy2(src, dst)
    return dst
shutil.copytree(source, target, dirs_exist_ok=True, copy_function=copy_missing)
lines = Path('apps/api/requirements.lock').read_text().splitlines()
for line in lines:
    if not line or line.startswith('#'): continue
    name, expected = line.split('==', 1)
    if version(name) != expected: raise SystemExit('Dependency mismatch: '+name)
print('Local dependency versions match requirements.lock')
