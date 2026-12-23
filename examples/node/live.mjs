/** Thinking events and warm-up over HTTP. Start the server first:
 *    python -m game_ai.web --model-url http://127.0.0.1:8080/v1/chat/completions --model gemma --no-think
 *    node examples/node/live.mjs "What do you sell?"
 */
import { pathToFileURL } from "node:url";

/** Send one player line. handlers: thinkingStart, thinkingEnd, done, error. */
export async function talk(url, request, handlers = {}, signal) {
  let thinking = false;
  const endThinking = () => { if (thinking) { thinking = false; handlers.thinkingEnd?.(); } };
  try {
    const reply = await fetch(url + "/talk", { method: "POST", body: JSON.stringify(request), signal });
    if (!reply.headers.get("content-type")?.startsWith("text/event-stream")) {
      return handlers.error?.((await reply.json()).code ?? "unexpected");
    }
    let rest = "", ended = false;
    const decoder = new TextDecoder();
    for await (const chunk of reply.body) {
      const parts = (rest + decoder.decode(chunk, { stream: true })).split("\n\n");
      rest = parts.pop();
      for (const part of parts) {
        const data = part.split("\n").find(l => l.startsWith("data: "));
        if (!data) continue;
        const e = JSON.parse(data.slice(6));
        if (e.event === "thinking_start") { thinking = true; handlers.thinkingStart?.(); }
        if (e.event === "thinking_end") endThinking();
        if (["done", "cancelled", "error"].includes(e.event)) { ended = true; endThinking(); }
        if (e.event === "done") handlers.done?.(e);
        if (e.event === "error") handlers.error?.(e.code);
      }
    }
    if (!ended) handlers.error?.("disconnected");
  } catch (error) {
    if (!signal?.aborted) handlers.error?.("unreachable");
  } finally {
    endThinking();
  }
}

/** Call when the player comes near the character. */
export const warmup = (url, request) => post(url + "/warmup", request);

/** What the character remembers (server started with --fields). op: list, approve, reject, forget, reset.
 *  A done event with `memory` holds a new value; approve it with its token. */
export const memory = (url, op, request) => post(url + "/memory", { ...request, op });

const post = (url, body) =>
  fetch(url, { method: "POST", body: JSON.stringify(body) }).then(r => r.json(), () => null);

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const url = process.env.GAME_AI_URL || "http://127.0.0.1:8766";
  const request = { world: "harbor", player: "lea", speaker: "baker", text: process.argv[2] || "What do you sell?",
                    persona: { voice: "A cheerful baker. Sells rye bread and honey cake.", lines: ["Fresh bread!"] } };
  await warmup(url, request);
  await talk(url, request, {
    thinkingStart: () => process.stdout.write("..."),
    thinkingEnd: () => process.stdout.write("\r   \r"),
    done: e => console.log(`${e.answer}\n(${e.status}, ${e.ms} ms)`),
    error: code => console.log("error: " + code),
  });
}
