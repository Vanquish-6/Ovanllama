/* Desktop editor: folder tree, Monaco, and the existing agent panel. */
(function () {
  const $ = (id) => document.getElementById(id);
  const state = {
    root: "",
    file: "",
    dirty: false,
    editor: null,
    ready: false,
    expanded: new Set(),
    project: null,
    bot: "",
    bots: [],
  };

  const LANGUAGES = {
    py: "python",
    js: "javascript",
    ts: "typescript",
    html: "html",
    css: "css",
    json: "json",
    md: "markdown",
    rs: "rust",
    lua: "lua",
    cs: "csharp",
    cpp: "cpp",
    cc: "cpp",
    cxx: "cpp",
    h: "cpp",
    hpp: "cpp",
    inl: "cpp",
    ini: "ini",
    uproject: "json",
    uplugin: "json",
    usf: "cpp",
    ush: "cpp",
    cmd: "bat",
    bat: "bat",
    ps1: "powershell",
    xml: "xml",
    yml: "yaml",
    yaml: "yaml",
  };

  function status(text) {
    const el = $("editor-status");
    if (el) el.textContent = text;
  }

  function languageFor(path) {
    const ext = (path.split(".").pop() || "").toLowerCase();
    return LANGUAGES[ext] || "plaintext";
  }

  function ensureEditor() {
    if (state.editor || state.loading) return;
    if (!window.require) {
      status("Editor files are missing.");
      return;
    }
    state.loading = true;
    window.require.config({ paths: { vs: "/static/vendor/monaco/vs" } });
    window.require(["vs/editor/editor.main"], () => {
      monaco.editor.defineTheme("ovan", {
        base: "vs-dark",
        inherit: true,
        rules: [],
        colors: {
          "editor.background": "#1e1e1e",
          "editor.foreground": "#d4d4d4",
          "editorCursor.foreground": "#aeafad",
          "editor.lineHighlightBackground": "#2a2d2e",
          "editor.selectionBackground": "#264f78",
          "editorLineNumber.foreground": "#6e6e6e",
          "editorLineNumber.activeForeground": "#c6c6c6",
        },
      });
      state.editor = monaco.editor.create($("monaco"), {
        value: "",
        language: "plaintext",
        theme: "ovan",
        fontFamily: "Cascadia Code, IBM Plex Mono, ui-monospace, monospace",
        fontSize: 13,
        lineHeight: 20,
        padding: { top: 8 },
        wordWrap: "on",
        minimap: { enabled: false },
        automaticLayout: true,
        scrollBeyondLastLine: false,
      });
      state.editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, saveFile);
      state.editor.onDidChangeModelContent(() => {
        if (!state.file) return;
        state.dirty = true;
        status("Unsaved");
        const mark = $("tab-dirty");
        if (mark) mark.hidden = false;
      });
      state.ready = true;
    });
  }

  function folderName(path) {
    if (!path) return "No folder";
    const parts = path.split(/[\\/]/).filter(Boolean);
    return parts[parts.length - 1] || path;
  }

  function showProject(project, index) {
    state.project = project && project.name ? project : null;
    if (index !== undefined) state.index = index;
    const kind = $("project-kind");
    if (kind) {
      const bits = [];
      if (state.project?.label && state.project.label !== "Folder") bits.push(state.project.label);
      if (state.project?.branch) bits.push(state.project.branch);
      kind.textContent = bits.join(" · ");
    }
    const statusProject = $("status-project");
    if (statusProject) statusProject.textContent = state.project?.label || "";
    const branch = $("status-branch");
    if (branch) branch.textContent = state.project?.branch || "";
    const indexed = $("status-index");
    const count = state.index && state.index.files ? state.index.files : 0;
    if (indexed) indexed.textContent = count ? `${count.toLocaleString()} files` : "";
    const context = $("agent-context");
    if (context) {
      const file = state.file ? state.file.split("/").pop() : "";
      const span = count ? `${count.toLocaleString()} files` : "";
      context.textContent = [state.project?.name, state.project?.label, span, file].filter(Boolean).join("  ·  ");
    }
    const heading = document.querySelector("#editor-welcome h2");
    const copy = $("welcome-copy");
    if (!state.file) {
      if (heading) heading.textContent = state.project?.name || "Ovanllama";
      if (copy) {
        if (!state.root) copy.textContent = "Open a folder to edit files on this machine.";
        else if (state.project?.kind === "unreal") {
          copy.textContent = "Questions search the whole project. The open file is included too.";
        } else if (state.project?.label && state.project.label !== "Folder") {
          copy.textContent = `${state.project.label} project. Select a file in the explorer.`;
        } else copy.textContent = "Select a file in the explorer.";
      }
    }
  }

  function showBreadcrumb(path) {
    const el = $("breadcrumb");
    if (!el) return;
    if (!path) {
      el.hidden = true;
      el.textContent = "";
      return;
    }
    el.hidden = false;
    el.textContent = path.split("/").join("  ›  ");
  }

  function context() {
    let selection = "";
    if (state.editor && state.file) {
      const range = state.editor.getSelection();
      const model = state.editor.getModel();
      if (range && model && !range.isEmpty()) {
        selection = model.getValueInRange(range).slice(0, 2000);
      }
    }
    return { file: state.file || "", selection };
  }

  async function refreshRoot() {
    const data = await fetch("/api/workspace").then((res) => res.json());
    state.root = data.root || "";
    const name = $("workspace-name");
    if (name) {
      name.textContent = state.root ? folderName(state.root) : "No folder open";
      name.title = state.root;
    }
    showProject(data.project);
    await refreshProjects();
    await refreshMcp();
    await refreshBots();
    await refreshRoutines();
    const indexed = $("status-index");
    if (indexed && !(state.index && state.index.files)) indexed.textContent = "Indexing…";
    await renderTree();
    fetch("/api/workspace/index")
      .then((res) => res.json())
      .then((index) => showProject(state.project, index))
      .catch(() => {
        if (indexed) indexed.textContent = "";
      });
  }

  async function loadLevel(relative) {
    const res = await fetch(`/api/workspace/tree?path=${encodeURIComponent(relative)}`);
    return res.json();
  }

  function addRow(parent, label, depth, onClick, kind) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = kind === "dir" ? "file-row dir" : "file-row";
    button.style.paddingLeft = `${10 + depth * 12}px`;
    const chev = document.createElement("span");
    chev.className = "chev";
    chev.textContent = kind === "dir" ? "▸" : "";
    const glyph = document.createElement("span");
    glyph.className = kind === "dir" ? "glyph folder" : "glyph file";
    const name = document.createElement("span");
    name.className = "name";
    name.textContent = label;
    button.append(chev, glyph, name);
    button.addEventListener("click", onClick);
    parent.appendChild(button);
    return { button, chev };
  }

  async function drawLevel(parent, relative, depth) {
    const data = await loadLevel(relative);
    for (const dir of data.dirs || []) {
      const kids = document.createElement("div");
      const open = state.expanded.has(dir.path);
      const row = addRow(parent, dir.name, depth, async () => {
        const nowOpen = !state.expanded.has(dir.path);
        if (nowOpen) {
          state.expanded.add(dir.path);
          kids.hidden = false;
          if (!kids.dataset.loaded) {
            kids.dataset.loaded = "1";
            await drawLevel(kids, dir.path, depth + 1);
          }
        } else {
          state.expanded.delete(dir.path);
          kids.hidden = true;
        }
        row.chev.textContent = nowOpen ? "▾" : "▸";
        row.button.classList.toggle("expanded", nowOpen);
      }, "dir");
      const button = row.button;
      if (open) {
        row.chev.textContent = "▾";
        button.classList.add("expanded");
      }
      kids.hidden = !open;
      parent.appendChild(kids);
      if (open && !kids.dataset.loaded) {
        kids.dataset.loaded = "1";
        await drawLevel(kids, dir.path, depth + 1);
      }
    }
    for (const file of data.files || []) {
      const button = addRow(parent, file.name, depth, () => openFile(file.path), "file").button;
      if (file.path === state.file) button.classList.add("open");
    }
  }

  async function renderTree() {
    const host = $("file-tree");
    if (!host) return;
    host.innerHTML = "";
    if (!state.root) {
      host.innerHTML = '<p class="hint">No folder open.</p>';
      return;
    }
    await drawLevel(host, "", 0);
  }

  async function openFile(path) {
    if (state.dirty && !confirm("Discard unsaved changes?")) return;
    const res = await fetch(`/api/workspace/file?path=${encodeURIComponent(path)}`);
    const data = await res.json();
    if (!res.ok) {
      status(data.detail || "Could not open that file.");
      return;
    }
    state.file = data.path;
    const tab = $("editor-tab");
    const parts = data.path.split(/[\\/]/).filter(Boolean);
    $("tab-name").textContent = parts[parts.length - 1] || data.path;
    tab.hidden = false;
    tab.title = data.path;
    $("save-file").hidden = false;
    $("tab-dirty").hidden = true;
    const lang = $("status-lang");
    if (lang) lang.textContent = languageFor(data.path);
    showBreadcrumb(data.path);
    showProject(state.project);
    $("editor-welcome").hidden = true;
    $("monaco").hidden = false;
    const apply = () => {
      const model = monaco.editor.createModel(data.content, languageFor(data.path));
      state.editor.setModel(model);
      state.dirty = false;
      status("");
    };
    if (state.editor) apply();
    else {
      const wait = setInterval(() => {
        if (!state.editor) return;
        clearInterval(wait);
        apply();
      }, 50);
    }
  }

  async function saveFile() {
    if (!state.file || !state.editor) return;
    const res = await fetch("/api/workspace/file", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: state.file, content: state.editor.getValue() }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      status(data.detail || "Could not save.");
      return;
    }
    state.dirty = false;
    const mark = $("tab-dirty");
    if (mark) mark.hidden = true;
    status("Saved");
  }

  function mountAgent(active) {
    const target = active ? $("editor-agent") : $("chat-stack");
    const pieces = ["messages", "agent-bar", "chat-form"]
      .map((id) => document.getElementById(id))
      .filter(Boolean);
    if (!target) return;
    for (const piece of pieces) target.appendChild(piece);
    if (state.editor) state.editor.layout();
  }

  async function refreshProjects() {
    const select = $("project-switch");
    if (!select) return;
    const data = await fetch("/api/projects").then((res) => res.json());
    const projects = data.projects || [];
    select.innerHTML = "";
    if (!projects.length) {
      const option = document.createElement("option");
      option.value = "";
      option.textContent = "No projects yet";
      select.appendChild(option);
      return;
    }
    for (const project of projects) {
      const option = document.createElement("option");
      option.value = project.path;
      option.textContent = project.name;
      option.title = project.path;
      if (project.path === data.active) option.selected = true;
      select.appendChild(option);
    }
  }

  async function refreshMcp() {
    const host = $("mcp-list");
    if (!host) return;
    const data = await fetch("/api/mcp").then((res) => res.json());
    const servers = data.servers || [];
    host.innerHTML = "";
    if (!state.root) return;
    const title = document.createElement("div");
    title.textContent = servers.length ? "MCP in this folder" : "No MCP servers in this folder";
    host.appendChild(title);
    for (const server of servers) {
      const row = document.createElement("div");
      row.textContent = `${server.name} · ${server.transport}`;
      row.title = server.target || server.source;
      host.appendChild(row);
    }
  }

  function currentBot() {
    return state.bots.find((bot) => bot.id === state.bot) || null;
  }

  async function refreshBots() {
    const host = $("bot-list");
    if (!host) return;
    const data = await fetch("/api/bots").then((res) => res.json());
    state.bots = data.bots || [];
    if (state.bot && !state.bots.some((bot) => bot.id === state.bot)) state.bot = "";
    const title = $("agent-title");
    const bot = currentBot();
    if (title) title.textContent = bot ? bot.name : "Agent";
    host.innerHTML = "";
    for (const item of state.bots) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = item.id === state.bot ? "active" : "";
      button.textContent = item.name;
      button.title = item.instructions;
      button.addEventListener("click", async () => {
        state.bot = state.bot === item.id ? "" : item.id;
        if (state.bot && window.OvanAgent) OvanAgent.setMode(item.mode);
        await refreshBots();
        await refreshRoutines();
      });
      const remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = "×";
      remove.title = `Remove ${item.name}`;
      remove.addEventListener("click", async (event) => {
        event.stopPropagation();
        await fetch(`/api/bots/${item.id}`, { method: "DELETE" });
        if (state.bot === item.id) state.bot = "";
        await refreshBots();
        await refreshRoutines();
      });
      host.append(button, remove);
    }
  }

  async function newBot() {
    const name = prompt("Bot name") || "";
    if (!name.trim()) return;
    const instructions = prompt("What is this bot for? It stays available in every project.") || "";
    if (!instructions.trim()) return;
    const res = await fetch("/api/bots", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name,
        instructions,
        mode: window.OvanAgent ? OvanAgent.mode() : "ask_re_lookup",
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      status(data.detail || "Could not create that bot.");
      return;
    }
    state.bot = data.bot.id;
    if (window.OvanAgent) OvanAgent.setMode(data.bot.mode);
    await refreshBots();
    await refreshRoutines();
  }

  async function refreshRoutines() {
    const host = $("routine-list");
    if (!host) return;
    host.innerHTML = "";
    const bot = currentBot();
    const label = $("routine-label");
    if (label) label.textContent = bot ? `${bot.name} routines` : "Folder routines";
    const routines = bot ? bot.routines || [] : await folderRoutines();
    for (const routine of routines) {
      const row = document.createElement("div");
      row.className = "routine-row";
      const run = document.createElement("button");
      run.type = "button";
      run.className = "routine";
      run.textContent = routine.name;
      run.title = routine.prompt;
      run.addEventListener("click", () => runRoutine(routine));
      const remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = "×";
      remove.title = "Remove routine";
      remove.addEventListener("click", async () => {
        const bot = currentBot();
        const url = bot ? `/api/bots/${bot.id}/routines/${routine.id}` : `/api/routines/${routine.id}`;
        await fetch(url, { method: "DELETE" });
        await refreshBots();
        await refreshRoutines();
      });
      row.append(run, remove);
      host.appendChild(row);
    }
  }

  async function folderRoutines() {
    if (!state.root) return [];
    const data = await fetch("/api/routines").then((res) => res.json());
    return data.routines || [];
  }

  function runRoutine(routine) {
    if (window.OvanAgent) OvanAgent.setMode(routine.mode);
    const prompt = $("prompt");
    if (!prompt) return;
    prompt.value = routine.prompt;
    prompt.dispatchEvent(new Event("input", { bubbles: true }));
    $("chat-form")?.requestSubmit();
  }

  async function saveRoutine() {
    const text = ($("prompt")?.value || "").trim();
    if (!state.root && !currentBot()) {
      status("Open a folder, or select a bot.");
      return;
    }
    if (!text) {
      status("Write the routine in the agent box, then save it.");
      return;
    }
    const name = prompt("Routine name") || "";
    if (!name.trim()) return;
    const bot = currentBot();
    const res = await fetch(bot ? `/api/bots/${bot.id}/routines` : "/api/routines", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name,
        prompt: text,
        mode: window.OvanAgent ? OvanAgent.mode() : "ask_re_lookup",
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      status(data.detail || "Could not save that routine.");
      return;
    }
    $("prompt").value = "";
    status(`Saved routine ${name.trim()}.`);
    await refreshBots();
    await refreshRoutines();
  }

  async function openProject(path) {
    if (!path || path === state.root) return;
    if (state.dirty && !confirm("Discard unsaved changes?")) {
      await refreshProjects();
      return;
    }
    const res = await fetch("/api/workspace", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      status(data.detail || "Could not open that project.");
      return;
    }
    state.file = "";
    state.dirty = false;
    state.expanded = new Set();
    $("editor-tab").hidden = true;
    $("save-file").hidden = true;
    $("monaco").hidden = true;
    $("editor-welcome").hidden = false;
    showBreadcrumb("");
    await refreshRoot();
  }

  async function chooseFolder() {
    let path = "";
    if (window.pywebview && window.pywebview.api) {
      path = await window.pywebview.api.choose_folder();
    } else {
      path = prompt("Workspace folder") || "";
    }
    if (!path) return;
    state.file = "";
    state.dirty = false;
    state.expanded = new Set();
    const res = await fetch("/api/workspace", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      status(data.detail || "Could not open that folder.");
      return;
    }
    await refreshRoot();
  }

  function setActive(active) {
    mountAgent(active);
    if (!active) return;
    ensureEditor();
    refreshRoot();
    if (window.OvanAgent) window.OvanAgent.refresh();
  }

  document.querySelectorAll(".activity-bar [data-view]").forEach((button) => {
    button.addEventListener("click", () => window.setView && window.setView(button.dataset.view));
  });
  const filesButton = $("act-files");
  const agentButton = $("act-agent");
  if (filesButton) {
    filesButton.addEventListener("click", () => {
      document.body.classList.toggle("hide-files");
      filesButton.classList.toggle("active");
      if (state.editor) state.editor.layout();
    });
  }
  if (agentButton) {
    agentButton.addEventListener("click", () => {
      document.body.classList.toggle("hide-agent");
      agentButton.classList.toggle("active");
      if (state.editor) state.editor.layout();
    });
  }
  const opener = $("open-folder");
  if (opener) opener.addEventListener("click", chooseFolder);
  const switcher = $("project-switch");
  if (switcher) switcher.addEventListener("change", () => openProject(switcher.value));
  const saver = $("save-routine");
  if (saver) saver.addEventListener("click", saveRoutine);
  const newer = $("new-bot");
  if (newer) newer.addEventListener("click", newBot);
  const welcomeOpen = $("welcome-open");
  if (welcomeOpen) welcomeOpen.addEventListener("click", chooseFolder);
  const saveButton = $("save-file");
  if (saveButton) saveButton.addEventListener("click", saveFile);

  window.OvanEditor = {
    setActive,
    saveFile,
    context,
    botId() {
      return state.bot || "";
    },
  };
  if (new URLSearchParams(location.search).get("app") === "desktop" && window.setView) {
    window.setView("editor");
  }
})();
