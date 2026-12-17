"""Arranque local con un entorno de Python propio fuera de la carpeta web."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.request
import venv


def main():
    root = Path(__file__).resolve().parent
    folder = Path(os.getenv('LOCALAPPDATA', Path.home())) / 'TraductorLSB' / 'venv'
    python = folder / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not python.exists():
        venv.create(folder, with_pip=True)
    requirements = root / 'requirements.txt'
    version = hashlib.sha256(requirements.read_bytes()).hexdigest()
    stamp = folder / 'requirements.sha256'
    if not stamp.exists() or stamp.read_text() != version:
        subprocess.run([python, '-m', 'pip', 'install', '-r', requirements], check=True)
        stamp.write_text(version)
    try:
        with urllib.request.urlopen('http://127.0.0.1:8001/api/ready', timeout=8) as response:
            if json.load(response).get('engine') == 'Python':
                print('El traductor ya está activo en http://localhost:8001/')
                return 0
    except (OSError, ValueError):
        pass
    return subprocess.call([python, root / 'app.py'], cwd=root)


if __name__ == '__main__':
    sys.exit(main())
