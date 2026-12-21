"""Local retrieval of canonical book names and German verse passages."""
import re
import json
import sqlite3

import numpy as np
from rapidfuzz import fuzz
from rag import norm
from tuning import settings


def sound(text):
    """Approximate German consonants, ignoring vowels and word boundaries."""
    s = text.casefold().replace("ph","f").replace("sch","s").replace("ch","k")
    s = s.translate(str.maketrans("dtbpvwgczx","ttppffkkss"))
    return re.sub(r"(.)\1+",r"\1",re.sub("[^bcdfgklmnprstj]","",s))


def rank_books(word, names, previous):
    spoken = sound(word)
    scores = {}
    for stem,book in names:
        written = fuzz.ratio(word,stem)
        phonetic = fuzz.ratio(spoken,sound(stem))
        if not spoken or sound(stem)[:1]!=spoken[:1]:
            continue
        score = .52*written + .48*phonetic
        if previous == book:
            score += 4
        scores[book] = max(score,scores.get(book,0))
    return sorted(((s,b) for b,s in scores.items()),reverse=True)


def normalized(text):
    return norm(text)


class VerseIndex:
    def __init__(self, source, verses):
        self.cfg = settings()
        self.refs = list(verses)
        self.texts = [normalized(v) for v in verses.values()]
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE VIRTUAL TABLE lines USING fts5(body)")
        self.db.executemany("INSERT INTO lines VALUES (?)",((t,) for t in self.texts))
        self.db.commit()
        # Project individual verses into the same local LSA space as rag.py.
        data = dict(source.execute("SELECT name,data FROM vectors WHERE name IN ('keys','terms')"))
        self.keys = {w:i for i,w in enumerate(json.loads(data.get("keys","[]")))}
        if self.keys:
            self.weights = np.frombuffer(data["terms"],np.float32).reshape(-1,96)
            self.matrix = np.stack([self.vector(t) for t in self.texts])

    def vector(self,text):
        idx = [self.keys[w] for w in text.split() if w in self.keys]
        vec = self.weights[idx].sum(axis=0)
        return vec / max(1e-8,np.linalg.norm(vec))

    def search(self, text, chapter):
        query = normalized(text)
        words = query.split()
        if re.search(r"\b(?:nicht|kein(?:e|en|er|es)?) (?:der|die|das|ein|im|denn)\b",query):
            # Reject negated paraphrases unless the same wording occurs in the source.
            negated = True
        else:
            negated = False
        if len(words)<6 or len(query)<28:
            return []
        terms = set(w for w in words if len(w)>=4)
        if len(terms)<2:
            return []
        expression = " OR ".join('"'+w+'"' for w in sorted(terms)[:32])
        hits = self.db.execute("SELECT rowid,rank FROM lines WHERE lines MATCH ? ORDER BY rank LIMIT 48",
                               (expression,)).fetchall()
        scores = np.zeros(len(self.refs),np.float32)
        if self.keys:
            scores += .25*np.einsum("ij,j->i",self.matrix,self.vector(query))
        for row,rank in hits:
            scores[row-1] += .75 * rank / min(-1e-8,hits[0][1])
        ranked = []
        for i in np.argpartition(-scores,48)[:48]:
            verse = self.texts[i]
            if negated and query not in verse:
                continue
            common = terms.intersection(verse.split())
            if len(common)<2 or min(len(verse),len(query))<28:
                continue
            similarity = fuzz.partial_ratio(query,verse)
            if similarity<68:
                continue
            coverage = len(common)/max(1,min(len(terms),len({w for w in verse.split() if len(w)>=4})))
            bonus = 3 if chapter == self.refs[i].split(":")[0] else 0
            value = .78*similarity+12*coverage+10*float(scores[i])+bonus
            ranked.append((round(value,2),self.refs[i],similarity))
        return sorted(ranked,reverse=True)[:max(2,self.cfg["top_k"])]
