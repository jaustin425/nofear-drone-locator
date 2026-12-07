"""Run archived mocked lifecycle tests in temporary space on Linux only."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile


def main():
    if sys.platform != 'linux':
        print('Unavailable: the five headless lifecycle tests require Linux fcntl; no tests ran.', file=sys.stderr)
        return 2
    source = Path(__file__).resolve().parent / 'headless'
    with tempfile.TemporaryDirectory(prefix='scout-mobile-offline-') as folder:
        target = Path(folder)
        shutil.copyfile(source / 'radio_service.py.example', target / 'radio_service.py')
        shutil.copyfile(source / 'test_radio_service.py', target / 'test_radio_service.py')
        result = subprocess.run([sys.executable, '-B', '-m', 'unittest', '-v', 'test_radio_service'],
                                cwd=target, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'), timeout=30)
        return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
