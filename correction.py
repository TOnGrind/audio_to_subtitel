import json
import quality
import re
from pathlib import Path
from rag import Search, norm
from phrases import Phrases
from tuning import settings
from collections import deque
from huggingface_hub import hf_hub_download, try_to_load_from_cache

MODES = ("eco", "balanced", "quality")
REPO = "Qwen/Qwen2.5-1.5B-Instruct-GGUF"
FILE = "qwen2.5-1.5b-instruct-q4_k_m.gguf"


def available():
    path = try_to_load_from_cache(REPO, FILE)
    return path if isinstance(path, str) and quality.SERVER.is_file() else None


def download():
    quality.install()
    hf_hub_download(REPO, FILE)


def words(text):
    return set(re.findall(r"\w{4,}", text.casefold())) - {"einen", "eine", "seinen", "oder", "über", "sich"}


def pattern(term):
    return re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.I)


class Correction:
    def __init__(self, mode, cfg=None):
        self.mode = mode
        self.cfg = cfg or settings()
        self.search = Search()
        self.phrases = Phrases(self.search.db)
        self.history = deque(maxlen=self.cfg["history_sentences"])
        self.previous = ""
        self.evidence = ""
        self.llm = quality.LocalModel(available()) if mode == "quality" else None

    def close(self):
        self.search.db.close()
        if self.llm:
            self.llm.close()

    def approve(self, text, entry, match):
        # The model can only select a reviewed glossary substitution or abstain.
        prompt = (f"German ASR error correction. Choose the most plausible interpretation of "
                  f"'{match}' in the current sentence. Use the context of the sentence, "
                  "not spelling. Answer only A or B.\n"
                  f"A: biblical or church term {entry['term']} ({entry['en']}). "
                  f"Related words: {entry['context']}.\nB: ordinary secular meaning or unrelated.\n"
                  f"Related passages: {self.evidence[:420]}\nPrevious sentence: {self.previous[-160:]}\nCurrent sentence: {text[:500]}")
        return self.llm.choose(prompt)

    def apply(self, text, translator):
        for wrong, right in self.search.rules.items():
            text = pattern(wrong).sub(lambda _: right, text)
        self.previous = " ".join(self.history)
        self.hits = []
        self.evidence = ""
        pair = self.phrases.reference(text.strip())
        if not pair and self.mode != "eco":
            pair = self.phrases.phrase(text, self.cfg.get("phrase_score",94))
        if pair:
            german, english = pair
            if text[:1].isupper():
                german = german[:1].upper() + german[1:]
            english = english[:1].upper() + english[1:]
            punctuation = re.search(r"[.!?]+$",text.strip())
            if punctuation:
                german = german.rstrip(".!?") + punctuation[0]
                english = english.rstrip(".!?") + punctuation[0]
            self.history.append(german)
            return german, english
        k = self.cfg["top_k"]
        entries = self.search.candidates(text, k)
        if self.mode != "eco":
            self.hits = self.search.context(text, self.previous, k)
            self.evidence = " ".join(h[3] for h in self.hits)
        tokens = words(text)
        english_rules = []
        replacements = []
        direct = None
        for _, _, _, _, entry, ref, key in entries:
            if not ref and self.mode == "eco":
                continue
            term = entry["term"]
            match = re.search(r"(?<!\w)" + r"[\s.,:–-]+".join(map(re.escape,key.split())) + r"(?!\w)",text,re.I)
            if not match or any(match.start()<b and match.end()>a for a,b,_ in replacements):
                continue
            if ref:
                if re.match(r"[,.:]\d",text[match.end():]):
                    continue
            else:
                clues = words(entry["context"]) & (tokens - words(key))
                alias = key in {norm(w) for w in entry["aliases"]}
                supported = any(pattern(term).search(h[3]) for h in self.hits)
                if not clues and not (alias and len(key.split()) >= 4):
                    continue
                if not alias and key != norm(term) and not supported:
                    continue
                if supported:
                    clues.add("passage")
                if self.mode == "quality" and (len(clues)==1 or entry.get("replace_en")):
                    if self.hits:
                        en = self.search.english(self.hits[0][0],entry["en"])
                        if en:
                            self.evidence = self.hits[0][3][:210] + " / " + en[2][:195]
                    if not self.approve(text,entry,match.group()):
                        continue
            if ref and norm(text) == key:
                direct = entry["en"]
            replacement = term
            if match.start()==0 and text[0].isupper():
                replacement = term[:1].upper()+term[1:]
            replacements.append((match.start(),match.end(),replacement))
            for source in entry.get("replace_en", []):
                english_rules.append((source, entry["en"]))
        for start,end,value in sorted(replacements,reverse=True):
            text = text[:start]+value+text[end:]
        self.history.append(text)
        english = direct or translator.translate(text)
        for source,target in english_rules:
            english = pattern(source).sub(lambda m: target.capitalize() if m[0][0].isupper() else target,english)
        return text, english
