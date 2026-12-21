import wave
import time
import sys
from live import MODELS, Translator, vosk, recognize

vosk.SetLogLevel(-1)
rec = vosk.KaldiRecognizer(vosk.Model(str(MODELS / "vosk-model-small-de-0.15")), 16000)
translator = Translator()
with wave.open(sys.argv[1]) as wav:
    assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (16000, 1, 2)
    duration = wav.getnframes() / 16000
    blocks = list(iter(lambda: wav.readframes(1600), b"")) + [bytes(3200)] * 15
start = time.perf_counter()
for text in recognize(rec, blocks):
    print(text, "->", translator.translate(text))
print(f"{duration:.2f}s Audio in {time.perf_counter()-start:.2f}s ohne Modellstart")
