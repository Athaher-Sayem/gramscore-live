(() => {
  const root = document.getElementById("badminton-scorer");
  if (!root) return;

  const stateUrl = root.dataset.stateUrl;
  const ralliesUrl = root.dataset.ralliesUrl;
  const gameStartUrl = root.dataset.gameStartUrl;
  const undoUrl = root.dataset.undoUrl;
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";

  let version = Number(root.dataset.version || 1);
  let etag = root.dataset.etag || "";
  let state = null;
  let busy = false;

  const errorEl = document.getElementById("scorer-error");
  const pointButtons = Array.from(
    document.querySelectorAll(".badminton-point-btn[data-side]"),
  );
  const startButton = document.getElementById("start-next-game");
  const undoButton = document.getElementById("undo-rally");

  function showError(message) {
    if (!errorEl) return;
    errorEl.textContent = message;
    errorEl.hidden = false;
  }

  function hideError() {
    if (!errorEl) return;
    errorEl.hidden = true;
    errorEl.textContent = "";
  }

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (character) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    }[character]));
  }

  function labelFor(value) {
    return String(value || "")
      .replace(/_/g, " ")
      .replace(/\b\w/g, (character) => character.toUpperCase());
  }

  function updateSync() {
    const lastSync = document.getElementById("last-sync");
    if (lastSync) lastSync.textContent = `Synced ${new Date().toLocaleTimeString()}`;
  }

  function updateNetwork() {
    const status = document.getElementById("network-status");
    if (!status) return;
    const online = navigator.onLine;
    status.textContent = online ? "Online" : "Offline";
    status.classList.toggle("offline", !online);
  }

  function setHidden(id, hidden) {
    const element = document.getElementById(id);
    if (element) element.hidden = hidden;
  }

  function renderAlerts(current) {
    setHidden("result-alert", current.status !== "completed");
    const resultText = document.getElementById("result-text");
    if (resultText) {
      resultText.textContent = state.match?.result_summary || "Match completed.";
    }
    setHidden("game-break-alert", !current.game_break);
    const breakNumber = document.getElementById("game-break-number");
    if (breakNumber) breakNumber.textContent = String(current.current_game - 1);
    setHidden(
      "interval-alert",
      !current.interval_state || current.status === "completed",
    );
    setHidden(
      "change-ends-alert",
      !current.change_ends_state || current.status === "completed",
    );
  }

  function renderScoreboard(current) {
    for (const side of ["a", "b"]) {
      const summary = state.score?.[side] || { games: 0, points: 0 };
      const games = document.getElementById(`games-${side}`);
      const points = document.getElementById(`points-${side}`);
      if (games) games.textContent = summary.games;
      if (points) points.textContent = summary.points;
    }
    document.querySelectorAll(".badminton-side").forEach((element) => {
      element.classList.toggle(
        "is-serving",
        element.dataset.side === current.serving_side,
      );
    });
    const status = document.getElementById("match-status");
    if (status) status.textContent = labelFor(current.status);
    const game = document.getElementById("current-game");
    if (game) game.textContent = current.current_game;
    const server = document.getElementById("server-name");
    const receiver = document.getElementById("receiver-name");
    if (server) server.textContent = current.server || "—";
    if (receiver) receiver.textContent = current.receiver || "—";
    const locked =
      current.game_break ||
      current.status === "completed" ||
      current.status === "setup";
    pointButtons.forEach((button) => {
      button.disabled = locked;
    });
  }

  function renderGames() {
    const body = document.getElementById("games-body");
    if (!body) return;
    const games = state.games || [];
    if (!games.length) {
      body.innerHTML =
        '<tr><td colspan="4" class="text-muted">No games yet.</td></tr>';
      return;
    }
    body.innerHTML = games
      .map(
        (game) => `<tr>
          <td>${game.game_number}</td>
          <td>${game.points_a}</td>
          <td>${game.points_b}</td>
          <td>${game.winner_side ? escapeHtml(state.sides[game.winner_side].display_name) : "—"}</td>
        </tr>`,
      )
      .join("");
  }

  function renderRallies() {
    const list = document.getElementById("rally-list");
    if (!list) return;
    const rallies = state.recent || [];
    if (!rallies.length) {
      list.innerHTML = '<p class="text-muted">No rallies yet.</p>';
      return;
    }
    list.innerHTML = rallies
      .map(
        (rally) => `<div class="badminton-rally">
          <span class="badminton-rally-point">${rally.points_a}–${rally.points_b}</span>
          <span>${escapeHtml(state.sides[rally.scoring_side].display_name)}</span>
          <span class="text-muted">${escapeHtml(rally.server || "—")} → ${escapeHtml(rally.receiver || "—")}</span>
        </div>`,
      )
      .join("");
  }

  function renderState(nextState) {
    state = nextState;
    version = Number(state.match?.version || version + 1);
    etag = state.etag || etag;
    const current = state.state;
    renderAlerts(current);
    renderScoreboard(current);
    renderGames();
    renderRallies();
    updateSync();
  }

  function uuid() {
    if (window.crypto?.randomUUID) return window.crypto.randomUUID();
    return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
  }

  async function post(url, body) {
    if (busy) return false;
    busy = true;
    hideError();
    try {
      const response = await fetch(url, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrf,
        },
        body: JSON.stringify(body),
      });
      const data = await response.json().catch(() => ({}));
      if (response.status === 409) {
        showError("The match changed. Reloading the latest state.");
        setTimeout(() => window.location.reload(), 900);
        return false;
      }
      if (!response.ok) {
        showError(data.error?.message || "Could not save the rally.");
        return false;
      }
      renderState(data);
      return true;
    } catch (error) {
      showError("Network error. The rally was not confirmed.");
      return false;
    } finally {
      busy = false;
    }
  }

  pointButtons.forEach((button) => {
    button.addEventListener("click", () => {
      if (button.disabled) return;
      post(ralliesUrl, {
        client_uuid: uuid(),
        expected_version: version,
        scoring_side: button.dataset.side,
      });
    });
  });

  startButton?.addEventListener("click", () => {
    post(gameStartUrl, {
      client_uuid: uuid(),
      expected_version: version,
    });
  });

  undoButton?.addEventListener("click", () => {
    const reason = prompt("Reason for the correction?", "Scorer correction");
    if (reason === null) return;
    post(undoUrl, {
      client_uuid: uuid(),
      expected_version: version,
      reason: reason || "Scorer correction",
    });
  });

  window.addEventListener("online", updateNetwork);
  window.addEventListener("offline", updateNetwork);

  setInterval(async () => {
    if (!navigator.onLine || busy) return;
    try {
      const response = await fetch(stateUrl, {
        headers: etag ? { "If-None-Match": etag } : {},
      });
      if (response.status === 304) return;
      if (!response.ok) return;
      renderState(await response.json());
    } catch (error) {
      // Polling is best-effort; the next tick retries.
    }
  }, 5000);

  const initial = JSON.parse(
    document.getElementById("badminton-initial-state")?.textContent || "null",
  );
  if (initial) renderState(initial);
  updateNetwork();
  updateSync();
})();
