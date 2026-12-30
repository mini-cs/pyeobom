"""라벨 요청문 새 판(photo_label_v2)을 연습으로 한 번 읽히고 (319)의 네 기준과 견준다. 확인용이 아니다.

자료는 라벨 26장이다: 옛 연습 그림 10장, 사용자 사진 10장(재고 난 뒤라 연습용), 새 연습 그림 6장. 표시창 사진은 읽지 않는다.
사진과 읽은 글은 measure/out/photo_read/(git 밖)에만 두고 화면에는 숫자와 사진 번호만 낸다. 기준은 docs/평가/photo.md에 먼저 적었다.
CLI: python -m measure.photo_label_practice read --estimate-usd <장부에 적은 예상> | score
read가 낸 SHA-256을 photo.md에 적고 커밋해야 score가 돈다. 부르는 법과 세는 법은 앞의 측정(photo_confirm · photo_compare)과 같다.
2026-12-29에 한 번 읽었고 기준을 못 넘어 app/photo/read.py는 v1로 되돌렸다. 2026-12-30에 크게 보내기와 함께 다시 v2가 됐다. 이미 다 읽어 read는 멈춘다.
"""
import argparse
import json
from collections import Counter

from app.catalog.registry import load_models
from app.photo.match import match_model
from app.photo.read import PROMPTS, prompt_sha256
from ingest.page_reader import CAP_USD
from measure import photo_confirm as pc
from measure.budget import check_budget
from measure.photo_compare import OUT, RESULTS, SMALL_TOOL, _checked_json, final_rows, judge, load_items, photo_path, picked

NEW_PROMPT = ("photo_label_v2.txt", "ad679d1a962a1da910a98e909f3a525ab01ee7fc20410d649d277c84ef069c7a")
NEW_SHA256 = "c75d64cb4eef5e06602a69041db89eafee2e09ee4925bfa0f8d210af3c59e0bd"
LEDGER, RULE = "| 22 |", "**(319)**"
GROUPS = ("옛 그림", "사용자 사진", "새 그림")
OLD_MIN, USER_MIN = 8, 2


def _path():
    return OUT / "label-v2.jsonl"


def _items() -> list[dict]:
    """라벨 26장의 {id, group, path, answers, model_id, serials}. 그림이나 정답의 해시가 다르면 멈춘다."""
    old = [i | {"group": GROUPS[0], "path": photo_path(SMALL_TOOL, i), "serials": [i["serial"]]} for i in load_items(SMALL_TOOL) if i["set"] == "label"]
    user = [{"id": f"{p['no']:02d}", "group": GROUPS[1], "path": pc.OUT / "label" / f"{p['no']:02d}.jpg", "sha256": p["sha256"], "serials": [],
             "answers": [p["model"]], "model_id": match_model([p["model"]], load_models())[1]}
            for p in json.loads(pc.ITEMS.read_text(encoding="utf-8"))["label"]["photos"]]
    folder = OUT / "practice-label2"
    new = [i | {"group": GROUPS[2], "path": folder / f"{i['id']}.jpg"} for i in _checked_json(folder / "practice-label2.json", NEW_SHA256)]
    items = [i | {"set": "label"} for i in old + user + new]
    if [Counter(i["group"] for i in items)[g] for g in GROUPS] != [10, 10, 6]:
        raise SystemExit("라벨이 10 · 10 · 6장이 아님")
    if bad := [i["id"] for i in items if pc._sha(i["path"].read_bytes()) != i["sha256"]]:
        raise SystemExit(f"그림의 해시가 적어 둔 값과 다름: {', '.join(bad)}")
    return items


def _committed_report() -> str:
    return pc._git("show", f"HEAD:{pc.REPORT.relative_to(pc.ROOT).as_posix()}")


def read(estimate_usd: float) -> None:
    print(f"커밋 {pc._check_committed()}")  # 요청문과 부르고 세는 코드
    if RULE not in _committed_report():
        raise SystemExit(f"연습 기준 {RULE}가 커밋된 {pc.REPORT.name}에 없어 부르지 않음")
    if PROMPTS["label"] != NEW_PROMPT or prompt_sha256("label") != NEW_PROMPT[1]:
        raise SystemExit("라벨 요청문이 새 판이 아니어서 부르지 않음")
    paths, rows = {i["id"]: i["path"] for i in _items()}, pc.read_rows(_path())
    if set(paths) <= set(final_rows(rows)):
        raise SystemExit("이미 다 읽었으므로 다시 읽지 않음")
    line = next((ln for ln in pc.REPORT.read_text(encoding="utf-8").splitlines() if ln.startswith(LEDGER)), None)
    limit, total = float(line.split("|")[3]) if line else 0, sum(r.get("cost_usd", 0) for r in rows) + estimate_usd
    if not (estimate_usd > 0 and total <= limit and check_budget([], total, cap_usd=CAP_USD)):
        raise SystemExit(f"장부 22번 줄이 없거나, 이미 쓴 값과 더해 예상 {limit:.4f}달러를 넘어 부르지 않음")
    pc.read_photos("label", paths, _path(), limit)


def _judge(item: dict, row: dict) -> dict:
    """judge는 제조번호를 하나만 본다. 없는 사진은 빈칸을 뺀 글에 있을 수 없는 빈칸으로 두어 세지 않는다."""
    verdicts = [judge(item | {"serial": s}, *picked(item, row)) for s in item["serials"] or [" "]]
    return verdicts[0] | {"serial": any(v["serial"] for v in verdicts)}


def score() -> None:
    items, rows = _items(), final_rows(pc.read_rows(_path()))
    if left := [i["id"] for i in items if "failed" in rows.get(i["id"], {"failed": "읽지 않음"})]:
        raise SystemExit(f"읽지 않았거나 오류로 끝난 사진이 있어 세지 않음: {', '.join(left)}")
    sha256 = pc._sha(_path().read_bytes())
    if sha256 not in _committed_report():
        raise SystemExit(f"읽은 글의 SHA-256 {sha256}이 커밋된 {pc.REPORT.name}에 없어 멈춤")
    print(f"읽은 글 SHA-256 {sha256}")
    verdicts = {i["id"]: _judge(i, rows[i["id"]]) | {"group": i["group"], "named": bool(i["answers"])} for i in items}

    def ids(keep) -> list[str]:
        return [id_ for id_, v in verdicts.items() if keep(v)]

    def shown(keep) -> str:
        return ", ".join(ids(keep)) or "없음"
    print("| 묶음 | 맞음 · 틀림 · 못 읽음 | 잘못 이어짐 | 제조번호 |\n|---|---|---|---|")
    for g in GROUPS:
        cells = [" · ".join(str(len(ids(lambda v, r=r: v["group"] == g and v["result"] == r))) for r in RESULTS)]
        cells += [str(len(ids(lambda v, k=k: v["group"] == g and v[k]))) for k in ("wrong_link", "serial")]
        print(f"| {g} | {' | '.join(cells)} |")
    for name, r in zip(("맞은 사진", "틀린 사진", "못 읽은 사진"), RESULTS):
        print(f"{name}: {shown(lambda v: v['result'] == r)}")
    print(f"잘못 이어진 사진: {shown(lambda v: v['wrong_link'])}\n제조번호가 섞인 사진: {shown(lambda v: v['serial'])}")
    print(f"시간 초과: {', '.join(i for i, r in rows.items() if r.get('timeout')) or '없음'}")

    right, wrong, unread = RESULTS
    old, user = (len(ids(lambda v, g=g: v["group"] == g and v["result"] == right)) for g in GROUPS[:2])
    missed = ids(lambda v: v["group"] == GROUPS[2] and v["result"] != (right if v["named"] else unread))
    bad = [len(ids(keep)) for keep in (lambda v: v["result"] == wrong, lambda v: v["wrong_link"], lambda v: v["serial"])]
    checks = {f"옛 그림 맞음 {old}({OLD_MIN} 이상)": old >= OLD_MIN, f"사용자 사진 맞음 {user}({USER_MIN} 이상)": user >= USER_MIN,
              f"새 그림에서 바라는 것과 다른 사진 {len(missed)}({', '.join(missed) or '없음'}, 0이어야 함)": not missed,
              f"26장의 틀림 {bad[0]} · 잘못 이어짐 {bad[1]} · 제조번호 {bad[2]}(모두 0이어야 함)": not any(bad)}
    print("(319)의 기준")
    for name, passed in checks.items():
        print(f"- {name}: {'넘음' if passed else '못 넘음'}")
    print("넷을 모두 넘음 → 새 판을 쓴다" if all(checks.values()) else "하나라도 못 넘음 → v1로 되돌린다")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m measure.photo_label_practice")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("read").add_argument("--estimate-usd", type=float, required=True)
    sub.add_parser("score")
    a = p.parse_args(argv)
    if a.command == "read":
        read(a.estimate_usd)
    else:
        score()


if __name__ == "__main__":
    main()
