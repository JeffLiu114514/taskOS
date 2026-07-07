import { readFile } from "node:fs/promises";
import path from "node:path";

const cwd = process.cwd();
const zhPath = path.join(cwd, "apps/web/src/i18n/locales/zh-CN.json");
const enPath = path.join(cwd, "apps/web/src/i18n/locales/en-US.json");

const [zhRaw, enRaw] = await Promise.all([readFile(zhPath, "utf8"), readFile(enPath, "utf8")]);
const zh = JSON.parse(zhRaw);
const en = JSON.parse(enRaw);

const flatten = (value, prefix = "") =>
  Object.entries(value).flatMap(([key, nested]) => {
    const next = prefix ? `${prefix}.${key}` : key;
    if (nested && typeof nested === "object" && !Array.isArray(nested)) {
      return flatten(nested, next);
    }
    return [next];
  });

const zhKeys = new Set(flatten(zh));
const enKeys = new Set(flatten(en));
const missingInZh = [...enKeys].filter((key) => !zhKeys.has(key));
const missingInEn = [...zhKeys].filter((key) => !enKeys.has(key));

if (missingInZh.length || missingInEn.length) {
  if (missingInZh.length) {
    console.error("Missing in zh-CN:", missingInZh.join(", "));
  }
  if (missingInEn.length) {
    console.error("Missing in en-US:", missingInEn.join(", "));
  }
  process.exit(1);
}

console.log("i18n keys match");
