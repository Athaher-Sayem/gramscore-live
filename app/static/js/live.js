// Keeps open score pages up to date: asks the server for the score block again,
// swaps it in only when it changed, and runs the football clock in between.
(function () {
  const block = document.querySelector("[data-live-url]");
  if (!block) return;
  const announce = document.querySelector("[data-live-announce]");
  const problem = document.querySelector("[data-live-problem]");
  let seconds = Number(block.dataset.poll);
  let etag = null;
  let timer = null;
  let busy = false;
  let clockStart = performance.now();

  function schedule() {
    clearTimeout(timer);
    if (seconds > 0 && !document.hidden) timer = setTimeout(refresh, seconds * 1000);
  }

  async function refresh() {
    if (busy) return;
    busy = true;
    try {
      const response = await fetch(block.dataset.liveUrl, {
        headers: etag ? { "If-None-Match": etag } : {},
        cache: "no-store",
        signal: AbortSignal.timeout(10000),
      });
      if (response.status !== 304) {
        if (!response.ok) throw new Error(String(response.status));
        const html = await response.text();
        etag = response.headers.get("ETag");
        const before = scoreText();
        block.innerHTML = html;
        clockStart = performance.now();
        const next = block.querySelector("[data-poll-next]");
        if (next) seconds = Number(next.dataset.pollNext);
        const after = scoreText();
        if (announce && after !== before) announce.textContent = after;
      }
      if (problem) problem.hidden = true;
    } catch {
      if (problem) problem.hidden = false;
    } finally {
      busy = false;
      schedule();
    }
  }

  function scoreText() {
    return block.querySelector("[data-score-text]")?.dataset.scoreText.trim() ?? "";
  }

  function tick() {
    const clock = block.querySelector("[data-clock][data-running='1']");
    if (!clock) return;
    const total = Number(clock.dataset.clock) + Math.floor((performance.now() - clockStart) / 1000);
    const pad = (value) => String(value).padStart(2, "0");
    clock.textContent = `${pad(Math.floor(total / 60))}:${pad(total % 60)}`;
  }

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) clearTimeout(timer);
    else if (seconds > 0) refresh();
  });
  setInterval(tick, 1000);
  schedule();
})();
