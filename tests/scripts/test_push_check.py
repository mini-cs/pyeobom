# 가짜 값은 이어 붙여 만든다(이 파일이 push 전 점검에 걸리지 않게)
import ast
import io
import json
import re
import sys

from scripts import push_check
from scripts.push_check import (
    ROOT,
    env_file_hits,
    find_hits_in_diff,
    find_hits_in_text,
    format_summary,
    load_allow,
    main,
    sha256_hex,
    summarize,
)

KEY_SB = "sb_" + "secret_" + "FAKE0000"
JWT = "ey" + "J" + "FAKEhead" + "." + "ey" + "J" + "FAKEbody" + ".sig"
UUID0 = "-".join(["0" * 8, "0" * 4, "0" * 4, "0" * 4, "0" * 12])
MAIL = "someone" + "@" + "fake.test"
NOTION = "https://www." + "notion" + ".so/fake-page"
ZERO = {"env_files": 0, "keys": 0, "uuids": 0, "mails": 0, "urls": 0, "allowed": 0}
VALUES = [KEY_SB, "FAKEhead", "FAKEbody", UUID0, MAIL, "fake-page", "notion"]


def run(argv, capsys):
    code = main(argv)
    out, err = capsys.readouterr()
    return code, out, err


def counts_of(out: str) -> dict:
    return json.loads(out.splitlines()[1])


def allow_line(value: str) -> str:
    return f"{sha256_hex(value)}\tfeat/x\t2026-12-04\t가짜 값 승인\n"


def diff_of(*added: str, removed: tuple = (), context: tuple = ()) -> str:
    body = [f"-{r}" for r in removed] + [f" {c}" for c in context] + [f"+{a}" for a in added]
    return "\n".join(["diff --git a/x b/x", "--- a/x", "+++ b/x", "@@ -1 +1 @@", *body]) + "\n"


# --- 글에서 세기 ---


def test_text_counts_each_kind():
    hits = find_hits_in_text(f"{KEY_SB} {UUID0} {MAIL} {NOTION}")
    assert summarize(hits, set()) == {**ZERO, "keys": 1, "uuids": 1, "mails": 1, "urls": 1}


def test_jwt_counts_two_keys():
    assert summarize(find_hits_in_text(JWT), set()) == {**ZERO, "keys": 2}


def test_prefix_alone_or_inside_word_is_not_key():
    text = "sb_" + "secret_" + " 처럼 / " + "re" + "_`x` / " + "are" + "_you"
    assert summarize(find_hits_in_text(text), set())["keys"] == 0


def test_allowed_mails():
    allowed = ["x" + "@example.com", "x" + "@sub.example.com", "noreply" + "@mail.pyeobom.help", "PYEOBOM" + "@gmail.com"]
    assert summarize(find_hits_in_text(" ".join(allowed)), set())["mails"] == 0
    counted = ["other" + "@gmail.com", "x" + "@example.com.fake.test"]
    assert summarize(find_hits_in_text(" ".join(counted)), set())["mails"] == 2


def test_google_and_notion_urls():
    urls = [
        "https://docs." + "google.com/forms/d/x",
        "https://docs." + "google.com/spreadsheets/d/x",
        "https://docs." + "google.com/document/d/x",
        "https://forms." + "gle/x",
        "https://drive." + "google.com/file/d/x",
        "https://fake." + "notion" + ".site/p",
    ]
    assert summarize(find_hits_in_text("\n".join(urls)), set())["urls"] == 6
    slides = "https://docs." + "google.com/presentation/d/x"
    assert summarize(find_hits_in_text(slides), set())["urls"] == 0


# --- diff에서 세기 ---


def test_diff_counts_only_added_lines():
    diff = diff_of(removed=(f"{KEY_SB} {MAIL}",), context=(f"{UUID0} {NOTION}",))
    assert summarize(find_hits_in_diff(diff), set()) == ZERO


def test_diff_decorator_is_not_mail():
    assert summarize(find_hits_in_diff(diff_of("@" + "pytest.fixture")), set())["mails"] == 0


def test_diff_counts_added_line_starting_with_plusplus():
    diff = "diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -0,0 +1 @@\n" + "+++" + MAIL + "\n"
    assert summarize(find_hits_in_diff(diff), set())["mails"] == 1


def test_uuid_next_to_korean_counts():
    assert summarize(find_hits_in_text("아이디 " + UUID0 + "가 들어감"), set())["uuids"] == 1


def test_diff_line_with_unicode_line_separator_counts_rest():
    diff = diff_of("본문" + " " + MAIL)
    assert summarize(find_hits_in_diff(diff), set())["mails"] == 1


def test_diff_crlf_lines_still_counted():
    diff = "diff --git a/x b/x\r\n--- a/x\r\n+++ b/x\r\n@@ -0,0 +1 @@\r\n+" + MAIL + "\r\n"
    assert summarize(find_hits_in_diff(diff), set())["mails"] == 1


def test_utf16_or_nul_file_is_error(tmp_path, capsys):
    cases = {
        "le.md": b"\xff\xfe" + ("본문 " + MAIL).encode("utf-16-le"),
        "be.md": b"\xfe\xff" + ("본문 " + MAIL).encode("utf-16-be"),
        "nul.md": ("본문 " + MAIL).encode("utf-8") + b"\x00",
    }
    for name, data in cases.items():
        src = tmp_path / name
        src.write_bytes(data)
        code, out, err = run(["--file", str(src), "--allow", str(tmp_path / "none.tsv")], capsys)
        assert code == 2, name
        assert "UTF-16이나 바이너리 글은 셀 수 없음" in err
        assert str(tmp_path) not in err


def test_utf16_stdin_is_error(monkeypatch, capsys, tmp_path):
    data = b"\xff\xfe" + ("본문 " + MAIL).encode("utf-16-le")
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(data), encoding="utf-8"))
    code, _, err = run(["--stdin", "--allow", str(tmp_path / "none.tsv")], capsys)
    assert code == 2
    assert "UTF-16이나 바이너리 글은 셀 수 없음" in err


def test_env_file_names():
    paths = [".env", "a/.env.local", "a/.env.example", "env.txt", "a/b.env"]
    assert summarize(env_file_hits(paths), set())["env_files"] == 2


# --- 출력 ---


def test_output_never_contains_values(tmp_path, capsys):
    src = tmp_path / "plan.md"
    src.write_text(f"{KEY_SB}\n{JWT}\n{UUID0}\n{MAIL}\n{NOTION}\n", encoding="utf-8")
    code, out, err = run(["--file", str(src)], capsys)
    assert code == 1
    for value in VALUES:
        assert value not in out and value not in err
    expected = {**ZERO, "keys": 3, "uuids": 1, "mails": 1, "urls": 1}
    lines = out.splitlines()
    assert lines[0] == format_summary(expected)
    assert lines[0].endswith("→ 걸림")
    assert json.loads(lines[1]) == expected


def test_print_hashes_prints_category_and_hash_only(tmp_path, capsys):
    src = tmp_path / "plan.md"
    src.write_text(f"{KEY_SB} {UUID0} {MAIL} {NOTION}\n", encoding="utf-8")
    code, out, err = run(["--file", str(src), "--print-hashes"], capsys)
    assert code == 1
    rest = out.splitlines()[2:]
    assert len(rest) == 4
    for line in rest:
        assert re.fullmatch(r"(env_files|keys|uuids|mails|urls)\t[0-9a-f]{64}", line)
    for value in VALUES:
        assert value not in out and value not in err


def test_pass_summary_says_pass(tmp_path, capsys):
    src = tmp_path / "plan.md"
    src.write_text("평범한 글\n", encoding="utf-8")
    code, out, _ = run(["--file", str(src), "--allow", str(tmp_path / "none.tsv")], capsys)
    assert code == 0
    assert out.splitlines()[0] == format_summary(ZERO)
    assert out.splitlines()[0].endswith("→ 통과")


# --- 승인 목록 ---


def test_allow_list_removes_hit(tmp_path, capsys):
    allow = tmp_path / "allow.tsv"
    allow.write_text(allow_line(MAIL), encoding="utf-8")
    src = tmp_path / "plan.md"
    src.write_text(MAIL + "\n", encoding="utf-8")
    code, out, _ = run(["--file", str(src), "--allow", str(allow)], capsys)
    assert code == 0
    assert counts_of(out) == {**ZERO, "mails": 0, "allowed": 1}


def test_allow_value_is_whole_key_run(tmp_path, capsys):
    allow = tmp_path / "allow.tsv"
    allow.write_text(allow_line(KEY_SB), encoding="utf-8")
    src = tmp_path / "plan.md"
    src.write_text(f"{KEY_SB} {KEY_SB}X\n", encoding="utf-8")
    code, out, _ = run(["--file", str(src), "--allow", str(allow)], capsys)
    assert code == 1
    assert counts_of(out) == {**ZERO, "keys": 1, "allowed": 1}


def test_allow_value_is_whole_url_token(tmp_path, capsys):
    allow = tmp_path / "allow.tsv"
    allow.write_text(allow_line(NOTION), encoding="utf-8")
    other = "https://www." + "notion" + ".so/other-page"
    src = tmp_path / "plan.md"
    src.write_text(f"보기 ({NOTION}). 그리고 {other}\n", encoding="utf-8")
    code, out, _ = run(["--file", str(src), "--allow", str(allow)], capsys)
    assert code == 1
    assert counts_of(out) == {**ZERO, "urls": 1, "allowed": 1}


def test_allow_list_comments_blank_and_missing_file_ok(tmp_path):
    allow = tmp_path / "allow.tsv"
    allow.write_text("# 머리말\n\n" + allow_line(MAIL), encoding="utf-8")
    assert load_allow(allow) == {sha256_hex(MAIL)}
    assert load_allow(tmp_path / "없음.tsv") == set()


def test_repo_allow_file_has_header_only_and_loads():
    allow = ROOT / "scripts" / "push_check_allow.tsv"
    assert load_allow(allow) == set()
    assert allow.read_bytes().startswith("# push 전 점검 승인 목록".encode("utf-8"))
    lines = allow.read_text(encoding="utf-8").splitlines()
    assert lines[3] == (
        "# 해시는 승인받은 가짜 값을 하나씩 직접 구해(python -c 로 hashlib.sha256) --print-hashes 출력에 있는지"
        " 맞춰 본 뒤 더한다. 출력된 해시를 한꺼번에 모두 더하지 않는다."
    )


def test_allow_list_malformed_is_error(tmp_path, capsys):
    allow = tmp_path / "allow.tsv"
    allow.write_text(allow_line(MAIL) + "nothex\tb\t2026-12-04\t이유\n", encoding="utf-8")
    src = tmp_path / "plan.md"
    src.write_text("평범한 글\n", encoding="utf-8")
    code, out, err = run(["--file", str(src), "--allow", str(allow)], capsys)
    assert code == 2
    assert "2번째 줄" in err
    assert "nothex" not in err and "nothex" not in out


def test_allow_path_unreadable_is_error(tmp_path, capsys):
    src = tmp_path / "plan.md"
    src.write_text("평범한 글\n", encoding="utf-8")
    code, out, err = run(["--file", str(src), "--allow", str(tmp_path)], capsys)
    assert code == 2
    assert str(tmp_path) not in out and str(tmp_path) not in err
    assert tmp_path.name not in out and tmp_path.name not in err


def test_unexpected_error_exits_2(monkeypatch, capsys):
    def boom(text):
        raise RuntimeError("비밀-글자")

    monkeypatch.setattr(push_check, "find_hits_in_text", boom)
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO("평범한 글\n".encode("utf-8")), encoding="utf-8"))
    code, out, err = run(["--stdin"], capsys)
    assert code == 2
    assert "비밀-글자" not in err and "비밀-글자" not in out
    assert "RuntimeError" in err


# --- GitHub PR 본문(이벤트 파일) ---


def write_event(tmp_path, monkeypatch, content: str):
    event = tmp_path / "event.json"
    event.write_text(content, encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    return event


def test_github_pr_body_reads_event_file(tmp_path, monkeypatch, capsys):
    write_event(tmp_path, monkeypatch, json.dumps({"pull_request": {"body": "본문 " + MAIL}}, ensure_ascii=False))
    code, out, err = run(["--github-pr-body", "--allow", str(tmp_path / "none.tsv")], capsys)
    assert code == 1
    assert counts_of(out) == {**ZERO, "mails": 1}
    assert MAIL not in out and MAIL not in err


def test_github_pr_body_null_is_zero(tmp_path, monkeypatch, capsys):
    write_event(tmp_path, monkeypatch, json.dumps({"pull_request": {"body": None}}))
    code, out, _ = run(["--github-pr-body", "--allow", str(tmp_path / "none.tsv")], capsys)
    assert code == 0
    assert counts_of(out) == ZERO


def test_github_pr_body_errors_exit_2(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_EVENT_PATH", raising=False)
    cases = [None, "{깨진 json", json.dumps({"action": "opened"})]
    for content in cases:
        if content is not None:
            write_event(tmp_path, monkeypatch, content)
        code, out, err = run(["--github-pr-body", "--allow", str(tmp_path / "none.tsv")], capsys)
        assert code == 2
        assert str(tmp_path) not in err and tmp_path.name not in err


# --- git 저장소 (monkeypatch.chdir 뒤 main) ---


def test_diff_mode_counts_branch_commits_only(git_repo, monkeypatch, capsys):
    git_repo.commit_file("old.md", MAIL + "\n")
    git_repo.git("update-ref", "refs/remotes/origin/main", "HEAD")
    git_repo.git("switch", "-q", "-c", "feat/x")
    git_repo.commit_file("new.md", UUID0 + "\n")
    monkeypatch.chdir(git_repo.path)
    code, out, _ = run(["--diff", "origin/main"], capsys)
    assert code == 1
    assert counts_of(out) == {**ZERO, "uuids": 1}


def test_env_file_by_rename_counts(git_repo, monkeypatch, capsys):
    git_repo.commit_file("notes.txt", "메모\n")
    git_repo.git("update-ref", "refs/remotes/origin/main", "HEAD")
    git_repo.git("switch", "-q", "-c", "feat/x")
    git_repo.git("mv", "notes.txt", ".env")
    git_repo.git("commit", "-q", "-m", "mv")
    monkeypatch.chdir(git_repo.path)
    code, out, _ = run(["--diff", "origin/main"], capsys)
    assert code == 1
    assert counts_of(out)["env_files"] == 1


def test_empty_env_counts_example_does_not(git_repo, monkeypatch, capsys):
    git_repo.git("switch", "-q", "-c", "feat/x")
    git_repo.commit_file(".env.local", "")
    git_repo.commit_file(".env.example", "")
    monkeypatch.chdir(git_repo.path)
    code, out, _ = run(["--diff", "origin/main"], capsys)
    assert code == 1
    assert counts_of(out) == {**ZERO, "env_files": 1}


def test_env_in_korean_folder_and_korean_content(git_repo, monkeypatch, capsys):
    git_repo.git("switch", "-q", "-c", "feat/x")
    git_repo.commit_file("설정/.env", "한글 " + MAIL + "\n")
    monkeypatch.chdir(git_repo.path)
    code, out, _ = run(["--diff", "origin/main"], capsys)
    assert code == 1
    assert counts_of(out) == {**ZERO, "env_files": 1, "mails": 1}


def test_head_option_diffs_given_range(git_repo, monkeypatch, capsys):
    a = git_repo.git("rev-parse", "HEAD").strip()
    b = git_repo.commit_file("b.md", MAIL + "\n")
    git_repo.commit_file("c.md", UUID0 + "\n")
    monkeypatch.chdir(git_repo.path)
    code, out, _ = run(["--diff", a, "--head", b], capsys)
    assert code == 1
    assert counts_of(out) == {**ZERO, "mails": 1}


def test_missing_base_is_error(git_repo, monkeypatch, capsys):
    monkeypatch.chdir(git_repo.path)
    code, _, err = run(["--diff", "origin/없음"], capsys)
    assert code == 2
    assert err


# --- 문법 ---


def test_scripts_parse_with_python_312_grammar():
    files = sorted((ROOT / "scripts").rglob("*.py"))
    assert files
    for path in files:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 12))
