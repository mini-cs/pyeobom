import test from "node:test";
import assert from "node:assert/strict";
import { displayQuestion, fitSize, PhotoError, sendPhoto, typedQuestion } from "../../../public/js/photo.js";

test("fitSize: 긴 변 1024, 비율 그대로, 작은 사진은 그대로", () => {
  assert.deepEqual(fitSize(4032, 3024), { width: 1024, height: 768 });
  assert.deepEqual(fitSize(3024, 4032), { width: 768, height: 1024 });
  assert.deepEqual(fitSize(1024, 1024), { width: 1024, height: 1024 });
  assert.deepEqual(fitSize(300, 200), { width: 300, height: 200 });
  assert.deepEqual(fitSize(20000, 5), { width: 1024, height: 1 });  // 0이 되지 않는다
  assert.deepEqual(fitSize(200, 100, 50), { width: 50, height: 25 });
});

test("displayQuestion: 코드와 문장", () => {
  assert.equal(displayQuestion("5C", "code"), "표시창에 5C 표시가 떠요");
  assert.equal(displayQuestion("필터를 확인하세요", "sentence"), '표시창에 "필터를 확인하세요" 표시가 떠요');
});

test("typedQuestion: 짧은 영문·숫자는 코드, 나머지는 문장, 빈칸은 없음", () => {
  assert.equal(typedQuestion(" 5 c "), "표시창에 5C 표시가 떠요");
  assert.equal(typedQuestion("CH237"), "표시창에 CH237 표시가 떠요");
  assert.equal(typedQuestion("필터를   확인"), '표시창에 "필터를 확인" 표시가 떠요');
  assert.equal(typedQuestion("CLEAN FILTER"), '표시창에 "CLEAN FILTER" 표시가 떠요');
  assert.equal(typedQuestion("  "), "");
});

const withFetch = async (reply, run) => {
  const before = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url, init) => { calls.push({ url, ...init }); return reply(); };
  try { return [await run(), calls]; } finally { globalThis.fetch = before; }
};
const blob = new Blob(["x"], { type: "image/jpeg" });
const failure = (reply) => withFetch(reply, () => sendPhoto(blob, { kind: "label" }).then(() => null, (e) => e)).then(([e]) => e);

test("sendPhoto: 종류와 모델은 주소로, 사진은 본문으로", async () => {
  const ok = { kind: "display", status: "listed", text: "5C" };
  const [data, [call]] = await withFetch(() => Response.json(ok), () => sendPhoto(blob, { kind: "display", modelId: "washer-lg-fx25" }));
  assert.deepEqual(data, ok);
  assert.equal(call.url, "/api/ask/photo?kind=display&model_id=washer-lg-fx25");
  assert.deepEqual([call.method, call.body, call.headers], ["POST", blob, { "Content-Type": "image/jpeg" }]);
  const [, [label]] = await withFetch(() => Response.json(ok), () => sendPhoto(blob, { kind: "label" }));
  assert.equal(label.url, "/api/ask/photo?kind=label");
});

test("sendPhoto: 오류마다 까닭과 안내", async () => {
  const busy = await failure(() => new Response("<html>", { status: 429 }));
  assert.ok(busy instanceof PhotoError);
  assert.deepEqual([busy.reason, busy.message], ["busy", "잠깐 뒤에 다시 시도해 주세요"]);
  const invalid = await failure(() => Response.json({ error_code: "PHOTO_INVALID", message: "가짜 안내" }, { status: 400 }));
  assert.deepEqual([invalid.reason, invalid.message], ["open", "가짜 안내"]);
  const late = await failure(() => Response.json({ error_code: "AI_TIMEOUT", message: "가짜 늦음" }, { status: 504 }));
  assert.deepEqual([late.reason, late.message], ["failed", "가짜 늦음"]);
  for (const reply of [() => { throw new TypeError("network"); }, () => new Response("<html>", { status: 502 }), () => new Response("<html>")]) {
    const e = await failure(reply);
    assert.deepEqual([e.reason, e.message], ["failed", "일시적인 문제가 생겼어요. 잠시 후 다시 시도해 주세요"]);
  }
});
