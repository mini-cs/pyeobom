import subprocess
from decimal import Decimal

from scripts.count import (
    ROOT,
    count_ai_mistakes,
    count_commits,
    count_files,
    count_rows,
    count_tests,
    main,
    mean,
    total,
)

NEW_RULE = (
    "- 수(개수·합계·시각·줄 번호)를 보고·커밋 메시지·기록에 적을 때는 명령이나 `scripts/count.py`로 세고,"
    " 그 명령과 출력을 보고에 붙인다."
)


def git_show_to(tmp_path, rev_path: str, name: str):
    data = subprocess.run(["git", "show", rev_path], cwd=ROOT, capture_output=True, check=True).stdout
    target = tmp_path / name
    target.write_bytes(data)
    return target


def write_csv(tmp_path):
    path = tmp_path / "표.csv"
    rows = ["번호,판정,메모,값", "1,정답,,1", "2,정답,a,2", "3,오답,b,", "4,찾지못함,c,"]
    path.write_bytes(b"\xef\xbb\xbf" + "\r\n".join(rows).encode("utf-8") + b"\r\n")
    return path


def test_files_counts_korean_paths_and_skips_git(tmp_path):
    for rel in ["평가/가.md", "평가/하위/나.csv", "평가/.git/x"]:
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x", encoding="utf-8")
    folder = str(tmp_path / "평가")
    assert count_files([folder]) == 2
    assert count_files([folder], glob="*.md") == 1


def test_sum_uses_decimal():
    assert total(["0.1", "0.2"]) == Decimal("0.3")


def test_rows_filters_with_bom_and_crlf(tmp_path):
    path = str(write_csv(tmp_path))
    assert count_rows(path) == 4
    assert count_rows(path, col="판정", eq="정답") == 2
    assert count_rows(path, empty="메모") == 1
    assert count_rows(path, nonempty="메모") == 3


def test_rows_eq_without_col_is_error(tmp_path, capsys):
    path = str(write_csv(tmp_path))
    assert main(["rows", path, "--eq", "정답"]) == 2
    assert capsys.readouterr().out == ""


def test_rows_col_without_eq_is_error(tmp_path, capsys):
    path = str(write_csv(tmp_path))
    assert main(["rows", path, "--col", "판정"]) == 2
    assert capsys.readouterr().out == ""


def test_mean_skips_empty_and_na(tmp_path, capsys):
    path = write_csv(tmp_path)
    assert mean(str(path), "값") == Decimal("1.5")
    empty = tmp_path / "빈.csv"
    empty.write_text("번호,값\n1,\n2,\n", encoding="utf-8")
    assert mean(str(empty), "값") is None
    assert main(["mean", str(empty), "값"]) == 0
    assert capsys.readouterr().out.strip() == "NA"


def test_commits_counts_range(git_repo):
    first = git_repo.git("rev-parse", "HEAD").strip()
    git_repo.commit_file("a.md", "a\n")
    git_repo.commit_file("b.md", "b\n")
    assert count_commits(first, "HEAD", repo=git_repo.path) == 2


def test_tests_counts_py_and_js(tmp_path, capsys):
    py = tmp_path / "test_x.py"
    py.write_text(
        "def test_a():\n    pass\nasync def test_b():\n    pass\ndef helper():\n    pass\n"
        "class T:\n    def test_c(self):\n        pass\n",
        encoding="utf-8",
    )
    assert count_tests([str(py)]) == 3
    js = tmp_path / "x.test.mjs"
    js.write_text("test('a', () => {});\n  test('b', () => {});\nfoo.test(1);\n", encoding="utf-8")
    assert count_tests([str(js)]) == 2
    txt = tmp_path / "x.txt"
    txt.write_text("def test_a():\n", encoding="utf-8")
    assert main(["tests", str(txt)]) == 2
    assert str(tmp_path) not in capsys.readouterr().err


def test_tests_real_case_156(tmp_path):
    path = git_show_to(tmp_path, "55c9530:tests/web/js/request.test.mjs", "request.test.mjs")
    assert count_tests([str(path)]) == 18


def test_tests_real_case_158(tmp_path):
    path = git_show_to(tmp_path, "3255920:tests/notify/test_notify_routes.py", "test_notify_routes.py")
    assert count_tests([str(path)]) == 13


def test_ai_mistakes_real_case_231(tmp_path):
    path = git_show_to(tmp_path, "718629c:docs/AI-실수-기록.md", "기록.md")
    counts = count_ai_mistakes(path)
    assert counts == {"채팅 Claude": 149, "Claude Code": 81, "채팅 Claude / Claude Code": 1}
    assert sum(counts.values()) == 231


def test_ai_mistakes_ignores_lines_before_heading(tmp_path):
    path = tmp_path / "기록.md"
    path.write_text(
        "# AI 실수 기록\n- 2026 · 채팅 Claude · 제목 위 줄\n\n## 한 줄 기록 (2026-11-09~)\n\n"
        "- 2026-11-09 · Claude Code · a\n- 2026-11-28~29 · 채팅 Claude · b\n",
        encoding="utf-8",
    )
    assert count_ai_mistakes(path) == {"Claude Code": 1, "채팅 Claude": 1}


def test_cli_prints_numbers_only(tmp_path, capsys):
    path = write_csv(tmp_path)
    assert main(["files", str(tmp_path)]) == 0
    assert main(["rows", str(path), "--col", "판정", "--eq", "정답"]) == 0
    out = capsys.readouterr().out
    assert out.splitlines() == ["1", "2"]


def test_claude_md_has_count_line():
    lines = (ROOT / "CLAUDE.md").read_text(encoding="utf-8").splitlines()
    start = lines.index("## 작업 규칙")
    end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith("## "))
    items = [line for line in lines[start + 1 : end] if line.startswith("- ")]
    assert items[-1] == NEW_RULE
