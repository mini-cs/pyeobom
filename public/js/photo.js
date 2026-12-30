// 사진으로 묻기(v4.2): 사진을 줄여 JPEG로 다시 만들고(위치 같은 사진 정보가 이때 빠진다) 서버에 보낸다. 화면(DOM 그리기)은 app.js가 한다
const MAX_SIDE = 1024;  // 결정기록 052
export const LABEL_MAX_SIDE = 2576;  // 라벨은 글자가 작게 찍혀 크게 보낸다(결정기록 053)
const MAX_BYTES = 2 * 1024 * 1024;  // 서버 상한(app/photo/routes.py)
const FIND_SIDE = 768;  // 자리 찾기에 보내는 흐린 사진의 긴 변
export const BUSY = "잠깐 뒤에 다시 시도해 주세요";  // 횟수 제한(429). 방화벽이 막은 답은 JSON이 아니라 안내 글이 없다
const LIMIT = 5;  // 사진은 10분에 5번까지(계획 Task 8 Step 2-1)
const LIMIT_MS = 10 * 60_000;
let answered = [];  // 429가 아닌 답을 받은 시각(마지막 5개). 메모리에만 둔다
const MESSAGES = {
  open: "이 사진은 열 수 없어요. 다른 사진을 골라 주세요",
  busy: BUSY,
  failed: "일시적인 문제가 생겼어요. 잠시 후 다시 시도해 주세요",
};

// 다시 읽을 수 있는 시각. Retry-After가 1 ~ 600의 정수가 아니면 받은 답의 시각(times)으로 정한다
export function unlockTime(retryAfter, times, now) {
  const seconds = /^\d{1,3}$/.test(retryAfter ?? "") ? Number(retryAfter) : 0;
  if (seconds >= 1 && seconds <= 600) return now + seconds * 1000;
  return (times.filter((t) => t > now - LIMIT_MS).at(-LIMIT) ?? now) + LIMIT_MS;
}

export const minutesLeft = (until, now) => Math.max(1, Math.ceil((until - now) / 60_000));

// reason: open(다른 사진이 필요함) · busy(횟수 제한. until은 풀리는 시각) · failed(그 밖. 같은 사진으로 다시 해 볼 수 있음)
export class PhotoError extends Error {
  constructor(reason, message) {
    super(message || MESSAGES[reason]);
    this.reason = reason;
  }
}

export function fitSize(width, height, max = MAX_SIDE) {  // 작은 사진은 키우지 않는다
  const scale = Math.min(1, max / Math.max(width, height));
  return { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)) };
}

async function decode(file) {
  try {
    return await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch { /* createImageBitmap이 못 여는 사진은 <img>로 한 번 더 */ }
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    return img;
  } finally {
    URL.revokeObjectURL(url);
  }
}

// 그림의 한 네모([왼쪽, 위, 오른쪽, 아래] 픽셀)를 width × height로 그린 canvas
function draw(image, [left, top, right, bottom], { width, height }) {
  const canvas = Object.assign(document.createElement("canvas"), { width, height });
  const context = canvas.getContext("2d");
  context.imageSmoothingQuality = "high";  // 크기를 정할 때 잰 사진과 같은 방식
  context.fillStyle = "white";  // JPEG에는 비치는 곳이 없어, 비치는 PNG가 검게 나오지 않게
  context.fillRect(0, 0, width, height);
  if (image instanceof HTMLImageElement) {  // webkit은 <img>의 네모를 세우기 전 자리로 읽어 다른 곳을 자른다. 전체를 밀어 그리면 맞다
    const [x, y] = [width / (right - left), height / (bottom - top)];
    context.drawImage(image, -left * x, -top * y, image.naturalWidth * x, image.naturalHeight * y);
  } else {
    context.drawImage(image, left, top, right - left, bottom - top, 0, 0, width, height);
  }
  return canvas;
}

// 사진을 풀어 make(그림, 너비, 높이)가 그린 canvas를 JPEG로 만든다
async function remake(file, make) {
  try {
    const image = await decode(file);
    const canvas = make(image, image.naturalWidth ?? image.width, image.naturalHeight ?? image.height);
    image.close?.();  // 풀어 놓은 큰 사진을 바로 놓아준다(ImageBitmap만)
    const jpeg = (quality) => new Promise((resolve) => { canvas.toBlob(resolve, "image/jpeg", quality); });
    let blob = await jpeg(0.85);
    if (blob?.size > MAX_BYTES) blob = await jpeg(0.7);
    if (blob?.type === "image/jpeg") return blob;
  } catch { /* 풀지 못한 사진은 아래 안내로 */ }
  throw new PhotoError("open");
}

export const shrinkPhoto = (file, max = MAX_SIDE) => remake(file, (image, w, h) => draw(image, [0, 0, w, h], fitSize(w, h, max)));

// 자리 찾기에 보낼 흐린 사진(지금 화면은 쓰지 않는다. 재는 도구 measure/photo_box.py만 부른다): 긴 변을 side까지 줄여 자세한 것을 버린 뒤 768로 다시 키운다
export const blurPhoto = (file, side) => remake(file, (image, w, h) => {
  let small = image;
  let size = { width: w, height: h };
  while (Math.max(size.width, size.height) > side) {  // 한 번에 크게 줄이면 점을 골라 뽑는 브라우저가 있어, 절반씩 줄여 고르게 섞는다
    const next = fitSize(w, h, Math.max(side, Math.ceil(Math.max(size.width, size.height) / 2)));
    small = draw(small, [0, 0, size.width, size.height], next);
    size = next;
  }
  const scale = FIND_SIDE / Math.max(w, h);
  return draw(small, [0, 0, size.width, size.height],
    { width: Math.max(1, Math.round(w * scale)), height: Math.max(1, Math.round(h * scale)) });
});

// 네모는 똑바로 세운 사진에서의 비율 [왼쪽, 위, 오른쪽, 아래](0 ~ 1). 원본에서 먼저 자르고 줄인다
export const cropPhoto = (file, box, max = MAX_SIDE) => remake(file, (image, w, h) => {
  const left = Math.min(w - 1, Math.round(box[0] * w));
  const top = Math.min(h - 1, Math.round(box[1] * h));
  const right = Math.max(left + 1, Math.round(box[2] * w));
  const bottom = Math.max(top + 1, Math.round(box[3] * h));
  return draw(image, [left, top, right, bottom], fitSize(right - left, bottom - top, max));
});

// AI가 잡은 네모를 조금 넓힌다(위와 같이 재는 도구만 부른다): 네모의 10%와 사진의 2% 가운데 큰 쪽만큼. 사진 밖은 잘라 낸다
export function growBox([left, top, right, bottom]) {
  const x = Math.max((right - left) * 0.1, 0.02);
  const y = Math.max((bottom - top) * 0.1, 0.02);
  return [Math.max(0, left - x), Math.max(0, top - y), Math.min(1, right + x), Math.min(1, bottom + y)];
}

// 네모를 dx, dy(사진에 대한 비율)만큼 옮긴다. corner는 잡은 모서리의 자리([0 왼쪽 | 2 오른쪽, 1 위 | 3 아래]), null이면 통째로.
// 사진 밖으로 나가지 않고, min([너비, 높이])보다 작아지지 않는다
export function moveBox(box, corner, dx, dy, min) {
  const next = [...box];
  for (const [axis, by] of [dx, dy].entries()) {
    const [from, to] = [box[axis], box[axis + 2]];
    if (!corner) {
      const step = Math.min(Math.max(by, -from), 1 - to);
      next[axis] = from + step;
      next[axis + 2] = to + step;
      continue;
    }
    const least = Math.min(min[axis], to - from);
    if (corner[axis] === axis) next[axis] = Math.min(Math.max(from + by, 0), to - least);
    else next[axis + 2] = Math.max(Math.min(to + by, 1), from + least);
  }
  return next;
}

export async function sendPhoto(blob, { kind, modelId, signal }) {
  const query = new URLSearchParams({ kind, ...(modelId ? { model_id: modelId } : {}) });
  let res = null;
  let data = null;
  try {
    res = await fetch(`/api/ask/photo?${query}`, { method: "POST", headers: { "Content-Type": "image/jpeg" }, body: blob, signal });
    if (res.status !== 429) answered = [...answered, Date.now()].slice(-LIMIT);
    data = await res.json();
  } catch { /* 연결이 끊겼거나 JSON이 아닌 답(횟수 제한의 429 등)은 아래에서 */ }
  if (res?.status === 429) throw Object.assign(new PhotoError("busy"), { until: unlockTime(res.headers.get("Retry-After"), answered, Date.now()) });
  if (res?.ok && data?.status) return data;
  throw new PhotoError(res?.status >= 400 && res.status < 500 ? "open" : "failed", data?.message);
}

export const displayQuestion = (text, kind) => `표시창에 ${kind === "sentence" ? `"${text}"` : text} 표시가 떠요`;

// 사용자가 고쳐 적은 글자로 만든 질문. 빈칸이면 빈 글
export function typedQuestion(text) {
  const code = text.replace(/\s/g, "").toUpperCase();
  if (!code) return "";
  return /^[0-9A-Z]{1,5}$/.test(code) ? displayQuestion(code, "code") : displayQuestion(text.trim().replace(/\s+/g, " "), "sentence");
}
