"""Install pinned, same-origin Mandarin recognition assets in the dashboard's static root."""

import gzip
import hashlib
import io
from pathlib import Path
import shutil
import tarfile
import tempfile
import urllib.request
import zipfile
import zlib


PROJECT = Path(__file__).resolve().parents[1]
PUBLIC = PROJECT / 'public' / 'teleprompter'
STATIC_ROOT = Path.home() / '.openclaw/workspace/ai_workspace/scripts'
ENGINE_URL = 'https://registry.npmjs.org/vosk-browser/-/vosk-browser-0.0.8.tgz'
ENGINE_SHA256 = '29504515526e974f4cb053cf08811c4de5fb2a74007c0a5a957db50eaa8d5d0c'
MODEL_URL = 'https://alphacephei.com/vosk/models/vosk-model-small-cn-0.22.zip'
ZIP_SHA256 = '3af8b0e7e0f835ae9d414ce5df580237a3cfb08d586c9fbbb0f7ff29ad5b14ba'
TAR_SHA256 = '5f98a09f2df098de690055c4e64cfeeb48a71c7045c011b780ae54c4325a617b'


def download(url):
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read()


def matches(path, digest):
    if not path.is_file():
        return False
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest() == digest


def pack_model(source, dest):
    # The browser loader expects a gzipped tar with the Vosk model under model/.
    with zipfile.ZipFile(source) as archive, dest.open('wb') as output:
        with gzip.GzipFile(fileobj=output, filename='', mode='wb', mtime=0) as zipped:
            with tarfile.open(fileobj=zipped, mode='w|', format=tarfile.USTAR_FORMAT) as tar:
                for entry in sorted(archive.infolist(), key=lambda item: item.filename):
                    relative = entry.filename.removeprefix('vosk-model-small-cn-0.22/')
                    info = tarfile.TarInfo(('model/' + relative).rstrip('/'))
                    info.mtime = 1651363200
                    if entry.is_dir():
                        info.type = tarfile.DIRTYPE
                        info.mode = 0o755
                        tar.addfile(info)
                        continue
                    info.size = entry.file_size
                    with archive.open(entry) as file:
                        tar.addfile(info, file)


def model_matches(path):
    try:
        with gzip.open(path, 'rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest() == TAR_SHA256
    except (OSError, EOFError, zlib.error):
        return False


def main():
    assets = PUBLIC / 'assets'
    assets.mkdir(parents=True, exist_ok=True)
    (PROJECT / 'tmp').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=PROJECT / 'tmp') as temp:
        work = Path(temp)
        engine = assets / 'vosk-0.0.8.js'
        if not matches(engine, ENGINE_SHA256):
            with tarfile.open(fileobj=io.BytesIO(download(ENGINE_URL))) as package:
                candidate = work / engine.name
                with package.extractfile('package/dist/vosk.js') as source, candidate.open('wb') as dest:
                    shutil.copyfileobj(source, dest)
            if not matches(candidate, ENGINE_SHA256):
                raise ValueError('语音引擎校验失败')
            candidate.replace(engine)
        model = assets / ('vosk-small-cn-0.22-' + TAR_SHA256[:8] + '.tar.gz')
        if not model_matches(model):
            archive = work / 'mandarin.zip'
            archive.write_bytes(download(MODEL_URL))
            if not matches(archive, ZIP_SHA256):
                raise ValueError('普通话模型校验失败')
            candidate = work / model.name
            pack_model(archive, candidate)
            if not model_matches(candidate):
                raise ValueError('浏览器模型包校验失败')
            candidate.replace(model)

    mount = STATIC_ROOT / 'teleprompter'
    if mount.resolve() != PUBLIC:
        # Never replace an existing entry belonging to a different application.
        mount.symlink_to(PUBLIC, target_is_directory=True)
    print('已就绪', mount, '→', PUBLIC)


if __name__ == '__main__':
    main()
