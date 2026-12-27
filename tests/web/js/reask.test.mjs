import test from "node:test";
import assert from "node:assert/strict";
import { mergePicked, replaceTurn, ro, searchedQuestion, withRo } from "../../../public/js/reask.js";

const turn = (q, kind = "not_found", extra = {}) => ({ question_masked: q, rewritten_question: null, answer: `답 ${q}`, found: kind === "answer", citations: [], kind, ...extra });

test("withRo: 받침", () => {
  for (const [word, want] of [["제습", "제습으로"], ["살균", "살균으로"], ["통풍로", "통풍로로"], ["겨울", "겨울로"], ["UV", "UV(으)로"], ["코스 2", "코스 2(으)로"]]) {
    assert.equal(withRo(word), want);
  }
  assert.equal(ro("제습"), "으로");
});

test("searchedQuestion: 바뀐 질문이 있으면 그것", () => {
  assert.equal(searchedQuestion(turn("그건요?", "not_found", { rewritten_question: "제습은 어떻게 해요?" })), "제습은 어떻게 해요?");
  assert.equal(searchedQuestion(turn("제습은요?")), "제습은요?");
});

test("mergePicked는 원래 질문을 지킨다", () => {
  const before = turn("그건요?", "not_found", { rewritten_question: "습기는 어떻게 빼요?" });
  const data = { found: true, answer: "새 답", citations: [{ page: 3 }], official_url: "u", latency_ms: 1, pii_masked: false, question_masked: "습기는 어떻게 빼요?", rewritten_question: null, reason: null, picked_term: "제습" };
  assert.deepEqual(mergePicked(before, data), { question_masked: "그건요?", rewritten_question: "습기는 어떻게 빼요?", answer: "새 답", found: true, citations: [{ page: 3 }], kind: "answer", picked_term: "제습" });
  const { picked_term, ...unused } = data;  // 서버가 낱말을 쓰지 않았으면 그 값이 없다
  assert.ok(!("picked_term" in mergePicked(before, unused)));
});

test("replaceTurn은 마지막 not_found 하나만 바꾼다", () => {
  const before = turn("같은 질문");
  const after = turn("같은 질문", "answer", { picked_term: "제습" });
  const turns = [turn("같은 질문"), turn("같은 질문"), turn("같은 질문", "answer"), turn("다른 질문")];
  assert.deepEqual(replaceTurn(turns, before, after), [turns[0], after, turns[2], turns[3]]);
  assert.deepEqual(turns[1], before);  // 받은 배열은 그대로
  const none = [turn("다른 질문"), undefined];
  assert.deepEqual(replaceTurn(none, before, after), none);
});
