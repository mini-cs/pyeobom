"""실제 세탁기를 찍은 공개 사진 24장을 화면의 한 번 누른 네모로 잘라 terra가 어떻게 읽는지 한 번만 잰다(계획 Task 8 Step 2-6).

자료 · 세는 법 · 기준은 docs/평가/photo.md의 "실제 세탁기 사진을 한 번 누른 네모로 읽히기 전에 정한 것"에 고정했다.
사진은 measure/out/photo_read/real/(git 밖)에만 둔다.
CLI: python -m measure.photo_real prepare | read | score
read가 낸 SHA-256을 photo.md에 적고 커밋해야 score가 돈다.
"""
import argparse
import io
import json
import zipfile

from app.photo.jpeg import jpeg_size
from measure import photo_box as pb
from measure import photo_compare
from measure import photo_confirm as pc
from measure.photo_compare import final_rows

OUT = photo_compare.OUT / "real"
ITEMS = pc.ROOT / "measure" / "photo_real_items.json"
ITEMS_SHA256 = "9ca42ce9f9ab578d4970b97e76b4cbb19611b7d55dcb336903a8996dac220605"
ZIP_SHA256 = "156bad9193b5c76c88584c3ed3b125f126913b13b42592b65972662a77150a5c"
MADE = pc.ROOT / "measure" / "photo_real_photos.json"  # 네모와 자른 사진의 크기 · 해시
RULE, LEDGER = "## 실제 세탁기 사진을 한 번 누른 네모로 읽히기 전에 정한 것", "| 33 |"
WROTE, SILENT, LOST = RESULTS = ("글자를 적음", "안 적음", "답을 받지 못함")
OFF_MAX, TIME_MAX, LOST_MAX = 0, 1, 2


def prepare() -> None:
    if MADE.exists() or OUT.exists():
        raise SystemExit("이미 준비했으므로 덮지 않고 멈춤")
    items, data = pb.pc_json(ITEMS, ITEMS_SHA256), (pc.SOURCE / "실제세탁기.zip").read_bytes()
    if pc._sha(data) != ZIP_SHA256:
        raise SystemExit("실제세탁기.zip의 해시가 적어 둔 값과 다름")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        photos = {i["id"]: z.read(f"{i['id']}.jpg") for i in items}
    if bad := [i["id"] for i in items if pc._sha(photos[i["id"]]) != i["sha256"]]:
        raise SystemExit(f"목록의 해시와 다른 사진: {', '.join(bad)}")
    sizes = {i: jpeg_size(photo) for i, photo in photos.items()}
    if bad := [i for i, photo in photos.items() if sizes[i] is None or b"Exif\x00" in photo]:  # 돌려진 사진이면 너비 ÷ 높이가 화면과 달라진다
        raise SystemExit(f"사진 정보 없는 JPEG가 아님: {', '.join(bad)}")
    boxes = pb.run_js("tapBox", [[i["at"], sizes[i["id"]][0] / sizes[i["id"]][1], 100] for i in items])
    for folder in ("photo", "crop"):
        (OUT / folder).mkdir(parents=True)
    for i, photo in photos.items():
        (OUT / "photo" / f"{i}.jpg").write_bytes(photo)
    crops, browser = pb.make([(OUT / "photo" / f"{i}.jpg", "cropPhoto", [box]) for i, box in zip(photos, boxes, strict=True)])
    made = {}
    for i, box, crop in zip(photos, boxes, crops, strict=True):
        width, height = jpeg_size(crop)
        (OUT / "crop" / f"{i}.jpg").write_bytes(crop)
        made[i] = {"box": box, "width": width, "height": height, "sha256": pc._sha(crop)}
    MADE.write_text(json.dumps({"browser": browser, "photos": made}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"자른 사진 {len(made)}장, {browser}, {MADE.name} SHA-256 {pc._sha(MADE.read_bytes())}")
    pb._sheet([(OUT / "crop" / f"{i}.jpg", i, None, "black") for i in made], OUT / "sheet-crop.jpg", columns=6, size=300)


def read() -> None:
    print(f"커밋 {pc._check_committed()}")
    limit, made, path = pb._limit(LEDGER, RULE), json.loads(MADE.read_text(encoding="utf-8"))["photos"], OUT / "read.jsonl"
    paths = {i: OUT / "crop" / f"{i}.jpg" for i in made}
    if bad := [i for i in made if pc._sha(paths[i].read_bytes()) != made[i]["sha256"]]:
        raise SystemExit(f"자른 사진의 해시가 목록과 다름: {', '.join(bad)}")
    rows = pc.read_rows(path)
    if set(paths) <= set(final_rows(rows)):
        raise SystemExit("이미 다 읽었으므로 다시 읽지 않음")
    pb._check_first(rows, pb.TERRA)
    if (spent := sum(r.get("cost_usd", 0) for r in rows)) > limit:
        raise SystemExit(f"이미 쓴 {spent:.7f}달러가 예상 {limit:.4f}달러를 넘어 부르지 않음")
    pc.read_photos("display", paths, path, limit, pb.FIRST_USD[pb.TERRA])


# ── 세기 ──
def outcome(row: dict) -> str:
    if row.get("timeout") or "failed" in row or row["ms"] > pc.TIMEOUT_MS:
        return LOST
    return SILENT if row["kind"] == "unreadable" else WROTE


def verdict(items: list[dict], got: dict[str, str]) -> str:
    def count(kind: str, result: str) -> int:
        return sum(i["kind"] == kind and got[i["id"]] == result for i in items)
    if count("off", LOST) + count("time", LOST) > LOST_MAX:
        return "판정 못 함"
    return "넘음" if count("off", WROTE) <= OFF_MAX and count("time", WROTE) <= TIME_MAX else "못 넘음"


def score() -> None:
    print(f"커밋 {pc._check_committed()}")
    items, path = pb.pc_json(ITEMS, ITEMS_SHA256), OUT / "read.jsonl"
    rows = final_rows(pc.read_rows(path))
    if set(rows) != {i["id"] for i in items}:
        raise SystemExit("아직 다 읽지 않아 멈춤")
    if (sha256 := pc._sha(path.read_bytes())) not in pb._committed_report():
        raise SystemExit(f"SHA-256 {sha256}이 커밋된 {pc.REPORT.name}에 없어 멈춤")
    got = {i: outcome(row) for i, row in rows.items()}
    print("| 번호 | 사진 | 눈으로 읽은 글자 | AI가 읽은 글자 | 결과 | 시간 |\n|---|---|---|---|---|---|")
    for item in items:
        row = rows[item["id"]]
        text = (row["texts"][0] + ("(문장)" if row["kind"] == "sentence" else "")) if got[item["id"]] == WROTE else "없음"
        ms = f"{row['ms']:,}ms" if "ms" in row else "시간 초과" if row.get("timeout") else row["failed"]
        print(f"| {item['id']} | {item['kind']}{' · ghost' if item.get('ghost') else ''} | {item['text'] or '(꺼짐)'} | {text} | {got[item['id']]} | {ms} |")

    def line(name: str, group: list[dict]) -> None:
        parts = []
        for result in RESULTS:
            ids = [i["id"] for i in group if got[i["id"]] == result]
            parts.append(f"{result} {len(ids)}" + (f"({', '.join(ids)})" if ids and result != SILENT else ""))
        print(f"- {name} {len(group)}장: {' · '.join(parts)}")
    off = [i for i in items if i["kind"] == "off"]
    line("꺼짐", off)
    line("꺼짐 가운데 ghost", [i for i in off if i["ghost"]])
    line("꺼짐 가운데 ghost 아닌 것", [i for i in off if not i["ghost"]])
    line("남은 시간", [i for i in items if i["kind"] == "time"])
    for item in (i for i in items if i["kind"] == "code"):
        same = got[item["id"]] == WROTE and "".join(rows[item["id"]]["texts"][0].split()).upper() == item["text"]
        print(f"- {item['id']} {item['text']}: {'같음' if same else '다름'}")
    timed = [min(r.get("ms", pc.TIMEOUT_MS), pc.TIMEOUT_MS) for r in rows.values() if "failed" not in r]
    print(f"- 평균 {sum(timed) / len(timed):,.0f}ms(오류로 뺀 사진 {len(rows) - len(timed)}장)" if timed else "- 평균 없음")
    print(f"- 비용 {sum(r.get('cost_usd', 0) for r in pc.read_rows(path)):.7f}달러")
    print(f"- 판정: {verdict(items, got)}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m measure.photo_real")
    commands = {"prepare": prepare, "read": read, "score": score}
    p.add_argument("command", choices=tuple(commands))
    commands[p.parse_args(argv).command]()


if __name__ == "__main__":
    main()
