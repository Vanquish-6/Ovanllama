const $ = (id) => document.getElementById(id);

const state = {
  provider: "ollama",
  model: "",
  mode: "chat",
  modelFilter: "suggested",
  messages: [],
  streaming: false,
  status: null,
};

const CLOUD_DEFAULTS = {
  openai: "gpt-4o-mini",
  anthropic: "claude-sonnet-4-5",
  google: "gemini-2.0-flash",
};

const MODE_HINTS = {
  chat: "General-purpose conversation",
  coding: "Code generation, debugging, and refactoring",
  team: "Planner → Coder → Reviewer (three sequential model calls)",
};

function setView(name) {
  document.querySelectorAll(".view").forEach((el) => {
    el.classList.toggle("active", el.id === `view-${name}`);
  });
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === name);
  });
}

function escapeHtml(text) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

/** Lightweight markdown: fenced code + paragraphs. */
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
      // language tag — skip, used with next
      continue;
    } else {
      const lang = parts[i - 1] || "";
      html += `<pre><code class="language-${lang}">${parts[i]}</code></pre>`;
    }
  }
  return html || `<p></p>`;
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
  $("prompt").placeholder = placeholders[state.mode] || placeholders.chat;
}

function renderEmpty() {
  const box = $("messages");
  if (state.messages.length) return;
  const hw = state.status?.hardware?.profile;
  box.innerHTML = `
    <div class="empty">
      <h2>No messages yet</h2>
      <p>
        ${
          state.mode === "team"
            ? "Team mode runs Planner, Coder, then Reviewer."
            : state.mode === "coding"
              ? "Coding mode uses a software-focused system prompt."
              : "Select a model and send a message."
        }
        ${
          hw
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
    el.innerHTML = `<span class="who">${who}</span><div class="body">${
      msg.role === "user" || msg.error
        ? escapeHtml(msg.content).replaceAll("\n", "<br>")
        : renderMarkdown(msg.content)
    }</div>`;
    box.appendChild(el);
  }
  box.scrollTop = box.scrollHeight;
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
      // Prefer coding models when switching to coding/team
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
  $("ram-pill").textContent = hw.ram_gb != null ? `${hw.ram_gb} GB RAM` : "RAM ?";
  $("hardware-blurb").textContent = hw.profile?.blurb || "";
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
  const prev = select.value;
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
    prev ||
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
    hint.textContent =
      "Ollama is offline. Start the Ollama app or run ollama serve, then refresh.";
  }
}

function syncProviderPanels() {
  const local = state.provider === "ollama";
  $("local-models-panel").hidden = !local;
  $("cloud-model-panel").hidden = local;
  if (!local) {
    $("cloud-model").value = CLOUD_DEFAULTS[state.provider] || "";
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
  $("key-openai").placeholder = data.openai_set
    ? `saved (${data.openai_api_key})`
    : "sk-…";
  $("key-anthropic").placeholder = data.anthropic_set
    ? `saved (${data.anthropic_api_key})`
    : "sk-ant-…";
  $("key-google").placeholder = data.google_set
    ? `saved (${data.google_api_key})`
    : "AIza…";
  $("openai-status").textContent = data.openai_set ? "Key on file" : "Not set";
  $("anthropic-status").textContent = data.anthropic_set ? "Key on file" : "Not set";
  $("google-status").textContent = data.google_set ? "Key on file" : "Not set";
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
  const openai = $("key-openai").value.trim();
  const anthropic = $("key-anthropic").value.trim();
  const google = $("key-google").value.trim();
  if (openai) body.openai_api_key = openai;
  if (anthropic) body.anthropic_api_key = anthropic;
  if (google) body.google_api_key = google;

  const res = await fetch("/api/keys", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  $("save-status").textContent = res.ok ? "Saved." : "Could not save.";
  $("key-openai").value = "";
  $("key-anthropic").value = "";
  $("key-google").value = "";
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

  const model =
    state.provider === "ollama"
      ? $("model").value || state.model
      : $("cloud-model").value.trim() || CLOUD_DEFAULTS[state.provider];

  if (state.provider === "ollama" && !model) {
    state.messages.push({
      role: "assistant",
      content: "Pull a local model first (e.g. qwen2.5-coder:1.5b or :3b).",
      error: true,
    });
    renderMessages();
    return;
  }

  state.messages.push({ role: "user", content: text });
  $("prompt").value = "";
  autosize();
  renderMessages();

  state.streaming = true;
  $("send-btn").disabled = true;

  // Rebuild clean history (skip errors / team agent bubbles)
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

        if (data.error) {
          state.messages.push({
            role: "assistant",
            content: data.error,
            error: true,
            agent: data.agent,
            agent_name: data.agent_name,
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

    // Non-team: ensure we got something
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
  }
}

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
  });

  $("model").addEventListener("change", (e) => {
    state.model = e.target.value;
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
  $("clear-chat").addEventListener("click", () => {
    state.messages = [];
    renderMessages();
  });
  $("save-keys").addEventListener("click", saveKeys);

  $("prompt").addEventListener("input", autosize);
  $("prompt").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      $("chat-form").requestSubmit();
    }
  });
}

wire();
renderEmpty();
refreshStatus();
loadKeys();
setInterval(refreshStatus, 8000);
