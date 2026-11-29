import { copyFile, mkdir, readFile, rm, writeFile } from "node:fs/promises";

const source = new URL("../../navigator/", import.meta.url);
const assets = new URL("../public/navigator-assets/", import.meta.url);
const html = await readFile(new URL("index.html", source), "utf8");
const head = html.match(/<head>([\s\S]*?)<\/head>/)?.[1];
const body = html.match(/<body>([\s\S]*?)<\/body>/)?.[1];
const theme = head?.match(/<script>([\s\S]*?)<\/script>/)?.[1];
const tokens = head?.match(/<style>([\s\S]*?)<\/style>/)?.[1];
const stylesheet = head?.match(/<link rel="stylesheet" href="(css\/[\w-]+\.css)">/)?.[1];
if (!body || !theme || !tokens || !stylesheet) {
  throw new Error("The classic demo must provide a body, a theme script, tokens and a local stylesheet.");
}

const scripts = [];
const markup = body.replace(/<script src="((?:data|js)\/[\w-]+\.js)"><\/script>/g, (_, path) => {
  scripts.push(path);
  return "";
}).trim();
if (!scripts.length || /<script\b/i.test(markup)) {
  throw new Error("The classic demo body must load its scripts from local data/ or js/ files.");
}

await rm(assets, { recursive: true, force: true });
for (const path of [stylesheet, ...scripts]) {
  const file = new URL(path, assets);
  await mkdir(new URL(".", file), { recursive: true });
  await copyFile(new URL(path, source), file);
}
await writeFile(
  new URL("../app/classic.generated.json", import.meta.url),
  JSON.stringify({ markup, scripts, stylesheet, theme, tokens }),
);
