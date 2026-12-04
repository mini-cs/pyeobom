import subprocess
from pathlib import Path

import pytest


class GitRepo:
    """테스트용 임시 git 저장소. main에 첫 커밋 하나, origin/main은 그 커밋."""

    def __init__(self, path: Path):
        self.path = path

    def git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", "-c", "user.name=test", "-c", "user.email=test@example.com", *args],
            cwd=self.path,
            capture_output=True,
            check=True,
        )
        return result.stdout.decode("utf-8", errors="replace")

    def commit_file(self, rel: str, content: str, message: str = "c") -> str:
        target = self.path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode("utf-8"))
        self.git("add", "--", rel)
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD").strip()


@pytest.fixture
def git_repo(tmp_path) -> GitRepo:
    repo = GitRepo(tmp_path / "repo")
    repo.path.mkdir()
    repo.git("init", "-q", "-b", "main")
    # Git for Windows 시스템 설정의 줄 끝 바꾸기를 끈다(테스트 결과가 컴퓨터마다 달라지지 않게)
    repo.git("config", "core.autocrlf", "false")
    repo.commit_file("README.md", "init\n")
    repo.git("update-ref", "refs/remotes/origin/main", "HEAD")
    return repo
