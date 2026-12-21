"""Extract the typeset Schlachter 2000 edition supplied with this project."""
import json
from pathlib import Path
import re
import unicodedata
from collections import defaultdict
from asv import ROOT

PDF = ROOT / "Schlachterbibel2000.pdf"
CACHE = ROOT / "models" / "schlachter.json"


def clean(parts):
    text = " ".join(parts)
    text = re.sub(r"- (?=[a-zäöü])", "", text)
    text = re.sub(r"([ﬂﬁ]) (?=[a-zäöü])", r"\1", text)
    text = re.sub(r"\bH ERR", "HERR", text)
    return unicodedata.normalize("NFKC",re.sub(r" +([,.;:!?])",r"\1",text)).strip()


def extract(names):
    import pymupdf
    verses = defaultdict(list)
    with pymupdf.open(PDF) as doc:
        starts = [p for level,_,p in doc.get_toc() if level==2]+[1351]
        assert len(starts)==67 and len(names)==66
        for book,start,end in zip(names,starts,starts[1:]):
            chapter = verse = 0
            # This PDF repeats 2 Corinthians and parts of the following letters.
            end = {1209:1226,1254:1260}.get(start,end)
            for page_no in range(start,end):
                page = doc[page_no-1]
                scale = page.rect.width / 358
                marks = {(round(r.x0/scale),round(r.y0/scale)) for drawing in page.get_drawings()
                         if 12 < (r:=drawing["rect"]).height/scale < 18 and r.width/scale<35}
                blocks = page.get_text("dict")["blocks"]
                if page_no in (734,741,931):
                    blocks.sort(key=lambda b:b["bbox"][0]>170)
                last_digit = False
                for block in blocks:
                    for line in block.get("lines",[]):
                        for span in line["spans"]:
                            value = span["text"].strip()
                            if not value:
                                continue
                            x,y = (n/scale for n in span["bbox"][:2])
                            size = span["size"]/scale
                            font = span["font"]
                            if y<38:
                                continue
                            prior_digit, last_digit = last_digit, False
                            if page_no==936 and value=="3,31]":
                                value = "[3,31]"
                            if page_no==178 and verse==82 and value=="3":
                                verses["Numbers 7:82"][-1] = verses["Numbers 7:82"][-1].removesuffix("  8")
                                value = "83"
                            if "Semibold" in font and re.fullmatch(r"\[\d+[,:]\d+\]",value):
                                chapter,verse = map(int,re.findall(r"\d+",value))
                                marks = {m for m in marks if not (abs(m[1]-y)<8 and abs(m[0]-x)<40)}
                                continue
                            if "Semibold" in font and value.isdigit() and 6.5<size<8.5:
                                if prior_digit:
                                    verse = verse*10+int(value)
                                    if book=="Psalms":
                                        chapter -= 1
                                    continue
                                last_digit = True
                                verse = int(value)
                                if verse==1 and (book=="Psalms" or not chapter or page_no in (728,748,936,977)):
                                    chapter += 1
                                continue
                            psalm_title = book=="Psalms" and verse in (1,2) and "Italic" in font and not value.startswith("Psalm ") and 7.7<size<8.5
                            if not psalm_title and ("Regular" not in font or not (7.7<size<8.6 or 5.3<size<5.9)):
                                continue
                            for point in list(marks):
                                if -2<x-point[0]<38 and -5<y-point[1]<10:
                                    if page_no != 958:
                                        chapter += 1
                                        verse = 1
                                    marks.remove(point)
                            if chapter and verse:
                                verses[f"{book} {chapter}:{verse}"].append(value)
                if marks:
                    print("Unresolved",page_no,marks)
    data = {k:clean(v) for k,v in verses.items()}
    # In this edition Joshua 20:2 follows the colon without a printed number.
    first, sep, second = data["Joshua 20:1"].partition(" Rede zu den Kindern")
    if sep:
        data["Joshua 20:1"] = first
        data["Joshua 20:2"] = sep.strip() + second
    return data


def load(names):
    if not PDF.exists():
        return {}
    if CACHE.exists() and CACHE.stat().st_mtime>max(PDF.stat().st_mtime, Path(__file__).stat().st_mtime):
        return json.loads(CACHE.read_text(encoding="utf-8"))
    data = extract(names)
    tmp = CACHE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data),encoding="utf-8")
    tmp.replace(CACHE)
    return data


if __name__=="__main__":
    import asv
    en=asv.load()
    names=list(dict.fromkeys(k.rsplit(" ",1)[0] for k in en))
    data=load(names)
    print(len(data),len(set(k.split(":")[0] for k in data)))
    for k in ["Genesis 1:1","Psalms 23:1","John 3:16","Numbers 6:24","1 Corinthians 13:13"]:
        print(k,ascii(data.get(k)))
