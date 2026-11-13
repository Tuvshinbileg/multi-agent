// Parses every mock reply against the generated library spec and fails on any problem.
// Run: npm run check:mock  (after npm run prompt:gen)
import { readFileSync } from "node:fs";
import { createParser } from "@openuidev/lang-core";
import { allReplies } from "../src/lib/mock/scenarios";

const spec = JSON.parse(readFileSync("../backend/app/prompts/system_prompt.spec.json", "utf8"));
const parser = createParser(spec.schema, spec.root);
let failed = false;
for (const [name, reply] of Object.entries(allReplies())) {
  const r = parser.parse(reply.program);
  const { errors, unresolved, orphaned, incomplete } = r.meta;
  const ok = r.root && !errors.length && !unresolved.length && !orphaned.length && !incomplete;
  console.log(`${ok ? "OK  " : "FAIL"} ${name}`);
  if (!ok) {
    failed = true;
    console.log(JSON.stringify({ root: !!r.root, errors, unresolved, orphaned, incomplete }, null, 2));
  }
}
process.exit(failed ? 1 : 0);
