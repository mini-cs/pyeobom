// 되묻기(v4.1) 계산: 화면(DOM)에 닿지 않는다. 그리기와 요청은 app.js가 한다
import { toStoredTurn } from "./store.js";

// 조사 "(으)로": 받침이 없거나 ㄹ이면 "로", 다른 받침이면 "으로". 한글로 끝나지 않으면 읽는 소리를 몰라 "(으)로"
export function ro(word) {
  const code = word.charCodeAt(word.length - 1) - 0xac00;
  if (!(code >= 0 && code <= 0xd7a3 - 0xac00)) return "(으)로";
  const final = code % 28;
  return final === 0 || final === 8 ? "로" : "으로";
}

export const withRo = (word) => word + ro(word);

// 서버가 실제로 검색에 쓴 질문. 앞 대화로 바뀐 질문이 있으면 그것
export const searchedQuestion = (turn) => turn.rewritten_question ?? turn.question_masked;

// 고른 낱말로 다시 받은 답을 원래 턴에 넣는다. 말풍선(가린 질문)과 바뀐 질문은 원래 턴의 것을 지킨다
export function mergePicked(turn, data) {
  return { ...toStoredTurn(data), question_masked: turn.question_masked, rewritten_question: turn.rewritten_question };
}

// 뒤에서부터 같은 질문의 못 찾은 턴 하나만 바꾼다. 없으면 그대로
export function replaceTurn(turns, before, after) {
  const i = turns.findLastIndex((t) => t?.kind === "not_found" && t.question_masked === before.question_masked);
  return turns.map((t, j) => (j === i ? after : t));
}
