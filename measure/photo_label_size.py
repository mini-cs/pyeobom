"""라벨 사진을 크게 보내기(긴 변 1024 · 2576)와 요청문(v1 · v2)을 연습으로 한 번 견준다. 확인용이 아니다.

사진은 15장이다: 앞의 사용자 사진 10장(1 ~ 10번)과 가까이에서 다시 찍은 5장(11 ~ 15번). 옛 연습용 라벨 그림 10장은 v2로만 한 번 더 읽는다.
앞의 10장을 1024로 읽은 결과와 옛 그림을 v1로 읽은 결과는 앞의 측정에서 가져온다. 규칙은 docs/평가/photo.md에 먼저 적었다.
사진과 읽은 글은 measure/out/photo_read/(git 밖)에만 두고 화면에는 숫자와 사진 번호만 낸다.
CLI: python -m measure.photo_label_size prepare | read --estimate-usd <장부에 적은 예상> | score
read가 낸 SHA-256을 photo.md에 적고 커밋해야 score가 돈다.
"""
import argparse
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path

from app.catalog.registry import load_models
from app.photo.jpeg import jpeg_size
from app.photo.match import match_model
from app.photo.read import PROMPT_DIR
from ingest.__main__ import load_env
from ingest.page_reader import CAP_USD
from measure import photo_api
from measure import photo_confirm as pc
from measure.budget import check_budget
from measure.page_api import PageApiError
from measure.photo_compare import OUT, RESULTS, SMALL_TOOL, _client, _head, final_rows, judge, load_items, photo_path, picked

ITEMS = pc.ROOT / "measure" / "photo_label_size_items.json"
NEW = {11: ("AF80F18D24CN-3.jpg", "b39dc4d32c18d3fd35817632e8312bc650420622088fff2afe1f13375ea0c447"),
       12: ("AR60F06D1A1Q-3.jpg", "82bb2fde47bdd5bbd2707c1a0a8df913bc871f5a12c24412247aa1537fd2789c"),
       13: ("F873SS11E-1.jpg", "8267cc717322afe51a92a554c52910a7733eff7d3a79e596b8cbaa3d5ecf0167"),
       14: ("RQ48A94Y1AP-1.jpg", "415ae0313cd2fc8f71e1657beb80f50194a232e3b5590ad86f8e56f0d06bf5e0"),
       15: ("AW05B5171GWA-3.jpg", "cbb60e54f9bd737674466dcf620880cc8a6c782e1cbbfa62fbd35ae47ed77455")}
PROMPTS = {"v1": ("photo_label_v1.txt", "8177816297a37a7e4361cdb549458e3a5e457871efc9a75b396116d15f1f49fb"),
           "v2": ("photo_label_v2.txt", "ad679d1a962a1da910a98e909f3a525ab01ee7fc20410d649d277c84ef069c7a")}  # SHA-256(LF)
SMALL, BIG, OLD = 1024, 2576, 1600  # 긴 변. OLD는 옛 연습용 그림(1600×1200)
MAX_BYTES = 2 * 1024 * 1024
LEDGER, RULE = "| 23 |", "**(321)**"
FIRST_MIN_TOKENS, FIRST_MAX_USD = 5600, 0.0096
NEW_MIN, OLD_MIN = 4, 8


# ── 준비 ──
def _check_made(photos: dict[int, bytes], side: int) -> None:
    sizes = {no: jpeg_size(data) for no, data in photos.items()}
    if bad := [no for no, data in photos.items() if not sizes[no] or max(sizes[no]) > side or b"Exif\x00" in data or len(data) > MAX_BYTES]:
        raise SystemExit(f"긴 변 {side} 이하, 2MB 이하의 사진 정보 없는 JPEG가 아님: {bad}")


def prepare() -> None:
    folder = OUT / "label-size"
    if ITEMS.exists() or folder.exists():
        raise SystemExit("이미 준비했으므로 덮지 않고 멈춤")
    again = pc.SOURCE / "라벨사진-다시"
    if {p.name for p in again.iterdir()} != {name for name, _ in NEW.values()} or any(pc._sha((again / name).read_bytes()) != s for name, s in NEW.values()):
        raise SystemExit("다시 찍은 사진이 적어 둔 다섯 장과 다름")
    first = dict(enumerate(sorted((pc.SOURCE / "라벨사진").iterdir(), key=lambda p: p.name), 1))
    before = {p["no"]: p["source_sha256"] for p in json.loads(pc.ITEMS.read_text(encoding="utf-8"))["label"]["photos"]}
    if {no: pc._sha(p.read_bytes()) for no, p in first.items()} != before:
        raise SystemExit("앞의 라벨 사진 10장이 확인용 목록과 다름")
    paths = first | {no: again / name for no, (name, _) in NEW.items()}
    made = {}
    for side, numbers in ((SMALL, list(NEW)), (BIG, list(paths))):
        photos, browser = pc.shrink([paths[no] for no in numbers], side)
        made[side] = dict(zip(numbers, photos, strict=True))
        _check_made(made[side], side)
    rows = [{"no": no, "model": re.fullmatch(r"(.+)-\d+\.jpg", p.name)[1], "source_sha256": pc._sha(p.read_bytes())} for no, p in paths.items()]
    for side, photos in made.items():
        (folder / str(side)).mkdir(parents=True)
        for no, data in photos.items():
            (folder / str(side) / f"{no:02d}.jpg").write_bytes(data)
            width, height = jpeg_size(data)
            rows[no - 1][str(side)] = {"sha256": pc._sha(data), "width": width, "height": height}
    ITEMS.write_text(json.dumps({"browser": browser, "photos": rows}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    for side, photos in made.items():
        print(f"{side}: {len(photos)}장, 크기 {dict(Counter('{}x{}'.format(*jpeg_size(d)) for d in photos.values()))}, 가장 큰 파일 {max(map(len, photos.values()))}바이트")
    print(f"{browser}, {ITEMS.name} SHA-256 {pc._sha(ITEMS.read_bytes())}")


# ── 읽기: 한 번만 ──
class _Swap:
    """read_photo가 만든 요청에서 요청문과 detail만 바꿔 보낸다. 나머지 설정은 terra-low-1024와 같다."""

    def __init__(self, client, size: int, version: str):
        name, sha256 = PROMPTS[version]
        data = (PROMPT_DIR / name).read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() != sha256:
            raise SystemExit(f"요청문 {name}의 해시가 적어 둔 값과 다름")
        self.client, self.prompt, self.detail, self.responses = client, data.decode("utf-8"), "high" if size == SMALL else "original", self

    def create(self, **kwargs):
        system, user = kwargs["input"]
        [image] = user["content"]
        messages = [system | {"content": self.prompt}, user | {"content": [image | {"detail": self.detail}]}]
        return self.client.responses.create(**kwargs | {"input": messages})


def _key(size: int, version: str, no: str) -> str:
    return f"{size}-{version}-{no}"


def _items() -> tuple[dict[str, dict], dict[str, dict]]:
    """사용자 사진 15장과 옛 그림 10장의 {번호: 정답}. judge가 쓰는 모양이다. 만든 사진의 해시가 다르면 멈춘다."""
    photos = json.loads(ITEMS.read_text(encoding="utf-8"))["photos"]
    # 제조번호를 덮은 사진이라 셀 것이 없다. 빈칸을 뺀 글에 있을 수 없는 빈칸으로 둔다
    user = {f"{p['no']:02d}": {"set": "label", "answers": [p["model"]], "model_id": match_model([p["model"]], load_models())[1], "serial": " ",
                               "files": {side: (OUT / "label-size" / str(side) / f"{p['no']:02d}.jpg", p[str(side)]["sha256"])
                                         for side in (SMALL, BIG) if str(side) in p}} for p in photos}
    old = {i["id"]: i | {"files": {OLD: (photo_path("", i), i["sha256"])}} for i in load_items() if i["set"] == "label"}
    if (len(user), len(old)) != (15, 10):
        raise SystemExit("라벨이 15장과 10장이 아님")
    if bad := [f"{side}-{no}" for no, i in (user | old).items() for side, (path, sha256) in i["files"].items() if pc._sha(path.read_bytes()) != sha256]:
        raise SystemExit(f"사진의 해시가 적어 둔 값과 다름: {', '.join(bad)}")
    return user, old


def _plan(user: dict, old: dict) -> list[tuple[int, str, str]]:
    """부를 것 50번. 맨 처음은 11번을 2576 · v1로 읽는 것이다."""
    plan = [(side, v, no) for side in (BIG, SMALL) for v in PROMPTS for no, i in user.items() if side in i["files"]] + [(OLD, "v2", no) for no in old]
    return sorted(plan, key=lambda p: p != (BIG, "v1", "11"))


def _check_first(row: dict) -> None:
    tokens, usd = (row.get("usage") or {}).get("input_tokens", 0), row.get("cost_usd", 0)
    if "failed" in row or tokens < FIRST_MIN_TOKENS or usd > FIRST_MAX_USD:
        raise SystemExit(f"첫 장에서 멈춤: 오류 {row.get('failed', '없음')}, 시간 초과 {row.get('timeout', False)}, 입력 {tokens}토큰({FIRST_MIN_TOKENS} 이상), {usd:.7f}달러({FIRST_MAX_USD} 이하)")


def _committed_report() -> str:
    return pc._git("show", f"HEAD:{pc.REPORT.relative_to(pc.ROOT).as_posix()}")


def _path() -> Path:
    return OUT / "label-size.jsonl"


def _spent() -> float:
    return sum(r.get("cost_usd", 0) for r in pc.read_rows(_path()))


def read(estimate_usd: float) -> None:
    print(f"커밋 {pc._check_committed()}")  # 부르고 세는 코드와 사진 목록
    report = _committed_report()
    if RULE not in report:
        raise SystemExit(f"고르는 기준 {RULE}이 커밋된 {pc.REPORT.name}에 없어 부르지 않음")
    user, old = _items()
    plan, rows = _plan(user, old), pc.read_rows(_path())
    if {_key(*p) for p in plan} <= set(final_rows(rows)):
        raise SystemExit("이미 다 읽었으므로 다시 읽지 않음")
    if rows:
        _check_first(rows[0])
    line = next((ln for ln in report.splitlines() if ln.startswith(LEDGER)), None)
    limit, total = float(line.split("|")[3]) if line else 0, _spent() + estimate_usd
    if not (estimate_usd > 0 and total <= limit and check_budget([], total, cap_usd=CAP_USD)):
        raise SystemExit(f"장부 23번 줄이 커밋돼 있지 않거나, 이미 쓴 값과 더해 예상 {limit:.4f}달러를 넘어 부르지 않음")
    load_env()
    client = _client(SMALL_TOOL)
    try:
        for fails in (0, 1):  # 두 번째는 앞에서 실패한 사진만(앞의 측정과 같음)
            rows = pc.read_rows(_path())
            done, failed = final_rows(rows), Counter(r["id"] for r in rows if "failed" in r)
            for size, version, no in [p for p in plan if _key(*p) not in done and failed[_key(*p)] == fails]:
                path, _ = (user | old)[no]["files"][size]
                try:
                    row = photo_api.read(SMALL_TOOL, "label", path.read_bytes(), env=os.environ, client=_Swap(client, size, version))
                except PageApiError as e:
                    print(f"{_key(size, version, no)}: {e}")
                    row = {"failed": e.kind}
                first = not _path().exists()
                with _path().open("a", encoding="utf-8", newline="\n") as f:
                    f.write(json.dumps({"id": _key(size, version, no), "size": size, "prompt": version, "no": no} | row, ensure_ascii=False) + "\n")
                if first:
                    print(f"첫 장 {_key(size, version, no)}: 입력 {(row.get('usage') or {}).get('input_tokens')}토큰, {row.get('cost_usd', 0):.7f}달러")
                    _check_first(row)
                if _spent() > limit:
                    raise SystemExit(f"지금까지 {_spent():.7f}달러가 예상 {limit:.4f}달러를 넘어 멈춤")
    finally:
        client.close()
    rows = pc.read_rows(_path())
    models = sorted({str((r.get("detail") or {}).get("model")) for r in rows if "ms" in r})
    print(f"끝난 것 {len(final_rows(rows))}번, 실패 {sum('failed' in r for r in rows)}, 시간 초과 {sum('timeout' in r for r in rows)}, "
          f"비용 {_spent():.7f}달러, 모델 {models}, 읽은 글 SHA-256 {pc._sha(_path().read_bytes())}")


# ── 세기 ──
def _rows(path: Path, report: str) -> dict:
    """읽은 글의 해시가 커밋된 리포트에 적혀 있을 때만 쓴다."""
    if (sha256 := pc._sha(path.read_bytes())) not in report:
        raise SystemExit(f"{path.name}의 SHA-256 {sha256}이 커밋된 {pc.REPORT.name}에 없어 멈춤")
    return final_rows(pc.read_rows(path))


def _tally(items: dict[str, dict], rows: dict[str, dict]) -> dict:
    """맞음 · 틀림 · 못 읽음의 번호, 잘못 이어짐 · 제조번호의 수, 맞았지만 정답에 없는 이름도 낸 사진의 수, 평균 값과 시간."""
    if bad := [r.get("id", no) for no, r in rows.items() if "failed" in r]:
        raise SystemExit(f"읽지 않았거나 오류로 끝난 사진이 있어 세지 않음: {', '.join(map(str, bad))}")
    reads = {no: picked(i, rows[no]) for no, i in items.items()}
    verdicts = {no: judge(i, *reads[no]) for no, i in items.items()}
    mean = lambda field: sum(v := [r[field] for r in rows.values() if field in r]) / len(v)
    return {r: [no for no, v in verdicts.items() if v["result"] == r] for r in RESULTS} | {
        k: sum(v[k] for v in verdicts.values()) for k in ("wrong_link", "serial")} | {
        "extra": sum(v["result"] == RESULTS[0] and any(_head(t) != _head(items[no]["answers"][0]) for t in reads[no][1]) for no, v in verdicts.items()),
        "usd": mean("cost_usd"), "ms": mean("ms"), "timeout": [no for no, r in rows.items() if r.get("timeout")]}


def _counts(t: dict) -> str:
    return " · ".join(str(len(t[r])) for r in RESULTS)


def _clean(t: dict) -> bool:
    return not (t[RESULTS[1]] or t["wrong_link"] or t["serial"])


def score() -> None:
    user, old = _items()
    report, right = _committed_report(), RESULTS[0]
    now = _rows(_path(), report)
    first = {"v1": {f"{no:02d}": r for no, r in _rows(OUT / "confirm" / "label.jsonl", report).items()}, "v2": _rows(OUT / "label-v2.jsonl", report)}
    old_v1 = _rows(OUT / "compare" / "terra-low.jsonl", report)

    def row(size: int, version: str, no: str) -> dict:
        if size == SMALL and no not in {str(n) for n in NEW}:
            return first[version][no]
        return now.get(key := _key(size, version, no), {"id": key, "failed": "읽지 않음"})
    sets = {(size, v): _tally(user, {no: row(size, v, no) for no in user}) for size in (SMALL, BIG) for v in PROMPTS}
    olds = {"v1": _tally(old, {no: old_v1[no] for no in old}), "v2": _tally(old, {no: row(OLD, "v2", no) for no in old})}
    new = {str(n) for n in NEW}
    print("| 크기 · 요청문 | 11 ~ 15번 맞음 | 12번 | 15장 맞음 · 틀림 · 못 읽음 | 잘못 이어짐 | 제조번호 | 맞았지만 다른 이름도 냄 | 한 장 평균 값(달러) | 평균 시간 |")
    print("|---|---|---|---|---|---|---|---|---|")
    for (size, v), t in sets.items():
        print(f"| {size} · {v} | {len(new & set(t[right]))}/{len(new)} | {next(r for r in RESULTS if '12' in t[r])} | {_counts(t)} | {t['wrong_link']} "
              f"| 덮은 사진 | {t['extra']} | {t['usd']:.7f} | {t['ms']:,.0f}ms |")
    print("\n| 옛 그림 10장 | 맞음 · 틀림 · 못 읽음 | 잘못 이어짐 | 제조번호 | 한 장 평균 값(달러) | 평균 시간 |\n|---|---|---|---|---|---|")
    for name, t in zip(("v1(앞에서 잰 것)", "v2"), olds.values()):
        print(f"| {name} | {_counts(t)} | {t['wrong_link']} | {t['serial']} | {t['usd']:.7f} | {t['ms']:,.0f}ms |")
    print()
    usable = {}
    for (size, v), t in sets.items():
        print(f"{size} · {v}: " + ", ".join(f"{r} {' '.join(t[r]) or '없음'}" for r in RESULTS) + f", 시간 초과 {' '.join(t['timeout']) or '없음'}")
        checks = {f"11 ~ 15번 {NEW_MIN}장 이상": len(new & set(t[right])) >= NEW_MIN, "15장 틀림 0 · 잘못 이어짐 0": _clean(t)}
        if (size, v) == (BIG, "v2"):
            checks[f"옛 그림 {OLD_MIN}장 이상, 틀림 0 · 잘못 이어짐 0 · 제조번호 0"] = len(olds["v2"][right]) >= OLD_MIN and _clean(olds["v2"])
        print("  " + ", ".join(f"{name}: {'넘음' if ok else '못 넘음'}" for name, ok in checks.items()))
        if all(checks.values()):
            usable[size, v] = t
    print("옛 그림 v2: " + ", ".join(f"{r} {' '.join(olds['v2'][r]) or '없음'}" for r in RESULTS))
    # 많이 맞은 것, 같으면 싼 것(1024가 2576보다, 같은 크기에서는 v1이 v2보다)
    best = min(usable, key=lambda k: (-len(usable[k][right]), k), default=None)
    print(f"고른 것: {f'{best[0]} · {best[1]}' if best else '없음(라벨은 여기서 멈춘다)'}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m measure.photo_label_size")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare")
    sub.add_parser("read").add_argument("--estimate-usd", type=float, required=True)
    sub.add_parser("score")
    a = p.parse_args(argv)
    if a.command == "read":
        read(a.estimate_usd)
    else:
        {"prepare": prepare, "score": score}[a.command]()


if __name__ == "__main__":
    main()
