// Which lines of web/src ran while the tests did. scripts/check_page_coverage.py runs this, with the
// folder of the counts. What it finds goes to its output as JSON: {file: [lines that ran, lines]}.
//
// Two counts are joined. browser/ has one from Chromium for each page a test opened, in places of the
// built page, and web/maps/ leads those back to the source. node/ has those of the tests that run a
// file of web/src as it is.
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { encodedMap, FlattenMap } from "@jridgewell/trace-mapping";
import { CoverageReport } from "monocart-coverage-reports";

const WEB = dirname(fileURLToPath(import.meta.url));
const SRC = join(WEB, "src");
const BUILT = join(WEB, "..", "src", "redoubt", "api", "page");
const [counts] = process.argv.slice(2);

const json = (file) => JSON.parse(readFileSync(file, "utf8"));
const all = (folder) => (existsSync(folder) ? readdirSync(folder).map((name) => json(join(folder, name))) : []);

/** Chromium's count of one built file, with the file and its map. */
function withSource(entry) {
  const source = readFileSync(join(BUILT, entry.url), "utf8");
  const named = [...source.matchAll(/sourceMappingURL=([\w.-]+\.js\.map)/g)].at(-1)?.[1];
  if (!named) return null; // the browser's own start, which has no code of ours
  const map = encodedMap(new FlattenMap(json(join(WEB, "maps", named)))); // Next.js writes it in sections
  return { ...entry, url: `http://page/${entry.url}`, source, sourceMap: { ...map, version: 3 } };
}

/** For each file of web/src that a test ran in Node: whether each character of it ran. Node takes the
 * types out and leaves spaces, so the places are those of the source. */
function inNode() {
  const ran = {};
  for (const { result } of all(join(counts, "node"))) {
    for (const { url, functions } of result) {
      if (!url.startsWith("file:")) continue;
      const file = fileURLToPath(url.split("?")[0]);
      if (dirname(file) !== SRC) continue;
      const here = new Uint8Array(readFileSync(file, "utf8").length).fill(1);
      const ranges = functions.flatMap((one) => one.ranges);
      ranges.sort((a, b) => a.startOffset - b.startOffset || b.endOffset - a.endOffset); // the inner ones last
      for (const { startOffset, endOffset, count } of ranges) here.fill(count > 0 ? 1 : 0, startOffset, endOffset);
      const before = (ran[file] ??= new Uint8Array(here.length));
      here.forEach((yes, at) => (before[at] |= yes));
    }
  }
  return ran;
}

const folder = mkdtempSync(join(tmpdir(), "page-coverage-"));
const report = new CoverageReport({
  outputDir: folder,
  reports: [["json", { file: "all.json" }]],
  logging: "error",
  sourceFilter: (path) => /(^|\/)src\/.*\.tsx?$/.test(path) && !path.includes("node_modules"),
});
for (const entries of all(join(counts, "browser"))) {
  const ours = entries.map(withSource).filter(Boolean);
  if (ours.length > 0) await report.add(ours);
}
await report.generate();
const found = existsSync(join(folder, "all.json")) ? json(join(folder, "all.json")) : {};
rmSync(folder, { recursive: true });

const node = inNode();
const files = {};
for (const [path, { statementMap, s }] of Object.entries(found)) {
  const name = path.slice(path.lastIndexOf("src/") + 4);
  const file = join(SRC, name);
  const text = readFileSync(file, "utf8");
  const starts = [0];
  for (let at = text.indexOf("\n"); at >= 0; at = text.indexOf("\n", at + 1)) starts.push(at + 1);
  const lines = {};
  for (const [id, { start }] of Object.entries(statementMap)) {
    const there = node[file]?.[starts[start.line - 1] + start.column] === 1;
    lines[start.line] = lines[start.line] || s[id] > 0 || there;
  }
  files[name] = [Object.keys(lines).filter((n) => lines[n]).map(Number), Object.keys(lines).map(Number)];
}
console.log(JSON.stringify(files));
