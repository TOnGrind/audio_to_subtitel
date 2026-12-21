import json
from pathlib import Path


def settings(**overrides):
    cfg = json.loads(Path(__file__).with_name("tuning.json").read_text(encoding="utf-8-sig"))
    cfg.update(overrides)
    for key, low, high in [('clip_seconds',2,20),('overlap_seconds',0,2),('silence_seconds',.2,2)]:
        value = cfg[key]
        if not low <= value <= high or abs(value*5-round(value*5)) > .0001:
            raise ValueError(f"{key}: {low} bis {high} in 0,2-s-Schritten")
    if cfg["overlap_seconds"] > cfg["clip_seconds"]/2:
        raise ValueError("Überlappung höchstens halbe Abschnittslänge")
    for key,low,high in [('quote_score',80,100),('quote_margin',1,30),('review_score',65,95),('phrase_score',85,100),('top_k',1,12),('history_sentences',0,5)]:
        if type(cfg[key]) is not int or not low <= cfg[key] <= high:
            raise ValueError(f"{key}: {low} bis {high}")
    return cfg
