const $ = (id) => document.getElementById(id);

const state = {
  provider: "ollama",
  model: "",
  mode: "chat",
  modelFilter: "suggested",
  messages: [],
  streaming: false,
  status: null,
  conversationId: null,
  title: "",
  history: [],
  saveTimer: null,
};

const CLOUD_DEFAULTS = {
  openai: "gpt-4o-mini",
  anthropic: "claude-sonnet-4-5",
  google: "gemini-2.0-flash",
  deepseek: "deepseek-v4-pro",
  zai: "glm-5.3",
  openrouter: "deepseek/deepseek-v3.2",
};

const KEY_FIELDS = [
  ["openai", "key-openai", "openai-status", "openai_api_key", "sk-…"],
  ["anthropic", "key-anthropic", "anthropic-status", "anthropic_api_key", "sk-ant-…"],
  ["google", "key-google", "google-status", "google_api_key", "AIza…"],
  ["deepseek", "key-deepseek", "deepseek-status", "deepseek_api_key", "sk-…"],
  ["zai", "key-zai", "zai-status", "zai_api_key", "key"],
  ["openrouter", "key-openrouter", "openrouter-status", "openrouter_api_key", "sk-or-…"],
];

const MODE_HINTS = {
  chat: "General-purpose conversation",
  coding: "Code generation, debugging, and refactoring",
  team: "Planner → Coder → Reviewer (three sequential model calls)",
};

function newId() {
  if (crypto.randomUUID) return crypto.randomUUID().replaceAll("-", "");
  return `${Date.now().toString(16)}${Math.random().toString(16).slice(2, 10)}`;
}

function setView(name) {
  document.querySelectorAll(".view").forEach((el) => {
    el.classList.toggle("active", el.id === `view-${name}`);
  });
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === name);
  });
  document.body.classList.toggle("ide", name === "editor");
  if (name === "models" && window.OvanModels) window.OvanModels.refresh();
  if (window.OvanEditor) window.OvanEditor.setActive(name === "editor");
}

function escapeHtml(text) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function renderMarkdown(text) {
  const escaped = escapeHtml(text);
  const parts = escaped.split(/```([a-zA-Z0-9_+-]*)\n?([\s\S]*?)```/g);
  let html = "";
  for (let i = 0; i < parts.length; i++) {
    if (i % 3 === 0) {
      const chunk = parts[i];
      if (!chunk) continue;
      html += chunk
        .split(/\n{2,}/)
        .map((p) => `<p>${p.replaceAll("\n", "<br>")}</p>`)
        .join("");
    } else if (i % 3 === 1) {
      continue;
    } else {
      const lang = parts[i - 1] || "";
      html += `<pre><code class="language-${lang}">${parts[i]}</code></pre>`;
    }
  }
  return html || `<p></p>`;
}

function currentModel() {
  if (state.provider === "ollama") {
    return $("model").value || state.model;
  }
  return $("cloud-model").value.trim() || CLOUD_DEFAULTS[state.provider];
}

function updateModeBanner() {
  const el = $("mode-banner");
  const label =
    (state.status?.modes || []).find((m) => m.id === state.mode)?.name ||
    state.mode;
  el.innerHTML = `Mode: <strong>${label}</strong> — ${MODE_HINTS[state.mode] || ""}`;
  const placeholders = {
    chat: "Message… (Enter to send, Shift+Enter for newline)",
    coding: "Describe a coding task or paste code/errors…",
    team: "Describe a task for the Planner → Coder → Reviewer pipeline…",
  };
  $("prompt").placeholder = document.body.classList.contains("ide")
    ? "Ask, build, or fix…"
    : placeholders[state.mode] || placeholders.chat;
}

function setSaveIndicator(text) {
  $("save-indicator").textContent = text || "";
}

function syncTitleInput() {
  $("chat-title").value = state.title || "";
}

function renderEmpty() {
  const box = $("messages");
  if (state.messages.length) return;
  const hw = state.status?.hardware?.profile;
  if (document.body.classList.contains("ide")) {
    box.innerHTML = `
      <div class="empty ide-empty">
        <p>Ask about the project. The question searches the indexed files, and the open file is included.</p>
      </div>`;
    return;
  }
  box.innerHTML = `
    <div class="empty">
      <h2>No messages yet</h2>
      <p>
        ${
          state.mode === "team"
            ? "Team mode runs Planner, Coder, then Reviewer. Plans and builds are saved to History."
            : state.mode === "coding"
              ? "Coding mode uses a software-focused system prompt. Sessions auto-save."
              : "Select a model and send a message. Conversations auto-save to History."
        }
        ${
          document.body.classList.contains("ide")
            ? ""
            : hw
              ? `<br><br>Detected profile: <strong>${hw.label}</strong>. Suggested model: ${hw.default_model}.`
              : ""
        }
      </p>
    </div>`;
}

function renderMessages() {
  const box = $("messages");
  if (!state.messages.length) {
    renderEmpty();
    return;
  }
  box.innerHTML = "";
  for (const msg of state.messages) {
    const el = document.createElement("div");
    const agentClass = msg.agent ? ` agent ${msg.agent}` : "";
    el.className = `msg ${msg.role}${msg.error ? " error" : ""}${agentClass}`;
    const who = msg.error
      ? "Error"
      : msg.agent_name
        ? msg.agent_name
        : msg.role;
    const via = msg.routeLabel ? `<span class="hint">${escapeHtml(msg.routeLabel)}</span>` : "";
    el.innerHTML = `<span class="who">${who}</span>${via}<div class="body">${
      msg.role === "user" || msg.error
        ? escapeHtml(msg.content).replaceAll("\n", "<br>")
        : renderMarkdown(msg.content)
    }</div>`;
    if (msg.actions && msg.actions.length) {
      const row = document.createElement("div");
      row.className = "row-actions";
      for (const action of msg.actions) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "ghost";
        button.textContent = action.label;
        button.addEventListener("click", () => window.OvanAgent && OvanAgent.runAction(action));
        row.appendChild(button);
      }
      el.appendChild(row);
    }
    box.appendChild(el);
  }
  box.scrollTop = box.scrollHeight;
}

function formatWhen(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function renderHistory() {
  const list = $("history-list");
  list.innerHTML = "";
  if (!state.history.length) {
    list.innerHTML = `<div class="history-empty">No saved conversations yet.</div>`;
    return;
  }
  for (const item of state.history) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `history-item${item.id === state.conversationId ? " active" : ""}`;
    btn.innerHTML = `
      <span class="htitle">${escapeHtml(item.title || "Untitled")}</span>
      <button type="button" class="hdel" title="Delete" data-del="${item.id}">×</button>
      <span class="hmeta">${escapeHtml(item.mode || "chat")} · ${escapeHtml(
        formatWhen(item.updated_at)
      )}</span>`;
    btn.addEventListener("click", (e) => {
      if (e.target.closest("[data-del]")) return;
      loadConversation(item.id);
    });
    btn.querySelector("[data-del]").addEventListener("click", async (e) => {
      e.stopPropagation();
      await deleteConversation(item.id);
    });
    list.appendChild(btn);
  }
}

async function refreshHistory() {
  try {
    const res = await fetch("/api/conversations");
    const data = await res.json();
    state.history = data.conversations || [];
    renderHistory();
  } catch {
    /* ignore listing errors while offline/starting */
  }
}

async function persistConversation({ quiet = false } = {}) {
  if (!state.messages.length && !state.conversationId) return null;
  if (!state.conversationId) state.conversationId = newId();

  const title =
    ($("chat-title").value || "").trim() ||
    state.title ||
    "";

  const body = {
    id: state.conversationId,
    title,
    mode: state.mode,
    provider: state.provider,
    model: currentModel() || "",
    messages: state.messages.map((m) => ({
      role: m.role,
      content: m.content || "",
      agent: m.agent || null,
      agent_name: m.agent_name || null,
      error: !!m.error,
    })),
  };

  if (!quiet) setSaveIndicator("Saving…");
  try {
    const res = await fetch(`/api/conversations/${state.conversationId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error("save failed");
    const saved = await res.json();
    state.title = saved.title || title;
    syncTitleInput();
    if (!quiet) setSaveIndicator("Saved");
    await refreshHistory();
    return saved;
  } catch (err) {
    if (!quiet) setSaveIndicator("Save failed");
    console.error(err);
    return null;
  }
}

function scheduleSave() {
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(() => {
    persistConversation({ quiet: false });
  }, 400);
}

function startNewChat() {
  state.conversationId = null;
  state.title = "";
  state.messages = [];
  syncTitleInput();
  setSaveIndicator("");
  renderMessages();
  renderHistory();
  $("prompt").focus();
}

async function loadConversation(id) {
  if (state.streaming) return;
  const res = await fetch(`/api/conversations/${id}`);
  if (!res.ok) {
    setSaveIndicator("Could not load");
    return;
  }
  const data = await res.json();
  state.conversationId = data.id;
  state.title = data.title || "";
  state.mode = data.mode || "chat";
  state.provider = data.provider || "ollama";
  state.model = data.model || "";
  state.messages = (data.messages || []).map((m) => ({
    role: m.role,
    content: m.content || "",
    agent: m.agent || undefined,
    agent_name: m.agent_name || undefined,
    error: !!m.error,
  }));

  if (state.status) {
    fillModes(state.status);
    fillProviders(state.status);
    $("provider").value = state.provider;
    syncProviderPanels();
    if (state.provider === "ollama" && state.model) {
      if ([...$("model").options].some((o) => o.value === state.model)) {
        $("model").value = state.model;
      }
    } else if (state.provider !== "ollama") {
      $("cloud-model").value = state.model || CLOUD_DEFAULTS[state.provider] || "";
    }
  }

  syncTitleInput();
  updateModeBanner();
  renderMessages();
  renderHistory();
  setView("chat");
  setSaveIndicator("Loaded");
}

async function deleteConversation(id) {
  if (!confirm("Delete this conversation?")) return;
  const res = await fetch(`/api/conversations/${id}`, { method: "DELETE" });
  if (!res.ok) {
    setSaveIndicator("Delete failed");
    return;
  }
  if (state.conversationId === id) startNewChat();
  await refreshHistory();
  setSaveIndicator("Deleted");
}

async function exportConversation() {
  if (!state.conversationId || !state.messages.length) {
    setSaveIndicator("Nothing to export");
    return;
  }
  await persistConversation({ quiet: true });
  const res = await fetch(`/api/conversations/${state.conversationId}/export`, {
    method: "POST",
  });
  if (!res.ok) {
    setSaveIndicator("Export failed");
    return;
  }
  const data = await res.json();
  setSaveIndicator(`Exported: ${data.path}`);
}

function fillModes(status) {
  const row = $("mode-row");
  row.innerHTML = "";
  for (const mode of status.modes || [
    { id: "chat", name: "Chat" },
    { id: "coding", name: "Coding" },
    { id: "team", name: "Team" },
  ]) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `mode-btn${state.mode === mode.id ? " active" : ""}`;
    btn.textContent = mode.name;
    btn.title = mode.desc || "";
    btn.addEventListener("click", () => {
      state.mode = mode.id;
      fillModes(status);
      updateModeBanner();
      if (!state.messages.length) renderEmpty();
      if (state.messages.length) scheduleSave();
      if ((mode.id === "coding" || mode.id === "team") && state.modelFilter === "suggested") {
        state.modelFilter = "coding";
        document.querySelectorAll(".chip").forEach((c) => {
          c.classList.toggle("active", c.dataset.filter === "coding");
        });
        fillModels(status);
      }
    });
    row.appendChild(btn);
  }
}

function fillProviders(status) {
  const select = $("provider");
  select.innerHTML = "";
  for (const [id, info] of Object.entries(status.providers)) {
    const opt = document.createElement("option");
    opt.value = id;
    opt.textContent = info.ready ? info.label : `${info.label} (needs setup)`;
    opt.disabled = id !== "ollama" && !info.ready;
    select.appendChild(opt);
  }
  select.value = state.provider;
}

function fillHardware(status) {
  const hw = status.hardware;
  if (!hw) return;
  const ram = hw.ram_gb != null ? `${hw.ram_gb} GB RAM` : "RAM ?";
  const vram = hw.vram_gb != null ? `${hw.vram_gb} GB VRAM` : "";
  $("ram-pill").textContent = vram ? `${ram} · ${vram}` : ram;
  const gpu = hw.gpu_name ? `${hw.gpu_name}. ` : "";
  $("hardware-blurb").textContent = `${gpu}${hw.profile?.blurb || ""}`;
  const tips = $("hardware-tips");
  tips.innerHTML = "";
  for (const tip of (hw.tips || []).slice(0, 2)) {
    const div = document.createElement("div");
    div.className = "tip";
    div.textContent = tip;
    tips.appendChild(div);
  }

  const select = $("hardware-profile");
  if (select && !select.options.length) {
    for (const p of hw.profiles || []) {
      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = p.label;
      select.appendChild(opt);
    }
  }
  if (select && hw.profile) select.value = hw.profile.id;
}

function modelMatchesFilter(item, status) {
  if (state.modelFilter === "all") return true;
  if (state.modelFilter === "coding") return !!item.coding;
  const tiers = status.hardware?.profile?.suggested_tiers || ["cpu", "light", "balanced"];
  return tiers.includes(item.tier);
}

function fillModels(status) {
  const select = $("model");
  const models = status.ollama.models || [];
  const prev = select.value || state.model;
  select.innerHTML = "";
  if (!models.length) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "No models yet — pull one below";
    select.appendChild(opt);
  } else {
    for (const name of models) {
      const opt = document.createElement("option");
      opt.value = name;
      opt.textContent = name;
      select.appendChild(opt);
    }
  }

  const preferred =
    (prev && models.includes(prev) && prev) ||
    models.find((m) => m === status.default_model) ||
    models.find((m) => m.includes("coder")) ||
    models.find((m) => m.startsWith("qwen2.5")) ||
    models[0] ||
    status.default_model;

  state.model = preferred || "";
  if (preferred && [...select.options].some((o) => o.value === preferred)) {
    select.value = preferred;
  }

  const curated = $("curated");
  curated.innerHTML = "";
  for (const item of status.curated_models || []) {
    if (!modelMatchesFilter(item, status)) continue;
    const installed = models.some(
      (m) => m === item.id || m.startsWith(`${item.id}`)
    );
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "model-card";
    const badge = item.coding ? " · coding" : "";
    const tier = item.tier ? ` · ${item.tier}` : "";
    btn.innerHTML = `
      <strong>${item.name}${installed ? " · installed" : ""}</strong>
      <span>${item.desc}</span>
      <em>${item.size}${tier}${badge}${installed ? "" : " — click to pull"}</em>`;
    btn.addEventListener("click", () => {
      if (installed) {
        const match =
          models.find((m) => m === item.id) ||
          models.find((m) => m.startsWith(item.id));
        if (match) {
          select.value = match;
          state.model = match;
        }
      } else {
        $("custom-model").value = item.id;
        pullModel(item.id);
      }
    });
    curated.appendChild(btn);
  }
}

function updateOllamaPill(status) {
  const pill = $("ollama-pill");
  const hint = $("ollama-hint");
  const setup = $("status-ollama");
  const installed = status.ollama.installed !== false;
  if (setup) {
    if (!installed) {
      setup.textContent = "Install Ollama";
      setup.disabled = false;
      setup.classList.add("needs-setup");
      setup.dataset.action = "install";
    } else if (!status.ollama.online) {
      setup.textContent = "Start Ollama";
      setup.disabled = false;
      setup.classList.add("needs-setup");
      setup.dataset.action = "start";
    } else {
      setup.textContent = "Ollama";
      setup.disabled = true;
      setup.classList.remove("needs-setup");
      setup.dataset.action = "";
    }
  }
  if (status.ollama.online) {
    pill.textContent = "online";
    pill.className = "pill online";
    const n = status.ollama.models.length;
    hint.textContent = n
      ? `${n} model${n === 1 ? "" : "s"} ready on this PC`
      : "Online — pull a model to start chatting";
  } else {
    pill.textContent = "offline";
    pill.className = "pill offline";
    hint.textContent = installed
      ? "Ollama is offline. Start it from the status bar."
      : "Ollama is not installed. Install it from the status bar.";
  }
}

async function installOllama() {
  if (state.installing) return;
  state.installing = true;
  const status = $("editor-status");
  const write = (text) => {
    if (status) status.textContent = text;
  };
  write("Checking Ollama…");
  try {
    const res = await fetch("/api/runtime/install", { method: "POST" });
    if (!res.ok || !res.body) {
      write("Could not start the Ollama installer.");
      return;
    }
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
        let event;
        try {
          event = JSON.parse(line);
        } catch {
          continue;
        }
        if (event.status === "downloading" && event.total) {
          const pct = Math.min(100, Math.round((event.completed / event.total) * 100));
          write(`Downloading Ollama… ${pct}%`);
        } else if (event.status === "launching" || event.status === "waiting") {
          write(event.message || "Approve the Ollama installer.");
        } else if (event.status === "ready" || event.status === "already-installed") {
          write("Ollama is installed.");
        } else if (event.status === "error") {
          write(event.error || "Ollama setup failed.");
        }
      }
    }
    await refreshStatus();
  } finally {
    state.installing = false;
  }
}

function syncProviderPanels() {
  const local = state.provider === "ollama";
  $("local-models-panel").hidden = !local;
  $("cloud-model-panel").hidden = local;
  if (!local) {
    if (!$("cloud-model").value) {
      $("cloud-model").value = state.model || CLOUD_DEFAULTS[state.provider] || "";
    }
    state.model = $("cloud-model").value;
  } else {
    state.model = $("model").value;
  }
}

async function refreshStatus() {
  const res = await fetch("/api/status");
  const status = await res.json();
  state.status = status;
  updateOllamaPill(status);
  fillHardware(status);
  fillModes(status);
  fillProviders(status);
  fillModels(status);
  syncProviderPanels();
  updateModeBanner();
  if (!state.messages.length) renderEmpty();
}

async function loadKeys() {
  const res = await fetch("/api/keys");
  const data = await res.json();
  for (const [name, inputId, statusId, , placeholder] of KEY_FIELDS) {
    const set = Boolean(data[`${name}_set`]);
    $(inputId).placeholder = set ? `saved (${data[`${name}_api_key`]})` : placeholder;
    $(statusId).textContent = set ? "Key on file" : "Not set";
  }
  $("default-model").value = data.default_model || "qwen2.5:7b";
  if (data.hardware_profile) {
    $("hardware-profile").value = data.hardware_profile;
  }
}

async function saveKeys() {
  const body = {
    default_model: $("default-model").value.trim() || "qwen2.5:7b",
    hardware_profile: $("hardware-profile").value,
  };
  for (const [, inputId, , field] of KEY_FIELDS) {
    const value = $(inputId).value.trim();
    if (value) body[field] = value;
  }

  const res = await fetch("/api/keys", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  $("save-status").textContent = res.ok ? "Saved." : "Could not save.";
  for (const [, inputId] of KEY_FIELDS) $(inputId).value = "";
  await loadKeys();
  await refreshStatus();
}

async function pullModel(name) {
  const model = (name || $("custom-model").value || "").trim();
  if (!model) return;
  const log = $("pull-log");
  log.hidden = false;
  log.textContent = `Pulling ${model}…\n`;
  $("pull-btn").disabled = true;

  try {
    const res = await fetch("/api/pull", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model }),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      const detail = data.detail && typeof data.detail === "object" ? data.detail : data;
      const message = detail.error || detail.detail || "Could not download that model.";
      const replacement = detail.replacement ? ` Use ${detail.replacement} instead.` : "";
      log.textContent += `${message}${replacement}\n`;
      return;
    }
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
          const data = JSON.parse(line);
          if (data.error) {
            log.textContent += `Error: ${data.error}\n`;
          } else if (data.status) {
            const pct =
              data.total && data.completed
                ? ` ${Math.round((data.completed / data.total) * 100)}%`
                : "";
            log.textContent += `${data.status}${pct}\n`;
            log.scrollTop = log.scrollHeight;
          }
        } catch {
          log.textContent += `${line}\n`;
        }
      }
    }
    log.textContent += "Done.\n";
    await refreshStatus();
    state.model = model;
    if ([...$("model").options].some((o) => o.value === model)) {
      $("model").value = model;
    }
  } catch (err) {
    log.textContent += `Failed: ${err}\n`;
  } finally {
    $("pull-btn").disabled = false;
  }
}

async function sendChat(event) {
  event.preventDefault();
  if (state.streaming) return;

  const text = $("prompt").value.trim();
  if (!text) return;

  const model = currentModel();
  const usingAgent = window.OvanAgent && state.mode !== "team";

  if (state.provider === "ollama" && !model && !usingAgent) {
    state.messages.push({
      role: "assistant",
      content: "Pull a local model first (e.g. qwen2.5-coder:1.5b or :3b).",
      error: true,
    });
    renderMessages();
    return;
  }

  if (!state.conversationId) state.conversationId = newId();
  if (!state.title) {
    state.title = text.slice(0, 72);
    syncTitleInput();
  }

  state.messages.push({ role: "user", content: text });
  $("prompt").value = "";
  autosize();
  renderMessages();
  scheduleSave();

  state.streaming = true;
  $("send-btn").disabled = true;

  const cleanHistory = [];
  for (const m of state.messages) {
    if (m.error || m.agent) continue;
    if (m.role === "user" || (m.role === "assistant" && m.content)) {
      cleanHistory.push({ role: m.role, content: m.content });
    }
  }

  let current = null;

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        provider: state.provider,
        model,
        mode: state.mode,
        ...(usingAgent ? OvanAgent.chatFields() : {}),
        ...(window.OvanEditor ? { editor: OvanEditor.context(), bot_id: OvanEditor.botId() } : {}),
        messages:
          state.mode === "team"
            ? [{ role: "user", content: text }]
            : cleanHistory,
      }),
    });

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop() || "";
      for (const part of parts) {
        const line = part.split("\n").find((l) => l.startsWith("data: "));
        if (!line) continue;
        let data;
        try {
          data = JSON.parse(line.slice(6));
        } catch {
          continue;
        }

        if (data.route && !data.error) {
          if (!current) {
            current = { role: "assistant", content: "", routeLabel: "" };
            state.messages.push(current);
          }
          const name = document.body.classList.contains("tier-pro")
            ? data.route.mode_label
            : data.route.simple_label || data.route.mode_label;
          current.routeLabel = `${name} · ${data.route.label}${data.route.notice ? ` · ${data.route.notice}` : ""}`;
          renderMessages();
          continue;
        }

        if (data.error) {
          state.messages.push({
            role: "assistant",
            content: data.error,
            error: true,
            agent: data.agent,
            agent_name: data.agent_name,
            actions: data.actions || [],
          });
          renderMessages();
          break;
        }

        if (data.phase === "start" && data.agent) {
          current = {
            role: "assistant",
            content: "",
            agent: data.agent,
            agent_name: data.agent_name,
          };
          state.messages.push(current);
          renderMessages();
          continue;
        }

        if (data.content) {
          if (!current) {
            current = { role: "assistant", content: "" };
            state.messages.push(current);
          }
          current.content += data.content;
          if (data.agent) {
            current.agent = data.agent;
            current.agent_name = data.agent_name;
          }
          renderMessages();
        }

        if (data.phase === "done") {
          current = null;
        }
      }
    }

    if (state.mode !== "team") {
      const last = state.messages[state.messages.length - 1];
      if (!last || last.role !== "assistant" || !last.content) {
        if (last && last.role === "assistant") {
          last.content = "(no response)";
          last.error = true;
        } else {
          state.messages.push({
            role: "assistant",
            content: "(no response)",
            error: true,
          });
        }
        renderMessages();
      }
    }
  } catch (err) {
    state.messages.push({
      role: "assistant",
      content: String(err),
      error: true,
    });
    renderMessages();
  } finally {
    state.streaming = false;
    $("send-btn").disabled = false;
    await persistConversation();
  }
}

function setExperience(tier, options = {}) {
  const pro = tier === "pro";
  document.body.classList.toggle("tier-pro", pro);
  $("tier-simple").classList.toggle("active", !pro);
  $("tier-pro").classList.toggle("active", pro);
  if (options.persist === false) return;
  fetch("/api/preferences", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ experience_tier: pro ? "pro" : "simple" }),
  }).catch(() => {});
}

window.setExperience = setExperience;

function autosize() {
  const el = $("prompt");
  el.style.height = "auto";
  el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
}

function wire() {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => setView(btn.dataset.view));
  });

  $("provider").addEventListener("change", (e) => {
    state.provider = e.target.value;
    syncProviderPanels();
    if (state.messages.length) scheduleSave();
  });

  $("model").addEventListener("change", (e) => {
    state.model = e.target.value;
    if (state.messages.length) scheduleSave();
  });

  $("cloud-model").addEventListener("input", (e) => {
    state.model = e.target.value.trim();
  });

  document.querySelectorAll(".chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      state.modelFilter = chip.dataset.filter;
      document.querySelectorAll(".chip").forEach((c) => {
        c.classList.toggle("active", c === chip);
      });
      if (state.status) fillModels(state.status);
    });
  });

  $("refresh-models").addEventListener("click", refreshStatus);
  $("pull-btn").addEventListener("click", () => pullModel());
  $("chat-form").addEventListener("submit", sendChat);
  $("new-chat").addEventListener("click", startNewChat);
  $("export-chat").addEventListener("click", exportConversation);
  $("delete-chat").addEventListener("click", async () => {
    if (!state.conversationId) {
      startNewChat();
      return;
    }
    await deleteConversation(state.conversationId);
  });
  $("clear-chat").addEventListener("click", () => {
    if (state.messages.length && !confirm("Clear messages in this conversation?")) return;
    state.messages = [];
    renderMessages();
    if (state.conversationId) scheduleSave();
  });
  $("save-keys").addEventListener("click", saveKeys);
  $("rerun-setup").addEventListener("click", () => {
    if (window.OvanOnboarding) window.OvanOnboarding.open();
  });
  $("tier-simple").addEventListener("click", () => setExperience("simple"));
  $("tier-pro").addEventListener("click", () => setExperience("pro"));

  $("chat-title").addEventListener("change", () => {
    state.title = $("chat-title").value.trim();
    if (state.conversationId || state.messages.length) scheduleSave();
  });

  $("prompt").addEventListener("input", autosize);
  $("prompt").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      $("chat-form").requestSubmit();
    }
  });
}

window.setView = setView;
window.pullModel = pullModel;
window.installOllama = installOllama;
const ollamaButton = $("status-ollama");
if (ollamaButton) {
  ollamaButton.addEventListener("click", () => {
    if (ollamaButton.dataset.action === "install") installOllama();
    else if (ollamaButton.dataset.action === "start" && window.OvanAgent) {
      OvanAgent.runAction({ id: "start_ollama" });
    }
  });
}
wire();
if (new URLSearchParams(location.search).get("app") === "desktop") {
  setView("editor");
}
renderEmpty();
refreshStatus();
loadKeys();
refreshHistory();
setInterval(refreshStatus, 8000);
