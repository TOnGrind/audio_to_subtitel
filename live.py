import argparse
import time
import numpy as np
import json
import queue
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import ctranslate2
import sentencepiece
import sounddevice as sd
import vosk
import speech
import bible
import correction

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / "models"
latest = (0, "", "")
commands = queue.Queue()
default_model = next((key for key in ("small", "base", "vosk", "tiny", "medium")
                      if speech.local(key)), "small")
state = {"mode": "balanced", "model": default_model, "active": None, "error": "", "devices": [], "preferred": None}


def refresh(preferred=None):
    hosts = sd.query_hostapis()
    inputs = [(i, d) for i, d in enumerate(sd.query_devices()) if d["max_input_channels"]]
    # DirectSound exposes full names and converts common 48 kHz devices to 16 kHz.
    direct = [(i, d) for i, d in inputs if hosts[d["hostapi"]]["name"] == "Windows DirectSound"]
    if len(direct) > 1:
        inputs = direct[1:]  # first entry is the virtual primary capture driver
    if preferred is None:
        default = sd.default.device[0]
        if default >= 0:
            prefix = sd.query_devices(default)["name"]
            preferred = next((i for i, d in inputs if d["name"].startswith(prefix)), None)
    devices = []
    for i, d in inputs:
        name = d["name"].replace(" )", ")").strip()
        if name.startswith("Mikrofon (") and name.endswith(")"):
            name = name[10:-1].strip()
        if any(item["label"] == name for item in devices):
            name += f" ({i})"
        devices.append({"id": i, "label": name})
    state.update(devices=devices, preferred=preferred)


window = np.hanning(1600)
edges = np.unique(np.geomspace(5, 800, 82).astype(int))
signal = (0, None)
partial = ""


def meter(show):
    stamp, block = signal
    if block is None or time.monotonic() - stamp > .6:
        return -100, []
    samples = np.frombuffer(block, dtype=np.int16) / 32768.0
    db = round(20 * np.log10(max(1e-5, np.sqrt(np.mean(samples ** 2)))))
    if not show:
        return db, []
    spectrum = np.abs(np.fft.rfft(samples * window)) / 400
    peaks = np.maximum.reduceat(spectrum, edges)[:-1]
    bars = np.clip((20 * np.log10(peaks + 1e-6) + 78) * 1.5, 0, 100)
    return db, bars.astype(int).tolist()


class Display(BaseHTTPRequestHandler):
    def do_POST(self):
        origin = f"127.0.0.1:{self.server.server_port}"
        if (self.path not in ("/input", "/download", "/verse") or self.headers.get("Host") != origin
                or self.headers.get("Origin") != "http://" + origin
                or self.headers.get("Content-Type") != "application/json"):
            return self.send_error(403)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length < 128:
                raise ValueError
            action = json.loads(self.rfile.read(length))
            if self.path == "/verse":
                if not isinstance(action, str):
                    return self.send_error(400)
                found = self.server.bible.lookup(action)
                self.send_response(204 if found else 404)
                self.end_headers()
                return
            if self.path == "/download":
                if not isinstance(action, str) or (action not in speech.SIZES and action != "quality"):
                    return self.send_error(400)
                try:
                    if action == "quality":
                        correction.download()
                    else:
                        speech.download(action)
                except Exception as error:
                    print(error)
                    return self.send_error(502)
                self.send_response(204)
                self.end_headers()
                return
            model_id = state["model"]
            mode = state["mode"]
            if isinstance(action, dict):
                mode = action.get("mode", mode)
                if mode not in correction.MODES or (mode == "quality" and not correction.available()):
                    return self.send_error(400)
                model_id = action.get("model")
                action = action.get("device")
                if not isinstance(model_id, str) or not speech.local(model_id):
                    return self.send_error(400)
            if action not in ("stop", "refresh") and (
                    type(action) is not int or action not in [d["id"] for d in state["devices"]]):
                raise ValueError
        except ValueError:
            return self.send_error(400)
        done = threading.Event()
        commands.put((action, model_id, mode, done))
        if not done.wait(90):
            return self.send_error(503)
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            return self.send_error(403)
        if self.path == "/verse":
            data = json.dumps(self.server.bible.last).encode()
            mime = "application/json"
        elif self.path == "/devices":
            data = json.dumps(dict(state, models=speech.catalog(), quality=bool(correction.available()))).encode()
            mime = "application/json"
        elif self.path in ("/caption", "/caption?meter"):
            db, bars = meter(self.path.endswith("?meter") and state["active"] is not None)
            data = json.dumps([*latest, state["active"], state["error"], db, bars, partial, self.server.bible.revision]).encode()
            mime = "application/json"
        elif self.path in ("/", "/subtitles.js", "/bible.js"):
            data = (ROOT / (self.path[1:] or "index.html")).read_bytes()
            mime = "text/html" if self.path == "/" else "text/javascript"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class Translator:
    def __init__(self):
        folder = next(MODELS.glob("translate-de_en*"))
        self.tokenizer = sentencepiece.SentencePieceProcessor(
            model_file=str(folder / "sentencepiece.model"))
        self.model = ctranslate2.Translator(
            str(folder / "model"), device="cpu", compute_type="int8",
            intra_threads=1, inter_threads=1)

    def translate(self, text):
        text = text[0].upper() + text[1:]
        pieces = self.tokenizer.encode(text, out_type=str)
        result = self.model.translate_batch([pieces], beam_size=1, max_decoding_length=96)
        return self.tokenizer.decode(result[0].hypotheses[0])


def recognize(rec, blocks):
    global partial
    active = 0
    for block in blocks:
        if rec.AcceptWaveform(block):
            text = json.loads(rec.Result())["text"]
        else:
            active += len(block)
            if active % 9600 == 0:
                partial = json.loads(rec.PartialResult())["partial"]
            if active < 6 * 32000:
                continue
            if not json.loads(rec.PartialResult())["partial"]:
                active = 0
                continue
            text = json.loads(rec.FinalResult())["text"]
        active = 0
        partial = ""
        if text.strip():
            yield text


def listen(device, model, translator, done, corrector, scripture):
    global latest
    rec = vosk.KaldiRecognizer(model, 16000) if state["model"] == "vosk" else None
    audio = queue.Queue(maxsize=40)
    lost = threading.Event()

    def capture(data, frames, time_info, status):
        global signal
        block = bytes(data)
        signal = (time.monotonic(), block)
        if status:
            lost.set()
        try:
            audio.put_nowait(block)
        except queue.Full:
            lost.set()

    def blocks():
        while commands.empty():
            if lost.is_set():
                print("Audioaussetzer – Eingabegerät und CPU prüfen.")
                lost.clear()
                # Keep the current phrase even on a transient overflow.
            yield audio.get(timeout=5)

    with sd.RawInputStream(device=device, samplerate=16000, channels=1, dtype="int16",
                           blocksize=1600, callback=capture):
        state.update(active=device, preferred=device, error="")
        done.set()
        results = recognize(rec, blocks()) if rec is not None else speech.recognize(model, blocks(), corrector.cfg)
        for german in results:
            corrected, english = corrector.apply(german, translator)
            passage = scripture.lookup(corrected, listen=True, model=corrector.llm)
            if passage and passage.get("standalone"):
                corrected, english = passage["deRef"], passage["ref"]
            print(german, "->", corrected, "->", english)
            latest = (latest[0] + 1, german, english)


def main():
    global latest, signal, partial
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", type=int)
    args = parser.parse_args()
    refresh(args.device)
    vosk.SetLogLevel(-1)
    loaded = model = translator = None
    with bible.Service() as scripture, ThreadingHTTPServer(("127.0.0.1", 0), Display) as server:
        server.bible = scripture
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/"
        print(url, "Audioeingang im Browser auswählen. Zum Beenden Strg+C drücken.")
        webbrowser.open(url)
        if args.device is not None:
            commands.put((args.device, default_model, "balanced", threading.Event()))
        while True:
            try:
                action, model_id, mode, done = commands.get(timeout=.5)
            except queue.Empty:
                continue
            signal = (0, None)
            partial = ""
            state.update(active=None, error="")
            latest = (latest[0] + 1, "", "")
            try:
                if action == "refresh":
                    # PortAudio caches the device list until reinitialization.
                    sd._terminate()
                    sd._initialize()
                    refresh()
                elif action != "stop":
                    sd.check_input_settings(device=action, channels=1, samplerate=16000, dtype="int16")
                    if loaded != model_id:
                        loaded = model = None
                        model = speech.load(model_id)
                        loaded = model_id
                    state["model"] = model_id
                    if translator is None:
                        translator = Translator()
                    corrector = correction.Correction(mode)
                    state["mode"] = mode
                    try:
                        listen(action, model, translator, done, corrector, scripture)
                    finally:
                        scripture.cancel_review()
                        corrector.close()
            except queue.Empty:
                state["error"] = "Keine Audiodaten. Bitte Eingang prüfen."
            except Exception as error:
                print(error)
                state["error"] = f"Start fehlgeschlagen. {error}"
            finally:
                state["active"] = None
                done.set()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass

