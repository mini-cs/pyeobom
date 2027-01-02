import test from "node:test";
import assert from "node:assert/strict";
import { displayQuestion, fitSize, growBox, minutesLeft, PhotoError, scaleBox, sendPhoto, tapBox, typedQuestion, unlockTime } from "../../../public/js/photo.js";

test("fitSize: 긴 변 1024, 비율 그대로, 작은 사진은 그대로", () => {
  assert.deepEqual(fitSize(4032, 3024), { width: 1024, height: 768 });
  assert.deepEqual(fitSize(3024, 4032), { width: 768, height: 1024 });
  assert.deepEqual(fitSize(1024, 1024), { width: 1024, height: 1024 });
  assert.deepEqual(fitSize(300, 200), { width: 300, height: 200 });
  assert.deepEqual(fitSize(20000, 5), { width: 1024, height: 1 });  // 0이 되지 않는다
  assert.deepEqual(fitSize(200, 100, 50), { width: 50, height: 25 });
});

test("growBox: 네모의 10%와 사진의 2% 가운데 큰 쪽만큼 넓히고 사진 밖은 잘라 낸다", () => {
  const near = (box, wanted) => box.forEach((v, i) => assert.ok(Math.abs(v - wanted[i]) < 1e-9, `${box}`));
  near(growBox([0.3, 0.4, 0.7, 0.6]), [0.26, 0.38, 0.74, 0.62]);  // 너비 0.4의 10%, 높이 0.2의 10%
  near(growBox([0.5, 0.5, 0.6, 0.55]), [0.48, 0.48, 0.62, 0.57]);  // 작은 네모는 2%
  near(growBox([0.01, 0, 1, 0.995]), [0, 0, 1, 1]);
});

test("tapBox: 누른 곳이 가운데, 너비 60% · 높이 40%, 세로 사진은 높이를 줄인다", () => {
  const near = (box, wanted) => box.forEach((v, i) => assert.ok(Math.abs(v - wanted[i]) < 1e-9, `${box}`));
  near(tapBox([0.5, 0.5], 4 / 3), [0.2, 0.3, 0.8, 0.7]);
  near(tapBox([0.5, 0.5], 1), [0.2, 0.3, 0.8, 0.7]);
  near(tapBox([0.5, 0.5], 3 / 4), [0.2, 0.35, 0.8, 0.65]);
  near(tapBox([0.5, 0.5], 4 / 3, 160), [0.02, 0.18, 0.98, 0.82]);
  near(tapBox([0.5, 0.5], 4 / 3, 40), [0.38, 0.42, 0.62, 0.58]);
  near(tapBox([0, 0], 4 / 3), [0, 0, 0.6, 0.4]);  // 가장자리에서는 안쪽으로 밀어 크기를 지킨다
  near(tapBox([1, 1], 4 / 3), [0.4, 0.6, 1, 1]);
});

test("scaleBox: 처음 크기의 20%씩, 40%에서 160%까지", () => {
  assert.deepEqual([scaleBox(100, 1), scaleBox(100, -1), scaleBox(160, 1), scaleBox(40, -1), scaleBox(140, 1)], [120, 80, 160, 40, 160]);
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

const MINUTE = 60_000;
const NOW = 1_800_000_000_000;

test("unlockTime: Retry-After가 1 ~ 600의 정수면 그 값", () => {
  for (const seconds of [1, 420, 600]) assert.equal(unlockTime(String(seconds), [], NOW), NOW + seconds * 1000);
});

test("unlockTime: Retry-After가 없거나 이상하면 받은 답의 시각으로", () => {
  const five = [9, 8, 6, 4, 1].map((ago) => NOW - ago * MINUTE);
  for (const header of [null, "", "0", "601", "-5", "1.5", "7m", "1e2", "Wed, 21 Oct 2026 07:28:00 GMT"]) {
    assert.equal(unlockTime(header, five, NOW), NOW + MINUTE);  // 다섯 개: 뒤에서 다섯 번째(9분 전) + 10분
    assert.equal(unlockTime(header, five.slice(1), NOW), NOW + 10 * MINUTE);  // 네 개: 지금 + 10분
    assert.equal(unlockTime(header, [], NOW), NOW + 10 * MINUTE);
  }
  assert.equal(unlockTime(null, [NOW - 9.5 * MINUTE, ...five], NOW), NOW + MINUTE);  // 여섯 개여도 뒤에서 다섯 번째
  assert.equal(unlockTime(null, [NOW - 10 * MINUTE, ...five.slice(1)], NOW), NOW + 10 * MINUTE);  // 10분이 지난 것은 세지 않는다
});

test("minutesLeft: 올림, 가장 작은 값은 1", () => {
  assert.deepEqual([1, 59_999, MINUTE, MINUTE + 1, 10 * MINUTE].map((ms) => minutesLeft(NOW + ms, NOW)), [1, 1, 1, 2, 10]);
  assert.equal(minutesLeft(NOW - 5, NOW), 1);
});

test("sendPhoto: 429면 풀리는 시각을 주고, 429가 아닌 답을 받은 시각만 센다", async (t) => {
  t.mock.timers.enable({ apis: ["Date"], now: NOW });
  const limited = (headers) => failure(() => new Response("<html>", { status: 429, headers }));
  assert.equal((await limited({ "Retry-After": "420" })).until, NOW + 420_000);
  await withFetch(() => Response.json({ status: "listed" }), () => sendPhoto(blob, { kind: "display" }));
  t.mock.timers.setTime(NOW + 3 * MINUTE);
  await failure(() => new Response("<html>", { status: 502 }));  // 오류 답도 횟수에 든다
  await failure(() => { throw new TypeError("network"); });  // 답을 받지 못한 것은 세지 않는다
  for (let i = 0; i < 2; i += 1) await failure(() => Response.json({}, { status: 400 }));
  assert.equal((await limited()).until, NOW + 13 * MINUTE);  // 네 개
  await withFetch(() => Response.json({ status: "listed" }), () => sendPhoto(blob, { kind: "display" }));
  assert.equal((await limited()).until, NOW + 10 * MINUTE);  // 다섯 개: 첫 답 + 10분
});
