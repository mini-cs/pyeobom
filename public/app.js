// 펴봄 화면 전환: ① 랜딩 → ② 카테고리 → ③ 모델 → ④ 채팅(# 주소, 브라우저 뒤로 가기), ☰ ⑤ 지난 대화 서랍. API 글자는 textContent로만 넣는다(XSS 방지).
import { deleteAllConversations, deleteConversation, loadConversations, makeTitle, saveConversation, toStoredTurn } from "./js/store.js";
import { buildHistory, shouldShowRewritten } from "./js/history.js";
import { EXAMPLES } from "./js/examples.js";
import { wheelToScroll } from "./js/wheel.js";
import { docLinks, evidenceLabel, groupCitations, offerText, warnings } from "./js/evidence.js";
import { parentHash } from "./js/nav.js";
import { mergePicked, replaceTurn, ro, searchedQuestion, withRo } from "./js/reask.js";
import { BUSY, cropPhoto, displayQuestion, LABEL_MAX_SIDE, minutesLeft, PhotoError, scaleBox, sendPhoto, shrinkPhoto, tapBox, typedQuestion } from "./js/photo.js";
import {
  findExistingModel, hasSavedLogin, LOGIN_REQUIRED, requestErrorMessage, requestRow, requestView, sortRequests, summarizeRequests,
  UNAVAILABLE, validateRequest,
} from "./js/request.js";
import { initAuth, isOtpCode, onAuthChange, signInMethod } from "./js/auth.js";

const MAX_LEN = 500;
const NETWORK_ERROR = "일시적인 문제가 생겼어요. 잠시 후 다시 시도해 주세요";
const MODELS_ERROR = "모델 목록을 불러오지 못했어요. 새로고침해 주세요";
const APPLIANCES = { washer: "세탁기", dryer: "건조기", aircon: "에어컨" };
const RECENT_LIMIT = { landing: 1, category: 3 };  // 설계 2절 ①·②, 계획 기본값 5

const $ = (id) => document.getElementById(id);
const ui = {
  topbar: $("topbar"), menu: $("drawer-open"), brand: $("brand"), newChat: $("new-chat"), tiles: $("tiles"), dots: $("tile-dots"),
  modelTitle: $("model-title"), modelCards: $("model-cards"), chatTitle: $("chat-title"),
  form: $("ask-form"), question: $("question"), counter: $("counter"), send: $("send"),
  formError: $("form-error"), pii: $("pii-note"), saveNote: $("save-note"), status: $("chat-status"),
  thread: $("thread"), suggestions: $("suggestions"), camera: $("photo-display-open"),
};
const PLACEHOLDER = ui.question.placeholder;

let busy = false;
let renderId = 0;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function icon(name) {
  const span = el("span", `icon icon-${name}`);
  span.setAttribute("aria-hidden", "true");
  return span;
}

function link(text, href) {
  const a = el("a", "doc-link", text);
  a.href = href;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}

function storage() {
  try { return window.localStorage; } catch { return null; }  // 쿠키 차단이면 접근만 해도 예외
}

const modelsReady = fetch("/api/models")
  .then((res) => { if (!res.ok) throw new Error(String(res.status)); return res.json(); })
  .catch(() => []);

// 공개 설정(켜진 기능)은 처음 필요할 때 한 번만 받는다. 받지 못하면 그때만 꺼진 것으로 보고, 다음에 다시 받는다
let configOnce = null;
const publicConfig = () => (configOnce ??= fetch("/api/public-config")
  .then((res) => { if (!res.ok) throw new Error(String(res.status)); return res.json(); })
  .catch(() => { configOnce = null; return {}; }));

// ── 주소 ──
function parseRoute(hash) {
  try {
    const [name, a, b] = hash.replace(/^#/, "").split("/").map(decodeURIComponent);
    if (name === "category") return { screen: "category" };
    if (name === "model" && APPLIANCES[a]) return { screen: "model", appliance: a };
    if (name === "request" && APPLIANCES[a]) return { screen: "request", appliance: a };
    if (name === "chat" && a) return { screen: "chat", modelId: a, conversationId: b };
    if (name === "requests") return { screen: "requests" };
  } catch { /* 잘못된 % 표기는 랜딩으로 */ }
  return { screen: "landing" };
}

const heading = (name) => (name === "chat" ? ui.chatTitle : document.querySelector(`[data-screen="${name}"] h1`));

function show(name, focus) {
  for (const s of document.querySelectorAll(".screen")) s.hidden = s.dataset.screen !== name;
  ui.topbar.hidden = name === "landing";
  const chat = name === "chat";
  ui.brand.hidden = chat;
  ui.chatTitle.hidden = !chat;
  ui.newChat.hidden = !chat;
  if (focus) {
    window.scrollTo(0, 0);
    heading(name).focus();
  }
}

// 화면은 바로 바꾸고, 모델 목록이 필요한 부분은 받은 뒤 채운다
async function render(focus) {
  const id = ++renderId;
  const route = parseRoute(location.hash);
  if (route.screen === "model") {
    ui.modelTitle.textContent = `${APPLIANCES[route.appliance]} 모델을 골라 주세요`;
    ui.modelCards.replaceChildren();
    $("no-model-error").hidden = true;
  }
  if (route.screen === "request") prepareRequest(route.appliance);
  if (route.screen === "requests") clearRequests();
  resetLabel();  // 화면을 옮기면 읽던 라벨 사진은 버린다
  show(route.screen, focus);
  if (route.screen === "category") showLabelCard();
  if (route.screen === "category") updateDots();
  const models = await modelsReady;
  if (id !== renderId) return;  // 그사이 다른 화면으로 옮겼으면 버린다
  if (route.screen === "landing" || route.screen === "category") {
    renderRecent($(`${route.screen}-recent`), RECENT_LIMIT[route.screen], models);
    if (route.screen === "landing") renderLandingRequests(id);
  } else if (route.screen === "requests") {
    renderRequests(id, models);
  } else if (route.screen === "model") {
    renderModelCards(route.appliance, models);
  } else if (route.screen === "request") {
    showRequestHint(route.appliance, models);
    requireLogin(location.hash);
  } else {
    const model = models.find((m) => m.id === route.modelId);
    if (model) openChat(model, route.conversationId);
    else location.replace("#category");  // 없는 모델 주소
  }
}

// ── 최근 대화 카드 ──
function formatDate(iso) {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleDateString("ko-KR", { month: "long", day: "numeric" });
}

// 목록에 있는 모델의 대화만, 최신순(깨진 링크 방지). 모델 코드는 모델 선택 화면에서만이라 이름은 name
function knownConversations(models) {
  const names = new Map(models.map((m) => [m.id, m.name]));
  return loadConversations(storage()).filter((c) => names.has(c.model_id)).map((c) => ({ c, name: names.get(c.model_id) }));
}

function convCard({ c, name }) {
  const a = el("a", "conv-card");
  a.href = `#chat/${encodeURIComponent(c.model_id)}/${encodeURIComponent(c.id)}`;
  const text = el("span", "card-text");
  const date = formatDate(c.updated_at);
  const meta = el("span", "card-meta", name);
  if (date) meta.append(" · ", el("span", "card-date", date));  // 날짜는 "11월 / 11일"로 나뉘지 않게 한 덩어리
  text.append(el("span", "card-title", String(c.title ?? "")), meta);
  a.append(text, icon("chevron"));
  return a;
}

function renderRecent(section, limit, models) {
  const list = knownConversations(models).slice(0, limit);
  section.hidden = list.length === 0;
  section.querySelector("ul").replaceChildren(...list.map((item) => {
    const li = el("li");
    li.append(convCard(item));
    return li;
  }));
}

// ── 카테고리 타일: 화살표 키로 옆 타일, 점은 넘긴 위치 ──
function pageCount() {
  return Math.max(1, Math.ceil(ui.tiles.scrollWidth / ui.tiles.clientWidth));
}

function updateDots() {
  const pages = pageCount();
  const max = ui.tiles.scrollWidth - ui.tiles.clientWidth;
  const active = max > 0 ? Math.round((ui.tiles.scrollLeft / max) * (pages - 1)) : 0;
  if (ui.dots.childElementCount !== pages) {
    ui.dots.replaceChildren(...Array.from({ length: pages }, (_, i) => {
      const b = el("button", "dot");
      b.type = "button";
      b.setAttribute("aria-label", `가전 목록 ${i + 1}쪽`);
      b.addEventListener("click", () => {
        const end = ui.tiles.scrollWidth - ui.tiles.clientWidth;
        ui.tiles.scrollTo({ left: (end * i) / Math.max(1, pageCount() - 1) });
      });
      return b;
    }));
  }
  ui.dots.hidden = pages < 2;
  [...ui.dots.children].forEach((b, i) => b.setAttribute("aria-current", String(i === active)));
}

// 옆으로 넘기는 줄(카테고리 타일·추천 카드)은 화살표 키로 옆 항목에 포커스(가이드 6절 5)
function arrowKeys(box, selector) {
  box.addEventListener("keydown", (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    const items = [...box.querySelectorAll(selector)];
    const next = items[items.indexOf(document.activeElement) + step];
    if (next) {
      e.preventDefault();
      next.focus();
    }
  });
}
// 마우스 세로 휠로도 옆으로 넘긴다. 휠이 조금씩 여러 번 들어와 바로 이동(instant)이 자연스럽고 동작 줄이기와도 맞다
function wheelScroll(box) {
  box.addEventListener("wheel", (e) => {
    const left = wheelToScroll(e, box);
    if (!left) return;
    e.preventDefault();
    box.scrollBy({ left, behavior: "instant" });
  }, { passive: false });
}
// 아래 고정 입력창 높이를 --composer-h로 알려, 스크롤·포커스 이동 때 그 높이만큼 여백을 둔다(styles.css html, WCAG 2.2 2.4.11).
// 채팅이 아닌 화면에서는 입력창이 숨어 0이 된다
new ResizeObserver(() => document.documentElement.style.setProperty("--composer-h", `${ui.form.offsetHeight}px`)).observe(ui.form);

for (const [box, selector] of [[ui.tiles, ".tile"], [ui.suggestions, ".suggestion"]]) {
  arrowKeys(box, selector);
  wheelScroll(box);
}
ui.tiles.addEventListener("click", (e) => {
  const tile = e.target.closest(".tile");
  if (tile && tile.dataset.appliance) location.hash = `#model/${tile.dataset.appliance}`;  // "더 추가 예정"은 이동하지 않음
});
ui.tiles.addEventListener("scroll", updateDots, { passive: true });
window.addEventListener("resize", () => { if (!ui.tiles.closest(".screen").hidden) updateDots(); });

// ── 사진으로 묻기(v4.2). 읽은 결과는 메모리에만 두고 저장하지 않는다 ──
const PHOTO = {
  loading: "글자를 읽고 있어요", retake: "다시 찍기", retry: "다시 시도", pick: "직접 고르기", take: "사진 찍기",
  guide: "라벨을 가까이에서 찍어 주세요", guideNote: "제조번호는 가리고 찍어도 돼요",
  blurry: "라벨이 작거나 흐리면 읽기 어려워요. 더 가까이에서 다시 찍어 주세요",
  read: "이렇게 읽었어요", unlisted: "설명서 목록에 없는 글자예요", unreadable: "글자를 읽지 못했어요",
  edit: "고치기", write: "직접 적기", editTitle: "읽은 글자 고치기", field: "표시창에 보이는 글자", blank: "글자를 적어 주세요",
  rule: "사진은 10분에 5번까지 읽을 수 있어요", unlocked: "이제 사진을 읽을 수 있어요",
  tap: "사진에서 표시창을 한 번 눌러 주세요", tapNote: "누른 곳 둘레만 AI에 보내요", send: "네모 안만 보내기",
  framed: "표시창이 네모 안에 있나요?", framedNote: "아니면 표시창을 다시 눌러 주세요",
};
const PHOTO_WAIT_MS = 30_000;  // 서버의 읽기 제한 15초에 느린 휴대폰 인터넷으로 올리는 시간을 더함

const photoOn = async (kind) => (await publicConfig()).photo?.includes(kind) === true;

// 횟수 제한(계획 Task 8 Step 2-1): 사진 요청이 429를 받으면 라벨과 표시창을 함께 잠근다. 시각은 메모리에만 둔다
let photoUntil = 0;  // 풀리는 시각. 0이면 잠기지 않음
let photoTimer = 0;

function lockPhoto(until) {
  photoUntil = until;
  tickPhoto();
}

// 1분마다 숫자를 바꾸고, 시간이 되면 푼다
function tickPhoto() {
  clearTimeout(photoTimer);
  photoUntil = Math.min(photoUntil, Date.now() + 10 * 60_000);  // 기기 시계가 뒤로 가도 10분을 넘기지 않는다
  const left = photoUntil - Date.now();
  if (left > 0) photoTimer = setTimeout(tickPhoto, left % 60_000 || 60_000);
  else photoUntil = 0;
  drawPhotoLock();
}

function photoLocked() {
  if (photoUntil && Date.now() >= photoUntil) tickPhoto();  // 꺼진 화면에서는 타이머가 늦을 수 있다
  return photoUntil > 0;
}

document.addEventListener("visibilitychange", () => { if (photoUntil) tickPhoto(); });

function drawPhotoLock() {
  const locked = photoUntil > 0;
  const wait = `늦어도 ${minutesLeft(photoUntil, Date.now())}분 뒤에`;
  for (const button of [ui.camera, label.open]) button.setAttribute("aria-disabled", locked);
  ui.camera.setAttribute("aria-label", locked ? `${CAMERA_NAME}, ${wait} 다시 찍을 수 있어요` : CAMERA_NAME);
  ui.camera.replaceChildren(icon("camera"), ...(locked ? [el("span", null, `${minutesLeft(photoUntil, Date.now())}분`)] : []));
  label.open.querySelector(".card-meta").textContent = locked ? `${wait} 다시 찍을 수 있어요. 10분에 5번까지 읽을 수 있어요` : CARD_META;
  display.why.textContent = `사진은 ${wait} 다시 찍을 수 있어요. 10분에 5번까지 읽을 수 있어요`;
  if (!locked) display.why.hidden = true;
  const chatHidden = ui.camera.closest(".screen").hidden;
  if (!chatHidden) updateCounter();  // 숫자만큼 입력창이 좁아져 높이를 다시 잰다
  label.drawLimit?.();
  display.drawLimit?.();
  if (locked) return;
  if (!chatHidden && !ui.camera.hidden) ui.status.textContent = PHOTO.unlocked;
  if (!label.area.closest(".screen").hidden) label.status.textContent = PHOTO.unlocked;
}

// 횟수 제한 상자. 숫자가 바뀌거나 풀리면 그 자리에서 글과 버튼만 바꾼다(포커스가 남게)
function limitBox(area, manual, again) {
  const title = el("p", "reask-title");
  const note = el("p", "photo-note", PHOTO.rule);
  note.id = `${area.file.id}-rule`;
  const retry = photoButton(PHOTO.retry, again, true);
  const box = photoBox("", ...(area === display ? [photoRow(shot.img, title, note)] : [title, note]), photoActions(manual, retry));
  area.drawLimit = () => {
    const locked = photoUntil > 0;
    title.textContent = locked ? `늦어도 ${minutesLeft(photoUntil, Date.now())}분 뒤에 읽을 수 있어요` : PHOTO.unlocked;
    box.setAttribute("aria-label", title.textContent);
    if (locked) box.setAttribute("aria-describedby", note.id);
    else box.removeAttribute("aria-describedby");
    note.hidden = !locked;
    retry.hidden = locked;
    manual.classList.toggle("pill-white", !locked);
  };
  area.drawLimit();
  return box;
}

// 줄이거나 자른 사진을 보내고 답을 받는다. stop.abort()면 멈춘다. 잠긴 동안에는 보내지 않는다
async function readPhoto(blob, stop, options) {
  if (photoLocked()) throw new PhotoError("busy");
  const timer = setTimeout(() => stop.abort(), PHOTO_WAIT_MS);
  try {
    return await sendPhoto(blob, { ...options, signal: stop.signal });
  } catch (e) {
    if (e.until) lockPhoto(e.until);
    throw e;
  } finally {
    clearTimeout(timer);
  }
}

function openPicker(input) {
  if (photoLocked()) {  // 고르기를 열지 않고 까닭을 보인다. 라벨은 까닭이 카드에 적혀 있다
    if (input === display.file) {
      display.why.hidden = false;
      ui.status.textContent = display.why.textContent;
    } else {
      resetLabel();
      label.open.focus();
    }
    return;
  }
  input.value = "";  // 같은 사진을 다시 골라도 change가 오게
  input.click();
}

function photoButton(text, onClick, main = false) {
  const b = el("button", main ? "pill" : "pill pill-white", text);
  b.type = "button";
  b.addEventListener("click", onClick);
  return b;
}

function photoLoading() {
  const wait = el("div", "loading");
  wait.append(el("span", null, PHOTO.loading), el("div", "progress"));
  return wait;
}

function photoActions(...buttons) {
  const row = el("div", "photo-actions");
  row.append(...buttons);
  return row;
}

function photoBox(title, ...content) {
  const box = el("div", "photo-box");
  box.setAttribute("role", "group");
  box.setAttribute("aria-label", title);
  box.tabIndex = -1;
  box.append(...content);
  return box;
}

// 보낸 그 사진. 상자를 버릴 때 주소를 풀어 준다. 사진이 그려져 상자가 커진 뒤에 자리를 다시 맞춘다(입력창에 가리지 않게)
function photoThumb(blob, slot) {
  const img = el("img", "photo-thumb");
  img.alt = "고른 사진";
  img.addEventListener("load", () => slot.firstChild?.scrollIntoView({ block: "nearest" }));
  img.src = URL.createObjectURL(blob);
  return img;
}

function photoRow(img, ...text) {
  const row = el("div", "photo-row");
  if (img) row.append(img);
  const side = el("div", "photo-text");
  side.append(...text);
  row.append(side);
  return row;
}

// 한 번 누르면 그 둘레에 네모가 놓이는 사진. 키보드로는 Enter · Space로 가운데에 놓고 화살표로 옮긴다. 네모가 바뀔 때마다 changed를 부른다.
// box()는 지금 네모([왼쪽, 위, 오른쪽, 아래], 0 ~ 1), sizes는 크기 버튼 줄. 돌려준 img의 주소는 부른 쪽이 풀어 준다
async function cropFrame(blob, changed) {
  const img = el("img");
  img.alt = "고른 사진";
  img.src = URL.createObjectURL(blob);
  try {
    await img.decode();
  } catch (e) {
    URL.revokeObjectURL(img.src);
    throw e;
  }
  const ratio = img.naturalWidth / img.naturalHeight;
  const stage = el("button", "crop-stage");
  stage.type = "button";
  stage.style.setProperty("--ratio", ratio);
  const crop = el("span", "crop");
  crop.hidden = true;
  stage.append(img, crop);
  let at = null;  // 누른 곳
  let percent = 100;
  let box = null;
  const sizes = el("div", "photo-actions crop-sizes");
  sizes.hidden = true;
  const buttons = [["작게", -1], ["크게", 1]].map(([name, step]) => [photoButton(name, () => { percent = scaleBox(percent, step); draw(); }), step]);
  sizes.append(el("span", "photo-note", "네모 크기"), ...buttons.map(([button]) => button));
  const draw = () => {
    box = tapBox(at, ratio, percent);
    ["left", "top", "right", "bottom"].forEach((side, i) => crop.style.setProperty(side, `${(i < 2 ? box[i] : 1 - box[i]) * 100}%`));
    for (const [button, step] of buttons) button.setAttribute("aria-disabled", scaleBox(percent, step) === percent);
    crop.hidden = sizes.hidden = false;
    changed();
  };
  stage.addEventListener("click", (e) => {
    if (!e.detail && box) return;  // 키보드(detail 0)로는 이미 놓은 네모를 되돌리지 않는다
    const photo = img.getBoundingClientRect();
    at = e.detail ? [(e.clientX - photo.left) / photo.width, (e.clientY - photo.top) / photo.height] : [0.5, 0.5];
    draw();
  });
  stage.addEventListener("keydown", (e) => {
    const step = { ArrowLeft: [-0.05, 0], ArrowRight: [0.05, 0], ArrowUp: [0, -0.05], ArrowDown: [0, 0.05] }[e.key];
    if (!step || !box) return;
    e.preventDefault();  // 화면이 함께 밀리지 않게
    at = [(box[0] + box[2]) / 2 + step[0], (box[1] + box[3]) / 2 + step[1]];
    draw();
  });
  return { stage, sizes, img, box: () => box };
}

// 그 자리에 있던 포커스만 상자로 옮긴다(제목이 읽힌다). 그사이 다른 곳을 쓰고 있으면 옮기지 않고 알림 칸으로만 알린다
function announceBox(box, areas, status) {
  const active = document.activeElement;
  const move = !active || active === document.body || areas.some((area) => area.contains(active));
  status.textContent = move ? "" : box.getAttribute("aria-label");
  if (move) box.focus({ preventScroll: true });
  box.scrollIntoView({ block: "nearest" });
}

// 라벨 사진으로 모델 찾기(설계 5-2): 카드 자리에 읽는 중 → 결과 상자
const label = {
  area: $("photo-label"), start: $("photo-label-start"), open: $("photo-label-open"),
  file: $("photo-label-file"), box: $("photo-label-box"), status: $("photo-label-status"),
};
const CARD_META = label.open.querySelector(".card-meta").textContent;
let labelImg = null;  // 못 읽었을 때 상자에 보이는 사진
let labelStop = null;  // 읽는 중인 요청. 바뀌었으면 늦게 온 답을 버린다
let requestedName = "";  // 라벨에서 읽은 아직 없는 모델명. 요청 화면을 열 때 한 번 쓴다(주소에는 넣지 않는다)

function resetLabel() {
  labelStop?.abort();
  labelStop = null;
  label.drawLimit = null;
  if (labelImg) URL.revokeObjectURL(labelImg.src);
  labelImg = null;
  label.box.replaceChildren();
  label.status.textContent = "";
  label.start.hidden = false;
}

async function showLabelCard() {
  label.area.hidden = !(await photoOn("label"));
}

// 카드 자리에 상자를 놓는다. 상자에 포커스가 가면 안내 글도 읽히게 잇는다
function placeLabel(title, buttons, note, { img, example } = {}) {
  const text = [el("p", "reask-title", title)];
  if (example) text.push(example);
  if (note) text.push(Object.assign(el("p", "photo-note", note), { id: "photo-label-note" }));
  const box = photoBox(title, ...(img ? [photoRow(img, ...text)] : text), photoActions(...buttons));
  if (note) box.setAttribute("aria-describedby", "photo-label-note");
  label.box.replaceChildren(box);
  announceBox(box, [label.area], label.status);
}

function showGuide() {
  if (photoLocked()) return;  // 까닭은 카드에 적혀 있다
  resetLabel();
  label.start.hidden = true;
  placeLabel(PHOTO.guide, [photoButton(PHOTO.pick, pickByHand), photoButton(PHOTO.take, () => openPicker(label.file), true)],
    PHOTO.guideNote, { example: $("photo-example").content.firstElementChild.cloneNode(true) });
}

function labelView({ status, text, model_id: modelId }, sent) {
  const retake = photoButton(PHOTO.retake, () => openPicker(label.file));
  const pick = photoButton(PHOTO.pick, pickByHand);
  if (status === "matched") {
    return [`${text} 맞나요?`, [photoButton("네, 이 모델로 시작", () => { location.hash = chatHash(modelId); }, true), retake, pick]];
  }
  if (status === "unsupported") {
    retake.classList.add("pill-wide");
    const kinds = Object.entries(APPLIANCES).map(([appliance, name]) => photoButton(name, () => {
      requestedName = text;
      location.hash = `#request/${appliance}`;
    }));
    return [`${text}는 아직 없어요`, [...kinds, retake], "가전 종류를 누르면 이 모델을 요청할 수 있어요"];
  }
  if (status === "choose") return ["모델을 하나로 정하지 못했어요", [pick]];
  labelImg = photoThumb(sent, label.box);
  retake.classList.remove("pill-white");
  return ["모델명을 읽지 못했어요", [pick, retake], PHOTO.blurry, { img: labelImg }];
}

function pickByHand() {
  resetLabel();
  ui.tiles.querySelector(".tile").focus();
}

async function readLabel(file) {
  resetLabel();
  const stop = labelStop = new AbortController();
  label.start.hidden = true;
  label.box.replaceChildren(photoBox(PHOTO.loading, photoLoading()));
  label.status.textContent = PHOTO.loading;
  let result = null;
  let error = null;
  let sent = null;
  try {
    sent = await shrinkPhoto(file, LABEL_MAX_SIDE);
    result = await readPhoto(sent, stop, { kind: "label" });
  } catch (e) {
    error = e;
  }
  if (labelStop !== stop) return;  // 그사이 화면을 옮겼거나 다른 사진을 골랐으면 버린다
  labelStop = null;
  if (result) return placeLabel(...labelView(result, sent));
  const pick = photoButton(PHOTO.pick, pickByHand);
  if (error.reason === "busy") {
    label.box.replaceChildren(limitBox(label, pick, () => readLabel(file)));
    return announceBox(label.box.firstChild, [label.area], label.status);
  }
  const again = error.reason === "open" ? photoButton(PHOTO.retake, () => openPicker(label.file)) : photoButton(PHOTO.retry, () => readLabel(file));
  placeLabel(error.message, [again, pick]);
}

label.open.addEventListener("click", showGuide);
label.file.addEventListener("change", () => { if (label.file.files[0]) readLabel(label.file.files[0]); });

// 표시창 사진으로 묻기(설계 5-3): 대화 아래 상자 하나. 대화를 바꾸거나 질문을 보내면 버린다
const display = { file: $("photo-display-file"), slot: $("photo-display-box"), why: $("photo-limit-note") };
const CAMERA_NAME = ui.camera.getAttribute("aria-label");
let shot = null;  // 지금 상자의 { stop, img(보이는 사진) }. 바뀌었으면 늦게 온 답을 버린다

async function showCamera(model) {
  const washer = model.appliance === "washer";  // 에어컨 표시부에는 글자가 없다
  if (!washer) ui.camera.hidden = true;
  const on = washer && (await photoOn("display"));
  if (chat.model !== model) return;
  ui.camera.hidden = !on;
  updateCounter();  // 버튼만큼 입력창이 좁아져 높이를 다시 잰다
}

function clearShot() {
  display.why.hidden = true;
  if (!shot) return;
  shot.stop.abort();
  if (shot.img) URL.revokeObjectURL(shot.img.src);
  shot = null;
  display.drawLimit = null;
  display.slot.replaceChildren();
  display.slot.hidden = true;
  ui.status.textContent = "";
  ui.suggestions.hidden = chat.entries.length > 0;
}

const showShot = (title, ...content) => placeShot(photoBox(title, ...content));

function placeShot(box) {
  display.slot.replaceChildren(box);
  announceBox(box, [display.slot, ui.camera], ui.status);
}

function askShot(question) {
  ui.question.focus({ preventScroll: true });  // 상자가 사라져도 키보드 포커스가 남게
  ask(question);
}

const retakeShot = () => photoButton(PHOTO.retake, () => openPicker(display.file));

function showRead({ status, text }) {
  const sentence = status === "sentence";
  const lines = [el("p", "photo-note", PHOTO.read), el("p", sentence ? "photo-read is-sentence" : "photo-read", text)];
  if (status === "unlisted") lines.push(el("p", "photo-note", PHOTO.unlisted));
  showShot(`${PHOTO.read} ${text}`, photoRow(shot.img, ...lines), photoActions(
    photoButton(PHOTO.edit, () => editShot(text)),
    photoButton(sentence ? "이 문장으로 찾기" : `${text}로 찾기`, () => askShot(displayQuestion(text, sentence ? "sentence" : "code")), true)));
}

function showShotFailure(message, again) {
  showShot(message, photoRow(shot.img, el("p", "reask-title", message)), photoActions(again, photoButton(PHOTO.write, () => editShot(""))));
}

function editShot(text) {
  const input = el("input");
  Object.assign(input, { id: "photo-display-text", type: "text", maxLength: 40, autocomplete: "off", spellcheck: false, value: text });
  // 5C 같은 코드를 자판이 바꾸지 않게 하고, 엔터 글쇠에 찾기를 보인다
  for (const [name, value] of [["autocorrect", "off"], ["autocapitalize", "off"], ["enterkeyhint", "search"]]) input.setAttribute(name, value);
  const caption = el("label", null, PHOTO.field);
  caption.htmlFor = input.id;
  const error = el("p", "form-error");
  error.setAttribute("role", "alert");
  error.hidden = true;
  const find = el("button", "pill", "찾기");
  const form = el("form", "photo-form");
  form.append(photoRow(shot.img, caption, input), error, photoActions(find));
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const question = typedQuestion(input.value);
    if (question) return askShot(question);
    showError(error, PHOTO.blank);
    input.focus();
  });
  showShot(PHOTO.editTitle, form);
  input.focus();
}

// 보내기 전에 사진을 보여 주고 표시창을 한 번 누르게 한다(사용자 결정 (327) · (331)). 버튼을 누르기 전에는 아무것도 보내지 않는다
async function frameDisplay(file) {
  clearShot();
  const mine = shot = { stop: new AbortController(), img: null };
  const title = el("p", "reask-title", PHOTO.tap);
  const note = Object.assign(el("p", "photo-note", PHOTO.tapNote), { id: "photo-display-note" });
  const send = photoButton(PHOTO.send, () => cropDisplay(file, frame.box()), true);
  send.disabled = true;
  let frame = null;
  let error = null;
  try {
    frame = await cropFrame(await shrinkPhoto(file), () => {
      if (!send.disabled) return;  // 글은 네모가 처음 놓일 때만 바꾸고 한 번 알린다
      send.disabled = false;
      title.textContent = ui.status.textContent = PHOTO.framed;
      note.textContent = PHOTO.framedNote;
      box.setAttribute("aria-label", PHOTO.framed);
      box.scrollIntoView({ block: "nearest" });
    });
  } catch (e) {
    error = e;
  }
  if (shot !== mine) {
    if (frame) URL.revokeObjectURL(frame.img.src);
    return;
  }
  display.slot.hidden = false;
  ui.suggestions.hidden = true;
  if (error) return showShotFailure(error instanceof PhotoError ? error.message : new PhotoError("open").message, retakeShot());
  mine.img = frame.img;
  const box = photoBox(PHOTO.tap, title, frame.stage, note, frame.sizes, photoActions(retakeShot(), send));
  box.setAttribute("aria-describedby", note.id);
  placeShot(box);
}

// 자른 사진만 남기고 원본의 주소는 풀어 준다
async function cropDisplay(file, box) {
  const mine = shot;
  URL.revokeObjectURL(mine.img.src);
  mine.img = null;
  drawReading();
  let blob = null;
  try {
    blob = await cropPhoto(file, box);
  } catch (e) {
    if (shot === mine) showShotFailure(e.message, retakeShot());
    return;
  }
  if (shot !== mine) return;
  mine.img = photoThumb(blob, display.slot);
  readDisplay(blob);
}

function drawReading() {
  display.slot.replaceChildren(photoBox(PHOTO.loading, photoRow(shot.img, photoLoading())));
  display.slot.scrollIntoView({ block: "nearest" });
  ui.status.textContent = PHOTO.loading;
}

// blob은 네모 안만 자른 사진. 다시 시도도 이 사진을 그대로 보낸다
async function readDisplay(blob) {
  const mine = shot;
  mine.stop = new AbortController();
  drawReading();
  let result = null;
  let error = null;
  try {
    result = await readPhoto(blob, mine.stop, { kind: "display", modelId: chat.model.id });
  } catch (e) {
    error = e;
  }
  if (shot !== mine) return;  // 그사이 대화를 바꿨거나 질문을 보냈으면 버린다
  if (error?.reason === "busy") placeShot(limitBox(display, photoButton(PHOTO.write, () => editShot("")), () => readDisplay(blob)));
  else if (error) showShotFailure(error.message, error.reason === "open" ? retakeShot() : photoButton(PHOTO.retry, () => readDisplay(blob)));
  else if (result.status === "unreadable") showShotFailure(PHOTO.unreadable, retakeShot());
  else showRead(result);
}

ui.camera.addEventListener("click", () => openPicker(display.file));
display.file.addEventListener("change", () => { if (display.file.files[0]) frameDisplay(display.file.files[0]); });

// ── 모델 카드 ──
function renderModelCards(appliance, models) {
  const mine = models.filter((m) => m.appliance === appliance);
  $("ai-note").hidden = mine.length === 0;  // 그림이 없으면 그림 안내도 없다
  if (!models.length) {
    ui.modelCards.replaceChildren(el("li", "empty", MODELS_ERROR));
    return;
  }
  if (!mine.length) {  // 건조기처럼 아직 모델이 없는 종류: 아래 "내 모델이 없어요"로 요청한다
    ui.modelCards.replaceChildren(el("li", "empty", `아직 등록된 ${APPLIANCES[appliance]} 모델이 없어요.`));
    return;
  }
  ui.modelCards.replaceChildren(...mine.map((m) => {
    const a = el("a", "model-card");
    a.href = `#chat/${encodeURIComponent(m.id)}`;
    const img = el("img", "model-illust");
    img.src = `/images/models/${encodeURIComponent(m.id)}.svg`;
    img.alt = "";  // 이름이 바로 옆에 있어 그림은 꾸밈(AI 일러스트라 설명을 읽어 줄 필요가 없음)
    const text = el("span", "card-text");
    // 코드 하나는 줄을 바꾸지 않고, 코드 사이(" · " 뒤)에서만 줄이 바뀐다
    const codes = el("span", "card-meta model-codes");
    m.model_codes.forEach((code, i) => codes.append(...(i ? [" · "] : []), el("span", "model-code", code)));
    const hint = el("span", "card-meta");
    hint.append(el("strong", null, "모델명 찾는 법 "), m.model_name_hint);
    text.append(el("span", "card-title", m.name), codes, hint);
    a.append(img, text, icon("chevron"));
    const li = el("li");
    li.append(a);
    return li;
  }));
}

// ── ④ 채팅(설계 2절 ④·5절): 대화 하나 = 모델 하나. 저장은 가린 질문만(toStoredTurn) ──
// entries: 화면의 턴. { question, history, pending } → 응답 뒤 { turn(저장 형식), officialUrl } 또는 { error }
// 대화를 열거나 새로 시작할 때마다 새 chat 객체를 만든다. 기다리던 답은 보낸 때의 객체(대화)에 저장한다
let chat = { model: null, conv: null, entries: [] };

const chatHash = (modelId, convId) => `#chat/${encodeURIComponent(modelId)}` + (convId ? `/${encodeURIComponent(convId)}` : "");

function openChat(model, conversationId) {
  ui.chatTitle.textContent = model.short_name ?? model.name;  // 위쪽 막대 한 줄(2026-11-10 사용자 결정)
  // 같은 대화 주소면 그대로 둔다. 대화 id가 없는 주소(모델 카드·새 대화)는 언제나 새 대화(2026-11-10 사용자 결정)
  if (conversationId && chat.model?.id === model.id && conversationId === chat.conv?.id) {
    updateCounter();  // 숨은 채 답이 와서 renderChat이 높이를 0으로 잰 경우가 있어 보이는 지금 다시 잰다
    return;
  }
  const saved = conversationId
    ? loadConversations(storage()).find((c) => c.id === conversationId && c.model_id === model.id)
    : null;  // 없는 id이거나 다른 모델의 대화면 새 대화(다른 모델의 앞 대화가 섞이지 않게)
  resetChat(model, saved ?? null);
}

// 저장소의 턴은 그리기 전에 모양을 맞춘다(망가진 항목 때문에 화면이 멈추지 않게)
function entriesFrom(turns) {
  return turns
    .filter((t) => t && typeof t.question_masked === "string" && typeof t.answer === "string")
    .map((t) => ({
      ...t,
      rewritten_question: typeof t.rewritten_question === "string" ? t.rewritten_question : null,
      picked_term: typeof t.picked_term === "string" ? t.picked_term : undefined,
      citations: Array.isArray(t.citations) ? t.citations.filter((c) => c !== null && typeof c === "object") : [],
    }))
    .map((t) => ({ question: t.question_masked, turn: t }));
}

function resetChat(model, conv) {
  chat = { model, conv, entries: entriesFrom(conv ? conv.turns : []), saved: !!conv };  // saved: 저장소에 있었던 대화
  setBusy(false);  // 기다리던 답은 원래 대화에 저장만 되고 이 화면은 막지 않는다
  clearShot();
  showCamera(model);
  ui.question.value = "";
  updateCounter();
  showFormError("");
  ui.pii.hidden = true;
  ui.saveNote.hidden = true;
  ui.status.textContent = "";
  renderSuggestions();
  renderChat(false);
}

// 화면은 여기서 바로 비우고, 주소는 pushState로만 바꾼다(hashchange가 늦게 와서 그사이 보낸 질문까지 비우지 않게).
// 뒤로 가기로 앞 대화 주소에 돌아가면 hashchange가 와서 그 대화를 다시 연다
ui.newChat.addEventListener("click", () => {
  const target = chatHash(chat.model.id);
  resetChat(chat.model, null);
  if (location.hash !== target) history.pushState(null, "", target);
});

function renderSuggestions() {
  ui.suggestions.replaceChildren(...(EXAMPLES[chat.model.id] || []).map(({ question, hint }) => {
    const b = el("button", "suggestion");
    b.type = "button";
    b.append(el("strong", null, question), el("span", "muted", hint));
    b.addEventListener("click", () => {
      ui.question.focus();  // 카드가 사라져도 키보드 포커스가 입력창에 남게
      ask(question);
    });
    return b;
  }));
}

function updateCounter() {
  const left = MAX_LEN - ui.question.value.length;
  ui.counter.textContent = `${left}자 남음`;
  ui.counter.classList.toggle("is-low", left <= 50);
  ui.question.style.height = "auto";  // 글이 길어지면 입력창이 늘어난다(최대 높이는 CSS)
  ui.question.style.height = `${ui.question.scrollHeight}px`;
}

function showFormError(message) {
  ui.formError.textContent = message;
  ui.formError.hidden = !message;
}

function setBusy(on) {
  busy = on;
  // 꺼지는 버튼에 있던 키보드 포커스는 body로 떨어진다. 입력창으로 옮겨 둔다(계획 3 최종 검토 M2)
  if (on && document.activeElement === ui.send) ui.question.focus();
  ui.send.disabled = ui.camera.disabled = on;
}

// 누르면 target을 펼치고 접는 한 줄(이전 답 접기·근거 접기 공용)
function foldButton(text, target) {
  const fold = el("button", "fold");
  fold.type = "button";
  fold.append(el("span", null, text), icon("chevron-down"));
  fold.setAttribute("aria-controls", target.id);
  fold.setAttribute("aria-expanded", "false");
  fold.addEventListener("click", () => {
    target.hidden = !target.hidden;
    fold.setAttribute("aria-expanded", String(!target.hidden));
  });
  return fold;
}

// 같은 출처(설명서 쪽·가이드 문서) 한 상자: 라벨·제목·인용들만, 링크는 없다.
// 인용은 원문이 "•"로 시작하는 일이 많아 목록 기호를 붙이지 않고 인용마다 blockquote(원문 그대로, 간격으로 구분)
function renderGroup(g) {
  const box = el("div", "evidence");
  if (g.doc_type === "manual") box.append(el("p", "evidence-label", `사용설명서 ${g.page}쪽`), el("p", "evidence-title", g.title));
  else box.append(el("p", "evidence-label", `공식 해결 가이드: ${g.title}`));
  box.append(...g.quotes.map((q) => el("blockquote", null, q)));
  return box;
}

let evidenceSeq = 0;  // 근거 묶음 id(aria-controls)용. 다시 그릴 때마다 새 번호

// 근거 접기(2026-11-11 사용자 결정, 가이드 6절 7·8): 공용 가이드 경고 → 접힌 한 줄 → 회색 "드릴까요?" 버튼 하나
function renderCitations(body, citations) {
  const groups = groupCitations(citations);
  if (!groups.length) return;
  for (const w of warnings(citations)) body.append(notice("info", "참고", w));  // 경고는 접지 않는다
  const list = el("div", "evidence-list");
  list.id = `evidence-${++evidenceSeq}`;
  list.hidden = true;
  list.append(...groups.map(renderGroup));
  body.append(foldButton(evidenceLabel(citations), list), list);
  const links = docLinks(citations, chat.model.model_codes);
  if (!links.length) return;
  const offer = el("button", "offer");
  offer.type = "button";
  offer.append(icon("file"), el("span", null, offerText(citations)));
  offer.addEventListener("click", () => {
    const box = el("div", "doc-links");
    box.append(...links.map(({ text, url }) => {
      const row = el("p", "doc-link-row");
      row.append(icon("file"), link(text, url));
      return row;
    }));
    offer.replaceWith(box);
    box.querySelector("a").focus();  // 버튼이 사라지므로 포커스는 첫 링크로
  });
  body.append(offer);
}

function notice(name, label, text) {
  const p = el("p", "notice");
  const body = el("span");
  body.append(el("strong", null, label), " ", el("span", null, text));
  p.append(icon(name), body);
  return p;
}

const STATES = { answer: "answer", not_found: "not-found", other_brand: "other-brand" };

// ── 되묻기(v4.1, 설계 5-1): 못 찾은 답 아래 회색 상자. 상태는 entry.reask(메모리에만)라 다시 연 대화에는 없다 ──
// step: loading · terms · picking · dismissed · failed(terms와 같고 message가 더 있음)
const REASK = {
  loading: "설명서에서 비슷한 낱말을 찾는 중…",
  ask: "혹시 이 낱말이 맞나요?",
  no: "아니에요",
  dismissed: "다른 말로 다시 물어보시면 한 번 더 찾아볼게요",
};

const reaskEnabled = async () => (await publicConfig()).reask === true;

const isLatest = (state, entry) => state === chat && chat.entries.at(-1) === entry;

function reaskBox(entry) {
  const { step, terms, message } = entry.reask;
  const box = el("div", "reask");
  if (step === "loading") {
    box.classList.add("is-loading");
    const wait = el("div", "loading");
    wait.append(el("span", null, REASK.loading), el("div", "progress"));
    box.append(wait);
  } else if (step === "dismissed") {
    box.append(el("p", null, REASK.dismissed));
  } else {
    box.setAttribute("role", "group");
    box.setAttribute("aria-label", REASK.ask);
    const state = chat;
    const row = el("div", "reask-actions");
    row.append(...terms.map((term) => {
      const b = el("button", "reask-pick", `${withRo(term)} 찾기`);
      b.type = "button";
      b.addEventListener("click", () => pickTerm(state, entry, term));
      return b;
    }));
    const no = el("button", "text-button", REASK.no);
    no.type = "button";
    no.addEventListener("click", () => {
      entry.reask = { step: "dismissed" };
      drawReask(entry);
      ui.status.textContent = REASK.dismissed;
      ui.question.focus({ preventScroll: true });  // 누른 버튼이 사라져도 키보드 포커스가 남게
    });
    row.append(no);
    box.append(el("p", "reask-title", REASK.ask), row);
    if (message) {
      const error = el("p", "form-error", message);
      error.setAttribute("role", "alert");
      box.append(error);
    }
  }
  return box;
}

// 상자만 바꾼다. renderChat으로 다시 그리면 펼쳐 둔 이전 답이 접히고 스크롤이 움직인다
function drawReask(entry) {
  const body = ui.thread.lastElementChild.querySelector(".answer-body");
  body.querySelector(".reask")?.remove();
  if (entry.reask) body.append(reaskBox(entry));
}

const REASK_WAIT_MS = 15_000;  // 서버의 후보 AI 제한 8초보다 길게(배포에서 잰 가장 긴 값 4.4초). 넘으면 후보 없음과 같다

async function suggestTerms(state, entry) {
  if (!(await reaskEnabled()) || !isLatest(state, entry)) return;
  entry.reask = { step: "loading" };
  drawReask(entry);
  let terms = [];
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), REASK_WAIT_MS);
  try {
    const res = await postJson("/api/ask/terms", { model_id: state.model.id, question: searchedQuestion(entry.turn) }, stop.signal);
    const data = await res.json();
    if (res.ok && Array.isArray(data.terms)) terms = data.terms;
  } catch { /* 후보는 덤이라 오류도 시간 제한도 알리지 않고 지금 모습으로 둔다 */ }
  clearTimeout(timer);
  entry.reask = terms.length ? { step: "terms", terms } : null;
  if (!isLatest(state, entry)) return;  // 그사이 새 질문을 보냈거나 다른 대화로 옮겼으면 버린다
  drawReask(entry);
  if (terms.length) ui.status.textContent = REASK.ask;
}

async function pickTerm(state, entry, term) {
  if (busy || !isLatest(state, entry)) return;
  const { terms } = entry.reask;
  clearShot();
  entry.reask = { step: "picking" };
  setBusy(true);
  ui.status.textContent = "설명서를 펴 보는 중…";
  renderChat();
  let res = null;
  let data = null;
  try {
    // 앞 대화는 보내지 않는다. 이미 바뀐 질문을 그대로 보내므로 다시 바꾸지 않게
    res = await postJson("/api/ask", { model_id: state.model.id, question: searchedQuestion(entry.turn), picked_term: term });
    data = await res.json().catch(() => null);
  } catch { /* 네트워크 오류는 아래에서 상자 안 안내로 */ }
  const answered = res?.ok && isAnswer(data);
  if (answered) {
    const before = entry.turn;
    entry.turn = mergePicked(before, data);
    entry.officialUrl = data.official_url;
    entry.reask = null;
    saveTurns(state, (turns) => replaceTurn(turns, before, entry.turn));
    if (state !== chat && chat.conv?.id === state.conv.id) {  // 같은 대화를 다시 연 화면이면 그 턴도 바꾼다
      const turns = replaceTurn(chat.entries.map((e) => e.turn), before, entry.turn);
      chat.conv = state.conv;
      chat.entries.forEach((e, i) => { if (turns[i] === entry.turn) Object.assign(e, { turn: entry.turn, officialUrl: entry.officialUrl, reask: null }); });
      renderChat();
    }
  } else {
    entry.reask = { step: "failed", terms, message: failMessage(res, data) };
  }
  if (state !== chat) return;
  ui.status.textContent = answered ? "답이 도착했어요" : "";  // 오류는 role="alert"로 알린다
  setBusy(false);
  renderChat();
}

function answerBody(entry, latest) {
  const t = entry.turn;
  const body = el("div", "answer-body");
  if (shouldShowRewritten(t.question_masked, t.rewritten_question)) {
    body.append(el("p", "rewritten", `'${t.rewritten_question}'로 찾았어요`));
  }
  if (t.picked_term) {
    body.append(el("p", "rewritten", `'${t.picked_term}'${ro(t.picked_term)}${t.kind === "answer" ? " 찾았어요" : "도 찾지 못했어요"}`));
  }
  if (t.kind === "other_brand") {  // 서버 답 그대로 + 앱 안에서 모델을 다시 고르게(2026-11-10 사용자 결정)
    const again = el("button", "pill", "모델 다시 고르기");
    again.type = "button";
    again.addEventListener("click", () => { location.hash = "#category"; });
    body.append(notice("info", "모델 안내", t.answer), again);
  } else {
    body.append(el("p", "answer", t.answer));
    if (t.kind === "answer") renderCitations(body, t.citations);
    else body.append(link("공식 고객센터에서 찾아보기", entry.officialUrl ?? chat.model.official_url));  // 저장한 턴에는 official_url이 없다
  }
  if (latest && entry.reask) body.append(reaskBox(entry));  // 상자는 마지막 턴에만
  return body;
}

function renderEntry(entry, index, latest) {
  const turn = el("article", "turn");
  turn.append(el("p", "bubble", entry.turn ? entry.turn.question_masked : entry.question));
  if (entry.pending || entry.reask?.step === "picking") {
    turn.dataset.state = "loading";
    const box = el("div", "loading");
    box.append(el("span", null, "설명서를 펴 보는 중…"), el("div", "progress"));
    turn.append(box);
  } else if (entry.error) {
    turn.dataset.state = "error";
    const card = el("div", "error-card");
    card.setAttribute("role", "alert");
    const line = el("p");
    line.append(icon("alert"), el("span", null, entry.error.message));
    card.append(line);
    if (entry.error.retry) {
      const b = el("button", "pill", "다시 시도");
      b.type = "button";
      b.addEventListener("click", () => {
        ui.question.focus();
        ask(entry.question, entry);
      });
      card.append(b);
    }
    turn.append(card);
  } else {
    turn.dataset.state = STATES[entry.turn.kind] ?? "answer";
    const body = answerBody(entry, latest);
    if (!latest) {  // 이전 답은 본문과 근거를 함께 한 줄로 접는다(계획 기본값 11)
      const n = groupCitations(entry.turn.citations).length;  // 이전 답 줄 숫자 = 펼친 근거 카드 수(설명서 쪽·가이드 문서 묶음, D 의견 4, 2026-11-27)
      body.id = `turn-body-${index}`;
      body.hidden = true;
      turn.append(foldButton(n ? `이전 답 · 근거 ${n}개` : "이전 답 · 근거 없음", body));
    }
    turn.append(body);
  }
  return turn;
}

// 다시 그리면 목록 안 요소가 새로 만들어져 키보드 포커스가 body로 떨어진다(계획 3 최종 검토 M2).
// 몇 번째 턴의 어떤 줄인지 기억해 두었다가 같은 줄 → 그 턴의 이전 답 접기 줄 → 입력창 순서로 돌려준다
function focusSpot() {
  const a = document.activeElement;
  const turn = a?.closest(".turn");
  if (!turn || turn.parentElement !== ui.thread) return null;
  const inBody = !!a.closest(".answer-body");
  const sel = a.tagName + [...a.classList].map((c) => `.${CSS.escape(c)}`).join("");
  const scope = inBody ? a.closest(".answer-body") : turn;
  return { index: [...ui.thread.children].indexOf(turn), inBody, sel, nth: [...scope.querySelectorAll(sel)].indexOf(a) };
}

function restoreFocus(spot) {
  const turn = ui.thread.children[spot.index];
  const scope = spot.inBody ? turn?.querySelector(".answer-body") : turn;
  const same = scope?.querySelectorAll(spot.sel)[spot.nth];
  const fold = turn?.querySelector(":scope > .fold");
  const target = [same, fold, ui.question].find((e) => e && e.getClientRects().length);  // 숨겨진 요소는 건너뜀
  target?.focus({ preventScroll: true });  // 새 답으로 옮긴 스크롤은 그대로
}

function renderChat(keepFocus = true) {
  const { entries } = chat;
  const spot = keepFocus ? focusSpot() : null;  // 다른 대화를 여는 resetChat은 돌려주지 않는다
  ui.thread.replaceChildren(...entries.map((e, i) => renderEntry(e, i, i === entries.length - 1)));
  ui.suggestions.hidden = entries.length > 0;
  ui.question.placeholder = entries.some((e) => e.turn) ? "이어서 물어보세요" : PLACEHOLDER;
  updateCounter();  // 안내 문구가 바뀌어도 입력창 높이를 다시 맞춘다
  ui.thread.lastElementChild?.scrollIntoView({ block: "start" });
  if (spot) restoreFocus(spot);
}

const newId = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;

// 첫 정상 응답에서 대화를 만들고(계획 기본값 4), 응답마다 턴을 더해 저장한다. 실패해도 화면은 계속 간다(설계 5절)
// state는 질문을 보낸 때의 대화. 지금 보고 있는 대화가 아니면 저장만 하고 화면·주소는 건드리지 않는다
function saveTurn(state, turn) {
  const now = new Date().toISOString();
  const current = state === chat;
  if (!state.conv) {
    state.conv = { id: newId(), model_id: state.model.id, title: makeTitle(turn.question_masked), created_at: now, updated_at: now, turns: [] };
    if (current && location.hash === chatHash(state.model.id)) history.replaceState(null, "", chatHash(state.model.id, state.conv.id));
  }
  saveTurns(state, (turns) => [...turns, turn]);
}

// change: 저장된 턴 배열 → 새 배열(이어 붙이기, 또는 되묻기에서 한 턴 바꾸기)
function saveTurns(state, change) {
  // 저장 직전에 같은 대화를 다시 읽어 그 턴들 뒤에 이어 붙인다. 그사이 같은 대화를 다시 연 화면이
  // 저장한 턴(또는 늦게 온 답)을 메모리의 옛 사본으로 덮어쓰지 않게. 개수 한도는 saveConversation(store.js)이 지킨다.
  // 이 대화의 앞 저장이 실패했으면 저장소 사본이 메모리보다 오래됐으므로 메모리 쪽을 쓴다
  const stored = loadConversations(storage()).find((c) => c.id === state.conv.id);
  const base = state.unsaved || !stored ? state.conv : stored;
  state.conv = { ...base, turns: change(base.turns), updated_at: new Date().toISOString() };
  // 한 번이라도 저장된 대화가 저장소에 없으면 그사이 지운 것이다(서랍·다른 탭). 늦은 답으로 되살리지 않는다
  state.unsaved = (state.saved && !stored) || !saveConversation(storage(), state.conv);
  if (!state.unsaved) state.saved = true;
  // 안내는 요소 하나라 여러 번 실패해도 대화당 하나만 보인다. 새 대화(resetChat)에서 끈다
  if (state.unsaved && state === chat) ui.saveNote.hidden = false;
}

const postJson = (url, body, signal) => fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });

const failMessage = (res, data) => (res?.status === 429 ? BUSY : data?.message || NETWORK_ERROR);

const isAnswer = (d) => d && !d.error_code && typeof d.answer === "string" && typeof d.question_masked === "string";

async function ask(text, retryOf) {
  if (busy || !chat.model) return;
  const question = text.trim();
  if (!question) return showFormError("질문을 입력해 주세요");
  if (question.length > MAX_LEN) return showFormError(`질문은 ${MAX_LEN}자 이내로 입력해 주세요`);
  showFormError("");
  clearShot();
  ui.pii.hidden = true;  // 이전 질문의 안내가 남지 않게
  // 오류 턴은 앞 대화에도 화면에도 남기지 않는다(계획 기본값 1). 다시 시도는 같은 질문·같은 history
  const prev = retryOf ? retryOf.history : buildHistory(chat.entries.filter((e) => e.turn).map((e) => e.turn));
  const entry = { question, history: prev, pending: true };
  chat.entries = [...chat.entries.filter((e) => !e.error), entry];
  if (!retryOf) {
    ui.question.value = "";
    updateCounter();
  }
  setBusy(true);
  ui.status.textContent = "설명서를 펴 보는 중…";
  renderChat();
  const state = chat;
  const { model } = state;
  let res = null;
  let data = null;
  try {
    const body = { model_id: model.id, question, ...(prev.length ? { history: prev } : {}) };  // 앞 대화가 없으면 보내지 않음
    res = await postJson("/api/ask", body);
    data = await res.json().catch(() => null);
  } catch { /* 네트워크 오류는 아래에서 오류 카드로 */ }
  entry.pending = false;
  const answered = res?.ok && isAnswer(data);
  if (answered) {
    entry.turn = toStoredTurn(data);
    entry.officialUrl = data.official_url;
    saveTurn(state, entry.turn);  // 그사이 새 대화·다른 대화로 옮겼어도 보낸 대화에 저장한다
    // 화면의 대화가 같은 대화면(다시 연 사본 포함) 저장된 턴으로 맞춘다. 방금 답은 entry를 그대로 써서
    // 응답의 official_url을 지키고, 그 화면에서 기다리는 질문·오류 카드는 뒤에 남긴다
    if (chat.conv?.id === state.conv.id) {
      const turns = state.conv.turns;
      const last = state === chat ? [entry] : entriesFrom(turns.slice(-1));
      chat.conv = state.conv;
      chat.entries = [...entriesFrom(turns.slice(0, -1)), ...last, ...chat.entries.filter((e) => e.pending || e.error)];
      if (state !== chat) renderChat();
    }
  }
  if (state !== chat) return;  // 그 밖의 화면 처리는 지금 보고 있는 대화일 때만
  if (answered) {
    ui.pii.hidden = !data.pii_masked;
    ui.status.textContent = "답이 도착했어요";
  } else {
    // 입력 오류는 고쳐서 다시 보내면 되고, 그 밖의 오류는 같은 질문으로 다시 시도한다
    const inputError = ["EMPTY_QUESTION", "QUESTION_TOO_LONG", "INVALID_MODEL", "INVALID_REQUEST"].includes(data?.error_code);
    entry.error = { message: failMessage(res, data), retry: !inputError };
    if (inputError && !ui.question.value) {
      ui.question.value = question;
      updateCounter();
    }
    ui.status.textContent = "";  // 오류 카드는 role="alert"로 알린다
  }
  setBusy(false);
  renderChat();
  if (entry.turn?.kind === "not_found") suggestTerms(state, entry);
}

ui.question.addEventListener("input", updateCounter);
ui.question.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {  // 한글 조합 중 Enter는 무시
    e.preventDefault();
    ask(ui.question.value);
  }
});
ui.form.addEventListener("submit", (e) => {
  e.preventDefault();
  ask(ui.question.value);
});

// ── ⑤ 지난 대화 서랍(설계 2절 ⑤): 카드·대화마다 삭제·전체 삭제(화면 안 확인 단계) ──
const drawer = {
  box: $("drawer"), title: $("drawer-title"), list: $("drawer-list"), empty: $("drawer-empty"), error: $("drawer-error"),
  all: $("delete-all"), confirm: $("delete-confirm"), confirmText: $("delete-confirm-text"), cancel: $("delete-cancel"),
  back: $("drawer-back"),
};
let drawerModels = [];
let closedByLink = false;  // 서랍 안 링크(대화 카드·새 대화)로 닫혔는지

function renderDrawer() {
  const list = knownConversations(drawerModels);
  drawer.list.replaceChildren(...list.map((item) => {
    const del = el("button", "text-button", "지우기");
    del.type = "button";
    del.setAttribute("aria-label", `'${String(item.c.title ?? "")}' 대화 지우기`);
    del.addEventListener("click", () => deleteOne(item.c.id, del));
    const li = el("li", "drawer-item");
    li.append(convCard(item), del);
    return li;
  }));
  drawer.empty.hidden = list.length > 0;
  drawer.all.hidden = list.length === 0;
  drawer.confirm.hidden = true;
  drawer.error.hidden = true;
}

// 지운 대화를 보고 있었으면 그 모델의 새 대화로. 뒤 화면의 최근 대화 카드도 다시 그린다. ids가 null이면 전체
function afterDelete(ids) {
  if (chat.conv && (!ids || ids.includes(chat.conv.id))) {
    resetChat(chat.model, null);
    if (parseRoute(location.hash).screen === "chat") history.replaceState(null, "", chatHash(chat.model.id));
  }
  const { screen } = parseRoute(location.hash);
  if (RECENT_LIMIT[screen]) renderRecent($(`${screen}-recent`), RECENT_LIMIT[screen], drawerModels);
  renderDrawer();
}

function deleteOne(id, button) {
  if (!deleteConversation(storage(), id)) {  // 읽기·쓰기 실패나 다른 버전 데이터: 지우지 않았으니 목록은 그대로
    drawer.error.hidden = false;
    return;
  }
  const i = [...drawer.list.querySelectorAll("button")].indexOf(button);
  afterDelete([id]);
  const rest = [...drawer.list.querySelectorAll("button")];
  (rest[i] ?? rest[i - 1] ?? drawer.title).focus();  // 다음 카드의 삭제 버튼, 없으면 이전 것, 비면 제목
}

function closeConfirm() {
  drawer.confirm.hidden = true;
  drawer.all.hidden = false;
  drawer.all.focus();
}

// ← 주소는 지금 화면 기준(서랍을 열 때와, 열린 채 주소가 바뀔 때 다시 정한다)
function updateBack() {
  const back = parentHash(parseRoute(location.hash), drawerModels);
  if (!back && document.activeElement === drawer.back) drawer.title.focus();  // 숨기기 전에 옮긴다(body로 떨어지지 않게)
  drawer.back.hidden = !back;  // 가전 고르기에서는 ⌂와 같아서 숨긴다
  if (back) drawer.back.href = back;
}

ui.menu.addEventListener("click", async () => {
  drawerModels = await modelsReady;
  renderDrawer();
  updateBack();
  $("drawer-login-error").hidden = true;
  if (!drawer.box.open) drawer.box.showModal();
  drawer.title.focus();
  updateAccount();  // 공개 설정·Supabase는 서랍을 열 때 처음 부른다(첫 화면에서는 부르지 않음)
});
$("drawer-close").addEventListener("click", () => drawer.box.close());
drawer.box.addEventListener("click", (e) => {  // 대화 카드·새 대화는 주소로 이동
  if (!e.target.closest("a")) return;
  closedByLink = true;
  drawer.box.close();
});
// 링크로 닫으면 그 화면의 h1로(주소가 같으면 hashchange가 없어 여기서 옮긴다), 그 밖에는 ☰로(브라우저가 돌려주지 않아도)
drawer.box.addEventListener("close", () => {
  if (closedByLink) heading(parseRoute(location.hash).screen).focus({ preventScroll: true });
  else ui.menu.focus();
  closedByLink = false;
});
drawer.all.addEventListener("click", () => {
  drawer.confirmText.textContent = `대화 ${loadConversations(storage()).length}개를 모두 지울까요?`;
  drawer.all.hidden = true;
  drawer.confirm.hidden = false;
  drawer.cancel.focus();
});
drawer.cancel.addEventListener("click", closeConfirm);
$("delete-ok").addEventListener("click", () => {
  if (!deleteAllConversations(storage())) {
    closeConfirm();
    drawer.error.hidden = false;
    return;
  }
  afterDelete(null);
  drawer.title.focus();
});

// ── 2차 내 모델 요청(계획 Task 6): 로그인은 요청할 때만(로그인 벽 없음). 첫 화면에서는 Supabase를 부르지 않는다 ──
const RETURN_KEY = "pyeobom.returnTo";  // 구글로 떠나기 전 경로(#request/<가전>)만 둔다. 이메일은 두지 않는다
const req = {
  kind: $("request-kind"), form: $("request-form"), brand: $("request-brand"), model: $("request-model"),
  hint: $("request-hint"), error: $("request-error"), submit: $("request-submit"),
  exists: $("request-exists"), existsName: $("request-exists-name"), done: $("request-done"),
};
let requestAppliance = null;
let existingModel = null;

function prepareRequest(appliance) {  // 같은 가전이면 입력한 값은 그대로 두고 안내만 지운다(로그인하고 돌아와도 이어서 쓰게)
  if (appliance !== requestAppliance) req.form.reset();  // 다른 가전이면 앞 가전의 브랜드·모델명을 지운다
  requestAppliance = appliance;
  if (requestedName) {  // 라벨 사진에서 읽은 모델명(v4.2). 보내는 것은 사용자가 한다
    req.model.value = requestedName;
    req.brand.value = "";  // 앞서 적은 다른 회사 이름과 섞이지 않게
  }
  requestedName = "";
  req.kind.textContent = APPLIANCES[appliance];
  req.error.hidden = req.exists.hidden = req.done.hidden = true;
  if ($("switch-confirm").open) $("switch-confirm").close();
}

// 모델명 찾는 법은 1.5차 모델 카드의 안내를 다시 쓴다. 모델이 없는 종류(건조기)는 세탁기 안내(둘 다 본체 라벨)
function showRequestHint(appliance, models) {
  const source = models.find((m) => m.appliance === appliance) ?? models.find((m) => m.appliance === "washer");
  req.hint.hidden = !source;
  if (source) req.hint.replaceChildren(el("strong", null, "모델명 찾는 법 "), source.model_name_hint);
}

// 안내 글자는 보일 때만 넣는다(숨은 같은 문장이 여러 곳에 남지 않게)
function showError(box, message) {
  box.textContent = message;
  box.hidden = false;
}
const showRequestError = (message) => showError(req.error, message);

// 요청 화면: 로그인한 메일(= 알림 받을 메일)과 로그인 방식(L1)을 보이고, 로그인 전이면 시트를 연다
let currentAccount = { email: "", method: null };
let googleReturn = null;  // 구글에서 돌아오는 중이면 세션 교환을 기다리는 약속(성공 여부)

function showAccount(session) {
  currentAccount = { email: session.user?.email ?? "", method: signInMethod(session) };
  $("request-account").hidden = $("account-switch").hidden = false;
  $("request-account-label").textContent = withMethod("알림 받을 메일", currentAccount.method);
  $("request-email").textContent = currentAccount.email;
}

// 로그아웃되면 화면 어디에도 이전 메일이 남지 않게 지운다
function clearAccount() {
  currentAccount = { email: "", method: null };
  $("request-account").hidden = true;
  for (const id of ["request-email", "switch-current-email", "login-sent-email"]) $(id).textContent = "";
  $("login-email").value = "";
}

async function requireLogin(hash) {
  if (googleReturn) {  // 교환이 끝날 때까지 "로그인 확인 중…"
    $("request-account").hidden = false;
    $("account-switch").hidden = true;
    $("request-account-label").textContent = "알림 받을 메일";
    $("request-email").textContent = "로그인 확인 중…";
    if (!(await googleReturn)) {  // 실패는 finishGoogleLogin·failGoogleLogin이 시트와 문구로 알린다
      const auth = await initAuth();
      const session = auth ? await auth.session() : null;
      if (session) showAccount(session);  // 계정 바꾸기 중 실패면 이전 계정 그대로
      else clearAccount();
      return;
    }
  }
  const auth = await initAuth();
  const session = auth ? await auth.session() : null;
  if (session) showAccount(session);
  else clearAccount();
  if (!auth) showRequestError(UNAVAILABLE);
  else if (!session) openLogin({ reason: true, then: hash });
}

// 로그인 상태가 바뀌면(로그아웃·토큰 만료·새 로그인) 요청 화면 상자와 서랍을 함께 고친다.
// 요청 화면에서 로그아웃되면 그 가전의 모델 화면([내 모델이 없어요])으로 돌아가고 입력값을 지운다
onAuthChange((event, session) => {
  updateAccount();
  const route = parseRoute(location.hash);
  if (event === "SIGNED_OUT") {
    clearAccount();
    hideLandingRequests();  // 다른 계정으로 바꾸는 장면에서 앞 계정의 요약·목록이 남지 않게
    clearRequests();
    if (route.screen === "requests") location.hash = "";
    if (route.screen === "request") {
      req.form.reset();
      location.hash = `#model/${route.appliance}`;
    }
  } else if (session && route.screen === "request" && !googleReturn) {
    showAccount(session);
  }
});
const withMethod = (label, method) => (method ? `${label} · ${method}` : label);

// 계정 바꾸기(S1): 막 위 확인 팝업 → [바꾸기]면 로그아웃 없이 빈 로그인 창. 새 로그인이 끝나면 그 세션으로 바뀌고, 닫으면 지금 계정 그대로
const switchConfirm = $("switch-confirm");
$("account-switch").addEventListener("click", () => {
  $("switch-current-label").textContent = withMethod("지금 계정", currentAccount.method);
  $("switch-current-email").textContent = currentAccount.email;
  switchConfirm.showModal();  // Esc·막 누르기(closedby="any")는 브라우저가 닫는다
  $("switch-cancel").focus();
});
switchConfirm.addEventListener("close", () => $("account-switch").focus());
$("switch-cancel").addEventListener("click", () => switchConfirm.close());
$("switch-ok").addEventListener("click", () => {
  switchConfirm.close();
  $("account-switch").focus();  // 시트를 닫으면 포커스가 [계정 바꾸기]로 돌아오게 시트를 열기 전에 옮긴다
  openLogin({ mode: "switch", then: location.hash });
});

$("no-model").addEventListener("click", async () => {
  const appliance = parseRoute(location.hash).appliance;
  $("no-model-error").hidden = true;
  const auth = await initAuth();
  if (!auth) {
    showError($("no-model-error"), UNAVAILABLE);
    return;
  }
  const target = `#request/${appliance}`;
  if (await auth.session()) location.hash = target;
  else openLogin({ reason: true, then: target });
});

req.form.addEventListener("submit", async (e) => {
  e.preventDefault();
  req.error.hidden = req.exists.hidden = req.done.hidden = true;
  const input = { appliance: requestAppliance, brand: req.brand.value, modelText: req.model.value };
  const invalid = validateRequest(input);
  if (invalid) return showRequestError(invalid);
  existingModel = findExistingModel(await modelsReady, requestAppliance, input.modelText);
  if (existingModel) {  // 이미 있는 모델은 요청을 넣지 않고 바로 질문하게 한다
    req.existsName.textContent = existingModel.name;
    req.exists.hidden = false;
    return;
  }
  const auth = await initAuth();
  if (!auth) return showRequestError(UNAVAILABLE);
  req.submit.disabled = true;
  let result;
  try {
    result = await auth.client.from("model_requests").insert(requestRow(input));
  } catch {
    result = { status: 0, error: {} };
  } finally {
    req.submit.disabled = false;
  }
  if (!result.error) {
    req.form.reset();
    req.done.hidden = false;
    return;
  }
  const message = requestErrorMessage(result);
  if (message === LOGIN_REQUIRED) openLogin({ reason: true, then: location.hash });
  else showRequestError(message);
});
$("request-ask").addEventListener("click", () => { location.hash = chatHash(existingModel.id); });

// ── 2차 Task 11 ① 내 요청(설계 docs/superpowers/specs/2026-11-27-my-requests-design.md) ──
// 화면이 Supabase에서 바로 읽고, 본인 것만 읽히는 일은 RLS "본인 요청만 읽기"가 맡는다. 이메일·user_id는 읽지 않는다
const REQUEST_COLUMNS = "id,category,brand,model_text,status,model_id,reason,updated_at";
const landingRequests = $("landing-requests");

// { auth: null } 쓸 수 없음 / { session: null } 로그인 안 됨 / { rows: null } 읽기 실패 / { rows: [...] }
async function readMyRequests() {
  try {
    const auth = await initAuth();
    if (!auth) return { auth: null };
    const session = await auth.session();
    if (!session) return { auth, session: null };
    const { data, error } = await auth.client.from("model_requests").select(REQUEST_COLUMNS);
    return { auth, session, rows: error ? null : (data ?? []) };
  } catch {
    return { auth: null };  // 망가진 로그인 기록·연결 끊김: 화면은 그대로 두고 요약만 없앤다
  }
}

function hideLandingRequests() {
  landingRequests.hidden = true;
  $("landing-requests-title").textContent = "";
  $("landing-requests-meta").replaceChildren();
}

// 첫 화면은 이 브라우저에 로그인 기록이 있을 때만 Supabase를 부른다(로그인하지 않은 방문자는 아무것도 부르지 않음)
async function renderLandingRequests(id) {
  if (!hasSavedLogin(storage())) return hideLandingRequests();
  const { rows } = await readMyRequests();
  if (id !== renderId) return;  // 그사이 다른 화면으로 옮겼으면 버린다
  if (!rows || rows.length === 0) return hideLandingRequests();
  const { total, parts } = summarizeRequests(rows);
  $("landing-requests-title").textContent = `내 요청 ${total}건`;
  $("landing-requests-meta").replaceChildren(...parts.flatMap(({ status, count }, i) => {
    const text = `${status} ${count}`;
    return [...(i ? [" · "] : []), status === "추가됨" ? el("strong", null, text) : text];
  }));
  landingRequests.hidden = false;
}

function clearRequests() {
  $("requests-list").replaceChildren();
  $("requests-empty").hidden = $("requests-note").hidden = $("requests-error").hidden = true;
}

// 한 줄: 제목 / 가전 · 상태(굵게) · 바뀐 날 / (추가됨) 눌러서 바로 질문하기 · (추가 어려움) 사유. 글자는 textContent로만
function requestItem(view) {
  const card = el(view.href ? "a" : "div", "conv-card request-item");
  if (view.href) card.href = view.href;
  const text = el("span", "card-text");
  const meta = el("span", "card-meta", `${APPLIANCES[view.category] ?? ""} · `);
  meta.append(el("strong", null, view.status));
  const date = formatDate(view.updatedAt);
  if (date) meta.append(" · ", el("span", "card-date", date));
  text.append(el("span", "card-title", view.title), meta);
  if (view.extra) text.append(el("span", "card-meta", view.extra));
  card.append(text);
  if (view.href) card.append(icon("chevron"));
  const li = el("li");
  li.append(card);
  return li;
}

async function renderRequests(id, models) {
  if (googleReturn && !(await googleReturn)) return;  // 구글에서 돌아오는 중이면 교환을 기다린다(실패는 시트로 알림)
  const result = await readMyRequests();
  if (id !== renderId) return;
  clearRequests();
  if (!result.auth || result.rows === null) return showError($("requests-error"), UNAVAILABLE);
  if (!result.session) return openLogin({ then: "#requests" });
  const rows = sortRequests(result.rows);
  if (rows.length === 0) {
    $("requests-empty").hidden = false;
    return;
  }
  const deployed = new Set(models.map((m) => m.id));
  $("requests-list").replaceChildren(...rows.map((row) => requestItem(requestView(row, deployed))));
  $("requests-note").hidden = false;
}

// ── 로그인 시트(덧붙임 D-3·D-4): ① 이메일 → 코드 보내기 또는 구글 ② 코드 입력 ──
const WRONG_CODE = "코드가 맞지 않아요. 다시 확인해 주세요";
const RESEND_WAIT = "잠시 뒤에 다시 보낼 수 있어요";
const SEND_FAILED = "메일을 보내지 못했어요. 잠시 뒤 다시 시도해 주세요";
const LOGIN_REASON = "모델이 추가되면 메일로 알려 드릴게요. 받을 이메일을 확인할게요";
const SWITCH_GUIDE = "새 계정으로 로그인하면 알림을 그 메일로 보내 드려요";
const login = {
  box: $("login-sheet"), title: $("login-title"), reason: $("login-reason"), emailForm: $("login-email-form"), email: $("login-email"),
  emailError: $("login-email-error"), codeForm: $("login-code-form"), code: $("login-code"), codeError: $("login-code-error"),
  sentEmail: $("login-sent-email"), resent: $("login-resent"),
};
let loginThen = null;  // 로그인한 뒤 갈 주소(요청 화면). 서랍에서 열면 없음
let sentTo = "";

function loginStep(n) {
  login.emailForm.hidden = n !== 1;
  login.codeForm.hidden = n !== 2;
  login.emailError.hidden = login.codeError.hidden = login.resent.hidden = true;
  (n === 1 ? login.email : login.code).focus();
}

const loginError = showError;

async function whileBusy(box, work) {
  const buttons = [...box.querySelectorAll("button")];
  const active = document.activeElement;  // 잠긴 버튼에서 포커스가 body로 떨어지므로 끝나면 돌려준다
  buttons.forEach((b) => { b.disabled = true; });
  try {
    return await work();
  } finally {
    buttons.forEach((b) => { b.disabled = false; });
    if (buttons.includes(active)) active.focus();
  }
}

// mode "switch"(계정 바꾸기)는 제목·맨 위 안내만 다르다. 새로 열면 이메일 칸은 늘 비운다([수정]으로 돌아올 때만 남김)
function openLogin({ reason = false, then = null, mode = "login" } = {}) {
  // 이미 열려 있으면 다시 초기화하지 않는다: 구글 실패 문구를 띄운 뒤 요청 화면이 늦게(모델 목록을 받은 뒤) 시트를 열어도 문구가 남게
  if (login.box.open) return;
  const switching = mode === "switch";
  loginThen = then;
  login.title.textContent = switching ? "다른 계정으로 로그인" : "로그인";
  login.reason.textContent = switching ? SWITCH_GUIDE : LOGIN_REASON;
  login.reason.hidden = !(reason || switching);
  login.email.value = "";
  if (!login.box.open) login.box.showModal();
  loginStep(1);
}

const sendError = (error) => (error.status === 429 ? RESEND_WAIT : SEND_FAILED);  // 같은 사람 60초에 1번(429)

login.emailForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const email = login.email.value.trim();
  if (!email || !login.email.checkValidity()) return loginError(login.emailError, "이메일 주소를 확인해 주세요");
  const auth = await initAuth();
  if (!auth) return loginError(login.emailError, UNAVAILABLE);
  const error = await whileBusy(login.emailForm, () => auth.sendCode(email));
  if (error) return loginError(login.emailError, sendError(error));
  sentTo = email;
  login.sentEmail.textContent = email;
  login.code.value = "";
  loginStep(2);
});

login.codeForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  login.resent.hidden = true;
  const code = login.code.value.replace(/\s/g, "");
  if (!isOtpCode(code)) return loginError(login.codeError, "숫자 6~10자리 코드를 넣어 주세요");
  const auth = await initAuth();
  if (!auth) return loginError(login.codeError, UNAVAILABLE);
  const error = await whileBusy(login.codeForm, () => auth.verifyCode(sentTo, code));
  if (error) return loginError(login.codeError, error.status && error.status < 500 ? WRONG_CODE : UNAVAILABLE);
  login.box.close();
  updateAccount();
  if (!loginThen) return;
  if (location.hash === loginThen) render(true);
  else location.hash = loginThen;
});

$("login-resend").addEventListener("click", async () => {
  login.codeError.hidden = login.resent.hidden = true;
  const auth = await initAuth();
  const error = auth ? await whileBusy(login.codeForm, () => auth.sendCode(sentTo)) : { status: 0 };
  if (error) loginError(login.codeError, sendError(error));
  else login.resent.hidden = false;
});
$("login-edit").addEventListener("click", () => loginStep(1));
$("login-close").addEventListener("click", () => login.box.close());

$("login-google").addEventListener("click", async () => {
  const auth = await initAuth();
  if (!auth) return loginError(login.emailError, UNAVAILABLE);
  try { sessionStorage.setItem(RETURN_KEY, loginThen ?? location.hash); } catch { /* 저장 못 하면 돌아와서 첫 화면 */ }
  // 돌아올 주소는 # 없는 사이트 주소(PKCE의 ?code=와 우리 # 경로가 섞이지 않게)
  const { error } = await auth.google(`${location.origin}/`);
  if (error) loginError(login.emailError, UNAVAILABLE);
});

// 서랍의 로그인·로그아웃(덧붙임 D-2): 로그인하면 같은 자리에 로그아웃
async function updateAccount() {
  const auth = await initAuth();
  const session = auth ? await auth.session() : null;
  const email = session?.user?.email ?? "";
  const method = session ? signInMethod(session) : null;
  $("drawer-avatar").textContent = email.charAt(0).toUpperCase();  // 프로필 사진 대신 메일 첫 글자(장식)
  $("drawer-email").textContent = email;
  $("drawer-method").textContent = method ?? "";
  $("drawer-method").hidden = !method;
  $("drawer-avatar").hidden = $("drawer-account-text").hidden = $("drawer-logout").hidden = !session;
  $("drawer-login").hidden = Boolean(session);
}
$("drawer-login").addEventListener("click", async () => {
  $("drawer-login-error").hidden = true;
  if (!(await initAuth())) {
    showError($("drawer-login-error"), UNAVAILABLE);
    return;
  }
  drawer.box.close();
  openLogin();
});
const LOGOUT_FAILED = "로그아웃하지 못했어요. 다시 시도해 주세요";
$("drawer-logout").addEventListener("click", async () => {
  $("drawer-login-error").hidden = true;
  const auth = await initAuth();
  try {
    await auth?.signOut();  // scope local은 이 기기의 세션부터 지운 뒤 서버에 알린다(서버만 실패하면 이 기기는 로그아웃됨)
  } catch { /* 세션을 지우지 못했으면 아래에서 남은 세션으로 안다 */ }
  if (!auth || (await auth.session())) {  // 이 기기에 세션이 남아 있으면 실패: 계정 줄은 그대로 두고 알린다
    showError($("drawer-login-error"), LOGOUT_FAILED);
    return;
  }
  await updateAccount();
  $("drawer-login").focus();  // 숨은 [로그아웃] 대신 같은 자리에 보이는 [로그인]으로
});

// 구글에서 돌아오면(?code=) 경로는 시작할 때 이미 복원했다(아래). 여기서는 세션 교환을 기다리고, 실패면 시트와 문구
const LOGIN_FAILED = "로그인하지 못했어요. 다시 시도해 주세요";
// 성공은 세션이 있는지가 아니라 교환 결과로 본다: 계정 바꾸기 중 실패면 이전 세션이 남아 있다
async function finishGoogleLogin() {
  const auth = await initAuth();
  const exchange = auth ? await auth.client.auth.initialize() : { error: true };  // detectSessionInUrl의 교환 결과
  const session = auth ? await auth.session() : null;
  history.replaceState(null, "", location.pathname + location.hash);  // 주소의 code는 지운다(성공이면 supabase-js도 지움)
  googleReturn = null;
  updateAccount();
  const ok = !exchange.error && Boolean(session);
  if (!ok) showGoogleFailure();
  return ok;
}

// 구글 창에서 취소하면 ?error=로 돌아온다: Supabase는 부르지 않고 시트와 실패 문구만(첫 화면을 그린 뒤)
async function failGoogleLogin() {
  await Promise.resolve();
  googleReturn = null;
  showGoogleFailure();
  return false;
}

function showGoogleFailure() {
  openLogin({ reason: parseRoute(location.hash).screen === "request", then: location.hash || null });
  showError(login.emailError, LOGIN_FAILED);
}

// 막(바깥)을 누르면 닫는다. closedby="any"를 모르는 브라우저(사파리 등)에서도 같게: 창 안쪽 상자 밖을 누르면 대상이 dialog 자신
for (const box of [drawer.box, login.box, switchConfirm]) {
  box.addEventListener("click", (e) => { if (e.target === box) box.close(); });
}

// 처음 열면 # 부분과 상관없이 랜딩(계획 기본값 3). 주소의 #도 지워 뒤로 가기가 랜딩으로 오게 한다.
// 단, 구글에서 돌아온 주소(?code=)에 떠나기 전 경로가 있으면 첫 화면을 그리기 전에 그 경로로 바로 간다
const authParams = new URLSearchParams(location.search);
const authCode = authParams.has("code");
const authError = !authCode && authParams.has("error");  // 구글 창에서 취소 등
let returnPath = "";
if (authCode || authError) {
  try {
    returnPath = sessionStorage.getItem(RETURN_KEY) ?? "";
    sessionStorage.removeItem(RETURN_KEY);
  } catch { /* 저장소를 못 쓰면 첫 화면 */ }
  if (parseRoute(returnPath).screen === "landing") returnPath = "";  // 우리 주소 형식일 때만
  googleReturn = authCode ? finishGoogleLogin() : failGoogleLogin();
}
// 오류로 돌아왔으면 주소의 오류 값은 지운다(code는 교환 뒤 finishGoogleLogin이 지움)
history.replaceState(null, "", location.pathname + (authError ? "" : location.search) + returnPath);
window.addEventListener("hashchange", () => {
  if (drawer.box.open) updateBack();  // 서랍이 열린 채 브라우저 뒤로·앞으로
  render(true);
});
render(false);
document.documentElement.classList.remove("auth-return");
