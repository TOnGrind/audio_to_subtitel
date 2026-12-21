import json
import re
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).resolve().parent
PDF = ROOT / "ENGASV.pdf"
CACHE = ROOT / "models" / "asv.json"


def extract():
    import pymupdf
    verses = defaultdict(list)
    with pymupdf.open(PDF) as doc:
        books = [(name, page) for level,name,page in doc.get_toc() if level==1][-66:]
        for ix,(book,start) in enumerate(books):
            end = books[ix+1][1] if ix+1<len(books) else len(doc)+1
            ch = v = 1
            for n in range(start,end):
                spans = [(s["text"].strip(),round(s["size"]),*s["bbox"][:2])
                         for b in doc[n-1].get_text("dict")["blocks"]
                         for line in b.get("lines",[]) for s in line["spans"] if s["text"].strip()]
                marks = {(round(x),round(y)):int(t) for t,z,x,y in spans if z==15 and t.isdigit()}
                for t,z,x,y in spans:
                    if z==7 and t.isdigit():
                        v = int(t)
                    if z!=11 or t in ("COMMONL","OMMONLY CALLED","Y CALLED"):
                        continue
                    for point,num in list(marks.items()):
                        dx,dy = x-point[0], y-point[1]
                        if 0 < dx < 40 and -8 < dy < 1:
                            ch,v = num,1
                            del marks[point]
                    verses[f"{book} {ch}:{v}"].append(t)
                if marks:
                    raise ValueError(f"Kapitel nicht erkannt: {book}, Seite {n}")
    return {key: re.sub(r"- (?=[a-z])","", " ".join(parts)) for key,parts in verses.items()}


def load():
    if not CACHE.exists() or CACHE.stat().st_mtime < max(PDF.stat().st_mtime, Path(__file__).stat().st_mtime):
        verses = extract()
        CACHE.parent.mkdir(exist_ok=True)
        tmp = CACHE.with_suffix(".tmp")
        tmp.write_text(json.dumps(verses),encoding="utf-8")
        tmp.replace(CACHE)
        return verses
    return json.loads(CACHE.read_text(encoding="utf-8"))


if __name__=="__main__":
    data=load()
    print(len(data),data.get("John 3:16"),data.get("Psalms 23:1"))

