// 쪽 그림을 로컬 도구로 읽는다(사진으로 묻기 1단계 도구 비교). 쪽마다 JSON 한 줄(file, text, ms)을 낸다.
// node measure/page_ocr.mjs <kordoc|tesseract|tesseract-lines> <그림…>
// tesseract-lines는 text 대신 lines(줄마다 [낱말, 네 꼭짓점])를 낸다(measure/photo_compare.py가 씀).
// kordoc은 처음 한 번 읽기 모델을 huggingface.co에서 받는다. 받은 뒤에는 KORDOC_OFFLINE=1로 통신을 막을 수 있다.
import { copyFileSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";

const require = createRequire(import.meta.url);

async function kordoc() {
  const { parseImage } = await import("kordoc");
  return {
    read: async (png) => {
      const result = await parseImage(png.buffer.slice(png.byteOffset, png.byteOffset + png.byteLength));
      if (!result.success) throw new Error(`kordoc ${result.code ?? "실패"}`);
      return result.markdown;
    },
    close: async () => {},
  };
}

async function tesseract(read = async (worker, png) => (await worker.recognize(png)).data.text) {
  const { createWorker } = await import("tesseract.js");
  // 언어 자료는 npm 패키지에 든 파일을 쓴다(인터넷에서 받지 않음). langPath가 폴더 하나만 받아 임시 폴더에 모은다
  const langPath = mkdtempSync(join(tmpdir(), "tessdata-"));
  for (const code of ["kor", "eng"]) {
    const name = `${code}.traineddata.gz`;
    copyFileSync(join(dirname(require.resolve(`@tesseract.js-data/${code}/package.json`)), "4.0.0_best_int", name), join(langPath, name));
  }
  const worker = await createWorker(["kor", "eng"], 1, { langPath, cacheMethod: "none" });
  rmSync(langPath, { recursive: true });
  return { read: (png) => read(worker, png), close: () => worker.terminate() };
}

async function readLines(worker, image) {
  const { data } = await worker.recognize(image, {}, { text: true, blocks: true });
  const corners = ({ x0, y0, x1, y1 }) => [[x0, y0], [x1, y0], [x1, y1], [x0, y1]];
  const lines = (data.blocks ?? []).flatMap((b) => b.paragraphs).flatMap((p) => p.lines);
  return { lines: lines.map((line) => line.words.map((w) => [w.text, corners(w.bbox)])) };
}

const [tool, ...files] = process.argv.slice(2);
const open = { kordoc, tesseract: () => tesseract(), "tesseract-lines": () => tesseract(readLines) }[tool];
if (!open || !files.length) {
  console.error("사용법: node measure/page_ocr.mjs <kordoc|tesseract|tesseract-lines> <그림…>");
  process.exit(2);
}
const reader = await open();
for (const file of files) {
  const png = readFileSync(file);
  const start = performance.now();
  const result = await reader.read(png);
  process.stdout.write(JSON.stringify({ file, ...(typeof result === "string" ? { text: result } : result), ms: Math.round(performance.now() - start) }) + "\n");
}
await reader.close();
