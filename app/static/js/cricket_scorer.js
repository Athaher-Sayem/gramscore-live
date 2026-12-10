(() => {
  const root = document.getElementById("cricket-scorer");
  if (!root) return;

  const stateUrl = root.dataset.stateUrl;
  const deliveriesUrl = root.dataset.deliveriesUrl;
  const undoUrl = root.dataset.undoUrl;
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";

  let version = Number(root.dataset.version || 1);
  let etag = root.dataset.etag || "";
  let state = null;
  let selectedRuns = 0;
  let busy = false;

  const errorEl = document.getElementById("scorer-error");
  const runsButtons = Array.from(document.querySelectorAll("[data-runs]"));
  const extrasType = document.getElementById("extras-type");
  const extrasRuns = document.getElementById("extras-runs");
  const extrasRunsLabel = document.getElementById("extras-runs-label");
  const wicketToggle = document.getElementById("is-wicket");
  const wicketFields = document.getElementById("wicket-fields");
  const dismissedSelect = document.getElementById("dismissed-player");
  const newBatterSelect = document.getElementById("new-batter");
  const fielderSelect = document.getElementById("fielder-player");
  const bowlerSelect = document.getElementById("new-bowler");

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

  function renderScoreboard() {
    for (const side of ["a", "b"]) {
      const summary = state.score?.[side] || { runs: 0, wickets: 0, overs: "0.0" };
      const score = document.getElementById(`score-${side}`);
      const overs = document.getElementById(`overs-${side}`);
      if (score) score.textContent = `${summary.runs}/${summary.wickets}`;
      if (overs) overs.textContent = `(${summary.overs})`;
    }
    const status = document.getElementById("match-status");
    if (status) status.textContent = labelFor(state.match?.status);

    const card = state.scorecard;
    const current = card?.current;
    if (card?.innings?.target) {
      const target = document.getElementById("target-line");
      if (target) {
        const need =
          current && current.required_runs !== null
            ? ` · Need <strong id="required-runs">${current.required_runs}</strong> from <strong id="required-balls">${current.required_balls}</strong> balls`
            : "";
        target.innerHTML = `Target ${card.innings.target}${need}`;
      }
    }
    const currentRate = document.getElementById("current-rate");
    const requiredRate = document.getElementById("required-rate");
    if (currentRate && current) currentRate.textContent = current.current_run_rate;
    if (requiredRate && current) {
      requiredRate.textContent = current.required_run_rate ?? "—";
    }
  }

  function setSelectOptions(select, options, placeholder) {
    if (!select) return;
    const previous = select.value;
    select.innerHTML = "";
    if (placeholder !== undefined) {
      const option = document.createElement("option");
      option.value = "";
      option.textContent = placeholder;
      select.appendChild(option);
    }
    for (const item of options) {
      const option = document.createElement("option");
      option.value = String(item.value);
      option.textContent = item.label;
      if (item.disabled) option.disabled = true;
      select.appendChild(option);
    }
    if (Array.from(select.options).some((option) => option.value === previous)) {
      select.value = previous;
    }
  }

  function renderCrease() {
    const card = state.scorecard;
    const current = card?.current;
    if (!current) return;
    const strikerName = document.getElementById("striker-name");
    const nonStrikerName = document.getElementById("non-striker-name");
    const bowlerName = document.getElementById("bowler-name");
    if (strikerName) strikerName.textContent = current.striker || "—";
    if (nonStrikerName) nonStrikerName.textContent = current.non_striker || "—";
    if (bowlerName) bowlerName.textContent = current.bowler || "—";

    const strikerRow = card.batting.find((row) => row.player_id === current.striker_id);
    const nonStrikerRow = card.batting.find((row) => row.player_id === current.non_striker_id);
    const bowlerRow = card.bowling.find((row) => row.player_id === current.bowler_id);
    const strikerScore = document.getElementById("striker-score");
    const nonStrikerScore = document.getElementById("non-striker-score");
    const bowlerFigures = document.getElementById("bowler-figures");
    if (strikerScore) {
      strikerScore.textContent = strikerRow ? `${strikerRow.runs} (${strikerRow.balls})` : "";
    }
    if (nonStrikerScore) {
      nonStrikerScore.textContent = nonStrikerRow
        ? `${nonStrikerRow.runs} (${nonStrikerRow.balls})`
        : "";
    }
    if (bowlerFigures) {
      bowlerFigures.textContent = bowlerRow
        ? `${bowlerRow.wickets}/${bowlerRow.runs} (${bowlerRow.overs})`
        : "";
    }

    setSelectOptions(
      dismissedSelect,
      [
        { value: current.striker_id, label: current.striker || "Striker" },
        { value: current.non_striker_id, label: current.non_striker || "Non-striker" },
      ].filter((item) => item.value),
      undefined,
    );
    setSelectOptions(
      newBatterSelect,
      (card.available_batters || []).map(([value, label]) => ({ value, label })),
      "— None (innings ends) —",
    );
    setSelectOptions(
      fielderSelect,
      (card.bowling || []).map((row) => ({
        value: row.player_id,
        label: row.player_name,
      })),
      "— Select —",
    );
    setSelectOptions(
      bowlerSelect,
      (state.available_bowlers || []).map(([value, label]) => ({
        value,
        label,
        disabled: value === current.last_bowler_id,
      })),
      "— Select —",
    );
  }

  function renderRecent() {
    const container = document.getElementById("recent-balls");
    if (!container) return;
    const recent = state.scorecard?.recent || [];
    if (!recent.length) {
      container.innerHTML = '<p class="text-muted">No deliveries yet.</p>';
      return;
    }
    container.innerHTML = recent
      .map((ball) => {
        const extras = ball.extras
          ? `<small>${escapeHtml(labelFor(ball.extras))}</small>`
          : "";
        const wicket = ball.wicket ? "<strong>W</strong>" : "";
        return `<span class="cricket-ball ${ball.wicket ? "is-wicket" : ""}">${ball.runs}${extras}${wicket}</span>`;
      })
      .join("");
  }

  function renderBatting() {
    const body = document.getElementById("batting-body");
    const card = state.scorecard;
    if (!body || !card) return;
    body.innerHTML = (card.batting || [])
      .map(
        (row) => `<tr class="${row.is_striker || row.is_non_striker ? "is-active" : ""}">
          <td>${escapeHtml(row.player_name)}${row.is_striker ? " *" : ""}</td>
          <td>${row.runs}</td><td>${row.balls}</td>
          <td>${row.fours}</td><td>${row.sixes}</td>
          <td>${row.strike_rate}</td><td>${escapeHtml(row.dismissal)}</td>
        </tr>`,
      )
      .join("");
    const extrasTotal = document.getElementById("extras-total");
    if (extrasTotal) extrasTotal.textContent = card.extras.total;
    const fow = document.getElementById("fow-list");
    if (fow) {
      fow.textContent = (card.fall_of_wickets || []).length
        ? card.fall_of_wickets
            .map((wicket) => `${wicket.runs}-${wicket.wickets} (${wicket.player})`)
            .join(", ")
        : "—";
    }
  }

  function renderBowling() {
    const body = document.getElementById("bowling-body");
    const card = state.scorecard;
    if (!body || !card) return;
    body.innerHTML = (card.bowling || [])
      .map(
        (row) => `<tr>
          <td>${escapeHtml(row.player_name)}</td>
          <td>${row.overs}</td><td>${row.maidens}</td>
          <td>${row.runs}</td><td>${row.wickets}</td>
          <td>${row.economy}</td><td>${row.wides}</td><td>${row.no_balls}</td>
        </tr>`,
      )
      .join("");
  }

  function renderState(nextState) {
    state = nextState;
    version = Number(state.match?.version || version + 1);
    etag = state.etag || etag;
    renderScoreboard();
    renderCrease();
    renderRecent();
    renderBatting();
    renderBowling();
    updateSync();
  }

  function uuid() {
    if (window.crypto?.randomUUID) return window.crypto.randomUUID();
    return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
  }

  async function post(url, body) {
    if (busy) return;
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
        showError(data.error?.message || "Could not save the delivery.");
        return false;
      }
      renderState(data);
      return true;
    } catch (error) {
      showError("Network error. The delivery was not confirmed.");
      return false;
    } finally {
      busy = false;
    }
  }

  function selectRuns(value) {
    selectedRuns = value;
    runsButtons.forEach((button) => {
      button.classList.toggle("is-active", Number(button.dataset.runs) === value);
    });
  }

  function applyExtrasMode() {
    const type = extrasType?.value || "";
    const batterRunsAllowed = !type || type === "no_ball";
    runsButtons.forEach((button) => {
      button.disabled = !batterRunsAllowed;
    });
    if (!batterRunsAllowed) selectRuns(0);
    if (extrasRunsLabel) {
      extrasRunsLabel.textContent = type === "penalty" ? "Penalty runs" : "Extra runs";
    }
    if (type && extrasRuns && Number(extrasRuns.value || 0) === 0) {
      extrasRuns.value = "1";
    }
    if (!type && extrasRuns) extrasRuns.value = "0";
  }

  runsButtons.forEach((button) => {
    button.addEventListener("click", () => {
      if (!button.disabled) selectRuns(Number(button.dataset.runs));
    });
  });

  extrasType?.addEventListener("change", applyExtrasMode);
  wicketToggle?.addEventListener("change", () => {
    if (wicketFields) wicketFields.hidden = !wicketToggle.checked;
  });

  document.getElementById("record-delivery")?.addEventListener("click", async () => {
    const card = state?.scorecard;
    if (!card || !card.current?.striker_id) {
      showError("Set the opening players before scoring.");
      return;
    }
    const type = extrasType?.value || "";
    const payload = {
      runs_batter: type === "wide" || type === "bye" || type === "leg_bye" || type === "penalty"
        ? 0
        : selectedRuns,
      extras_type: type || null,
      extras_runs: type ? Number(extrasRuns?.value || 0) : 0,
      is_wicket: Boolean(wicketToggle?.checked),
    };
    if (payload.is_wicket) {
      payload.wicket_type = document.getElementById("wicket-type")?.value;
      payload.dismissed_player_id = Number(dismissedSelect?.value || 0) || null;
      payload.fielder_id = Number(fielderSelect?.value || 0) || null;
      payload.new_batter_id = Number(newBatterSelect?.value || 0) || null;
    }
    if (!card.current.bowler_id) {
      payload.new_bowler_id = Number(bowlerSelect?.value || 0) || null;
    }
    const saved = await post(deliveriesUrl, {
      client_uuid: uuid(),
      expected_version: version,
      payload,
    });
    if (saved) {
      selectRuns(0);
      if (extrasType) extrasType.value = "";
      if (extrasRuns) extrasRuns.value = "0";
      if (wicketToggle) wicketToggle.checked = false;
      if (wicketFields) wicketFields.hidden = true;
      if (bowlerSelect) bowlerSelect.value = "";
      applyExtrasMode();
    }
  });

  document.getElementById("undo-delivery")?.addEventListener("click", async () => {
    const reason = prompt("Reason for the correction?", "Scorer correction");
    if (reason === null) return;
    await post(undoUrl, {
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

  const initial = JSON.parse(document.getElementById("cricket-initial-state")?.textContent || "null");
  if (initial) renderState(initial);
  applyExtrasMode();
  updateNetwork();
  updateSync();
})();
