"""Static checks for invariants that used to live only in prose."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {'.git', '.venv', 'venv', '__pycache__', '.pytest_cache'}


def problems() -> list[str]:
    found: list[str] = []
    compose = (ROOT / 'docker-compose.yml').read_text(encoding='utf-8')
    if 'LIVE_DOOR_ENABLED: "false"' not in compose:
        found.append('docker-compose.yml must force LIVE_DOOR_ENABLED false')
    if '127.0.0.1:8000:8000' not in compose:
        found.append('docker-compose.yml must publish only loopback 127.0.0.1:8000')
    if 'nfs' in compose.lower():
        found.append('docker-compose.yml must not mount the database on NFS')
    docker = (ROOT / 'Dockerfile').read_text(encoding='utf-8')
    if '"--workers", "1"' not in docker:
        found.append('Dockerfile must run a single uvicorn worker')
    if 'USER retail' not in docker:
        found.append('Dockerfile must drop to USER retail')
    for path in ROOT.rglob('*'):
        if not path.is_file() or SKIP_DIRS.intersection(path.parts):
            continue
        if path.suffix.lower() in {'.png', '.sqlite3', '.db'}:
            continue
        if path.stat().st_size > 2_000_000:
            continue
        data = path.read_bytes()
        markers = (b'BEGIN ' + b'PRIVATE KEY', b'BEGIN RSA ' + b'PRIVATE KEY')
        if any(marker in data for marker in markers):
            found.append(f'private key material in {path.relative_to(ROOT)}')
    return found


def main() -> int:
    found = problems()
    if found:
        print('\n'.join(found))
        return 1
    print('tree checks passed')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
