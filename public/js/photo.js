// 사진으로 묻기(v4.2): 사진을 줄여 JPEG로 다시 만들고(위치 같은 사진 정보가 이때 빠진다) 서버에 보낸다. 화면(DOM 그리기)은 app.js가 한다
const MAX_SIDE = 1024;  // 결정기록 052
export const LABEL_MAX_SIDE = 2576;  // 라벨은 글자가 작게 찍혀 크게 보낸다(결정기록 053)
const MAX_BYTES = 2 * 1024 * 1024;  // 서버 상한(app/photo/routes.py)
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

export async function shrinkPhoto(file, max = MAX_SIDE) {
  try {
    const image = await decode(file);
    const { width, height } = fitSize(image.naturalWidth ?? image.width, image.naturalHeight ?? image.height, max);
    const canvas = Object.assign(document.createElement("canvas"), { width, height });
    const context = canvas.getContext("2d");
    context.imageSmoothingQuality = "high";  // 크기를 정할 때 잰 사진과 같은 방식
    context.fillStyle = "white";  // JPEG에는 비치는 곳이 없어, 비치는 PNG가 검게 나오지 않게
    context.fillRect(0, 0, width, height);
    context.drawImage(image, 0, 0, width, height);
    image.close?.();  // 풀어 놓은 큰 사진을 바로 놓아준다(ImageBitmap만)
    const jpeg = (quality) => new Promise((resolve) => { canvas.toBlob(resolve, "image/jpeg", quality); });
    let blob = await jpeg(0.85);
    if (blob?.size > MAX_BYTES) blob = await jpeg(0.7);
    if (blob?.type === "image/jpeg") return blob;
  } catch { /* 풀지 못한 사진은 아래 안내로 */ }
  throw new PhotoError("open");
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
