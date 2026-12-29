"""고친 인용 검사(app/answer/check.py)를 저장된 AI 출력에 돌려 답이 얼마나 살아나는지 잰다(결정기록 054). AI를 부르지 않는다.

조각의 글, 인용, 답은 measure/out(git 밖)에만 쓴다. 화면에는 수와 번호만 낸다.
CLI: python -m measure.quote_check [--sheet]   (--sheet: 기준 ①과 ②를 넘었을 때만 판정지를 만든다. 이미 있으면 멈춘다)
"""
import argparse
import csv
import json
import random
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

from app.answer import check
from app.answer.check import _squash, parse_and_verify, quote_to_show
from app.retrieval.search import Chunk
from measure.stage2 import BLIND_HEADER, blind_sheet
from measure.v16_not_found import BAD_QUOTE, NOT_IN_CHUNK, PASS, UNRETRIEVED, classify

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "measure" / "out"
RESULTS = ROOT / "evaluation" / "results"
BASE = "eed37d0"  # 검사를 고치기 전의 main
SEED = 20261229
DRAWS = 5  # 인용 하나에서 종류마다 만드는 지어낸 인용의 최대 수
KINDS = ("숫자를 바꿈", "어절을 뺌", "어절을 바꿈", "차례를 바꿈", "다른 조각의 문장을 붙임", "두 문장의 절반을 이음")


def old_check():
    """고치기 전의 parse_and_verify. 새 코드에서 끌어내지 않고 git에서 그대로 꺼낸다."""
    source = subprocess.run(["git", "show", f"{BASE}:app/answer/check.py"], cwd=ROOT, capture_output=True, check=True).stdout
    module = sys.modules.setdefault("old_answer_check", ModuleType("old_answer_check"))  # dataclass가 모듈을 찾는다
    exec(source.decode("utf-8"), module.__dict__)
    return module.parse_and_verify


def _parts(text: str) -> list[str]:
    return [_squash(p) for p in re.split(r"(?<=[.!?])\s+|\n", text) if p.strip()]


def _in_order(parts: list[str], text: str) -> bool:
    at = 0
    for p in parts:
        at = text.find(p, at)
        if at < 0:
            return False
        at += len(p)
    return True


# ── 걸린 까닭 ──

def _quote_reason(quote: str, chunk: Chunk, chunks: list[Chunk]) -> str:
    text, parts = _squash(chunk.content), _parts(quote)
    if not all(p in text for p in parts):
        others = [_squash(c.content) for c in chunks]
        if all(any(p in t for t in others) for p in parts):
            return "다른 조각"
        wanted, words = _squash(quote).split(), iter(text.split())
        if not set(wanted) <= set(text.split()):
            return "낱말이 다름"
        return "자리가 아님" if all(w in words for w in wanted) else "낱말의 차례가 다름"
    if not _in_order(parts, text):
        return "차례가 다름"
    with patch.object(check, "MIN_JOINED", 1):
        if quote_to_show(quote, chunk.content):
            return "짧음"
    with patch.object(check, "MAX_QUOTE", 10**6):
        if quote_to_show(quote, chunk.content):
            return "표시를 넣으면 150자 초과"
    return "자리가 아님"


def reason(raw: str, chunks: list[Chunk]) -> str:
    """새 검사에서 처음 걸린 인용의 까닭."""
    judged = classify(raw, chunks)
    if judged["reason"] == PASS:
        return PASS
    if judged["reason"] == UNRETRIEVED:
        return "검색 안 된 조각 번호"
    if judged["reason"] not in (BAD_QUOTE, NOT_IN_CHUNK):
        return "그 밖"
    cited = json.loads(re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw))["citations"]
    quote, cid = next((c["quote"], c["chunk_id"]) for c, j in zip(cited, judged["citations"]) if not j["alone_ok"])
    if judged["reason"] == BAD_QUOTE:
        return "150자 초과" if isinstance(quote, str) and quote.strip() else "그 밖"
    return _quote_reason(quote, next(c for c in chunks if c.id == cid), chunks)


# ── 지어낸 인용(기준 ①) ──

def _fake(kind: str, sentences: list[str], content: str, foreign: list[str], rng) -> str | None:
    s, i = sentences[:], rng.randrange(len(sentences))
    words = s[i].split()
    if kind == "숫자를 바꿈":
        quote = " ".join(s)
        numbers = list(re.finditer(r"\d+", quote))
        if not numbers:
            return None
        m = rng.choice(numbers)
        new = "".join(rng.choice("0123456789") for _ in m.group())
        return quote[:m.start()] + new + quote[m.end():] if new != m.group() else None
    if kind == "어절을 뺌":
        if len(words) < 4:
            return None
        del words[rng.randrange(1, len(words) - 1)]
    elif kind == "어절을 바꿈":
        k, new = rng.randrange(len(words)), rng.choice(content.split())
        if new == words[k]:
            return None
        words[k] = new
    elif kind == "차례를 바꿈":
        if len(s) < 2:
            return None
        a, b = rng.sample(range(len(s)), 2)
        s[a], s[b] = s[b], s[a]
        return " ".join(s)
    elif kind == "다른 조각의 문장을 붙임":
        return " ".join(s + [rng.choice(foreign)]) if foreign else None
    else:
        others = [p.split() for p in _parts(content) if p != s[i] and len(p.split()) >= 4]
        if len(words) < 4 or not others:
            return None
        tail = rng.choice(others)
        return " ".join(words[:len(words) // 2] + tail[len(tail) // 2:])
    s[i] = " ".join(words)
    return " ".join(s)


def fakes(quote: str, content: str, foreign: list[str], rng) -> list[tuple[str, str]]:
    """통과하는 인용 하나를 망가뜨린 것들. 종류마다 서로 다른 것 DRAWS개까지."""
    sentences, made = _parts(quote), []
    for kind in KINDS:
        found = dict.fromkeys(f for f in (_fake(kind, sentences, content, foreign, rng) for _ in range(DRAWS * 4)) if f and f != _squash(quote))
        made += [(kind, f) for f in list(found)[:DRAWS]]
    return made


def try_fakes(quotes: list[tuple[str, str, list[str]]], old) -> dict:
    """(인용, 조각의 글, 다른 조각의 문장들)마다 지어낸 인용을 새 검사에 넣는다. 통과 = 새로 통과한 것."""
    rng = random.Random(SEED)
    result = {k: {"만듦": 0, "뺌": 0, "통과": []} for k in KINDS}
    for quote, content, foreign in quotes:
        text, chunk = _squash(content), Chunk(1, "", "manual", "", "", None, content, 0.0)
        for kind, fake in fakes(quote, content, foreign, rng):
            parts = _parts(fake)
            repeated = kind == "차례를 바꿈" and any(text.count(p) > 1 for p in parts) and _in_order(parts, text)
            raw = json.dumps({"found": True, "answer": "답", "citations": [{"chunk_id": 1, "quote": fake}]})
            if len(fake) > check.MAX_QUOTE or repeated or old(raw, [chunk]) is not None:
                result[kind]["뺌"] += 1
                continue
            result[kind]["만듦"] += 1
            passed = parse_and_verify(raw, [chunk])
            if passed:
                result[kind]["통과"].append({"인용": quote, "지어낸 것": fake, "화면": passed.citations[0].quote})
    return result


# ── 저장된 출력에 다시 돌리기 ──

def replay(rec: dict, texts: dict[int, Chunk], old) -> dict:
    """now = 지금 화면에 나간 답, new = 새 검사로 나갈 답(못 찾음이면 None). 저장된 결과가 되살아나지 않으면 skip에 까닭."""
    row, outputs = rec["row"], rec["raw_outputs"]
    done = rec | {"skip": None, "now": None, "new": None}
    ids = [int(i) for i in row["retrieved_chunk_ids"].split("|") if i]
    if any(i not in texts for i in ids):
        return done | {"skip": "조각의 글을 찾지 못함"}
    chunks = [texts[i] for i in ids]
    before, after = [old(o, chunks) for o in outputs], [parse_and_verify(o, chunks) for o in outputs]
    last = before[-1] if before[-1] and before[-1].found else None
    same = (len(outputs) > 1) == (before[0] is None) and (last is not None) == (row["found"] == "True")
    if not same or (last and last.answer != row["answer"].replace("\r\n", "\n")):
        return done | {"skip": "저장된 결과와 다름"}
    shown = next((a for a in after if a), None)
    return done | {"chunks": chunks, "before": before, "after": after, "now": last, "new": shown if shown and shown.found else None}


def same_answer(a, b) -> bool:
    """답과 인용이 모두 같은가. 옛 검사와 새 검사의 Answer는 클래스가 달라 값으로 견준다."""
    return a.answer == b.answer and [vars(c) for c in a.citations] == [vars(c) for c in b.citations]


def changed(r: dict) -> bool:
    return r["skip"] is None and r["new"] is not None and (r["now"] is None or r["now"].answer != r["new"].answer)


def sheet(rows: list[dict], names: dict[str, str], rng) -> tuple[str, list[dict], list[dict]]:
    """판정지, 대응표, 대조용 조각. 판정지와 조각 파일에는 어느 실행인지, 지금 무엇이 나가는지 적지 않는다."""
    asked = list(dict.fromkeys((r["model"], r["question"]) for r in rows))
    rng.shuffle(asked)
    no_of = {q: f"r{i:02d}" for i, q in enumerate(asked, 1)}
    rows = sorted(rows, key=lambda r: no_of[(r["model"], r["question"])])
    rid = [no_of[(r["model"], r["question"])] for r in rows]
    answers, key = blind_sheet([{"id": i, "method": r["method"], "answer": r["new"].answer} for i, r in zip(rid, rows)], rng)
    key = [k | {"file": r["file"], "case": r["id"], "now": "두 번째 답" if r["now"] else "못 찾음",
                "now_answer": r["now"].answer if r["now"] else None, "now_verdict": r["row"]["human_verdict"]} for k, r in zip(key, rows)]
    lines, sources = [BLIND_HEADER.replace("{label}", "quote-check")], []
    for (model, question), a in zip(asked, answers):
        lines += [f"## {a['id']}", f"- 모델: {names[model]}", f"- 질문: {question}"]
        lines += [f"- **답 {x['no']}**: {x['text'].replace(chr(10), ' ')}  → 판정: " for x in a["answers"]] + [""]
        cited = {}
        for r, k in zip(rows, key):
            if k["id"] != a["id"]:
                continue
            raw = r["raw_outputs"][next(i for i, x in enumerate(r["after"]) if x)]
            for c in classify(raw, r["chunks"])["citations"]:
                chunk = next(x for x in r["chunks"] if x.id == c["chunk_id"])
                cited.setdefault((chunk.id, chunk.content), (chunk, set()))[1].add(k["no"])
        sources.append({"id": a["id"], "model": names[model], "chunks": [
            {"id": c.id, "doc_id": c.doc_id, "title": c.title, "page": c.page, "answers": sorted(nos), "content": c.content}
            for c, nos in cited.values()]})
    return "\n".join(lines), key, sources


# ── 읽기(파일과 데이터베이스는 읽기만) ──

def load_questions() -> list[tuple[str, str, str]]:
    """평가 질문의 (번호, 질문, 모델 id)."""
    asked = []
    for path in [*sorted((ROOT / "evaluation").glob("*.csv")), OUT / "emb-large" / "5c.csv"]:  # 5C 세 번 묻기는 git 밖의 파일로 물었다
        lines = [x for x in path.read_text(encoding="utf-8-sig").splitlines(keepends=True) if not x.startswith("#")]
        asked += [(r.get("id"), r["question"], r["model_id"]) for r in csv.DictReader(lines) if r.get("model_id") and r.get("question")]
    return asked


def model_for(case_id: str, question: str, asked: list[tuple[str, str, str]]) -> str:
    """번호와 질문이 모두 같은 것, 없으면 질문이 같은 것. 글이 같고 모델만 다른 질문이 있어 하나로 정해지지 않으면 멈춘다."""
    found = {m for i, q, m in asked if q == question and i == case_id} or {m for _, q, m in asked if q == question}
    if len(found) != 1:
        raise SystemExit(f"모델을 정하지 못함: {case_id}")
    return found.pop()


def load_records() -> list[dict]:
    records, asked = [], load_questions()
    for path in sorted(OUT.glob("*-raw.jsonl")):
        name = path.name.removesuffix("-raw.jsonl")
        lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
        result = RESULTS / f"{name}.csv"
        if not lines or "raw_outputs" not in lines[0] or not result.exists():
            continue
        with open(result, encoding="utf-8-sig", newline="") as f:
            rows = {(r["id"], r["method"]): r for r in csv.DictReader(f)}
        for x in lines:
            if x["raw_outputs"]:
                row = rows[(x["id"], x["method"])]
                records.append(x | {"file": name, "row": row, "question": row["question"],
                                    "model": model_for(x["id"], row["question"], asked)})
    return records


def load_texts(conn) -> tuple[dict[str, dict[int, Chunk]], dict[str, set[str]]]:
    """방법 이름 → 조각 번호 → 조각, 그리고 모델 → 문서. m0은 지금 운영에 없는 번호를 바꾸기 전 백업에서 채운다."""
    docs = {r[0]: r[1:] for r in conn.execute("SELECT id, doc_type, title, source_url FROM documents").fetchall()}

    def chunk(cid, doc_id, page, content):
        kind, title, url = docs[doc_id]
        return Chunk(cid, doc_id, kind, title, url, page, content, 0.0)

    texts = {"m0": {r[0]: chunk(*r) for r in conn.execute("SELECT id, doc_id, page, content FROM chunks").fetchall()}}
    for backup in (OUT / "photo" / "backup-chunks.jsonl", OUT / "v17-rollout-backup" / "chunks-manual.jsonl"):
        for x in backup.read_text(encoding="utf-8").splitlines():
            r = json.loads(x)
            texts["m0"].setdefault(r["id"], chunk(r["id"], r["doc_id"], r["page"], r["content"]))
    for bundle, *r in conn.execute("SELECT bundle, id, doc_id, page, content FROM bundle_chunks").fetchall():
        texts.setdefault(bundle, {})[r[0]] = chunk(*r)
    models = {}
    for doc_id, model_id in conn.execute("SELECT doc_id, model_id FROM document_models").fetchall():
        models.setdefault(model_id, set()).add(doc_id)
    return texts, models


def passing_quotes(done: list[dict], texts: dict, docs_of: dict) -> list[tuple[str, str, list[str]]]:
    """새 검사를 통과한 인용(인용과 조각의 글이 같은 것은 한 번)과, 같은 모델의 다른 조각에만 있는 문장들."""
    found = {}
    for r in done:
        pool = [c for c in texts[r["method"]].values() if c.doc_id in docs_of[r["model"]]]
        for raw, after in zip(r["raw_outputs"], r["after"]):
            if not (after and after.found):
                continue
            for c in json.loads(re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw))["citations"]:
                content = next(x.content for x in r["chunks"] if x.id == c["chunk_id"])
                if (c["quote"], content) in found:
                    continue
                room, here = check.MAX_QUOTE - len(_squash(c["quote"])) - 1, _squash(content)
                found[(c["quote"], content)] = [p for x in pool if x.content != content for p in _parts(x.content)
                                                if 10 <= len(p) <= room and p[-1] in ".!?" and p not in here]
    return [(q, content, foreign) for (q, content), foreign in found.items()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", action="store_true")
    args = ap.parse_args()
    from app.catalog.registry import load_models
    from app.core.db import get_conn
    from ingest.__main__ import load_env
    load_env()
    with get_conn() as conn:
        conn.read_only = True
        texts, docs_of = load_texts(conn)
    old, records = old_check(), load_records()
    results = [replay(r, texts.get(r["method"], {}), old) for r in records]
    print("파일", len({r["file"] for r in records}), "· 답", len(records))
    print("뺀 답", dict(Counter((r["skip"], r["file"], r["method"]) for r in results if r["skip"])))
    done = [r for r in results if not r["skip"]]
    pairs = [(b, a) for r in done for b, a in zip(r["before"], r["after"])]
    now_pass = [(b, a) for b, a in pairs if b and b.found]
    kept = sum(bool(a) and same_answer(b, a) for b, a in now_pass)
    print("기준 ②: 지금 통과", len(now_pass), "· 같은 인용으로 통과", kept, "· found false", sum(bool(b) and not b.found for b, _ in pairs))
    for name, group in (("앞 18개", [r for r in done if not r["file"].startswith("photo-ask-")]), ("photo-ask", [r for r in done if r["file"].startswith("photo-ask-")])):
        first = [r for r in group if len(r["raw_outputs"]) > 1]
        saved, second, still = [r for r in first if r["after"][0]], [r for r in first if not r["after"][0] and r["after"][1]], [r for r in first if not any(r["after"])]
        dropped = [r for r in first if r["before"][1] is None]
        print(f"{name}: 첫 답이 걸림 {len(first)} → 첫 답 통과 {len(saved)} · 두 번째 답 통과 {len(second)}(지금도 통과 {sum(bool(r['before'][1]) for r in second)}) · 둘 다 걸림 {len(still)}")
        print("  첫 답이 여전히 걸리는 까닭", dict(Counter(reason(r["raw_outputs"][0], r["chunks"]) for r in first if not r["after"][0])))
        print("  둘 다 걸리는 것의 두 번째 까닭", dict(Counter(reason(r["raw_outputs"][1], r["chunks"]) for r in still)))
        print(f"  끝내 버려짐 {len(dropped)} → 살아남 {sum(r['new'] is not None for r in dropped)}",
              [(r["file"], r["id"], r["method"], "살아남" if r["new"] else "그대로") for r in dropped])
    quotes = passing_quotes(done, texts, docs_of)
    faked = try_fakes(quotes, old)
    print("기준 ①: 통과하는 인용", len(quotes), {k: (v["만듦"], v["뺌"], len(v["통과"])) for k, v in faked.items()}, "(만듦, 뺌, 새로 통과)")
    (OUT / "quote-check-fakes.json").write_text(json.dumps(faked, ensure_ascii=False, indent=1), encoding="utf-8")
    new = [r for r in done if changed(r)]
    print("화면의 답이 달라지는 줄", len(new), dict(Counter("두 번째 답" if r["now"] else "못 찾음" for r in new)),
          "· 답은 같고 인용만 달라지는 줄", sum(r["now"] is not None and r["new"] is not None and r["now"].answer == r["new"].answer
                                       and not same_answer(r["now"], r["new"]) for r in done))
    if not args.sheet:
        return
    if kept != len(now_pass) or any(v["통과"] for v in faked.values()):
        raise SystemExit("기준 ①이나 ②를 못 넘어 판정지를 만들지 않음")
    paths = [OUT / f"quote-check-{n}" for n in ("blind-sheet.md", "blind-key.json", "sources.json")]
    if any(p.exists() for p in paths):
        raise SystemExit("판정지가 이미 있음")
    text, key, sources = sheet(new, {m["id"]: f"{m['name']} ({m['id']})" for m in load_models()}, random.SystemRandom())
    for path, body in zip(paths, (text, json.dumps(key, ensure_ascii=False, indent=1), json.dumps(sources, ensure_ascii=False, indent=1))):
        path.write_text(body, encoding="utf-8", newline="\n")
    print("문항", len(sources), "· 답", len({k["no"] for k in key}), "· 대응", len(key), "· 지금 판정이 없는 두 번째 답",
          sum(k["now"] == "두 번째 답" and not k["now_verdict"] for k in key))


if __name__ == "__main__":
    main()
