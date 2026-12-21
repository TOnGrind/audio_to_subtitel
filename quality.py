import hashlib
import json
import secrets
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent / "models" / "runtime"
SERVER = ROOT / "llama-server.exe"
URL = "https://github.com/ggml-org/llama.cpp/releases/download/b6000/llama-b6000-bin-win-cpu-x64.zip"
SHA = "b32ae2698268562f951c983cac8333607b9d5b546de17fd800a02fbc58b06b6d"


def install():
    if SERVER.is_file():
        return
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "runtime.zip"
        subprocess.run(["curl.exe", "-fsSL", URL, "-o", path], check=True)
        if hashlib.sha256(path.read_bytes()).hexdigest() != SHA:
            raise ValueError("Prüfsumme der CPU-Laufzeit stimmt nicht.")
        with ZipFile(path) as archive:
            archive.extractall(ROOT)


class LocalModel:
    def __init__(self, path):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        self.key = secrets.token_hex(24)
        self.client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.process = subprocess.Popen([str(SERVER), "-m", path, "--host", "127.0.0.1",
            "--port", str(port), "--api-key", self.key, "-ngl", "0", "-t", "4", "-tb", "4",
            "-c", "1024", "-np", "1", "--no-webui", "--no-warmup"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(300):
                if self.process.poll() is not None:
                    break
                try:
                    with self.client.open(self.url + "/health", timeout=.2):
                        return
                except (OSError, TimeoutError):
                    time.sleep(.1)
            raise RuntimeError("Lokales Qwen-Modell konnte nicht starten.")
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            self.process.wait(timeout=5)

    def choose(self, prompt):
        data = {"messages": [{"role":"user","content":prompt}], "temperature":0,
                "max_tokens":1, "grammar":'root ::= "A" | "B"'}
        request = urllib.request.Request(self.url + "/v1/chat/completions",
            data=json.dumps(data).encode(), headers={"Content-Type":"application/json",
            "Authorization":"Bearer " + self.key})
        with self.client.open(request, timeout=15) as result:
            return json.load(result)["choices"][0]["message"]["content"].strip() == "A"
