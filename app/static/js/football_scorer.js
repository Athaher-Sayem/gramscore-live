(() => {
  const root = document.getElementById("scorer");
  if (!root) return;

  const stateUrl = root.dataset.stateUrl;
  const eventsUrl = root.dataset.eventsUrl;
  const undoUrl = root.dataset.undoUrl;
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const clockTypes = new Set([
    "match_start",
    "clock_pause",
    "clock_resume",
    "period_end",
    "period_start",
    "extra_time_start",
    "stoppage_time",
    "full_time",
    "undo",
  ]);

  let version = Number(root.dataset.version || 1);
  let etag = root.dataset.etag || "";
  let selected = null;

  const clockEl = document.getElementById("clock");
  let clockSeconds = Number(clockEl?.dataset.seconds || 0);
  let clockRunning = clockEl?.dataset.running === "true";

  const errorEl = document.getElementById("scorer-error");
  const eventList = document.getElementById("event-list");
  const statsBody = document.getElementById("stats-body");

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

  function formatClock(seconds) {
    const safe = Math.max(0, Math.floor(seconds));
    const minutes = String(Math.floor(safe / 60)).padStart(2, "0");
    const remainder = String(safe % 60).padStart(2, "0");
    return `${minutes}:${remainder}`;
  }

  function updateClock() {
    if (clockEl) clockEl.textContent = formatClock(clockSeconds);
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

  function renderEvents(events) {
    if (!eventList) return;
    if (!events || !events.length) {
      eventList.innerHTML = '<p class="text-muted">No events yet.</p>';
      return;
    }
    eventList.innerHTML = events
      .map((event) => {
        const payload = event.payload || {};
        const voided = Boolean(event.voided);
        const canUndo = !voided && !clockTypes.has(event.event_type);
        const player = payload.player_name ? ` — ${escapeHtml(payload.player_name)}` : "";
        const related = payload.related_player_name
          ? ` → ${escapeHtml(payload.related_player_name)}`
          : "";
        const undo = canUndo
          ? `<button class="event-undo" type="button" data-undo-event="${event.id}">Undo</button>`
          : "";
        return `<div class="event-row ${voided ? "voided" : ""}" data-event-id="${event.id}">
          <span class="event-minute">${escapeHtml(payload.minute ?? "")}'</span>
          <span class="event-side">${escapeHtml(payload.side ?? "")}</span>
          <span class="event-text">${escapeHtml(labelFor(event.event_type))}${player}${related}</span>
          ${undo}
        </div>`;
      })
      .join("");
  }

  function renderStats(stats) {
    if (!statsBody) return;
    statsBody.innerHTML = (stats || [])
      .map(
        (row) => `<tr>
          <td>${escapeHtml(row.player_name)}</td>
          <td>${escapeHtml(row.side)}</td>
          <td>${row.goals}</td>
          <td>${row.assists}</td>
          <td>${row.yellow_cards}</td>
          <td>${row.red_cards}</td>
        </tr>`,
      )
      .join("");
  }

  function renderState(state) {
    version = Number(state.match?.version || version + 1);
    etag = state.etag || etag;

    const scoreA = document.getElementById("score-a");
    const scoreB = document.getElementById("score-b");
    if (scoreA) scoreA.textContent = state.score?.a ?? 0;
    if (scoreB) scoreB.textContent = state.score?.b ?? 0;

    const minute = document.getElementById("minute");
    const period = document.getElementById("period");
    const status = document.getElementById("match-status");
    if (minute) minute.textContent = `${state.clock?.minute ?? 1}'`;
    if (period) {
      period.textContent = `P${state.clock?.period ?? 1}`;
      period.dataset.period = String(state.clock?.period ?? 1);
    }
    if (status) status.textContent = labelFor(state.status);

    const shootout = document.getElementById("shootout");
    if (shootout) {
      const shootoutA = state.shootout?.a || 0;
      const shootoutB = state.shootout?.b || 0;
      shootout.textContent =
        shootoutA || shootoutB ? `Pens ${shootoutA} – ${shootoutB}` : "";
    }

    clockSeconds = Number(state.clock?.period_elapsed_seconds || 0);
    clockRunning = Boolean(state.clock?.is_running);
    if (clockEl) {
      clockEl.dataset.seconds = String(clockSeconds);
      clockEl.dataset.running = clockRunning ? "true" : "false";
    }
    updateClock();
    renderEvents(state.events);
    renderStats(state.stats);
    updateSync();
  }

  function uuid() {
    if (window.crypto?.randomUUID) return window.crypto.randomUUID();
    return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
  }

  async function post(url, body) {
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
        return;
      }
      if (!response.ok) {
        showError(data.error?.message || "Could not save the event.");
        return;
      }
      renderState(data);
    } catch (error) {
      showError("Network error. The event was not confirmed.");
    }
  }

  function postEvent(type, payload = {}) {
    return post(eventsUrl, {
      client_uuid: uuid(),
      expected_version: version,
      event_type: type,
      payload,
    });
  }

  function postUndo(targetEventId, reason) {
    return post(undoUrl, {
      client_uuid: uuid(),
      expected_version: version,
      target_event_id: targetEventId,
      reason,
    });
  }

  document.querySelectorAll(".player-btn").forEach((button) => {
    button.addEventListener("click", () => {
      document
        .querySelectorAll(".player-btn.selected")
        .forEach((item) => item.classList.remove("selected"));
      button.classList.add("selected");
      selected = {
        id: Number(button.dataset.playerId),
        side: button.dataset.side,
        starter: button.dataset.starter === "true",
      };
      const label = button.querySelector(".player-name")?.textContent || "Player";
      const target = document.getElementById("selected-player");
      if (target) target.textContent = `${label} (${selected.side})`;
    });
  });

  document.querySelectorAll("[data-action]").forEach((button) => {
    button.addEventListener("click", () => {
      const action = button.dataset.action;
      if (!selected) {
        showError("Select a player first.");
        return;
      }
      if (action === "substitution") {
        const substitute = Number(document.getElementById("sub-in")?.value || 0);
        if (!substitute) {
          showError("Select the substitute coming on.");
          return;
        }
        postEvent("substitution", {
          side: selected.side,
          player_id: selected.id,
          related_player_id: substitute,
        });
        return;
      }
      const payload = { side: selected.side, player_id: selected.id };
      if (action === "goal" || action === "penalty_goal") {
        const assist = Number(document.getElementById("assist-player")?.value || 0);
        if (assist) payload.related_player_id = assist;
      }
      postEvent(action, payload);
    });
  });

  document.querySelectorAll("[data-clock]").forEach((button) => {
    button.addEventListener("click", () => {
      const type = button.dataset.clock;
      const payload = {};
      if (type === "period_start") {
        const period = Number(document.getElementById("period")?.dataset.period || 1);
        payload.period = period + 1;
      }
      if (type === "stoppage_time") {
        const minutes = Number(prompt("Stoppage time in minutes", "1"));
        if (!Number.isFinite(minutes) || minutes < 0) return;
        payload.seconds = Math.round(minutes * 60);
      }
      postEvent(type, payload);
    });
  });

  eventList?.addEventListener("click", (event) => {
    const button = event.target.closest("[data-undo-event]");
    if (!button) return;
    const reason = prompt("Reason for the correction?", "Scorer correction");
    if (reason === null) return;
    postUndo(Number(button.dataset.undoEvent), reason || "Scorer correction");
  });

  window.addEventListener("online", updateNetwork);
  window.addEventListener("offline", updateNetwork);

  setInterval(() => {
    if (clockRunning) {
      clockSeconds += 1;
      updateClock();
    }
  }, 1000);

  setInterval(async () => {
    if (!navigator.onLine) return;
    try {
      const response = await fetch(stateUrl, {
        headers: etag ? { "If-None-Match": etag } : {},
      });
      if (response.status === 304) return;
      if (!response.ok) return;
      const data = await response.json();
      renderState(data);
    } catch (error) {
      // Polling is best-effort; the next tick retries.
    }
  }, 5000);

  updateClock();
  updateNetwork();
  updateSync();
})();
