const assert = require("node:assert/strict");
const test = require("node:test");

require("../../app/static/js/score_queue.js");

function setup(answers, saved = {}) {
  const store = { ...saved };
  const log = { sent: [], states: [], clock: 0 };
  const queue = new globalThis.ScoreQueue({
    key: "k",
    storage: {
      getItem: (key) => store[key] ?? null,
      setItem: (key, value) => (store[key] = value),
      removeItem: (key) => delete store[key],
    },
    now: () => log.clock,
    onState: (state) => log.states.push(state),
    onChange: () => {},
    async send(item, secondsAgo) {
      const answer = answers.shift();
      if (answer === "offline") throw new Error("offline");
      log.sent.push([item.label, secondsAgo]);
      return answer ?? { status: 200, data: { ok: item.label } };
    },
  });
  return { queue, store, log };
}

test("sends at once when there is a connection", async () => {
  const { queue, store, log } = setup([]);
  assert.equal(await queue.add({ label: "goal" }), "sent");
  assert.deepEqual(log.states, [{ ok: "goal" }]);
  assert.equal(store.k, undefined);
});

test("keeps actions in order without a connection and says how old they are", async () => {
  const { queue, store, log } = setup(["offline", "offline"]);
  assert.equal(await queue.add({ label: "one" }), "waiting");
  log.clock = 30000;
  assert.equal(await queue.add({ label: "two" }), "waiting");
  assert.equal(JSON.parse(store.k).length, 2);
  log.clock = 90000;
  await queue.flush();
  assert.deepEqual(log.sent, [["one", 90], ["two", 60]]);
  assert.equal(queue.items.length, 0);
});

test("waiting actions survive closing the page", async () => {
  const { log, queue } = setup([], { k: JSON.stringify([{ label: "old", at: 0 }]) });
  await queue.flush();
  assert.deepEqual(log.sent, [["old", 0]]);
});

test("damaged storage does not break the page", () => {
  assert.deepEqual(setup([], { k: "{nope" }).queue.items, []);
});

test("an ordinary refusal is dropped, so the scorer can go on", async () => {
  const { queue } = setup([{ status: 400, data: { error: { message: "No player" } } }]);
  assert.equal(await queue.add({ label: "goal" }), "refused");
  assert.equal(queue.refusal, "No player");
  assert.equal(await queue.add({ label: "goal" }), "sent");
});

test("a refused waiting action stops the ones after it", async () => {
  const { queue, log } = setup(["offline", "offline", { status: 400, data: {} }]);
  await queue.add({ label: "one" });
  await queue.add({ label: "two" });
  await queue.flush();
  assert.equal(queue.problem.status, 400);
  assert.equal(queue.items.length, 2);
  await queue.flush();
  assert.equal(log.sent.length, 1);
  await queue.retry();
  assert.equal(queue.items.length, 0);
});

test("a change by someone else keeps the action and waits for a decision", async () => {
  const { queue, log } = setup([{ status: 409, data: { state: { version: 9 } } }]);
  assert.equal(await queue.add({ label: "goal" }), "waiting");
  assert.deepEqual(log.states, [{ version: 9 }]);
  await queue.retry();
  assert.equal(queue.items.length, 0);
});

test("a server fault is tried again later", async () => {
  const { queue } = setup([{ status: 503, data: {} }]);
  assert.equal(await queue.add({ label: "goal" }), "waiting");
  assert.equal(queue.problem, null);
  await queue.flush();
  assert.equal(queue.items.length, 0);
});

test("the last waiting action can be taken back, but not while it is being sent", async () => {
  const { queue } = setup(["offline"]);
  await queue.add({ label: "goal" });
  assert.equal(queue.removeLast().label, "goal");
  const sending = queue.add({ label: "card" });
  assert.equal(queue.removeLast(), null);
  assert.equal(await sending, "sent");
});
