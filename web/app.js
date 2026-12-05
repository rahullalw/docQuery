const state = {
  docs: [],
  activeDocId: null,
  conversationId: null,
  pollTimer: null,
};

const docListEl = document.getElementById("doc-list");
const uploadForm = document.getElementById("upload-form");
const fileInput = document.getElementById("file-input");
const uploadBtn = document.getElementById("upload-btn");
const uploadError = document.getElementById("upload-error");
const activeTitleEl = document.getElementById("active-doc-title");
const activeStatusEl = document.getElementById("active-doc-status");
const statusBannerEl = document.getElementById("status-banner");
const messagesEl = document.getElementById("messages");
const chatForm = document.getElementById("chat-form");
const questionInput = document.getElementById("question-input");
const askBtn = document.getElementById("ask-btn");

async function api(url, options = {}) {
  const res = await fetch(url, options);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data.detail) detail = data.detail;
    } catch (_) {}
    throw new Error(detail);
  }
  if (res.status === 204) return null;
  return res.json();
}

function setComposerEnabled(enabled) {
  questionInput.disabled = !enabled;
  askBtn.disabled = !enabled;
}

function renderDocList() {
  docListEl.innerHTML = "";
  for (const doc of state.docs) {
    const li = document.createElement("li");
    li.className = `doc-item${doc.id === state.activeDocId ? " active" : ""}`;

    const meta = document.createElement("div");
    meta.className = "doc-meta";
    meta.onclick = () => selectDocument(doc.id);

    const name = document.createElement("div");
    name.className = "doc-name";
    name.textContent = doc.filename;

    const sub = document.createElement("div");
    sub.className = "doc-sub";
    const badge = document.createElement("span");
    badge.className = `badge ${doc.status}`;
    badge.textContent = doc.status;
    sub.appendChild(badge);
    if (doc.page_count) {
      const pages = document.createElement("span");
      pages.textContent = `${doc.page_count}p`;
      sub.appendChild(pages);
    }

    meta.appendChild(name);
    meta.appendChild(sub);

    const delBtn = document.createElement("button");
    delBtn.className = "delete-btn";
    delBtn.type = "button";
    delBtn.title = "Delete document";
    delBtn.textContent = "×";
    delBtn.onclick = async (e) => {
      e.stopPropagation();
      await deleteDocument(doc.id);
    };

    li.appendChild(meta);
    li.appendChild(delBtn);
    docListEl.appendChild(li);
  }
}

function renderMessage(msg) {
  const wrap = document.createElement("div");
  const isNotFound =
    msg.role === "assistant" &&
    (!msg.citations || msg.citations.length === 0) &&
    msg.content.includes("couldn't find this in the document");
  wrap.className = `msg ${msg.role}${isNotFound ? " not-found" : ""}`;
  wrap.textContent = msg.content;

  if (msg.role === "assistant" && msg.citations && msg.citations.length > 0) {
    const cits = document.createElement("div");
    cits.className = "citations";
    for (const c of msg.citations) {
      const card = document.createElement("div");
      card.className = "citation-card";
      const page = document.createElement("span");
      page.className = "citation-page";
      page.textContent = c.page ? `[Page ${c.page}]` : "[Source]";
      const quote = document.createElement("span");
      quote.textContent = `"${c.quote}"`;
      card.appendChild(page);
      card.appendChild(quote);
      cits.appendChild(card);
    }
    wrap.appendChild(cits);
  }

  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function updateActiveHeader(doc) {
  if (!doc) {
    activeTitleEl.textContent = "Select or upload a document";
    activeStatusEl.className = "badge hidden";
    statusBannerEl.className = "status-banner hidden";
    setComposerEnabled(false);
    return;
  }

  activeTitleEl.textContent = doc.filename;
  activeStatusEl.className = `badge ${doc.status}`;
  activeStatusEl.textContent = doc.status;

  if (doc.status === "processing") {
    statusBannerEl.className = "status-banner";
    statusBannerEl.textContent = "Processing document and generating embeddings...";
    setComposerEnabled(false);
  } else if (doc.status === "failed") {
    statusBannerEl.className = "status-banner failed";
    statusBannerEl.textContent = doc.error || "Document ingestion failed.";
    setComposerEnabled(false);
  } else {
    statusBannerEl.className = "status-banner hidden";
    setComposerEnabled(true);
  }
}

async function loadMessages(docId) {
  messagesEl.innerHTML = "";
  const data = await api(`/documents/${docId}/messages`);
  state.conversationId = data.conversation_id;
  if (data.messages.length === 0) {
    messagesEl.innerHTML = '<div class="empty-state">Document is ready. Ask your first question below.</div>';
    return;
  }
  for (const m of data.messages) renderMessage(m);
}

function stopPolling() {
  if (state.pollTimer) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

function startPolling(docId) {
  stopPolling();
  state.pollTimer = setInterval(async () => {
    try {
      const doc = await api(`/documents/${docId}`);
      state.docs = state.docs.map((d) => (d.id === doc.id ? doc : d));
      renderDocList();
      if (state.activeDocId === doc.id) updateActiveHeader(doc);
      if (doc.status !== "processing") {
        stopPolling();
        if (doc.status === "ready" && state.activeDocId === doc.id) {
          await loadMessages(doc.id);
        }
      }
    } catch (_) {
      stopPolling();
    }
  }, 1500);
}

async function selectDocument(docId) {
  stopPolling();
  state.activeDocId = docId;
  state.conversationId = null;
  const doc = state.docs.find((d) => d.id === docId) || null;
  renderDocList();
  updateActiveHeader(doc);

  if (!doc) {
    messagesEl.innerHTML = '<div class="empty-state">Upload a PDF or DOCX on the left to start.</div>';
    return;
  }
  if (doc.status === "processing") {
    messagesEl.innerHTML = "";
    startPolling(doc.id);
  } else if (doc.status === "ready") {
    await loadMessages(doc.id);
    questionInput.focus();
  } else {
    messagesEl.innerHTML = "";
  }
}

async function deleteDocument(docId) {
  await api(`/documents/${docId}`, { method: "DELETE" });
  state.docs = state.docs.filter((d) => d.id !== docId);
  if (state.activeDocId === docId) {
    const next = state.docs[0]?.id || null;
    await selectDocument(next);
  } else {
    renderDocList();
  }
}

uploadForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  uploadError.classList.add("hidden");
  if (!fileInput.files.length) return;

  const formData = new FormData();
  formData.append("file", fileInput.files[0]);

  uploadBtn.disabled = true;
  try {
    const res = await api("/documents", { method: "POST", body: formData });
    fileInput.value = "";
    state.docs = await api("/documents");
    await selectDocument(res.document_id);
  } catch (err) {
    uploadError.textContent = err.message;
    uploadError.classList.remove("hidden");
  } finally {
    uploadBtn.disabled = false;
  }
});

chatForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const question = questionInput.value.trim();
  if (!question || !state.activeDocId) return;

  const empty = messagesEl.querySelector(".empty-state");
  if (empty) empty.remove();

  renderMessage({ role: "user", content: question, citations: null });
  questionInput.value = "";
  setComposerEnabled(false);

  try {
    const res = await api(`/documents/${state.activeDocId}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, conversation_id: state.conversationId }),
    });
    state.conversationId = res.conversation_id;
    renderMessage({
      role: "assistant",
      content: res.answer,
      citations: res.citations,
    });
  } catch (err) {
    renderMessage({
      role: "assistant",
      content: `Error: ${err.message}`,
      citations: null,
    });
  } finally {
    setComposerEnabled(true);
    questionInput.focus();
  }
});

(async function init() {
  state.docs = await api("/documents");
  const initial = state.docs.find((d) => d.status === "ready") || state.docs[0] || null;
  await selectDocument(initial ? initial.id : null);
})();

