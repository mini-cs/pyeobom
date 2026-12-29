import json
import re
from dataclasses import dataclass

from app.retrieval.search import Chunk

GUIDE_WARNING = "공용 콘텐츠라 모델에 따라 다를 수 있어요"
NOT_FOUND_MESSAGE = "설명서에서 찾지 못했어요. 공식 고객센터에 문의해 보세요."
MAX_QUOTE = 150  # 화면에 원문 통째 노출 금지(인용 150자 이내)
MIN_JOINED = 10  # 이어 붙인 인용에서 붙어 있는 묶음마다 필요한 글자 수(공백 포함)
GAP = " … "  # 건너뛴 자리에 넣어 붙어 있는 글이 아님을 보인다
BULLET = re.compile(r"[•·※]\s*")
NUMBER = re.compile(r"\d+\.(?!\d)|\d+\)|\(\d+\)|[①-⑳]")  # 숫자만으로는 번호로 보지 않는다("40 ℃ …"로 넘어간 줄)


@dataclass
class Citation:
    doc_id: str
    doc_type: str
    title: str
    page: int | None
    url: str
    quote: str

    @property
    def ref(self) -> str:
        return f"manual:{self.page}" if self.doc_type == "manual" else f"guide:{self.doc_id}"


@dataclass
class Answer:
    found: bool
    answer: str
    citations: list[Citation]


def _squash(text: str) -> str:
    return " ".join(text.split())


def _edges(content: str) -> tuple[set[int], set[int]]:
    """건너뛴 뒤 시작할 수 있는 자리와, 건너뛰기 전에 끝날 수 있는 자리(공백을 정리한 글 기준)."""
    starts, ends = set(), set()
    pos, blank = 0, False  # 이 줄이 시작하는 자리, 앞에 빈 줄이 있었는지
    for line in map(_squash, content.split("\n")):
        if not line:
            blank = True
            continue
        bullet = BULLET.match(line)
        starts.add(pos)
        if bullet:
            starts.add(pos + bullet.end())
        if blank or bullet or NUMBER.match(line):
            ends.add(pos - 1)
        for m in re.finditer(r"[.!?](?=\s|$)", line):
            starts.add(pos + m.end() + 1)
            if not line[:m.start()].rsplit(" ", 1)[-1].isdigit():  # 번호 "1."의 점은 문장 끝이 아니다
                ends.add(pos + m.end())
        pos, blank = pos + len(line) + 1, False
    return starts, ends


def quote_to_show(quote: str, content: str) -> str | None:
    """화면에 나갈 인용. 조각에 그대로 있으면 그대로, 떨어진 문장을 이어 붙였으면 건너뛴 자리에 GAP을 넣는다. 아니면 None.

    건너뛸 수 있는 자리와 글자 수는 결정기록 054의 규칙이다.
    """
    text = _squash(content)
    if _squash(quote) in text:
        return quote
    parts = [_squash(p) for p in re.split(r"(?<=[.!?])\s+|\n", quote) if p.strip()]
    starts, ends = _edges(content)
    # reach[i] = (앞의 부분 i개를 놓았을 때 가장 앞선 끝 자리, 그때의 묶음들). 묶음 수를 하나씩 늘려 건너뛰기가 가장 적은 것을 찾는다
    reach = {0: (-2, [])}
    while reach:
        longer = {}
        for i, (end, groups) in reach.items():
            for j in range(i + 1, len(parts) + 1):
                group = " ".join(parts[i:j])
                at = text.find(group, end + 2)  # 바로 붙은 자리(end + 1)는 건너뛴 것이 아니다
                if at < 0:
                    break  # 더 길게 묶어도 없다
                if len(group) < MIN_JOINED:
                    continue
                while at >= 0 and ((i and at not in starts) or (j < len(parts) and at + len(group) not in ends)):
                    at = text.find(group, at + 1)
                if at >= 0 and (j not in longer or at + len(group) < longer[j][0]):
                    longer[j] = (at + len(group), groups + [group])
        if len(parts) in longer:
            shown = GAP.join(longer[len(parts)][1])
            return shown if len(shown) <= MAX_QUOTE else None
        reach = longer
    return None


def parse_and_verify(raw: str, chunks: list[Chunk]) -> Answer | None:
    """AI 출력을 읽고, 인용이 실제로 검색된 조각에 있는지 확인한다. 하나라도 어긋나면 None."""
    raw = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("found"), bool):
        return None
    if not data["found"]:
        return Answer(False, NOT_FOUND_MESSAGE, [])
    answer, cited = data.get("answer"), data.get("citations")
    if not isinstance(answer, str) or not answer.strip() or not isinstance(cited, list) or not cited:
        return None
    by_id = {c.id: c for c in chunks}
    citations = []
    for item in cited:
        chunk = by_id.get(item.get("chunk_id")) if isinstance(item, dict) else None
        quote = item.get("quote") if chunk else None
        if not isinstance(quote, str) or not quote.strip() or len(quote) > MAX_QUOTE:
            return None
        quote = quote_to_show(quote, chunk.content)
        if quote is None:
            return None  # 지어낸 인용
        citations.append(Citation(chunk.doc_id, chunk.doc_type, chunk.title, chunk.page, chunk.source_url, quote))
    return Answer(True, answer.strip(), citations)
