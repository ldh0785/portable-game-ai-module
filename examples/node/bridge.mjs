/** Trusted Node.js game server example. Run from the repository root. */
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { once } from "node:events";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";

const child = spawn(process.env.PYTHON || "python", ["-B", "-u", "-m", "game_ai.bridge"], {
  cwd: fileURLToPath(new URL("../../", import.meta.url)),
  stdio: ["pipe", "pipe", "inherit"],
});
const exit = once(child, "close");
const lines = createInterface({ input: child.stdout, crlfDelay: Infinity })[Symbol.asyncIterator]();

// One outstanding request per stream. Keep the authoritative state on this side.
async function call(request) {
  child.stdin.write(JSON.stringify(request) + "\n");
  const { value, done } = await lines.next();
  if (done) throw new Error("AI process closed");
  const reply = JSON.parse(value);
  if (!reply.ok) throw new Error(reply.error);
  return reply.result;
}

const clock = () => Math.floor(Date.now() / 1000);
const actor = { world: "harbor", id: "courier", role: "companion", owner: "lea",
                revision: 7, zone: "pier", distance: 12 };
const targets = new Map([["lea", "mill"]]);
const options = () => [
  { id: "regroup", kind: "follow", target: actor.owner },
  { id: "wait", kind: "rest" },
];
function apply(reply) {
  // No await between checking state and mutating this single-threaded host.
  const option = options().find(o => o.id === reply.ids[0]);
  if (actor.revision !== reply.revision || option?.kind !== "follow" ||
      option.target !== actor.owner || !targets.has(actor.owner)) return false;
  actor.zone = targets.get(actor.owner);
  actor.distance = 0;
  actor.revision++;
  return true;
}

try {
  const offer = await call({ op: "plan", actor, options: options(), now: clock() });
  assert.equal(apply(offer), true);
  assert.equal(apply(offer), false);
  assert.equal(actor.zone, "mill");

  const session = { world: actor.world, player: actor.owner, speaker: "baker" };
  const persona = { voice: "짧고 친근한 말투", lines: ["빵이 막 나왔어!"] };
  const greeting = await call({ ...session, op: "greet", persona, now: clock() });
  const turn = await call({ ...session, op: "begin", persona, now: clock(), opening: greeting,
                            text: "무슨 빵이야?", zone: actor.zone });
  // Substitute a server-side model call here. Its text cannot execute game commands.
  assert.equal(turn.messages.at(-1).role, "user");
  const answer = await call({ ...session, op: "finish", token: turn.token, now: clock(),
                              answer: "오늘은 호밀빵이야." });
  assert.equal(answer, "오늘은 호밀빵이야.");
  console.log(actor.zone, greeting, answer);
} finally {
  child.stdin.end();
  const [code] = await exit;
  assert.equal(code, 0);
}
