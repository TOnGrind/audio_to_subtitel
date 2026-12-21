"""Match standalone utterances before word-level replacement and translation."""
import json
import re
from pathlib import Path

from rapidfuzz import fuzz, process
from rapidfuzz.distance import Levenshtein

from rag import norm


class Phrases:
    def __init__(self, db):
        self.db = db
        self.entries = {}
        self.chapters = {}
        for term, data, ref in db.execute(
            "SELECT term,data,ref FROM terms WHERE ref=0 OR term NOT LIKE '%,%'"
        ):
            if ref:
                entry = json.loads(data)
                self.chapters[norm(entry["en"])] = entry
            elif len(term.split()) >= 3:
                self.entries[norm(term)] = json.loads(data)
        self.aliases = {}
        for key, entry in self.entries.items():
            for alias in entry["aliases"]:
                if len(alias.split()) >= 3:
                    self.aliases[norm(alias)] = key
        path = Path(__file__).with_name("local_aliases.json")
        if path.exists():
            for term, aliases in json.loads(path.read_text(encoding="utf-8-sig")).items():
                if norm(term) in self.entries:
                    self.aliases.update({norm(alias): norm(term) for alias in aliases})

    def phrase(self, text, threshold):
        key = norm(text)
        if key in self.entries or key in self.aliases:
            target = key if key in self.entries else self.aliases[key]
        else:
            if len(key.split()) < 3 or len(key) < 14:
                return None
            matches = process.extract(key, self.entries.keys(), scorer=fuzz.ratio,
                                      score_cutoff=threshold-3, limit=2)
            if not matches or matches[0][1] < threshold:
                return None
            if len(matches)>1 and matches[0][1]-matches[1][1] < 3:
                return None
            target = matches[0][0]
            before, after = key.split(), target.split()
            if len(before) != len(after):
                return None
            changes = [(a,b) for a,b in zip(before, after) if a != b]
            # Do not replace pronouns, short words, negations or numbers.
            if len(changes) != 1:
                return None
            a,b = changes[0]
            if (min(len(a),len(b)) < 5 or not a.isalpha() or not b.isalpha()
                    or a.startswith(('nicht','kein')) or b.startswith(('nicht','kein'))
                    or Levenshtein.distance(a,b) > 1):
                return None
        entry = self.entries[target]
        return entry["term"], entry["en"]

    def reference(self, text):
        match = re.fullmatch(r"(.+?\d+)\s*[:,]\s*(\d+)(?:\s*(?:bis|[-–])\s*(\d+))?[.!?]?",text,re.I)
        if not match:
            return None
        chapter, first, last = match.groups()
        entry = self.chapters.get(norm(chapter))
        if not entry:
            return None
        # Preserve even unverified numbers verbatim. Never infer another book or verse.
        for number in dict.fromkeys((first,last)):
            if number is None:
                continue
            verse = entry["term"] + "," + number
            exists = self.db.execute(
                "SELECT 1 FROM aliases JOIN terms ON aliases.id=terms.id WHERE key=? AND term=?",
                (norm(verse),verse)).fetchone()
            if not exists:
                print(f"Bibelstelle bitte prüfen. {verse} fehlt im Versindex.")
        end = "–"+last if last else ""
        return entry["term"]+","+first+end, entry["en"]+":"+first+end
