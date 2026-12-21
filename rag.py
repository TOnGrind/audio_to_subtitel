import json
import re
import sqlite3
import unicodedata
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent
DB = ROOT / "models" / "rag.db"
SOURCES = ["glossary.json", "Schlachterbibel2000.pdf", "ENGASV.pdf"]


def norm(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def signature():
    return json.dumps([(p.name, p.stat().st_size, p.stat().st_mtime_ns)
                       for p in map(ROOT.joinpath, SOURCES) if p.exists()])


def passages(path, level):
    import pymupdf
    with pymupdf.open(path) as doc:
        books = [r for r in doc.get_toc() if r[0] == level][-66:]
        assert len(books) == 66
        for book, (_, title, start) in enumerate(books, 1):
            end = books[book][2] if book < 66 else len(doc)+1
            for page in range(start, end):
                text = unicodedata.normalize("NFKC", doc[page-1].get_text())
                text = re.sub(r"-\s*\n(?=[a-zäöü])", "", text)
                tokens = re.findall(r"[^\W\d_]+", text)
                for i in range(0, len(tokens), 60):
                    if len(tokens[i:]) >= 10:
                        yield book, title, page, " ".join(tokens[i:i+85])


def build():
    DB.parent.mkdir(exist_ok=True)
    tmp = DB.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript("""
    CREATE TABLE meta(signature, rules);
    CREATE TABLE terms(id INTEGER PRIMARY KEY, term, data, ref);
    CREATE TABLE aliases(key TEXT, id INTEGER);
    CREATE VIRTUAL TABLE pages USING fts5(book UNINDEXED,title UNINDEXED,page UNINDEXED,body,lang UNINDEXED);
    CREATE TABLE vectors(name PRIMARY KEY, data);
    """)
    glossary = json.loads((ROOT / SOURCES[0]).read_text(encoding="utf-8-sig"))
    db.execute("INSERT INTO meta VALUES (?,?)", (signature(), json.dumps(glossary["rules"])))
    for i, e in enumerate(glossary["entries"],1):
        ref = bool(re.search(r" \d+(,\d+(–\d+)?)?$", e["term"]))
        db.execute("INSERT INTO terms VALUES (?,?,?,?)", (i,e["term"],json.dumps(e),ref))
        db.executemany("INSERT INTO aliases VALUES (?,?)",
                       [(k,i) for k in {norm(w) for w in [e["term"],*e["aliases"]]} if k])
    db.execute("CREATE INDEX lookup ON aliases(key)")
    for file, lang, level in zip(SOURCES[1:], ["de","en"], [2,1]):
        if not (ROOT/file).exists():
            continue
        print("Index", file, flush=True)
        db.executemany("INSERT INTO pages VALUES (?,?,?,?,?)",
                       ((*row,lang) for row in passages(ROOT/file, level)))
    texts = [norm(r[0]) for r in db.execute("SELECT body FROM pages WHERE lang='de' ORDER BY rowid")]
    if texts:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.decomposition import TruncatedSVD
        from sklearn.preprocessing import normalize
        from threadpoolctl import threadpool_limits
        with threadpool_limits(limits=2):
            tf = TfidfVectorizer(min_df=3,max_df=.12,max_features=18000,dtype=np.float32)
            mat = tf.fit_transform(texts)
            svd = TruncatedSVD(n_components=96,random_state=42)
            docs = normalize(svd.fit_transform(mat))
            keys = tf.get_feature_names_out().tolist()
            for name,data in [('keys',json.dumps(keys)),('docs',docs.tobytes()),
                              ('terms',(svd.components_.T * tf.idf_[:,None]).tobytes())]:
                db.execute("INSERT INTO vectors VALUES (?,?)",(name,data))
    print(db.execute("SELECT lang,count(*) FROM pages GROUP BY lang").fetchall())
    db.commit()
    db.close()
    tmp.replace(DB)


if __name__ == "__main__":
    build()

class Search:
    def __init__(self):
        if not DB.exists() or self.stale():
            build()
        self.db = sqlite3.connect(DB)
        self.rules = json.loads(self.db.execute("SELECT rules FROM meta").fetchone()[0])
        self.terms = {i:term.casefold() for i,term in self.db.execute(
            "SELECT id,term FROM terms WHERE ref=0") if len(term)>=6 and " " not in term}
        vec = dict(self.db.execute("SELECT name,data FROM vectors"))
        self.keys = {w:i for i,w in enumerate(json.loads(vec.get("keys","[]")))}
        if self.keys:
            self.docs = np.frombuffer(vec["docs"],np.float32).reshape(-1,96)
            self.weights = np.frombuffer(vec["terms"],np.float32).reshape(-1,96)

    @staticmethod
    def stale():
        db = sqlite3.connect(DB)
        try:
            return db.execute("SELECT signature FROM meta").fetchone()[0] != signature()
        finally:
            db.close()

    def candidates(self, text, k):
        from rapidfuzz import process, fuzz
        tokens = norm(text).split()[:80]
        spans = {" ".join(tokens[i:i+n]) for i in range(len(tokens))
                 for n in range(1,min(14,len(tokens)-i)+1)}
        matches = {}
        if spans:
            query = "SELECT key,id FROM aliases WHERE key IN (" + ",".join("?"*len(spans)) + ")"
            for key, i in self.db.execute(query,tuple(spans)):
                if len(key)>len(matches.get(i,"")):
                    matches[i]=key
        exact = set(matches.values())
        for word in set(tokens) - exact:
            if len(word)>=6:
                for _,score,i in process.extract(word,self.terms,scorer=fuzz.ratio,score_cutoff=89,limit=2):
                    if word not in self.terms[i] and self.terms[i] not in word:
                        matches.setdefault(i,word)
        ranked = []
        for i,key in matches.items():
            raw,ref = self.db.execute("SELECT data,ref FROM terms WHERE id=?",(i,)).fetchone()
            entry = json.loads(raw)

            if not ref and key == norm(entry["term"]) and not entry.get("replace_en"):
                continue
            clues = set(norm(entry["context"]).split()) & set(tokens)
            ranked.append((key.count(" "),len(clues),len(key),i,entry,ref,key))
        return sorted(ranked,reverse=True)[:k]

    def context(self, text, previous, k):
        if not self.keys:
            return []
        words = [w for w in norm(text).split() if w in self.keys and len(w)>=4]
        if not words:
            return []
        idx = [self.keys[w] for w in words]
        vector = self.weights[idx].sum(axis=0)
        past = [self.keys[w] for w in norm(previous).split() if w in self.keys]
        if past:
            vector += .12*self.weights[past[-24:]].sum(axis=0)
        vector /= max(np.linalg.norm(vector),1e-8)
        scores = np.einsum("ij,j->i",self.docs,vector)
        query = " OR ".join('"'+w+'"' for w in dict.fromkeys(words[:12]))
        hits = self.db.execute("SELECT rowid,rank FROM pages WHERE pages MATCH ? AND lang='de' ORDER BY rank LIMIT 24",(query,)).fetchall()
        for row,rank in hits:
            scores[row-1] += .8*rank/min(-.01,hits[0][1])
        results=[]
        for i in np.argsort(-scores)[:k]:
            if scores[i]<.35:
                break
            results.append(self.db.execute("SELECT book,title,page,body FROM pages WHERE rowid=?",(int(i)+1,)).fetchone())
        return results

    def english(self, book, text):
        words = list(dict.fromkeys(w for w in norm(text).split() if len(w)>=5))[:8]
        if not words:
            return None
        query = " OR ".join('"'+w+'"' for w in words)
        return self.db.execute("SELECT title,page,body FROM pages WHERE pages MATCH ? AND lang='en' AND book=? ORDER BY rank LIMIT 1",(query,book)).fetchone()
