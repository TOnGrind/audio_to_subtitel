import time
from correction import Correction, MODES
from live import Translator

if __name__ == "__main__":
    translator = Translator()
    for mode in MODES:
        filter_ = Correction(mode)
        for sentence in [
            "Der Apostel Paul los schreibt einen Brief.",
            "Jesus betet im Garten Gasse Mane.",
            "Unsere Gemeinde feiert heute Gottesdienst.",
            "Die Gemeinde betet.",
            "Die Gemeinde repariert die Straße.",
            "Wir gehen durch die Gasse Mane.",
        ]:
            start = time.perf_counter()
            corrected, english = filter_.apply(sentence, translator)
            print(mode, round(time.perf_counter()-start, 3), corrected, "->", english)
        filter_.close()
