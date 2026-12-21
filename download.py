from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import run
from zipfile import ZipFile

root = Path(__file__).parent / "models"
for url in [
    "https://alphacephei.com/vosk/models/vosk-model-small-de-0.15.zip",
    "https://argos-net.com/v1/translate-de_en-1_3.argosmodel",
]:
    print(url, flush=True)
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "model.zip"
        run(["curl.exe", "-fSL", "--retry", "2", "-o", path, url], check=True)
        with ZipFile(path) as archive:
            archive.extractall(root)
