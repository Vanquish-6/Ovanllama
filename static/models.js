/* Models view: fit card, runtime, profiles, and loaded-model monitor. */
(function () {
  const $ = (id) => document.getElementById(id);

  function log(line) {
    const box = $("models-log");
    box.hidden = false;
    box.textContent += `${line}\n`;
    box.scrollTop = box.scrollHeight;
  }

  function ratingClass(rating) {
    if (rating === "fits_gpu") return "fit-fits_gpu";
    if (rating === "fits_ram") return "fit-fits_ram";
    if (rating === "too_large") return "fit-too_large";
    if (rating === "unavailable") return "fit-too_large";
    return "fit-cloud";
  }

  function renderCards(models) {
    const host = $("pc-card");
    const order = { fits_gpu: 0, fits_ram: 1, too_large: 2, cloud: 3, unavailable: 4 };
    const cards = (models || [])
      .filter((model) => model.show_on_card)
      .sort((a, b) => (order[a.rating] ?? 9) - (order[b.rating] ?? 9) || (a.size_gb || 0) - (b.size_gb || 0));
    host.innerHTML = "";
    const title = document.createElement("h3");
    title.textContent = "What your PC can run";
    host.appendChild(title);
    if (!cards.length) {
      host.appendChild(document.createTextNode("No catalog rows for this PC."));
      return;
    }
    for (const card of cards) {
      const row = document.createElement("div");
      row.className = `fit-row ${ratingClass(card.rating)}`;
      const size = card.size_gb ? `${card.size_gb} GB` : card.size || "";
      row.innerHTML = `
        <div>
          <strong>${escapeHtml(card.simple_name || card.name)}</strong>
          <span class="pro-only mono"> ${escapeHtml(card.tag || "")}</span>
          <div class="hint">${escapeHtml(size)}</div>
        </div>
        <div>${escapeHtml(card.summary || "")}</div>`;
      if (card.note) row.title = card.note;
      host.appendChild(row);
    }
  }

  function renderRuntime(runtime) {
    const host = $("runtime-panel");
    const intended = runtime.intended || {};
    const lines = Object.entries(intended)
      .map(([key, value]) => `<div><span class="mono">${escapeHtml(key)}</span> = ${escapeHtml(String(value))}</div>`)
      .join("");
    host.innerHTML = `
      <p>Talking to <span class="mono">${escapeHtml(runtime.active_host || "")}</span>.
        Tray app ${runtime.tray_online ? "is responding" : "is not responding"}.
        Managed copy ${runtime.managed_online ? "is responding" : "is stopped"}.</p>
      <div class="pro-only hint-block">${lines}</div>
      <div class="row-actions">
        ${runtime.installed === false ? '<button type="button" id="runtime-install">Install Ollama</button>' : ""}
        <button type="button" id="runtime-managed">Start managed Ollama</button>
        <button type="button" id="runtime-off" class="ghost">Use the Ollama app</button>
        <button type="button" id="runtime-persist" class="ghost pro-only">Save settings for my user</button>
      </div>`;
    const install = $("runtime-install");
    if (install && window.installOllama) install.addEventListener("click", () => window.installOllama());
    $("runtime-managed").addEventListener("click", () => applyRuntime("managed"));
    $("runtime-off").addEventListener("click", () => applyRuntime("off"));
    const persist = $("runtime-persist");
    if (persist) {
      persist.addEventListener("click", async () => {
        if (!confirm("Save Flash Attention and KV cache as Windows user variables? The Ollama tray app must be restarted afterward.")) {
          return;
        }
        await applyRuntime("persist");
      });
    }
  }

  async function applyRuntime(mode) {
    log(mode === "managed" ? "Starting a managed Ollama on port 11435…" : `Runtime: ${mode}`);
    const res = await fetch(mode === "restart" ? "/api/runtime/restart" : "/api/runtime/apply", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      log(data.detail || "Could not change the runtime.");
      return;
    }
    if (data.error) log(data.error);
    if (data.message) log(data.message);
    if (data.started || data.already_running) log(`Managed Ollama is at ${data.host || "port 11435"}.`);
    await refresh();
  }

  function renderProfiles(payload) {
    const host = $("profile-list");
    host.innerHTML = "";
    for (const profile of payload.profiles || []) {
      const row = document.createElement("article");
      row.className = "profile-row";
      const think = profile.think ? "think on" : "think off";
      row.innerHTML = `
        <div>
          <strong>${escapeHtml(profile.simple_name || profile.name)}</strong>
          <span class="pro-only mono"> ${escapeHtml(profile.name)}</span>
          <div class="hint">${escapeHtml(profile.base_tag || "")} · ${escapeHtml(think)} · ${profile.created ? "created" : "not created yet"}</div>
        </div>`;
      const actions = document.createElement("div");
      actions.className = "row-actions";
      if (!profile.base_installed) {
        const pull = document.createElement("button");
        pull.type = "button";
        pull.textContent = `Download ${profile.base_size || ""}`.trim();
        pull.addEventListener("click", () => pullTag(profile.base_tag));
        actions.appendChild(pull);
      }
      const create = document.createElement("button");
      create.type = "button";
      create.className = "ghost";
      create.textContent = profile.created ? "Recreate" : "Create profile";
      create.disabled = !profile.base_installed;
      create.addEventListener("click", () => createProfile(profile.name));
      actions.appendChild(create);
      row.appendChild(actions);
      host.appendChild(row);
    }
  }

  function renderLoaded(payload) {
    const host = $("ps-list");
    host.innerHTML = "";
    const models = payload.models || [];
    if (!payload.online) {
      host.innerHTML = `<p class="hint">Ollama isn't responding, so nothing is loaded.</p>`;
      return;
    }
    if (!models.length) {
      host.innerHTML = `<p class="hint">No models are loaded.</p>`;
      return;
    }
    for (const model of models) {
      const row = document.createElement("article");
      row.className = "profile-row";
      const share = model.gpu_share == null ? "n/a" : `${Math.round(model.gpu_share * 100)}% on GPU`;
      row.innerHTML = `
        <div>
          <strong class="mono">${escapeHtml(model.name)}</strong>
          <div class="hint">${escapeHtml(share)}${model.spill ? " · spilled into RAM" : ""}</div>
        </div>`;
      const actions = document.createElement("div");
      actions.className = "row-actions";
      if (model.spill && model.suggestion) {
        const tune = document.createElement("button");
        tune.type = "button";
        tune.textContent = "Tune GPU layers";
        tune.addEventListener("click", () => tuneProfile(model.name, model.suggestion.message));
        actions.appendChild(tune);
      }
      const unload = document.createElement("button");
      unload.type = "button";
      unload.className = "ghost";
      unload.textContent = "Unload";
      unload.addEventListener("click", () => unloadModel(model.name));
      actions.appendChild(unload);
      row.appendChild(actions);
      host.appendChild(row);
    }
  }

  async function pullTag(tag) {
    if (!tag) return;
    log(`Downloading ${tag}…`);
    const res = await fetch("/api/pull", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model: tag }),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      const detail = data.detail || data;
      log(detail.error || "Download blocked.");
      return;
    }
    await readNdjson(res, (item) => {
      if (item.error) log(item.error);
      else if (item.status) log(`${tag}: ${item.status}`);
    });
    log(`${tag} finished.`);
    await refresh();
  }

  async function createProfile(name) {
    log(`Creating ${name}…`);
    const res = await fetch(`/api/profiles/${encodeURIComponent(name)}/create`, { method: "POST" });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      const detail = data.detail || data;
      log(typeof detail === "string" ? detail : detail.error || "Could not create the profile.");
      return;
    }
    await readNdjson(res, (item) => {
      if (item.error) log(item.error);
      else if (item.status) log(`${name}: ${item.status}`);
    });
    await refresh();
  }

  async function unloadModel(name) {
    const res = await fetch("/api/models/unload", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model: name }),
    });
    if (!res.ok) log("Could not unload that model.");
    await refresh();
  }

  async function tuneProfile(name, message) {
    const bare = name.endsWith(":latest") ? name.slice(0, -":latest".length) : name;
    if (!confirm(message || "Lower the GPU layers for this profile?")) return;
    const res = await fetch("/api/models/tune", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile: bare, apply: true }),
    });
    const data = await res.json().catch(() => ({}));
    log(res.ok ? `Tuned ${bare}.` : data.detail || "Could not tune that profile.");
    await refresh();
  }

  async function readNdjson(res, onItem) {
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";
      for (const line of lines) {
        if (!line.trim()) continue;
        try {
          onItem(JSON.parse(line));
        } catch {
          onItem({ status: line });
        }
      }
    }
  }

  function escapeHtml(text) {
    return String(text)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;");
  }

  async function refresh() {
    const [registry, profiles, runtime, loaded] = await Promise.all([
      fetch("/api/registry").then((res) => res.json()),
      fetch("/api/profiles").then((res) => res.json()),
      fetch("/api/runtime").then((res) => res.json()),
      fetch("/api/models/ps").then((res) => res.json()),
    ]);
    renderCards(registry.models);
    renderRuntime(runtime);
    renderProfiles(profiles);
    renderLoaded(loaded);
  }

  window.OvanModels = { refresh };
  const button = $("models-refresh");
  if (button) button.addEventListener("click", refresh);
})();
