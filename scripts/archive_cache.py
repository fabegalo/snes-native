"""Shared, SHA-256 checked archives for developer tools and release packaging."""
import hashlib
from pathlib import Path
import shutil
import tempfile
import urllib.request


def sha(path):
    value = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            value.update(block)
    return value.hexdigest()


def cached(entry, cache):
    """Download once, check even on cache hits, and publish only verified bytes."""
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / entry.get('filename', entry['url'].rsplit('/', 1)[1])
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=cache) as directory:
            pending = Path(directory) / path.name
            with urllib.request.urlopen(entry['url'], timeout=120) as source, pending.open('wb') as output:
                shutil.copyfileobj(source, output, 1024 * 1024)
            if sha(pending) != entry['sha256']:
                raise ValueError('download hash mismatch: ' + entry['url'])
            pending.replace(path)
    if sha(path) != entry['sha256']:
        raise ValueError('cached archive hash mismatch: ' + str(path))
    return path
