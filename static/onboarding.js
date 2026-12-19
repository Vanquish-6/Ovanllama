/* First-run wizard: hardware card, track, optional cloud keys, recommended setup. */
(function () {
  const root = document.getElementById("onboarding");
  if (!root) return;

  const state = {
    registry: null,
    track: "learn",
    busy: false,
  };

  function escapeHtml(text) {
    return String(text)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;");
  }

  function hardwareLine(hardware) {
    const ram = hardware.ram_gb == null ? "unknown" : `${hardware.ram_gb} GB (${hardware.ram_free_gb ?? "?"} GB free)`;
    const gpu = hardware.gpu_name
      ? `${hardware.gpu_name}${hardware.vram_gb ? `, ${hardware.vram_gb} GB VRAM` : ""}`
      : "No discrete GPU reported";
    return { ram, gpu, cpu: hardware.cpu || "detected" };
  }

  function trackSizeGb() {
    const track = (state.registry.tracks || {})[state.track] || {};
    let total = 0;
    for (const id of track.models || []) {
      const model = (state.registry.models || []).find((item) => item.id === id);
      if (model && model.size_gb) total += model.size_gb;
    }
    return Math.round(total * 10) / 10;
  }

  function render() {
    const hardware = state.registry.hardware || {};
    const lines = hardwareLine(hardware);
    const order = { fits_gpu: 0, fits_ram: 1, too_large: 2, cloud: 3, unavailable: 4 };
    const cards = (state.registry.models || [])
      .filter((model) => model.show_on_card)
      .sort((a, b) => (order[a.rating] ?? 9) - (order[b.rating] ?? 9) || (a.size_gb || 0) - (b.size_gb || 0));
    const cardHtml = cards
      .map((card) => {
        const klass =
          card.rating === "fits_gpu" ? "fit-fits_gpu" : card.rating === "fits_ram" ? "fit-fits_ram" : "fit-too_large";
        const size = card.size_gb ? `${card.size_gb} GB` : "";
        return `<div class="fit-row ${klass}" title="${escapeHtml(card.tag || "")}"><strong>${escapeHtml(
          card.simple_name || card.name
        )}</strong> <span>${escapeHtml(size)} · ${escapeHtml(card.summary || "")}</span></div>`;
      })
      .join("");
    const tracks = state.registry.tracks || {};
    const trackHtml = Object.entries(tracks)
      .map(([id, track]) => {
        const pressed = id === state.track ? "true" : "false";
        return `<button type="button" class="track-btn ${id === state.track ? "active" : ""}" data-track="${id}" aria-pressed="${pressed}">${escapeHtml(
          track.label || id
        )}</button>`;
      })
      .join("");
    root.innerHTML = `
      <div class="onboarding-card" role="dialog" aria-labelledby="welcome-title">
        <div class="row between">
          <h2 id="welcome-title">Welcome to Ovanllama</h2>
          <div class="tier-toggle">
            <button type="button" id="ob-simple" class="tier-btn">Simple</button>
            <button type="button" id="ob-pro" class="tier-btn">Pro</button>
          </div>
        </div>
        <p class="lede">Step 1 of 3 · What your PC can run</p>
        <p class="hint">CPU ${escapeHtml(lines.cpu)}<br>RAM ${escapeHtml(lines.ram)}<br>GPU ${escapeHtml(lines.gpu)}</p>
        <div class="stack">${cardHtml}</div>
        <p class="lede">Step 2 · What do you want to do?</p>
        <div class="track-row">${trackHtml}</div>
        <p class="lede">Step 3 · Cloud models (optional)</p>
        <div class="key-grid">
          <label>OpenRouter <input id="ob-openrouter" type="password" autocomplete="off" placeholder="sk-or-…"></label>
          <label>DeepSeek <input id="ob-deepseek" type="password" autocomplete="off" placeholder="sk-…"></label>
          <label>Z.ai <input id="ob-zai" type="password" autocomplete="off" placeholder="key"></label>
        </div>
        <div class="row-actions">
          <button type="button" id="ob-test" class="ghost">Test keys</button>
          <button type="button" id="ob-skip-cloud" class="ghost">Skip — stay 100% free &amp; local</button>
        </div>
        <p id="ob-key-note" class="hint"></p>
        <div class="row-actions">
          <button type="button" id="ob-setup">Recommended Setup · about ${trackSizeGb()} GB</button>
          <button type="button" id="ob-later" class="ghost">Not now</button>
        </div>
        <pre id="ob-log" class="pull-log" hidden></pre>
      </div>`;
    root.querySelectorAll("[data-track]").forEach((button) => {
      button.addEventListener("click", () => {
        state.track = button.dataset.track;
        render();
      });
    });
    document.getElementById("ob-simple").addEventListener("click", () => window.setExperience && window.setExperience("simple"));
    document.getElementById("ob-pro").addEventListener("click", () => window.setExperience && window.setExperience("pro"));
    document.getElementById("ob-test").addEventListener("click", testKeys);
    document.getElementById("ob-skip-cloud").addEventListener("click", () => {
      document.getElementById("ob-key-note").textContent = "Cloud keys skipped. Recommended Setup stays on this PC.";
    });
    document.getElementById("ob-setup").addEventListener("click", runSetup);
    document.getElementById("ob-later").addEventListener("click", finishLater);
    const pro = document.body.classList.contains("tier-pro");
    document.getElementById("ob-simple").classList.toggle("active", !pro);
    document.getElementById("ob-pro").classList.toggle("active", pro);
  }

  function note(text) {
    const el = document.getElementById("ob-key-note");
    if (el) el.textContent = text;
  }

  function setupLog(line) {
    const box = document.getElementById("ob-log");
    if (!box) return;
    box.hidden = false;
    box.textContent += `${line}\n`;
    box.scrollTop = box.scrollHeight;
  }

  async function saveTypedKeys() {
    const body = {};
    const openrouter = document.getElementById("ob-openrouter").value.trim();
    const deepseek = document.getElementById("ob-deepseek").value.trim();
    const zai = document.getElementById("ob-zai").value.trim();
    if (openrouter) body.openrouter_api_key = openrouter;
    if (deepseek) body.deepseek_api_key = deepseek;
    if (zai) body.zai_api_key = zai;
    if (!Object.keys(body).length) return false;
    await fetch("/api/keys", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    return true;
  }

  async function testKeys() {
    await saveTypedKeys();
    const checks = ["openrouter", "deepseek", "zai"];
    const messages = [];
    for (const id of checks) {
      const res = await fetch(`/api/providers/${id}/test`, { method: "POST" });
      const data = await res.json().catch(() => ({}));
      messages.push(data.ok ? `${id} connected` : `${id}: ${data.error || "not saved"}`);
    }
    note(messages.join(" · "));
  }

  async function finishLater() {
    const track = (state.registry.tracks || {})[state.track] || {};
    await fetch("/api/preferences", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        onboarding_completed: true,
        track: state.track,
        experience_tier: track.experience_tier || "simple",
      }),
    });
    root.hidden = true;
  }

  async function runSetup() {
    if (state.busy) return;
    state.busy = true;
    const button = document.getElementById("ob-setup");
    if (button) button.disabled = true;
    await saveTypedKeys();
    setupLog("Starting recommended setup…");
    const res = await fetch("/api/setup/recommended", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ track: state.track }),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      setupLog(data.detail || "Setup could not start.");
      state.busy = false;
      if (button) button.disabled = false;
      return;
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let failed = false;
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";
      for (const line of lines) {
        if (!line.trim()) continue;
        let item = {};
        try {
          item = JSON.parse(line);
        } catch {
          setupLog(line);
          continue;
        }
        if (item.error) {
          failed = true;
          setupLog(item.error);
        } else if (item.step === "done") {
          setupLog("Setup finished.");
        } else if (item.model || item.profile) {
          setupLog(`${item.step}: ${item.model || item.profile} · ${item.status || ""}`);
        } else if (item.status) {
          setupLog(`${item.step}: ${item.status}`);
        }
      }
    }
    state.busy = false;
    if (!failed) root.hidden = true;
    else if (button) button.disabled = false;
  }

  async function open() {
    state.registry = await fetch("/api/registry").then((res) => res.json());
    root.hidden = false;
    render();
  }

  async function boot() {
    if (new URLSearchParams(location.search).get("app") === "desktop") return;
    try {
      const data = await fetch("/api/preferences").then((res) => res.json());
      const tier = data.preferences?.experience_tier || "simple";
      if (window.setExperience) window.setExperience(tier, { persist: false });
      else document.body.classList.toggle("tier-pro", tier === "pro");
      if (!data.preferences?.onboarding_completed) await open();
    } catch {
      /* The chat UI still works if preferences cannot be read. */
    }
  }

  window.OvanOnboarding = { open };
  window.setExperience = window.setExperience || function (tier) {
    document.body.classList.toggle("tier-pro", tier === "pro");
  };
  boot();
})();
