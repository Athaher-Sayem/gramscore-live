// Actions that could not be sent yet, kept on this phone and sent in order.
//
// Every action has its own id, and the server ignores an id it has already saved.
// So sending again after a lost answer never counts a goal, ball or point twice.
(function (scope) {
  class ScoreQueue {
    /**
     * send(item): sends one action and returns { status, data }. It throws without a connection.
     * onState(data): the newest state from the server.
     * onChange(items, problem): the list or its problem changed.
     */
    constructor({ key, storage, send, onState, onChange, now = Date.now }) {
      Object.assign(this, { key, storage, send, onState, onChange, now });
      this.items = this.load();
      this.problem = null;
      this.running = null;
    }

    load() {
      try {
        const saved = JSON.parse(this.storage.getItem(this.key) || "[]");
        return Array.isArray(saved) ? saved : [];
      } catch {
        return [];
      }
    }

    save() {
      try {
        if (this.items.length) this.storage.setItem(this.key, JSON.stringify(this.items));
        else this.storage.removeItem(this.key);
      } catch {
        // Storage is full or blocked. The list still works until the page closes.
      }
      this.onChange(this.items, this.problem);
    }

    /** Resolves to "sent", "waiting" or "refused". */
    async add(item) {
      const entry = { ...item, at: this.now() };
      this.items.push(entry);
      this.save();
      await this.flush();
      if (entry.refused) return "refused";
      return this.items.includes(entry) ? "waiting" : "sent";
    }

    /** Takes back the newest action, unless it is being sent right now. */
    removeLast() {
      if (this.running || !this.items.length) return null;
      const item = this.items.pop();
      if (!this.items.length) this.problem = null;
      this.save();
      return item;
    }

    clear() {
      if (this.running) return;
      this.items = [];
      this.problem = null;
      this.save();
    }

    /** Tries again after the scorer looked at a problem. */
    retry() {
      this.problem = null;
      return this.flush();
    }

    flush() {
      if (!this.running) {
        this.running = this.run().finally(() => {
          this.running = null;
          this.save();
        });
      }
      return this.running;
    }

    async run() {
      while (this.items.length && !this.problem) {
        const item = this.items[0];
        let result;
        try {
          result = await this.send(item, Math.max(0, Math.round((this.now() - item.at) / 1000)));
        } catch {
          item.delayed = true; // No connection. Keep everything and try again later.
          return;
        }
        const { status, data } = result;
        if (status >= 200 && status < 300) {
          this.items.shift();
          this.save();
          this.onState(data);
          continue;
        }
        if (status >= 500 || status === 429) {
          item.delayed = true;
          return;
        }
        const message = data?.error?.message || "The action could not be saved.";
        if (data?.state) this.onState(data.state);
        if (status === 400 && !item.delayed && this.items.length === 1) {
          // An ordinary refusal of something just pressed: nothing to keep.
          item.refused = true;
          this.items.shift();
          this.refusal = message;
          return;
        }
        // Later actions may depend on this one, so stop and let the scorer decide.
        this.problem = { status, message };
      }
    }
  }

  /** Connects a queue to a scoring page: its list, buttons and timers. */
  function connect({ root, csrf, getVersion, onState, onWaiting = () => {}, showError }) {
    const box = document.getElementById("waiting-box");
    const list = document.getElementById("waiting-list");
    const problemText = document.getElementById("waiting-problem");
    const count = document.getElementById("pending-count");

    const queue = new ScoreQueue({
      key: `gramscore-waiting-${root.dataset.userId}-${root.dataset.matchId}`,
      storage: window.localStorage,
      onState,
      async send(item, secondsAgo) {
        const response = await fetch(item.url, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
          body: JSON.stringify({
            ...item.body,
            expected_version: getVersion(),
            seconds_ago: secondsAgo,
          }),
          signal: AbortSignal.timeout(10000),
        });
        return { status: response.status, data: await response.json().catch(() => ({})) };
      },
      onChange(items, problem) {
        // One action that is on its way right now is normal, not a problem.
        const waiting = items.some((item) => item.delayed) || Boolean(problem);
        if (box) box.hidden = !waiting;
        if (count) count.textContent = String(items.length);
        if (list) {
          list.replaceChildren(
            ...items.map((item) => {
              const row = document.createElement("li");
              row.textContent = item.label;
              return row;
            }),
          );
        }
        if (problemText) {
          problemText.hidden = !problem;
          problemText.textContent = problem
            ? problem.status === 401
              ? problemText.dataset.signIn
              : `${problemText.dataset.stopped} ${problem.message}`
            : "";
        }
        onWaiting(items);
      },
    });

    document.getElementById("waiting-retry")?.addEventListener("click", () => queue.retry());
    document.getElementById("waiting-undo")?.addEventListener("click", () => queue.removeLast());
    document.getElementById("waiting-clear")?.addEventListener("click", (event) => {
      if (window.confirm(event.currentTarget.dataset.confirm)) queue.clear();
    });
    window.addEventListener("online", () => queue.flush());
    window.addEventListener("beforeunload", (event) => {
      if (queue.items.length) event.preventDefault();
    });
    setInterval(() => {
      if (queue.items.length) queue.flush();
    }, 5000);
    queue.save();
    queue.flush();

    return {
      queue,
      async post(url, body, label) {
        const result = await queue.add({ url, body, label });
        if (result === "refused") showError(queue.refusal);
        return result !== "refused";
      },
    };
  }

  scope.ScoreQueue = ScoreQueue;
  scope.connectScoreQueue = connect;
})(globalThis);
