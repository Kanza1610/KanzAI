/* KanzAI — Multimodal AI Cloud Studio Frontend Controller */

const state = {
  config: null,
  activeView: "home",
  currentSessionId: null,
  attachedDoc: null,
  adminPin: sessionStorage.getItem("kanzai_admin_pin") || "",
  sttData: null,
  sttActiveTab: "notulen",
  sttBlob: null,
  sttMediaRecorder: null,
  chatMediaRecorder: null,
  visionMode: "ocr",
  visionFile: null,
  visionText: "",
  captionPlatform: "Instagram",
  captionFile: null,
  vsubFile: null,
  arenaLast: null,
  selectedImageStyle: "realistic",
  lastTranslate: "",
  historyFilter: "all",
};

const VIEW_TITLES = {
  home: "Beranda",
  chat: "Chatbot LLM",
  stt: "Audio to Text",
  tts: "Text to Audio",
  translate: "Translate",
  vision: "Image to Text",
  imagegen: "Text to Image",
  caption: "Auto Caption",
  arena: "Arena Model",
  providers: "Provider API",
  history: "Riwayat",
  monitor: "Monitor",
};

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

/* ---------------- Utilities ---------------- */
function toast(msg, type = "ok") {
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  const icon = type === "err" ? "⚠" : "✓";
  el.textContent = `${icon}  ${msg}`;
  $("#toast-container").appendChild(el);
  setTimeout(() => el.remove(), 3400);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderMarkdown(raw) {
  if (!raw) return "";
  let text = escapeHtml(raw);

  const codeBlocks = [];
  text = text.replace(/```([\w-]*)\n([\s\S]*?)```/g, (_, lang, code) => {
    const idx = codeBlocks.length;
    codeBlocks.push(
      `<pre><button type="button" class="code-copy-btn" data-code="${idx}">Salin</button><code>${code.trim()}</code></pre>`
    );
    return `@@CODEBLOCK_${idx}@@`;
  });

  text = text.replace(/`([^`\n]+)`/g, "<code>$1</code>");
  text = text.replace(/^####\s+(.+)$/gm, "<h4>$1</h4>");
  text = text.replace(/^###\s+(.+)$/gm, "<h3>$1</h3>");
  text = text.replace(/^##\s+(.+)$/gm, "<h2>$1</h2>");
  text = text.replace(/^#\s+(.+)$/gm, "<h1>$1</h1>");
  text = text.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  text = text.replace(/\*([^*]+)\*/g, "<em>$1</em>");

  text = text.replace(/(?:^|\n)((?:[-*]\s+.+(?:\n|$))+)/g, (_, block) => {
    const items = block
      .trim()
      .split("\n")
      .map((l) => `<li>${l.replace(/^[-*]\s+/, "")}</li>`)
      .join("");
    return `\n<ul>${items}</ul>\n`;
  });
  text = text.replace(/(?:^|\n)((?:\d+\.\s+.+(?:\n|$))+)/g, (_, block) => {
    const items = block
      .trim()
      .split("\n")
      .map((l) => `<li>${l.replace(/^\d+\.\s+/, "")}</li>`)
      .join("");
    return `\n<ol>${items}</ol>\n`;
  });

  text = text
    .split(/\n{2,}/)
    .map((p) => {
      const t = p.trim();
      if (!t) return "";
      if (/^<(h[1-4]|ul|ol|pre)|^@@CODEBLOCK_/.test(t)) return t;
      return `<p>${t.replace(/\n/g, "<br>")}</p>`;
    })
    .join("");

  codeBlocks.forEach((html, idx) => {
    text = text.replace(`@@CODEBLOCK_${idx}@@`, html);
  });

  return `<div class="md-content">${text}</div>`;
}

function bindCodeCopy(container) {
  container.querySelectorAll(".code-copy-btn").forEach((btn) => {
    btn.onclick = () => {
      const code = btn.nextElementSibling?.textContent || "";
      copyText(code, "Kode disalin!");
    };
  });
}

async function copyText(text, successMsg = "Berhasil disalin!") {
  try {
    await navigator.clipboard.writeText(text);
    toast(successMsg, "ok");
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
    toast(successMsg, "ok");
  }
}

function downloadFile(filename, content, mime = "text/plain;charset=utf-8") {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([content], { type: mime }));
  a.download = filename;
  a.click();
}

async function apiJson(url, options = {}) {
  const resp = await fetch(url, options);
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.detail || `HTTP Error ${resp.status}`);
  }
  return data;
}

function formatDurationSec(sec) {
  const s = Math.floor(sec || 0);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  if (h > 0) return `${h}j ${m}m ${r}d`;
  if (m > 0) return `${m}m ${r}d`;
  return `${r} dtk`;
}

function formatDate(iso) {
  try {
    return new Date(iso).toLocaleString("id-ID", {
      day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
    });
  } catch {
    return iso || "";
  }
}

async function quickSpeak(text, targetContainer, voice = "") {
  if (!text?.trim()) return;
  targetContainer.classList.remove("hidden");
  targetContainer.innerHTML = `<div class="muted-text"><span class="spinner"></span> Menyiapkan suara Neural TTS...</div>`;
  try {
    const data = await apiJson("/api/text-to-audio", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text: text.slice(0, 1500),
        voice: voice || $("#tts-voice")?.value || "id-ID-GadisNeural",
      }),
    });
    targetContainer.innerHTML = `
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
        <audio controls autoplay src="${data.audio_url}" style="flex:1;min-width:220px"></audio>
        <a href="${data.audio_url}" download="${data.filename}" class="btn btn-outline btn-sm">Unduh MP3</a>
      </div>`;
  } catch (err) {
    targetContainer.innerHTML = `<span class="muted-text" style="color:var(--err)">${escapeHtml(err.message)}</span>`;
  }
}

/* ---------------- Theme & Navigation ---------------- */
function initTheme() {
  const saved = localStorage.getItem("kanzai_theme") || "light";
  document.documentElement.setAttribute("data-theme", saved);
  const toggle = () => {
    const cur = document.documentElement.getAttribute("data-theme");
    const next = cur === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("kanzai_theme", next);
  };
  $("#theme-toggle").onclick = toggle;
  $("#theme-toggle-mobile").onclick = toggle;
}

function switchView(viewName) {
  state.activeView = viewName;
  $$(".nav-item").forEach((el) => el.classList.toggle("active", el.dataset.view === viewName));
  $$(".view").forEach((el) => el.classList.toggle("active", el.id === `view-${viewName}`));
  $("#topbar-breadcrumb").textContent = VIEW_TITLES[viewName] || "KanzAI";
  $("#sidebar").classList.remove("open");
  $("#sidebar-backdrop").classList.remove("open");
  $(".main-content").scrollTop = 0;

  if (viewName === "home") refreshHomeStats();
  if (viewName === "arena") renderArenaCheckboxes();
  if (viewName === "providers") loadProvidersPanel();
  if (viewName === "history") loadHistory();
  if (viewName === "monitor") loadTelemetry();
}

function initNav() {
  $$(".nav-item").forEach((btn) => {
    btn.onclick = () => switchView(btn.dataset.view);
  });
  $("#brand-home-trigger").onclick = () => switchView("home");
  $("#open-full-chat-btn").onclick = () => switchView("chat");
  $("#home-goto-providers").onclick = () => switchView("providers");
  $$(".module-row").forEach((row) => {
    row.onclick = () => switchView(row.dataset.goto);
  });
  $("#mobile-menu-btn").onclick = () => {
    $("#sidebar").classList.toggle("open");
    $("#sidebar-backdrop").classList.toggle("open");
  };
  $("#sidebar-backdrop").onclick = () => {
    $("#sidebar").classList.remove("open");
    $("#sidebar-backdrop").classList.remove("open");
  };
}

/* ---------------- Home Hub ---------------- */
async function refreshHomeStats() {
  try {
    const [t, sessData] = await Promise.all([
      apiJson("/api/telemetry"),
      apiJson("/api/chat/sessions"),
    ]);
    $("#home-stat-status").textContent = "Healthy";
    $("#home-stat-reqs").textContent = String(t.usage?.total_requests ?? 0);
    $("#home-stat-chats").textContent = String(t.usage?.chat_sessions ?? 0);
    $("#home-stat-model").textContent = t.health?.llm?.model || "—";

    const recentEl = $("#home-recent-chats");
    const recent = (sessData.sessions || []).slice(0, 3);
    if (recent.length) {
      recentEl.classList.remove("hidden");
      recentEl.innerHTML =
        `<span>Lanjutkan:</span>` +
        recent
          .map(
            (s) =>
              `<button type="button" class="recent-chat-link" data-sid="${s.id}" title="${escapeHtml(s.title)}">${escapeHtml(s.title)}</button>`
          )
          .join("");
      recentEl.querySelectorAll(".recent-chat-link").forEach((btn) => {
        btn.onclick = () => {
          switchView("chat");
          openChatSession(btn.dataset.sid);
        };
      });
    } else {
      recentEl.classList.add("hidden");
    }
  } catch {
    $("#home-stat-status").textContent = "Offline";
  }
}

function initHome() {
  const launchPrompt = (text) => {
    if (!text.trim()) return;
    switchView("chat");
    $("#chat-input").value = text.trim();
    $("#chat-form").dispatchEvent(new Event("submit"));
  };

  $("#hero-omni-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      $("#hero-omni-form").dispatchEvent(new Event("submit"));
    }
  });

  $("#hero-omni-form").onsubmit = (e) => {
    e.preventDefault();
    const val = $("#hero-omni-input").value;
    $("#hero-omni-input").value = "";
    launchPrompt(val);
  };
}

function populateProviderSelects(providers) {
  const llmProviders = (providers || []).filter((p) => p.capabilities.includes("llm"));
  const visProviders = (providers || []).filter((p) => p.capabilities.includes("vision"));
  const imgProviders = (providers || []).filter((p) => p.capabilities.includes("image"));

  const buildOpts = (list) =>
    `<option value="auto">Auto (Failover)</option>` +
    list
      .map(
        (p) =>
          `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}${p.configured ? "" : " (perlu key)"}</option>`
      )
      .join("");

  const llmHtml = buildOpts(llmProviders);
  const visHtml = buildOpts(visProviders);
  $("#chat-provider").innerHTML = llmHtml;
  $$(".llm-provider-select").forEach((el) => {
    el.innerHTML = llmHtml;
  });
  $$(".vision-provider-select").forEach((el) => {
    el.innerHTML = visHtml;
  });
  $("#img-provider").innerHTML = buildOpts(imgProviders);
}

async function refreshChatModelsForProvider(providerId) {
  try {
    const data = await apiJson(`/api/providers/${encodeURIComponent(providerId)}/models`);
    const list = data.models || [];
    if (list.length) {
      $("#chat-model").innerHTML = list
        .map((m) => `<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`)
        .join("");
    }
  } catch (err) {
    console.error(err);
  }
}

/* ---------------- Bootstrap Config ---------------- */
async function loadConfig() {
  try {
    const cfg = await apiJson("/api/config");
    state.config = cfg;

    const activeCount = (cfg.providers || []).filter(
      (p) => p.capabilities.includes("llm") && p.configured
    ).length;

    const pill = $("#api-status-pill");
    pill.classList.remove("ok", "err");
    pill.classList.add(cfg.api_key_ready ? "ok" : "err");
    $("#api-status-text").textContent = cfg.api_key_ready
      ? `${activeCount} provider aktif`
      : "API key belum diisi";
    $("#home-onboarding").classList.toggle("hidden", !!cfg.api_key_ready);

    populateProviderSelects(cfg.providers);
    renderArenaCheckboxes();

    $("#chat-persona").innerHTML = cfg.personas
      .map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.label)}</option>`)
      .join("");

    const models = cfg.available_models.includes(cfg.default_llm_model)
      ? cfg.available_models
      : [cfg.default_llm_model, ...cfg.available_models];
    $("#chat-model").innerHTML = models
      .map(
        (m) =>
          `<option value="${escapeHtml(m)}" ${m === cfg.default_llm_model ? "selected" : ""}>${escapeHtml(m)}</option>`
      )
      .join("");

    $("#tts-voice").innerHTML = cfg.voices
      .map((v) => `<option value="${escapeHtml(v.id)}">${escapeHtml(v.label)}</option>`)
      .join("");

    $("#tr-source").innerHTML = cfg.languages
      .map((l) => `<option value="${escapeHtml(l)}">${escapeHtml(l)}</option>`)
      .join("");
    $("#tr-target").innerHTML = cfg.languages
      .filter((l) => l !== "Auto-detect")
      .map(
        (l) => `<option value="${escapeHtml(l)}" ${l === "English" ? "selected" : ""}>${escapeHtml(l)}</option>`
      )
      .join("");

    $("#img-style-grid").innerHTML = cfg.image_styles
      .map(
        (s) =>
          `<button type="button" class="style-card ${s.id === state.selectedImageStyle ? "active" : ""}" data-style="${escapeHtml(s.id)}">${escapeHtml(s.label)}</button>`
      )
      .join("");
    $$(".style-card").forEach((btn) => {
      btn.onclick = () => {
        state.selectedImageStyle = btn.dataset.style;
        $$(".style-card").forEach((b) => b.classList.toggle("active", b === btn));
      };
    });

    $("#img-ratio").innerHTML = cfg.aspect_ratios
      .map((r) => `<option value="${r}">${r}</option>`)
      .join("");

    if (!cfg.has_sample_audio) {
      $("#stt-sample-btn").classList.add("hidden");
    }
  } catch (err) {
    $("#api-status-pill").classList.add("err");
    $("#api-status-text").textContent = "Server tidak terjangkau";
    toast(`Gagal memuat konfigurasi: ${err.message}`, "err");
  }
}

/* ==================== 1. CHATBOT LLM ==================== */
async function loadChatSessions() {
  try {
    const data = await apiJson("/api/chat/sessions");
    const list = $("#chat-sessions-list");
    if (!data.sessions.length) {
      list.innerHTML = `<div class="muted-text" style="padding:8px">Belum ada obrolan tersimpan.</div>`;
      return;
    }
    list.innerHTML = data.sessions
      .map(
        (s) => `
        <div class="session-item ${s.id === state.currentSessionId ? "active" : ""}" data-id="${s.id}">
          <span class="session-title" title="${escapeHtml(s.title)}">${escapeHtml(s.title)}</span>
          <button type="button" class="session-del" data-del="${s.id}" title="Hapus">×</button>
        </div>`
      )
      .join("");

    list.querySelectorAll(".session-item").forEach((el) => {
      el.onclick = (e) => {
        if (e.target.dataset.del) return;
        openChatSession(el.dataset.id);
      };
    });
    list.querySelectorAll(".session-del").forEach((btn) => {
      btn.onclick = async (e) => {
        e.stopPropagation();
        const id = btn.dataset.del;
        await apiJson(`/api/chat/sessions/${id}`, { method: "DELETE" });
        if (state.currentSessionId === id) startFreshChat();
        loadChatSessions();
        toast("Obrolan dihapus");
      };
    });
  } catch (err) {
    console.error(err);
  }
}

function startFreshChat() {
  state.currentSessionId = null;
  $("#chat-messages").innerHTML = "";
  $("#chat-messages").appendChild(createChatEmptyEl());
  loadChatSessions();
}

function createChatEmptyEl() {
  const wrap = document.createElement("div");
  wrap.className = "chat-empty";
  wrap.id = "chat-empty";
  wrap.innerHTML = `
    <h2>Mulai percakapan baru</h2>
    <p>Riwayat obrolan disimpan otomatis di volume SQLite lokal. Anda bisa mengetik langsung atau memakai mikrofon.</p>
    <div class="prompt-starters">
      <button class="starter-chip" data-prompt="Jelaskan arsitektur Docker Compose untuk aplikasi AI dan perbedaan mode API cloud dibanding model lokal.">Arsitektur Docker AI</button>
      <button class="starter-chip" data-prompt="Bandingkan Groq API, Google Gemini API, dan Ollama lokal dari sisi kecepatan dan resource.">Groq vs Gemini vs Ollama</button>
      <button class="starter-chip" data-prompt="Buatkan contoh endpoint FastAPI untuk menerima upload file dan mengembalikan metadata JSON.">Contoh FastAPI Upload</button>
    </div>`;
  wrap.querySelectorAll(".starter-chip").forEach((btn) => {
    btn.onclick = () => {
      $("#chat-input").value = btn.dataset.prompt;
      $("#chat-form").dispatchEvent(new Event("submit"));
    };
  });
  return wrap;
}

async function openChatSession(sessionId) {
  try {
    const sess = await apiJson(`/api/chat/sessions/${sessionId}`);
    state.currentSessionId = sess.id;
    if (sess.persona) $("#chat-persona").value = sess.persona;
    const container = $("#chat-messages");
    container.innerHTML = "";
    if (!sess.messages.length) {
      container.appendChild(createChatEmptyEl());
    } else {
      sess.messages.forEach((m) => appendChatBubble(m.role, m.content, m.latency_ms, sess.model));
    }
    loadChatSessions();
  } catch (err) {
    toast(err.message, "err");
  }
}

function appendChatBubble(role, content, latencyMs = 0, metaTag = "") {
  $("#chat-empty")?.remove();
  const container = $("#chat-messages");
  const row = document.createElement("div");
  row.className = `msg-row ${role}`;

  const avatar = document.createElement("div");
  avatar.className = "msg-avatar";
  avatar.textContent = role === "user" ? "U" : "K";

  const bubble = document.createElement("div");
  bubble.className = "msg-bubble";
  if (role === "user") {
    bubble.textContent = content;
  } else {
    bubble.innerHTML = renderMarkdown(content);
    bindCodeCopy(bubble);
    const acts = document.createElement("div");
    acts.className = "msg-actions";
    const metaParts = [metaTag, latencyMs ? `${(latencyMs / 1000).toFixed(2)} dtk` : ""].filter(Boolean);
    acts.innerHTML = `
      <button type="button" class="msg-act-btn act-copy">Salin</button>
      <button type="button" class="msg-act-btn act-tts">Bacakan</button>
      <button type="button" class="msg-act-btn act-tr">Terjemahkan</button>
      <span style="margin-left:auto">${escapeHtml(metaParts.join(" · "))}</span>`;
    const ttsSlot = document.createElement("div");
    ttsSlot.className = "inline-audio hidden";
    ttsSlot.style.marginTop = "8px";

    acts.querySelector(".act-copy").onclick = () => copyText(content, "Balasan disalin!");
    acts.querySelector(".act-tts").onclick = () => quickSpeak(content, ttsSlot);
    acts.querySelector(".act-tr").onclick = () => {
      $("#tr-input").value = content;
      $("#tr-char-count").textContent = `${content.length} karakter`;
      switchView("translate");
    };
    bubble.appendChild(acts);
    bubble.appendChild(ttsSlot);
  }

  row.appendChild(avatar);
  row.appendChild(bubble);
  container.appendChild(row);
  container.scrollTop = container.scrollHeight;
  return row;
}

function initChat() {
  $$(".starter-chip").forEach((btn) => {
    btn.onclick = () => {
      $("#chat-input").value = btn.dataset.prompt;
      $("#chat-form").dispatchEvent(new Event("submit"));
    };
  });

  $("#chat-provider").onchange = (e) => {
    refreshChatModelsForProvider(e.target.value);
  };
  $("#chat-temp").oninput = (e) => {
    $("#chat-temp-val").textContent = e.target.value;
  };
  $("#new-chat-btn").onclick = startFreshChat;

  $("#export-chat-btn").onclick = async () => {
    if (!state.currentSessionId) return toast("Belum ada obrolan aktif untuk diekspor.", "err");
    const sess = await apiJson(`/api/chat/sessions/${state.currentSessionId}`);
    const md = [
      `# ${sess.title}`,
      `Diekspor dari KanzAI (${new Date().toLocaleString("id-ID")})\n`,
      ...sess.messages.map((m) => `### ${m.role === "user" ? "Pengguna" : "KanzAI"}\n${m.content}\n`),
    ].join("\n");
    downloadFile(`kanzai-chat-${sess.id}.md`, md, "text/markdown;charset=utf-8");
  };

  $("#chat-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      $("#chat-form").dispatchEvent(new Event("submit"));
    }
  });

  $("#chat-mic-btn").onclick = async () => {
    const btn = $("#chat-mic-btn");
    if (state.chatMediaRecorder && state.chatMediaRecorder.state === "recording") {
      state.chatMediaRecorder.stop();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const chunks = [];
      const rec = new MediaRecorder(stream);
      state.chatMediaRecorder = rec;
      rec.ondataavailable = (e) => chunks.push(e.data);
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        btn.classList.remove("recording");
        const blob = new Blob(chunks, { type: "audio/webm" });
        const fd = new FormData();
        fd.append("file", blob, "voice-chat.webm");
        fd.append("bahasa", "id");
        fd.append("ringkas", "false");
        toast("Mengonversi suara ke teks...");
        try {
          const res = await apiJson("/api/audio-to-text", { method: "POST", body: fd });
          $("#chat-input").value = res.teks_polos;
          $("#chat-input").focus();
          toast("Suara berhasil ditranskripsi!");
        } catch (err) {
          toast(err.message, "err");
        }
      };
      rec.start();
      btn.classList.add("recording");
      toast("Merekam suara... klik tombol mic lagi untuk berhenti.");
    } catch {
      toast("Izin mikrofon ditolak atau tidak tersedia.", "err");
    }
  };

  // Lampiran Dokumen (PDF / TXT / MD) di Chatbot LLM
  $("#chat-attach-btn").onclick = () => $("#chat-doc-file").click();
  $("#chat-doc-file").onchange = async () => {
    const file = $("#chat-doc-file").files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    toast(`Membaca ${file.name}...`);
    try {
      const res = await apiJson("/api/chat/extract-doc", { method: "POST", body: fd });
      state.attachedDoc = res;
      $("#chat-doc-label").textContent = `Dokumen: ${res.filename} (${res.page_count} hal · ${res.char_count} kar)`;
      $("#chat-doc-chip").classList.remove("hidden");
      toast("Dokumen siap ditanyakan di chat!");
    } catch (err) {
      toast(err.message, "err");
    } finally {
      $("#chat-doc-file").value = "";
    }
  };
  $("#chat-doc-clear").onclick = () => {
    state.attachedDoc = null;
    $("#chat-doc-chip").classList.add("hidden");
  };

  $("#chat-form").onsubmit = async (e) => {
    e.preventDefault();
    const input = $("#chat-input");
    const msg = input.value.trim();
    if (!msg) return;

    const sendBtn = $("#chat-send-btn");
    input.value = "";
    const doc = state.attachedDoc;
    const userDisplay = doc ? `[Lampiran: ${doc.filename}]\n${msg}` : msg;
    appendChatBubble("user", userDisplay);

    // Siapkan gelembung AI untuk streaming kata-per-kata (SSE)
    $("#chat-empty")?.remove();
    const container = $("#chat-messages");
    const row = document.createElement("div");
    row.className = "msg-row assistant";
    const avatar = document.createElement("div");
    avatar.className = "msg-avatar";
    avatar.textContent = "K";
    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";
    const contentSlot = document.createElement("div");
    contentSlot.innerHTML = `<div class="typing-dots"><span></span><span></span><span></span></div>`;
    bubble.appendChild(contentSlot);
    row.appendChild(avatar);
    row.appendChild(bubble);
    container.appendChild(row);
    container.scrollTop = container.scrollHeight;

    sendBtn.disabled = true;
    let accText = "";
    let usedMeta = "";
    let finalLatency = 0;

    try {
      const resp = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: state.currentSessionId,
          message: msg,
          persona: $("#chat-persona").value,
          provider: $("#chat-provider").value,
          model: $("#chat-model").value,
          temperature: parseFloat($("#chat-temp").value),
          doc_name: doc?.filename || "",
          doc_context: doc?.text || "",
        }),
      });
      if (!resp.ok) {
        const errBody = await resp.json().catch(() => ({}));
        throw new Error(errBody.detail || `HTTP Error ${resp.status}`);
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const lines = buf.split("\n");
        buf = lines.pop() || "";
        for (const rawLine of lines) {
          const line = rawLine.trim();
          if (!line.startsWith("data:")) continue;
          let ev = null;
          try {
            ev = JSON.parse(line.slice(5).trim());
          } catch {
            continue;
          }
          if (ev.type === "session" && ev.session_id) {
            state.currentSessionId = ev.session_id;
          } else if (ev.type === "meta") {
            usedMeta = `${ev.provider}/${ev.model}`;
          } else if (ev.type === "delta" && ev.content) {
            accText += ev.content;
            contentSlot.innerHTML = renderMarkdown(accText);
            container.scrollTop = container.scrollHeight;
          } else if (ev.type === "done") {
            state.currentSessionId = ev.session_id || state.currentSessionId;
            usedMeta = `${ev.provider}/${ev.model}`;
            finalLatency = ev.latency_ms || 0;
          } else if (ev.type === "error") {
            throw new Error(ev.detail || "Streaming gagal.");
          }
        }
      }

      // Finalize bubble dengan tombol aksi
      contentSlot.innerHTML = renderMarkdown(accText || "(Tidak ada balasan)");
      bindCodeCopy(bubble);
      const acts = document.createElement("div");
      acts.className = "msg-actions";
      const metaParts = [usedMeta, finalLatency ? `${(finalLatency / 1000).toFixed(2)} dtk` : ""].filter(Boolean);
      acts.innerHTML = `
        <button type="button" class="msg-act-btn act-copy">Salin</button>
        <button type="button" class="msg-act-btn act-tts">Bacakan</button>
        <button type="button" class="msg-act-btn act-tr">Terjemahkan</button>
        <span style="margin-left:auto">${escapeHtml(metaParts.join(" · "))}</span>`;
      const ttsSlot = document.createElement("div");
      ttsSlot.className = "inline-audio hidden";
      ttsSlot.style.marginTop = "8px";
      acts.querySelector(".act-copy").onclick = () => copyText(accText, "Balasan disalin!");
      acts.querySelector(".act-tts").onclick = () => quickSpeak(accText, ttsSlot);
      acts.querySelector(".act-tr").onclick = () => {
        $("#tr-input").value = accText;
        $("#tr-char-count").textContent = `${accText.length} karakter`;
        switchView("translate");
      };
      bubble.appendChild(acts);
      bubble.appendChild(ttsSlot);

      // Bersihkan lampiran setelah berhasil dikirim
      if (doc) {
        state.attachedDoc = null;
        $("#chat-doc-chip").classList.add("hidden");
      }
      loadChatSessions();
    } catch (err) {
      row.remove();
      toast(err.message, "err");
    } finally {
      sendBtn.disabled = false;
      input.focus();
    }
  };
}

/* ==================== 2. AUDIO TO TEXT (+ NOTULEN) ==================== */
function renderSttTab() {
  const d = state.sttData;
  if (!d) return;
  const out = $("#stt-output");
  out.classList.remove("empty-state-box");
  if (state.sttActiveTab === "notulen") {
    out.innerHTML = d.notulen
      ? renderMarkdown(d.notulen)
      : `<div class="muted-text">Ringkasan notulen dinonaktifkan. Lihat tab Transkrip.</div>`;
  } else if (state.sttActiveTab === "transkrip") {
    out.innerHTML = `<pre style="white-space:pre-wrap;font-family:var(--font-mono);font-size:12.5px;margin:0">${escapeHtml(d.transkrip)}</pre>`;
  } else {
    out.innerHTML = `<pre style="white-space:pre-wrap;font-family:var(--font-mono);font-size:12px;margin:0">${escapeHtml(d.srt)}</pre>`;
  }
}

function showSttResult(d) {
  state.sttData = d;
  state.sttActiveTab = d.notulen ? "notulen" : "transkrip";
  $$("#stt-result-tabs .pill").forEach((p) =>
    p.classList.toggle("active", p.dataset.tab === state.sttActiveTab)
  );
  const meta = $("#stt-meta");
  meta.classList.remove("hidden");
  meta.innerHTML = `
    <span class="meta-tag">Durasi: ${escapeHtml(d.durasi_audio)}</span>
    <span class="meta-tag">Bahasa: ${escapeHtml(d.bahasa_terdeteksi)}</span>
    <span class="meta-tag">STT: ${d.waktu_transkrip_detik} dtk</span>
    ${d.notulen ? `<span class="meta-tag">LLM: ${d.waktu_ringkasan_detik} dtk</span>` : ""}
    <span class="meta-tag">${escapeHtml(d.stt_model)}</span>`;
  $("#stt-actions").classList.remove("hidden");
  renderSttTab();
}

function setupDropzone(zoneId, inputId, onFile) {
  const zone = $(zoneId);
  const input = $(inputId);
  zone.onclick = () => input.click();
  input.onchange = () => {
    if (input.files?.[0]) onFile(input.files[0]);
  };
  zone.ondragover = (e) => {
    e.preventDefault();
    zone.classList.add("dragover");
  };
  zone.ondragleave = () => zone.classList.remove("dragover");
  zone.ondrop = (e) => {
    e.preventDefault();
    zone.classList.remove("dragover");
    if (e.dataTransfer.files?.[0]) onFile(e.dataTransfer.files[0]);
  };
}

function initStt() {
  setupDropzone("#stt-dropzone", "#stt-file", (file) => {
    state.sttBlob = file;
    $("#stt-file-label").innerHTML = `<b>${escapeHtml(file.name)}</b> (${(file.size / (1024 * 1024)).toFixed(2)} MB)`;
  });

  let timerInt = null;
  $("#stt-record-btn").onclick = async () => {
    const btn = $("#stt-record-btn");
    if (state.sttMediaRecorder && state.sttMediaRecorder.state === "recording") {
      state.sttMediaRecorder.stop();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const chunks = [];
      const rec = new MediaRecorder(stream);
      state.sttMediaRecorder = rec;
      const startTs = Date.now();
      $("#stt-wave").classList.remove("hidden");
      timerInt = setInterval(() => {
        const sec = Math.floor((Date.now() - startTs) / 1000);
        $("#stt-record-status").textContent = `Merekam... ${formatDurationSec(sec)}`;
      }, 400);

      rec.ondataavailable = (e) => chunks.push(e.data);
      rec.onstop = () => {
        clearInterval(timerInt);
        stream.getTracks().forEach((t) => t.stop());
        $("#stt-wave").classList.add("hidden");
        btn.classList.remove("recording");
        btn.innerHTML = `<span class="rec-dot"></span> Rekam Langsung dari Mikrofon`;
        const blob = new Blob(chunks, { type: "audio/webm" });
        state.sttBlob = new File([blob], "rekaman-mikrofon.webm", { type: "audio/webm" });
        $("#stt-file-label").innerHTML = `<b>rekaman-mikrofon.webm</b> (${(blob.size / 1024).toFixed(1)} KB)`;
        $("#stt-record-status").textContent = "Rekaman siap diproses!";
        toast("Rekaman mikrofon selesai. Klik Proses Transkripsi.");
      };
      rec.start();
      btn.classList.add("recording");
      btn.innerHTML = `<span class="rec-dot"></span> Hentikan Rekaman`;
    } catch {
      toast("Tidak dapat mengakses mikrofon browser.", "err");
    }
  };

  $$("#stt-result-tabs .pill").forEach((pill) => {
    pill.onclick = () => {
      state.sttActiveTab = pill.dataset.tab;
      $$("#stt-result-tabs .pill").forEach((p) => p.classList.toggle("active", p === pill));
      renderSttTab();
    };
  });

  $("#stt-form").onsubmit = async (e) => {
    e.preventDefault();
    const file = state.sttBlob || $("#stt-file").files?.[0];
    if (!file) return toast("Pilih file audio atau rekam suara terlebih dahulu.", "err");
    const fd = new FormData();
    fd.append("file", file);
    fd.append("judul", $("#stt-title").value.trim());
    fd.append("bahasa", $("#stt-lang").value);
    fd.append("ringkas", $("#stt-minutes").checked ? "true" : "false");
    fd.append("provider", $("#stt-provider").value);

    const btn = $("#stt-submit");
    btn.disabled = true;
    $("#stt-output").classList.remove("empty-state-box");
    $("#stt-output").innerHTML = `<div class="loading-box"><div class="spinner"></div><div>Memproses audio dengan Groq Whisper & LLM...</div></div>`;
    try {
      const data = await apiJson("/api/audio-to-text", { method: "POST", body: fd });
      showSttResult(data);
      toast("Transkripsi berhasil!");
    } catch (err) {
      $("#stt-output").innerHTML = `<div class="muted-text" style="color:var(--err)">${escapeHtml(err.message)}</div>`;
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  };

  $("#stt-sample-btn").onclick = async () => {
    const btn = $("#stt-sample-btn");
    btn.disabled = true;
    $("#stt-output").classList.remove("empty-state-box");
    $("#stt-output").innerHTML = `<div class="loading-box"><div class="spinner"></div><div>Memproses audio contoh rapat-contoh.mp3...</div></div>`;
    try {
      const fd = new FormData();
      fd.append("ringkas", $("#stt-minutes").checked ? "true" : "false");
      fd.append("provider", $("#stt-provider").value);
      const data = await apiJson("/api/audio-to-text/sample", { method: "POST", body: fd });
      showSttResult(data);
      toast("Uji audio contoh selesai!");
    } catch (err) {
      $("#stt-output").innerHTML = `<div class="muted-text" style="color:var(--err)">${escapeHtml(err.message)}</div>`;
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  };

  $("#stt-copy-btn").onclick = () => {
    if (!state.sttData) return;
    const map = { notulen: state.sttData.notulen, transkrip: state.sttData.transkrip, srt: state.sttData.srt };
    copyText(map[state.sttActiveTab] || state.sttData.transkrip);
  };
  $("#stt-dl-notulen").onclick = () =>
    state.sttData?.notulen && downloadFile("kanzai-notulen.txt", state.sttData.notulen);
  $("#stt-dl-transkrip").onclick = () =>
    state.sttData?.transkrip && downloadFile("kanzai-transkrip.txt", state.sttData.transkrip);
  $("#stt-dl-srt").onclick = () =>
    state.sttData?.srt && downloadFile("kanzai-subtitle.srt", state.sttData.srt);
  $("#stt-send-translate").onclick = () => {
    if (!state.sttData) return;
    $("#tr-input").value = state.sttData.teks_polos;
    $("#tr-char-count").textContent = `${state.sttData.teks_polos.length} karakter`;
    switchView("translate");
  };
}

/* ==================== 3. TEXT TO AUDIO (TTS) ==================== */
function initTts() {
  $("#tts-text").oninput = (e) => {
    $("#tts-char-count").textContent = `${e.target.value.length} / 4000 karakter`;
  };
  $("#tts-rate").oninput = (e) => {
    const v = parseInt(e.target.value, 10);
    $("#tts-rate-val").textContent = `${v >= 0 ? "+" : ""}${v}%`;
  };
  $("#tts-pitch").oninput = (e) => {
    const v = parseInt(e.target.value, 10);
    $("#tts-pitch-val").textContent = `${v >= 0 ? "+" : ""}${v}Hz`;
  };

  $$(".tts-preset").forEach((btn) => {
    btn.onclick = () => {
      $("#tts-text").value = btn.dataset.text;
      $("#tts-voice").value = btn.dataset.voice;
      $("#tts-char-count").textContent = `${btn.dataset.text.length} / 4000 karakter`;
    };
  });

  $("#tts-form").onsubmit = async (e) => {
    e.preventDefault();
    const text = $("#tts-text").value.trim();
    if (!text) return toast("Masukkan teks terlebih dahulu.", "err");
    const btn = $("#tts-submit");
    btn.disabled = true;
    const box = $("#tts-result");
    box.classList.remove("empty-state-box");
    box.innerHTML = `<div class="loading-box"><div class="spinner"></div><div>Menghasilkan suara neural MP3...</div></div>`;
    try {
      const data = await apiJson("/api/text-to-audio", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text,
          voice: $("#tts-voice").value,
          rate: parseInt($("#tts-rate").value, 10),
          pitch: parseInt($("#tts-pitch").value, 10),
          engine: $("#tts-engine").value,
        }),
      });
      box.innerHTML = `
        <div class="tts-player-card">
          <div class="meta-bar">
            <span class="meta-tag">${escapeHtml(data.engine)}</span>
            <span class="meta-tag">${escapeHtml(data.voice)}</span>
            <span class="meta-tag">${data.size_kb} KB</span>
            <span class="meta-tag">${(data.latency_ms / 1000).toFixed(2)} dtk</span>
          </div>
          <audio controls autoplay src="${data.audio_url}"></audio>
          <div class="action-bar">
            <a href="${data.audio_url}" download="${data.filename}" class="btn btn-primary btn-sm">Unduh MP3</a>
          </div>
        </div>`;
      toast("Audio MP3 berhasil dibuat!");
    } catch (err) {
      box.innerHTML = `<div class="muted-text" style="color:var(--err)">${escapeHtml(err.message)}</div>`;
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  };
}

/* ==================== 4. TRANSLATE MULTI LANGUAGE ==================== */
function initTranslate() {
  $("#tr-input").oninput = (e) => {
    $("#tr-char-count").textContent = `${e.target.value.length} karakter`;
  };

  $("#tr-swap").onclick = () => {
    const src = $("#tr-source").value;
    const dst = $("#tr-target").value;
    if (src === "Auto-detect") return toast("Pilih bahasa sumber spesifik untuk ditukar.", "err");
    $("#tr-source").value = dst;
    $("#tr-target").value = src;
    if (state.lastTranslate) {
      $("#tr-input").value = state.lastTranslate;
      $("#tr-char-count").textContent = `${state.lastTranslate.length} karakter`;
    }
  };

  $("#tr-submit").onclick = async () => {
    const text = $("#tr-input").value.trim();
    if (!text) return toast("Masukkan teks yang akan diterjemahkan.", "err");
    const btn = $("#tr-submit");
    btn.disabled = true;
    $("#tr-output").innerHTML = `<span class="spinner"></span> Menerjemahkan...`;
    $("#tr-extra").classList.add("hidden");
    $("#tr-audio-wrap").classList.add("hidden");
    try {
      const data = await apiJson("/api/translate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text,
          source_lang: $("#tr-source").value,
          target_lang: $("#tr-target").value,
          tone: $("#tr-tone").value,
          provider: $("#tr-provider").value,
        }),
      });
      state.lastTranslate = data.translated_text;
      $("#tr-output").classList.remove("muted-text");
      $("#tr-output").textContent = data.translated_text;
      $("#tr-meta").textContent = `${data.provider} · ${data.detected_language} · ${(data.latency_ms / 1000).toFixed(2)} dtk`;
      $("#tr-copy").disabled = false;
      $("#tr-speak").disabled = false;

      if (data.pronunciation || data.notes) {
        const extra = $("#tr-extra");
        extra.classList.remove("hidden");
        extra.innerHTML = `
          ${data.pronunciation ? `<div><b>Cara Baca:</b> ${escapeHtml(data.pronunciation)}</div>` : ""}
          ${data.notes ? `<div><b>Catatan:</b> ${escapeHtml(data.notes)}</div>` : ""}`;
      }
      toast("Terjemahan selesai!");
    } catch (err) {
      $("#tr-output").textContent = err.message;
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  };

  $("#tr-copy").onclick = () => state.lastTranslate && copyText(state.lastTranslate);
  $("#tr-speak").onclick = () => {
    if (!state.lastTranslate) return;
    const target = $("#tr-target").value.toLowerCase();
    let voice = "en-US-AriaNeural";
    if (target.includes("indonesia") || target.includes("jawa") || target.includes("sunda")) voice = "id-ID-GadisNeural";
    else if (target.includes("japanese")) voice = "ja-JP-NanamiNeural";
    else if (target.includes("korean")) voice = "ko-KR-SunHiNeural";
    else if (target.includes("mandarin")) voice = "zh-CN-XiaoxiaoNeural";
    else if (target.includes("arabic")) voice = "ar-SA-ZariyahNeural";
    else if (target.includes("french")) voice = "fr-FR-DeniseNeural";
    else if (target.includes("german")) voice = "de-DE-KatjaNeural";
    else if (target.includes("spanish")) voice = "es-ES-ElviraNeural";
    quickSpeak(state.lastTranslate, $("#tr-audio-wrap"), voice);
  };
}

/* ==================== 5. IMAGE TO TEXT (VISION & OCR) ==================== */
function initVision() {
  setupDropzone("#vis-dropzone", "#vis-file", (file) => {
    state.visionFile = file;
    $("#vis-preview").src = URL.createObjectURL(file);
    $("#vis-preview").classList.remove("hidden");
    $("#vis-placeholder").classList.add("hidden");
  });

  $$("#vis-modes .seg-btn").forEach((btn) => {
    btn.onclick = () => {
      state.visionMode = btn.dataset.mode;
      $$("#vis-modes .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
      $("#vis-question-wrap").classList.toggle("hidden", state.visionMode !== "qa");
    };
  });

  $("#vis-form").onsubmit = async (e) => {
    e.preventDefault();
    if (!state.visionFile) return toast("Unggah gambar terlebih dahulu.", "err");
    const fd = new FormData();
    fd.append("file", state.visionFile);
    fd.append("mode", state.visionMode);
    fd.append("question", $("#vis-question").value.trim());
    fd.append("language", $("#vis-lang").value);
    fd.append("provider", $("#vis-provider").value);

    const btn = $("#vis-submit");
    btn.disabled = true;
    const out = $("#vis-output");
    out.classList.remove("empty-state-box");
    out.innerHTML = `<div class="loading-box"><div class="spinner"></div><div>Menganalisis gambar dengan Groq Vision AI...</div></div>`;
    $("#vis-audio-wrap").classList.add("hidden");
    try {
      const data = await apiJson("/api/image-to-text", { method: "POST", body: fd });
      state.visionText = data.result;
      out.innerHTML = renderMarkdown(data.result);
      bindCodeCopy(out);
      $("#vis-meta").textContent = `${data.provider}/${data.model} · ${data.width}×${data.height}px · ${(data.latency_ms / 1000).toFixed(2)} dtk`;
      $("#vis-actions").classList.remove("hidden");
      toast("Analisis gambar selesai!");
    } catch (err) {
      out.innerHTML = `<div class="muted-text" style="color:var(--err)">${escapeHtml(err.message)}</div>`;
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  };

  $("#vis-copy").onclick = () => state.visionText && copyText(state.visionText);
  $("#vis-download").onclick = () => state.visionText && downloadFile("kanzai-vision.txt", state.visionText);
  $("#vis-speak").onclick = () => quickSpeak(state.visionText, $("#vis-audio-wrap"));
}

/* ==================== 6. TEXT TO IMAGE ==================== */
function initImageGen() {
  $$(".img-preset").forEach((btn) => {
    btn.onclick = () => {
      $("#img-prompt").value = btn.dataset.prompt;
      state.selectedImageStyle = btn.dataset.style;
      $$(".style-card").forEach((c) => c.classList.toggle("active", c.dataset.style === btn.dataset.style));
    };
  });

  $("#img-form").onsubmit = async (e) => {
    e.preventDefault();
    const prompt = $("#img-prompt").value.trim();
    if (!prompt) return toast("Tuliskan prompt gambar terlebih dahulu.", "err");
    const btn = $("#img-submit");
    btn.disabled = true;
    const box = $("#img-result");
    box.classList.remove("empty-state-box");
    box.innerHTML = `<div class="loading-box"><div class="spinner"></div><div>Menyusun prompt & merender gambar...</div></div>`;

    const seedRaw = $("#img-seed").value.trim();
    try {
      const data = await apiJson("/api/text-to-image", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt,
          negative_prompt: $("#img-negative").value.trim(),
          style: state.selectedImageStyle,
          aspect_ratio: $("#img-ratio").value,
          seed: seedRaw ? parseInt(seedRaw, 10) : null,
          enhance_prompt: $("#img-enhance").checked,
          provider: $("#img-provider").value,
          prompt_provider: $("#img-prompt-provider").value,
        }),
      });
      $("#img-meta").textContent = `${data.width}×${data.height}px · Seed ${data.seed} · ${(data.latency_ms / 1000).toFixed(1)} dtk`;
      box.innerHTML = `
        <div class="gen-img-frame"><img src="${data.image_url}" alt="${escapeHtml(data.original_prompt)}" /></div>
        <div class="prompt-box">
          <b>Enhanced Prompt:</b> ${escapeHtml(data.enhanced_prompt)}<br>
          <span class="muted-text">Provider: ${escapeHtml(data.provider)} · Ukuran: ${data.size_kb} KB</span>
        </div>
        <div class="action-bar" style="width:100%">
          <a href="${data.image_url}" download="${data.filename}" class="btn btn-primary btn-sm">Unduh</a>
          <a href="${data.image_url}" target="_blank" class="btn btn-outline btn-sm">Buka Penuh</a>
          <button type="button" class="btn btn-outline btn-sm" id="img-send-caption">Buat Caption</button>
          <button type="button" class="btn btn-ghost btn-sm" id="img-copy-prompt">Salin Prompt</button>
        </div>`;
      $("#img-copy-prompt").onclick = () => copyText(data.enhanced_prompt);
      $("#img-send-caption").onclick = async () => {
        try {
          const blob = await (await fetch(data.image_url)).blob();
          const file = new File([blob], data.filename, { type: blob.type || "image/jpeg" });
          state.captionFile = file;
          $("#cap-preview").src = data.image_url;
          $("#cap-preview").classList.remove("hidden");
          $("#cap-placeholder").classList.add("hidden");
          $("#cap-context").value = data.original_prompt;
          switchView("caption");
          // Pindah ke tab Caption Sosmed
          $$("#cap-mode-tabs .pill").forEach((p) => p.classList.toggle("active", p.dataset.subview === "social"));
          $("#cap-subview-video").classList.add("hidden");
          $("#cap-subview-social").classList.remove("hidden");
          toast("Gambar dikirim ke Auto Caption!");
        } catch {
          toast("Gagal memuat gambar ke Auto Caption.", "err");
        }
      };
      toast("Gambar AI berhasil dibuat!");
    } catch (err) {
      box.innerHTML = `<div class="muted-text" style="color:var(--err);padding:16px">${escapeHtml(err.message)}</div>`;
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  };
}

/* ==================== 7. AUTO CAPTION (VIDEO SUBTITLE + SOSMED) ==================== */
function initAutoCaption() {
  // Switcher Video Subtitle <-> Caption Sosmed
  $$("#cap-mode-tabs .pill").forEach((btn) => {
    btn.onclick = () => {
      const target = btn.dataset.subview;
      $$("#cap-mode-tabs .pill").forEach((b) => b.classList.toggle("active", b === btn));
      $("#cap-subview-video").classList.toggle("hidden", target !== "video");
      $("#cap-subview-social").classList.toggle("hidden", target !== "social");
    };
  });

  // 7A. Video Auto Subtitle
  setupDropzone("#vsub-dropzone", "#vsub-file", (file) => {
    state.vsubFile = file;
    $("#vsub-file-label").innerHTML = `<b>${escapeHtml(file.name)}</b> (${(file.size / (1024 * 1024)).toFixed(2)} MB)`;
  });

  $("#vsub-form").onsubmit = async (e) => {
    e.preventDefault();
    if (!state.vsubFile) return toast("Pilih file video terlebih dahulu.", "err");
    const fd = new FormData();
    fd.append("file", state.vsubFile);
    fd.append("bahasa", $("#vsub-lang").value);
    fd.append("translate_to", $("#vsub-translate").value);
    fd.append("burn_in", $("#vsub-burn").checked ? "true" : "false");
    fd.append("provider", $("#vsub-provider").value);

    const btn = $("#vsub-submit");
    btn.disabled = true;
    const out = $("#vsub-output");
    out.classList.remove("empty-state-box");
    out.innerHTML = `<div class="loading-box"><div class="spinner"></div><div>Mengekstrak audio & menyusun subtitle video${$("#vsub-burn").checked ? " + burn-in MP4" : ""}...</div></div>`;
    try {
      const d = await apiJson("/api/video-subtitle", { method: "POST", body: fd });
      $("#vsub-meta").textContent = `${d.durasi_audio} · ${d.bahasa_terdeteksi}${d.translated_to ? ` → ${d.translated_to}` : ""} · ${(d.latency_ms / 1000).toFixed(1)} dtk`;
      const playUrl = d.burned_url || d.video_url;
      const trackHtml = d.burned_url
        ? ""
        : `<track kind="subtitles" label="Subtitle" src="${d.vtt_url}" default />`;
      out.innerHTML = `
        <video class="vsub-player" controls crossorigin="anonymous" src="${playUrl}">${trackHtml}</video>
        <div class="action-bar">
          <a href="${d.srt_url}" download="kanzai-subtitle.srt" class="btn btn-primary btn-sm">Unduh .SRT</a>
          <a href="${d.vtt_url}" download="kanzai-subtitle.vtt" class="btn btn-outline btn-sm">Unduh .VTT</a>
          ${d.burned_url ? `<a href="${d.burned_url}" download="kanzai-subtitled.mp4" class="btn btn-primary btn-sm">Unduh Video (.MP4)</a>` : ""}
          <button type="button" class="btn btn-ghost btn-sm" id="vsub-copy-srt">Salin SRT</button>
        </div>
        <div class="srt-preview">${escapeHtml(d.srt)}</div>`;
      $("#vsub-copy-srt").onclick = () => copyText(d.srt, "Subtitle SRT disalin!");
      toast("Auto subtitle video selesai!");
    } catch (err) {
      out.innerHTML = `<div class="muted-text" style="color:var(--err)">${escapeHtml(err.message)}</div>`;
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  };

  // 7B. Caption Sosmed
  setupDropzone("#cap-dropzone", "#cap-file", (file) => {
    state.captionFile = file;
    $("#cap-preview").src = URL.createObjectURL(file);
    $("#cap-preview").classList.remove("hidden");
    $("#cap-placeholder").classList.add("hidden");
  });

  $$("#cap-platforms .seg-btn").forEach((btn) => {
    btn.onclick = () => {
      state.captionPlatform = btn.dataset.val;
      $$("#cap-platforms .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
    };
  });

  $("#cap-form").onsubmit = async (e) => {
    e.preventDefault();
    const ctx = $("#cap-context").value.trim();
    if (!state.captionFile && !ctx) {
      return toast("Unggah foto atau isi konteks tambahan terlebih dahulu.", "err");
    }
    const fd = new FormData();
    if (state.captionFile) fd.append("file", state.captionFile);
    fd.append("context_text", ctx);
    fd.append("platform_name", state.captionPlatform);
    fd.append("tone", $("#cap-tone").value);
    fd.append("language", $("#cap-lang").value);
    fd.append("provider", $("#cap-provider").value);

    const btn = $("#cap-submit");
    btn.disabled = true;
    const out = $("#cap-output");
    out.classList.remove("empty-state-box");
    out.innerHTML = `<div class="loading-box"><div class="spinner"></div><div>Membuat variasi caption & hashtag untuk ${escapeHtml(state.captionPlatform)}...</div></div>`;
    try {
      const data = await apiJson("/api/auto-caption", { method: "POST", body: fd });
      $("#cap-meta").textContent = `${data.platform} · ${data.provider}/${data.model} · ${(data.latency_ms / 1000).toFixed(2)} dtk`;
      const tagsStr = (data.hashtags || []).join(" ");
      out.innerHTML = `
        ${data.visual_summary ? `<div class="caption-item"><div class="caption-item-head"><b>Ringkasan Visual</b></div><div>${escapeHtml(data.visual_summary)}</div></div>` : ""}
        ${(data.captions || [])
          .map(
            (c, i) => `
          <div class="caption-item">
            <div class="caption-item-head">
              <span class="chip">${escapeHtml(c.style || `Opsi ${i + 1}`)}</span>
              <button type="button" class="btn btn-ghost btn-sm cap-copy-one" data-idx="${i}">Salin + Hashtag</button>
            </div>
            <div style="white-space:pre-wrap">${escapeHtml(c.text)}</div>
            ${c.cta ? `<div class="muted-text"><b>CTA:</b> ${escapeHtml(c.cta)}</div>` : ""}
          </div>`
          )
          .join("")}
        ${
          data.hashtags?.length
            ? `<div class="caption-item">
                <div class="caption-item-head">
                  <b>Rekomendasi Hashtag</b>
                  <button type="button" class="btn btn-ghost btn-sm" id="cap-copy-tags">Salin Semua</button>
                </div>
                <div class="hashtag-wrap">${data.hashtags.map((h) => `<span class="hashtag-chip">${escapeHtml(h)}</span>`).join("")}</div>
              </div>`
            : ""
        }
        ${
          data.alt_text
            ? `<div class="caption-item">
                <div class="caption-item-head">
                  <b>Alt-Text Aksesibilitas</b>
                  <button type="button" class="btn btn-ghost btn-sm" id="cap-copy-alt">Salin Alt-Text</button>
                </div>
                <div class="muted-text">${escapeHtml(data.alt_text)}</div>
              </div>`
            : ""
        }`;

      out.querySelectorAll(".cap-copy-one").forEach((b) => {
        b.onclick = () => {
          const item = data.captions[parseInt(b.dataset.idx, 10)];
          const full = [item.text, item.cta, tagsStr].filter(Boolean).join("\n\n");
          copyText(full, "Caption & hashtag disalin!");
        };
      });
      $("#cap-copy-tags")?.addEventListener("click", () => copyText(tagsStr, "Hashtag disalin!"));
      $("#cap-copy-alt")?.addEventListener("click", () => copyText(data.alt_text, "Alt-Text disalin!"));
      toast("Auto Caption berhasil dibuat!");
    } catch (err) {
      out.innerHTML = `<div class="muted-text" style="color:var(--err)">${escapeHtml(err.message)}</div>`;
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  };
}

/* ==================== 7.5 ARENA MODEL ==================== */
function renderArenaCheckboxes() {
  const wrap = $("#arena-provider-checks");
  if (!wrap || !state.config?.providers) return;
  const llms = state.config.providers.filter((p) => p.capabilities.includes("llm"));
  wrap.innerHTML = llms
    .map(
      (p) => `
      <label class="toggle-label" style="font-size:13px">
        <input type="checkbox" name="arena_prov" value="${escapeHtml(p.id)}" ${p.configured ? "checked" : "disabled"} />
        <span>${escapeHtml(p.name)}${p.configured ? "" : " (belum diatur)"}</span>
      </label>`
    )
    .join("");
}

function initArena() {
  $("#arena-form").onsubmit = async (e) => {
    e.preventDefault();
    const prompt = $("#arena-prompt").value.trim();
    if (!prompt) return toast("Tulis prompt pengujian terlebih dahulu.", "err");
    const chosen = $$('input[name="arena_prov"]:checked').map((el) => el.value);
    if (!chosen.length) return toast("Pilih minimal 1 provider aktif.", "err");

    const btn = $("#arena-submit");
    btn.disabled = true;
    const grid = $("#arena-results");
    grid.innerHTML = `<div class="panel loading-box"><div class="spinner"></div><div>Menguji ${chosen.length} provider secara paralel...</div></div>`;
    try {
      const data = await apiJson("/api/arena", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt, providers: chosen, temperature: 0.5 }),
      });
      state.arenaLast = data;
      $("#arena-export-btn").classList.remove("hidden");
      grid.innerHTML = data.results
        .map((r) => {
          const isFast = r.ok && r.provider === data.fastest_provider;
          return `
          <div class="arena-col">
            <div class="arena-col-head">
              <span class="arena-prov-name">${escapeHtml(r.provider_name)}</span>
              ${isFast ? `<span class="arena-fastest">Tercepat</span>` : ""}
            </div>
            <div class="arena-metrics">
              <span>${escapeHtml(r.model || "-")}</span>
              <span>${(r.latency_ms / 1000).toFixed(2)} dtk</span>
              ${r.ok ? `<span>${r.chars_per_sec} kar/dtk</span>` : ""}
            </div>
            <div class="arena-body">
              ${
                r.ok
                  ? renderMarkdown(r.reply)
                  : `<div class="muted-text" style="color:var(--err)">${escapeHtml(r.error)}</div>`
              }
            </div>
          </div>`;
        })
        .join("");
      grid.querySelectorAll(".arena-col").forEach(bindCodeCopy);
      toast("Perbandingan Arena selesai!");
    } catch (err) {
      grid.innerHTML = `<div class="panel muted-text" style="color:var(--err)">${escapeHtml(err.message)}</div>`;
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  };

  $("#arena-export-btn").onclick = () => {
    const d = state.arenaLast;
    if (!d) return;
    const rows = d.results.map(
      (r) =>
        `| ${r.provider_name} | \`${r.model}\` | ${r.ok ? "Berhasil" : "Gagal"} | ${(r.latency_ms / 1000).toFixed(2)} dtk | ${r.chars_per_sec} kar/dtk |`
    );
    const md = [
      `# Hasil Benchmark Arena Model KanzAI`,
      `Prompt: "${d.prompt}"`,
      ``,
      `| Provider | Model | Status | Latensi | Kecepatan |`,
      `|---|---|---|---|---|`,
      ...rows,
      ``,
      ...d.results.map((r) => `## ${r.provider_name} (\`${r.model}\`)\n\n${r.ok ? r.reply : r.error}\n`),
    ].join("\n");
    downloadFile("kanzai-arena-benchmark.md", md, "text/markdown;charset=utf-8");
  };
}

/* ==================== 8. PROVIDER API MANAGER ==================== */
function adminHeaders(extra = {}) {
  const h = { ...extra };
  if (state.adminPin) h["X-Admin-Pin"] = state.adminPin;
  return h;
}

async function loadProvidersPanel() {
  const wrap = $("#providers-list");
  wrap.innerHTML = `<div class="muted-text">Memuat daftar provider...</div>`;
  try {
    const data = await apiJson("/api/providers");
    const pinBar = $("#admin-pin-bar");
    pinBar.classList.toggle("hidden", !data.admin_pin_required);
    if (data.admin_pin_required && state.adminPin) {
      $("#admin-pin-status").textContent = "PIN aktif di sesi ini";
    }
    wrap.innerHTML = (data.providers || [])
      .map((p) => {
        const caps = (p.capabilities || []).map((c) => c.toUpperCase()).join(" · ");
        const showVision = p.capabilities.includes("vision");
        const modelLabel = p.capabilities.includes("image") ? "Model Gambar" : "Model LLM Default";
        const keyHint = p.api_key_masked
          ? `Tersimpan (${p.api_key_masked}, dari ${p.key_source})`
          : p.key_placeholder;

        return `
        <form class="prov-panel" data-pid="${escapeHtml(p.id)}">
          <div class="prov-head">
            <div>
              <div class="prov-title-wrap">
                <span class="prov-title">${escapeHtml(p.name)}</span>
                <span class="prov-state ${p.configured ? "ok" : "off"}">${p.configured ? "Aktif" : "Belum diatur"}</span>
              </div>
              <div class="prov-caps">${escapeHtml(caps)} · ${escapeHtml(p.base_url)}</div>
            </div>
            <div class="btn-group">
              <a href="${escapeHtml(p.docs_url)}" target="_blank" class="text-link">Ambil key ↗</a>
              <label class="toggle-label" style="font-size:12px">
                <input type="checkbox" name="enabled" ${p.enabled ? "checked" : ""} />
                <span>Aktifkan</span>
              </label>
            </div>
          </div>

          <div class="prov-fields">
            <div class="field">
              <label>API Key ${p.requires_key ? "" : "(Opsional)"}</label>
              <input type="password" name="api_key" placeholder="${escapeHtml(keyHint)}" autocomplete="off" />
            </div>
            <div class="field">
              <label>${modelLabel}</label>
              <input type="text" name="llm_model" value="${escapeHtml(p.llm_model)}" />
            </div>
            ${
              showVision
                ? `<div class="field"><label>Model Vision</label><input type="text" name="vision_model" value="${escapeHtml(p.vision_model)}" /></div>`
                : `<div class="field"><label>Base URL</label><input type="text" name="base_url" value="${escapeHtml(p.base_url)}" /></div>`
            }
          </div>

          ${
            p.id === "ollama"
              ? `<div class="field"><label>Server Base URL (mis. http://host.docker.internal:11434/v1)</label><input type="text" name="base_url" value="${escapeHtml(p.base_url)}" /></div>`
              : ""
          }

          <div class="prov-foot">
            <span class="prov-test-msg" id="prov-msg-${escapeHtml(p.id)}"></span>
            <div class="btn-group">
              <button type="button" class="btn btn-ghost btn-sm prov-reset" data-pid="${escapeHtml(p.id)}">Reset</button>
              <button type="button" class="btn btn-outline btn-sm prov-test" data-pid="${escapeHtml(p.id)}">Uji Koneksi</button>
              <button type="submit" class="btn btn-primary btn-sm">Simpan</button>
            </div>
          </div>
        </form>`;
      })
      .join("");

    wrap.querySelectorAll(".prov-panel").forEach((form) => {
      const pid = form.dataset.pid;
      form.onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(form);
        const body = {
          api_key: String(fd.get("api_key") || "").trim() || null,
          llm_model: String(fd.get("llm_model") || "").trim() || null,
          vision_model: fd.has("vision_model") ? String(fd.get("vision_model") || "").trim() || null : null,
          base_url: fd.has("base_url") ? String(fd.get("base_url") || "").trim() || null : null,
          enabled: form.querySelector('input[name="enabled"]').checked,
        };
        try {
          await apiJson(`/api/providers/${pid}`, {
            method: "PUT",
            headers: adminHeaders({ "Content-Type": "application/json" }),
            body: JSON.stringify(body),
          });
          toast(`Pengaturan ${pid} disimpan!`);
          await loadConfig();
          await loadProvidersPanel();
        } catch (err) {
          toast(err.message, "err");
        }
      };

      form.querySelector(".prov-test").onclick = async () => {
        const msgEl = $(`#prov-msg-${pid}`);
        msgEl.className = "prov-test-msg";
        msgEl.textContent = "Menguji koneksi...";
        try {
          const res = await apiJson(`/api/providers/${pid}/test`, {
            method: "POST",
            headers: adminHeaders(),
          });
          msgEl.className = `prov-test-msg ${res.ok ? "ok" : "err"}`;
          msgEl.textContent = `${res.ok ? "✓" : "✕"} ${res.message}${res.latency_ms ? ` (${res.latency_ms} ms)` : ""}`;
        } catch (err) {
          msgEl.className = "prov-test-msg err";
          msgEl.textContent = err.message;
        }
      };

      form.querySelector(".prov-reset").onclick = async () => {
        try {
          await apiJson(`/api/providers/${pid}`, { method: "DELETE", headers: adminHeaders() });
          toast(`Provider ${pid} direset ke bawaan .env`);
          await loadConfig();
          await loadProvidersPanel();
        } catch (err) {
          toast(err.message, "err");
        }
      };
    });
  } catch (err) {
    wrap.innerHTML = `<div class="muted-text">${escapeHtml(err.message)}</div>`;
  }
}

/* ==================== 9. HISTORY & GALLERY ==================== */
const SKILL_LABELS = {
  chatbot: "Chatbot LLM",
  arena: "Arena Model",
  audio_to_text: "Audio → Text",
  text_to_audio: "Text → Audio",
  translate: "Translate",
  image_to_text: "Image → Text",
  text_to_image: "Text → Image",
  auto_caption: "Auto Caption",
};

async function loadHistory() {
  const grid = $("#history-grid");
  grid.innerHTML = `<div class="muted-text">Memuat riwayat...</div>`;
  try {
    const data = await apiJson(`/api/history?skill=${encodeURIComponent(state.historyFilter)}&limit=50`);
    if (!data.items.length) {
      grid.innerHTML = `<div class="card muted-text">Belum ada riwayat aktivitas untuk kategori ini.</div>`;
      return;
    }
    grid.innerHTML = data.items
      .map((item) => {
        const isAudio = item.media_url && item.media_url.endsWith(".mp3");
        const isImg = item.media_url && !isAudio;
        return `
        <div class="history-card">
          <div class="history-card-head">
            <span class="chip">${escapeHtml(SKILL_LABELS[item.skill] || item.skill)}</span>
            <span class="muted-text">${formatDate(item.created_at)} · ${(item.latency_ms / 1000).toFixed(1)}s</span>
          </div>
          <div style="font-weight:700;font-size:14px">${escapeHtml(item.title)}</div>
          ${isImg ? `<img class="history-media-img" src="${item.media_url}" alt="media" loading="lazy" />` : ""}
          ${isAudio ? `<audio controls src="${item.media_url}" style="width:100%"></audio>` : ""}
          <div class="history-preview">${escapeHtml(item.output_preview || item.input_preview)}</div>
          <div class="pane-footer">
            <button type="button" class="btn btn-ghost btn-sm hist-copy" data-text="${escapeHtml(item.output_preview || "")}">Salin</button>
            <button type="button" class="btn btn-ghost btn-sm hist-del" data-id="${item.id}" style="color:var(--err)">Hapus</button>
          </div>
        </div>`;
      })
      .join("");

    grid.querySelectorAll(".hist-copy").forEach((b) => {
      b.onclick = () => copyText(b.dataset.text);
    });
    grid.querySelectorAll(".hist-del").forEach((b) => {
      b.onclick = async () => {
        await apiJson(`/api/history/${b.dataset.id}`, { method: "DELETE" });
        loadHistory();
        toast("Riwayat dihapus");
      };
    });
  } catch (err) {
    grid.innerHTML = `<div class="card muted-text">${escapeHtml(err.message)}</div>`;
  }
}

function initHistory() {
  $$("#history-filters .pill").forEach((p) => {
    p.onclick = () => {
      state.historyFilter = p.dataset.skill;
      $$("#history-filters .pill").forEach((x) => x.classList.toggle("active", x === p));
      loadHistory();
    };
  });
  $("#history-refresh-btn").onclick = loadHistory;
}

/* ==================== 9. CLOUD MONITOR ==================== */
async function loadTelemetry() {
  try {
    const t = await apiJson("/api/telemetry");
    const sys = t.system;
    const u = t.usage;
    const h = t.health;

    $("#monitor-kpis").innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">Container</div>
        <div class="kpi-value" style="color:var(--ok)">Healthy</div>
        <div class="kpi-sub">${escapeHtml(sys.hostname)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Uptime</div>
        <div class="kpi-value">${formatDurationSec(sys.uptime_seconds)}</div>
        <div class="kpi-sub">Python ${escapeHtml(sys.python_version)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Memori</div>
        <div class="kpi-value">${sys.process_memory_mb} MB</div>
        <div class="kpi-sub">CPU ${sys.cpu_percent}%</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Permintaan</div>
        <div class="kpi-value">${u.total_requests}</div>
        <div class="kpi-sub">${u.chat_sessions} sesi · ${u.chat_messages} pesan</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Media</div>
        <div class="kpi-value">${sys.media_files_count} file</div>
        <div class="kpi-sub">${sys.media_storage_kb} KB</div>
      </div>`;

    const providers = (t.providers || []).map((p) => ({
      name: p.name,
      model: `${(p.capabilities || []).join("/")} · ${p.llm_model || p.base_url}`,
      ok: p.configured,
    }));
    providers.push({ name: "Text to Audio (Edge / gTTS)", model: h.tts.default_voice, ok: true });
    $("#monitor-providers").innerHTML = providers
      .map(
        (p) => `
      <div class="provider-row">
        <div>
          <div class="provider-name">${escapeHtml(p.name)}</div>
          <div class="provider-model">${escapeHtml(p.model)}</div>
        </div>
        <span class="chip" style="color:${p.ok ? "var(--ok)" : "var(--ink-muted)"}">${p.ok ? "Aktif" : "Belum diatur"}</span>
      </div>`
      )
      .join("");

    const maxCnt = Math.max(1, ...(u.by_skill || []).map((s) => s.count));
    $("#monitor-skills").innerHTML = u.by_skill?.length
      ? u.by_skill
          .map(
            (s) => `
        <div class="skill-bar-row">
          <div class="skill-bar-head">
            <span>${escapeHtml(SKILL_LABELS[s.skill] || s.skill)}</span>
            <span class="muted-text">${s.count} req · rata-rata ${((s.avg_latency_ms || 0) / 1000).toFixed(2)} dtk</span>
          </div>
          <div class="bar-track"><div class="bar-fill" style="width:${Math.round((s.count / maxCnt) * 100)}%"></div></div>
        </div>`
          )
          .join("")
      : `<div class="muted-text">Belum ada statistik permintaan. Coba jalankan salah satu skill AI!</div>`;
  } catch (err) {
    toast(`Gagal memuat telemetri: ${err.message}`, "err");
  }
}

/* ---------------- App Init ---------------- */
async function bootstrap() {
  initTheme();
  initNav();
  initHome();
  initChat();
  initStt();
  initTts();
  initTranslate();
  initVision();
  initImageGen();
  initAutoCaption();
  initArena();
  initHistory();
  $("#admin-pin-unlock").onclick = async () => {
    const val = $("#admin-pin-input").value.trim();
    if (!val) return;
    try {
      await apiJson("/api/admin/verify", { method: "POST", headers: { "X-Admin-Pin": val } });
      state.adminPin = val;
      sessionStorage.setItem("kanzai_admin_pin", val);
      $("#admin-pin-input").value = "";
      $("#admin-pin-status").textContent = "✓ Terbuka";
      toast("PIN Admin terverifikasi!");
    } catch (err) {
      $("#admin-pin-status").textContent = "✕ PIN salah";
      toast(err.message, "err");
    }
  };
  $("#providers-refresh-btn").onclick = loadProvidersPanel;
  $("#monitor-refresh-btn").onclick = loadTelemetry;

  await loadConfig();
  await Promise.all([loadChatSessions(), refreshHomeStats()]);
}

document.addEventListener("DOMContentLoaded", bootstrap);
