/* Agent bar: Ask, Build, and Fix, each with a primary and secondary model. */
(function () {
  const $ = (id) => document.getElementById(id);
  const state = {
    mode: "ask_re_lookup",
    slot: "primary",
    modes: [],
  };

  function escapeHtml(text) {
    return String(text)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;");
  }

  function labelFor(mode) {
    const pro = document.body.classList.contains("tier-pro");
    return pro ? mode.label : mode.simple_label || mode.label;
  }

  function render() {
    const host = $("agent-bar");
    if (!host) return;
    const order = ["ask_re_lookup", "code_server_repo", "architect_debug"];
    const modes = order
      .map((id) => state.modes.find((item) => item.id === id))
      .filter(Boolean);
    const mode = modes.find((item) => item.id === state.mode) || modes[0];
    const buttons = modes
      .map(
        (item) =>
          `<button type="button" data-agent-mode="${item.id}" class="${item.id === state.mode ? "active" : ""}">${escapeHtml(labelFor(item))}</button>`
      )
      .join("");
    const primary = mode?.slots?.primary;
    const secondary = mode?.slots?.secondary;
    host.innerHTML = `
      <div class="agent-modes">${buttons}</div>
      <div class="agent-slots">
        <span class="hint">Primary ${escapeHtml(primary?.label || "")}${primary?.think ? " · think on" : ""}</span>
        <span class="hint">Secondary ${escapeHtml(secondary?.label || "")}</span>
        <button type="button" id="use-secondary" class="${state.slot === "secondary" ? "active" : ""}">${state.slot === "secondary" ? "Using alternate" : "Alternate"}</button>
      </div>`;
    host.querySelectorAll("[data-agent-mode]").forEach((button) => {
      button.addEventListener("click", () => {
        state.mode = button.dataset.agentMode;
        state.slot = "primary";
        render();
      });
    });
    const secondaryButton = $("use-secondary");
    if (secondaryButton) {
      secondaryButton.addEventListener("click", () => {
        state.slot = state.slot === "secondary" ? "primary" : "secondary";
        render();
      });
    }
    const shown = state.slot === "secondary" ? secondary : primary;
    const model = $("agent-model");
    if (model) {
      model.textContent = shown?.model || "";
      model.title = shown?.notice || shown?.label || "";
    }
  }

  async function refresh() {
    const res = await fetch("/api/modes");
    const data = await res.json();
    state.modes = data.modes || [];
    if (!state.modes.some((item) => item.id === state.mode)) {
      state.mode = data.default_mode || state.modes[0]?.id || "ask_re_lookup";
    }
    render();
  }

  async function runAction(action) {
    if (action.id === "install_ollama" && window.installOllama) {
      await window.installOllama();
      return;
    }
    if (action.id === "start_ollama") {
      await fetch("/api/runtime/apply", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: "managed" }),
      });
      return;
    }
    if (action.id === "pull" && action.model && window.pullModel) {
      await window.pullModel(action.model);
      return;
    }
    if (action.id === "open_settings") {
      document.querySelector('.nav-btn[data-view="settings"]')?.click();
      return;
    }
    if (action.id === "use_mode" && action.mode) {
      state.mode = action.mode;
      state.slot = action.slot || "primary";
      render();
    }
  }

  window.OvanAgent = {
    chatFields() {
      return { agent_mode: state.mode, slot: state.slot };
    },
    runAction,
    refresh,
    mode() {
      return state.mode;
    },
    setMode(mode) {
      if (!mode) return;
      state.mode = mode;
      state.slot = "primary";
      render();
    },
  };

  const simple = document.getElementById("tier-simple");
  const pro = document.getElementById("tier-pro");
  if (simple) simple.addEventListener("click", () => setTimeout(render, 0));
  if (pro) pro.addEventListener("click", () => setTimeout(render, 0));
  refresh();
})();
