"""Local speech models. Only download() may contact the model host."""
from pathlib import Path
import numpy as np
from huggingface_hub import try_to_load_from_cache, snapshot_download

VOSK = Path(__file__).resolve().parent / "models" / "vosk-model-small-de-0.15"
SIZES = {"tiny": "80 MB", "base": "150 MB", "small": "490 MB", "medium": "1,5 GB"}
FILES = ["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"]


def local(name):
    if name == "vosk":
        return VOSK if (VOSK / "am/final.mdl").is_file() else None
    if name not in SIZES:
        return None
    path = try_to_load_from_cache(f"Systran/faster-whisper-{name}", "model.bin")
    if isinstance(path, str) and all((Path(path).parent / f).is_file() for f in FILES):
        return Path(path).parent
    return None


def catalog():
    options = [{"id": name, "label": "Whisper " + name.title(), "size": size,
                "installed": bool(local(name))} for name, size in SIZES.items()]
    if local("vosk"):
        options.insert(0, {"id": "vosk", "label": "Vosk Small · Deutsch", "installed": True})
    return options


def download(name):
    if name not in SIZES:
        raise ValueError("Unbekanntes Modell")
    if not local(name):
        snapshot_download(f"Systran/faster-whisper-{name}", allow_patterns=FILES)
    if not local(name):
        raise RuntimeError("Modelldateien unvollständig")


def load(name):
    path = local(name)
    if not path:
        raise ValueError("Modell fehlt. Bitte zuerst herunterladen.")
    if name == "vosk":
        import vosk
        return vosk.Model(str(path))
    from faster_whisper import WhisperModel
    return WhisperModel(str(path), device="cpu", compute_type="int8",
                        cpu_threads=4, local_files_only=True)


def phrases(blocks, cfg):
    """Check the last 960 ms every 200 ms, keeping 400 ms before speech."""
    from faster_whisper.vad import get_vad_model
    vad = get_vad_model()
    history = bytes(30720)
    phrase = []
    quiet = 0
    pair = []
    limit = round(cfg["clip_seconds"]*5)
    overlap = round(cfg["overlap_seconds"]*5)
    pause = round(cfg["silence_seconds"]*5)
    carried = False
    for block in blocks:
        pair.append(block)
        if len(pair) < 2:
            continue
        chunk = b"".join(pair)
        pair.clear()
        history = (history + chunk)[-30720:]
        samples = np.frombuffer(history, np.int16).astype(np.float32) / 32768
        speech = vad(samples).ravel()[-7:].max() > .4
        if not phrase:
            if not speech:
                continue
            phrase.extend([history[i:i+6400] for i in (11520,17920,24320)])
        else:
            phrase.append(chunk)
        quiet = 0 if speech else quiet + 1
        if quiet >= pause or len(phrase) >= limit:
            yield np.frombuffer(b"".join(phrase), np.int16).astype(np.float32) / 32768, carried
            carried = bool(overlap and quiet < pause)
            phrase = phrase[-overlap:] if carried else []
            if not carried:
                history = bytes(30720)
    if len(phrase) > (overlap if carried else 0):
        yield np.frombuffer(b"".join(phrase), np.int16).astype(np.float32) / 32768, carried


def recognize(model, blocks, cfg=None):
    from tuning import settings
    from rag import norm
    previous = []
    for audio, carried in phrases(blocks, cfg or settings()):
        segments, _ = model.transcribe(audio, language="de", beam_size=3,
                                       temperature=0, condition_on_previous_text=False)
        tokens = " ".join(s.text.strip() for s in segments).split()
        if carried:
            for n in range(min(len(previous),len(tokens),10),0,-1):
                if norm(" ".join(previous[-n:])) == norm(" ".join(tokens[:n])):
                    tokens = tokens[n:]
                    break
        if tokens:
            previous = tokens
            yield " ".join(tokens)
