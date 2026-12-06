const state = {
  docs: [],
  activeDocId: null,
  conversationId: null,
  pollTimer: null,
  activeViewerPage: null,
  isSending: false,
};

const layoutEl = document.getElementById("layout");
const fileInput = document.getElementById("file-input");
const sidebarUploadBtn = document.getElementById("sidebar-upload-btn");
const composerUploadBtn = document.getElementById("composer-upload-btn");
const sidebarCollapseBtn = document.getElementById("sidebar-collapse-btn");
const sidebarExpandBtn = document.getElementById("sidebar-expand-btn");
const uploadError = document.getElementById("upload-error");

const docListEl = document.getElementById("doc-list");
const docEmptyEl = document.getElementById("doc-empty");
const activeTitleEl = document.getElementById("active-doc-title");
const activeStatusEl = document.getElementById("active-doc-status");
const openDocBtn = document.getElementById("open-doc-btn");
const statusBannerEl = document.getElementById("status-banner");

const messagesEl = document.getElementById("messages");
const scrollBottomBtn = document.getElementById("scroll-bottom-btn");
const chatForm = document.getElementById("chat-form");
const questionInput = document.getElementById("question-input");
const askBtn = document.getElementById("ask-btn");

const viewerEl = document.getElementById("viewer");
const viewerTitleEl = document.getElementById("viewer-title");
const viewerPageBadgeEl = document.getElementById("viewer-page-badge");
const viewerFrame = document.getElementById("viewer-frame");
const viewerCloseBtn = document.getElementById("viewer-close");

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

function activeDoc() {
  return state.docs.find((d) => d.id === state.activeDocId) || null;
}

function isPdf(doc) {
  return !!doc && doc.filename.toLowerCase().endsWith(".pdf");
}

function updateSendButtonState() {
  const doc = activeDoc();
  const ready = !!doc && doc.status === "ready";
  const hasText = questionInput.value.trim().length > 0;
  askBtn.disabled = !ready || !hasText || state.isSending;
}

function setComposerEnabled(enabled) {
  questionInput.disabled = !enabled;
  updateSendButtonState();
}

function autoResizeTextarea() {
  questionInput.style.height = "auto";
  questionInput.style.height = `${Math.min(questionInput.scrollHeight, 160)}px`;
}

function scrollToBottom(smooth = false) {
  messagesEl.scrollTo({
    top: messagesEl.scrollHeight,
    behavior: smooth ? "smooth" : "auto",
  });
}

function updateScrollBottomBtn() {
  const distanceFromBottom =
    messagesEl.scrollHeight - messagesEl.scrollTop - messagesEl.clientHeight;
  if (distanceFromBottom > 120) {
    scrollBottomBtn.classList.remove("hidden");
  } else {
    scrollBottomBtn.classList.add("hidden");
  }
}

function createDocIconSvg() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("width", "15");
  svg.setAttribute("height", "15");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.8");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.innerHTML =
    '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>' +
    '<polyline points="14 2 14 8 20 8"></polyline>';
  return svg;
}

function createDeleteIconSvg() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("width", "13");
  svg.setAttribute("height", "13");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.innerHTML =
    '<line x1="18" y1="6" x2="6" y2="18"></line>' +
    '<line x1="6" y1="6" x2="18" y2="18"></line>';
  return svg;
}

function createBookIconSvg() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("width", "12");
  svg.setAttribute("height", "12");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.innerHTML =
    '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path>' +
    '<path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path>';
  return svg;
}

function renderDocList() {
  docListEl.innerHTML = "";
  if (state.docs.length === 0) {
    docEmptyEl.classList.remove("hidden");
    return;
  }
  docEmptyEl.classList.add("hidden");

  for (const doc of state.docs) {
    const li = document.createElement("li");
    li.className = `doc-item${doc.id === state.activeDocId ? " active" : ""}`;
    li.onclick = () => selectDocument(doc.id);

    const icon = document.createElement("span");
    icon.className = "doc-item-icon";
    icon.appendChild(createDocIconSvg());

    const meta = document.createElement("div");
    meta.className = "doc-meta";

    const name = document.createElement("div");
    name.className = "doc-name";
    name.textContent = doc.filename;
    name.title = doc.filename;

    const sub = document.createElement("div");
    sub.className = "doc-sub";

    const dot = document.createElement("span");
    dot.className = `status-dot ${doc.status}`;
    sub.appendChild(dot);

    const statusLabel = document.createElement("span");
    statusLabel.textContent = doc.status;
    sub.appendChild(statusLabel);

    if (doc.page_count) {
      const pages = document.createElement("span");
      pages.textContent = `• ${doc.page_count}p`;
      sub.appendChild(pages);
    }

    meta.appendChild(name);
    meta.appendChild(sub);

    const delBtn = document.createElement("button");
    delBtn.className = "delete-btn";
    delBtn.type = "button";
    delBtn.title = "Delete document";
    delBtn.setAttribute("aria-label", `Delete ${doc.filename}`);
    delBtn.appendChild(createDeleteIconSvg());
    delBtn.onclick = async (e) => {
      e.stopPropagation();
      await deleteDocument(doc.id);
    };

    li.appendChild(icon);
    li.appendChild(meta);
    li.appendChild(delBtn);
    docListEl.appendChild(li);
  }
}

function clearActiveSourceHighlights() {
  document.querySelectorAll(".source-chip.active-source").forEach((el) => {
    el.classList.remove("active-source");
  });
}

function openPdfViewer(doc, page, sourceChipEl = null) {
  const targetPage = page || 1;
  state.activeViewerPage = targetPage;

  viewerTitleEl.textContent = doc.filename;
  viewerPageBadgeEl.textContent = `Page ${targetPage}`;
  viewerPageBadgeEl.classList.remove("hidden");

  // Query param ensures browser PDF viewer navigates cleanly to the exact page even if already open
  viewerFrame.src = `/documents/${doc.id}/file?p=${targetPage}#page=${targetPage}`;
  viewerEl.classList.remove("hidden");
  layoutEl.classList.add("viewer-open");

  clearActiveSourceHighlights();
  if (sourceChipEl) {
    sourceChipEl.classList.add("active-source");
  }
}

function closeViewer() {
  state.activeViewerPage = null;
  viewerEl.classList.add("hidden");
  layoutEl.classList.remove("viewer-open");
  viewerPageBadgeEl.classList.add("hidden");
  viewerFrame.src = "";
  clearActiveSourceHighlights();
}

function renderMessage(msg) {
  const row = document.createElement("div");
  row.className = `msg-row ${msg.role}`;

  if (msg.role === "user") {
    const bubble = document.createElement("div");
    bubble.className = "msg-bubble user";
    bubble.textContent = msg.content;
    row.appendChild(bubble);
  } else {
    const isNotFound =
      (!msg.citations || msg.citations.length === 0) &&
      msg.content.includes("couldn't find this in the document");

    const content = document.createElement("div");
    content.className = `msg-content assistant${isNotFound ? " not-found" : ""}`;
    content.textContent = msg.content;
    row.appendChild(content);

    if (msg.citations && msg.citations.length > 0) {
      const sourcesSection = document.createElement("div");
      sourcesSection.className = "sources-section";

      const sourcesHeader = document.createElement("div");
      sourcesHeader.className = "sources-header";
      sourcesHeader.appendChild(createBookIconSvg());
      const label = document.createElement("span");
      label.textContent = "Sources";
      sourcesHeader.appendChild(label);

      const sourcesList = document.createElement("div");
      sourcesList.className = "sources-list";

      const doc = activeDoc();
      const canOpenPdf = isPdf(doc);

      for (const c of msg.citations) {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "source-chip";

        const pageTag = document.createElement("span");
        pageTag.className = "source-page-tag";
        pageTag.textContent = c.page ? `Page ${c.page}` : "Source";

        const quote = document.createElement("span");
        quote.className = "source-quote-truncate";
        quote.textContent = c.quote;

        chip.appendChild(pageTag);
        chip.appendChild(quote);

        if (canOpenPdf && c.page) {
          chip.title = `Open page ${c.page} in viewer`;
          chip.onclick = () => openPdfViewer(doc, c.page, chip);
        } else {
          chip.title = "Click to expand quote";
          chip.onclick = () => chip.classList.toggle("expanded");
        }

        sourcesList.appendChild(chip);
      }

      sourcesSection.appendChild(sourcesHeader);
      sourcesSection.appendChild(sourcesList);
      row.appendChild(sourcesSection);
    }
  }

  messagesEl.appendChild(row);
  scrollToBottom();
  updateScrollBottomBtn();
}

function appendThinkingIndicator() {
  const row = document.createElement("div");
  row.className = "msg-row assistant";
  row.id = "thinking-row";
  row.innerHTML =
    '<div class="thinking-dots" aria-label="Thinking"><span></span><span></span><span></span></div>';
  messagesEl.appendChild(row);
  scrollToBottom();
}

function removeThinkingIndicator() {
  const el = document.getElementById("thinking-row");
  if (el) el.remove();
}

function updateActiveHeader(doc) {
  if (!doc) {
    activeTitleEl.textContent = "Select or upload a document";
    activeStatusEl.className = "badge hidden";
    openDocBtn.classList.add("hidden");
    statusBannerEl.className = "status-banner hidden";
    setComposerEnabled(false);
    return;
  }

  activeTitleEl.textContent = doc.filename;

  if (doc.status === "ready") {
    activeStatusEl.className = "badge hidden";
    statusBannerEl.className = "status-banner hidden";
    setComposerEnabled(true);
    if (isPdf(doc)) {
      openDocBtn.classList.remove("hidden");
    } else {
      openDocBtn.classList.add("hidden");
    }
  } else if (doc.status === "processing") {
    activeStatusEl.className = "badge processing";
    activeStatusEl.textContent = "processing";
    openDocBtn.classList.add("hidden");
    statusBannerEl.className = "status-banner";
    statusBannerEl.textContent = "Processing document and generating embeddings...";
    setComposerEnabled(false);
  } else {
    activeStatusEl.className = "badge failed";
    activeStatusEl.textContent = "failed";
    openDocBtn.classList.add("hidden");
    statusBannerEl.className = "status-banner failed";
    statusBannerEl.textContent = doc.error || "Document ingestion failed.";
    setComposerEnabled(false);
  }
}

function renderEmptyMessages(subtitle) {
  messagesEl.innerHTML = `
    <div class="empty-state">
      <div class="empty-icon">
        <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
          <polyline points="14 2 14 8 20 8"></polyline>
          <line x1="16" y1="13" x2="8" y2="13"></line>
          <line x1="16" y1="17" x2="8" y2="17"></line>
        </svg>
      </div>
      <h2>Chat with your documents</h2>
      <p>${subtitle}</p>
    </div>
  `;
  updateScrollBottomBtn();
}

async function loadMessages(docId) {
  messagesEl.innerHTML = "";
  const data = await api(`/documents/${docId}/messages`);
  state.conversationId = data.conversation_id;
  if (data.messages.length === 0) {
    renderEmptyMessages("Document is ready. Ask your first question below.");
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
  closeViewer();
  state.activeDocId = docId;
  state.conversationId = null;
  const doc = state.docs.find((d) => d.id === docId) || null;
  renderDocList();
  updateActiveHeader(doc);

  if (!doc) {
    renderEmptyMessages("Upload a PDF or DOCX using the <strong>+</strong> button to ask questions with clickable page citations.");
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

function triggerUploadPicker() {
  uploadError.classList.add("hidden");
  fileInput.click();
}

async function handleFileSelected() {
  uploadError.classList.add("hidden");
  if (!fileInput.files.length) return;

  const formData = new FormData();
  formData.append("file", fileInput.files[0]);

  sidebarUploadBtn.classList.add("uploading");
  composerUploadBtn.classList.add("uploading");
  try {
    const res = await api("/documents", { method: "POST", body: formData });
    fileInput.value = "";
    state.docs = await api("/documents");
    await selectDocument(res.document_id);
  } catch (err) {
    uploadError.textContent = err.message;
    uploadError.classList.remove("hidden");
  } finally {
    sidebarUploadBtn.classList.remove("uploading");
    composerUploadBtn.classList.remove("uploading");
  }
}

async function submitQuestion() {
  const question = questionInput.value.trim();
  if (!question || !state.activeDocId || state.isSending) return;

  const empty = messagesEl.querySelector(".empty-state");
  if (empty) empty.remove();

  renderMessage({ role: "user", content: question, citations: null });
  questionInput.value = "";
  autoResizeTextarea();
  state.isSending = true;
  setComposerEnabled(false);
  appendThinkingIndicator();

  try {
    const res = await api(`/documents/${state.activeDocId}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, conversation_id: state.conversationId }),
    });
    removeThinkingIndicator();
    state.conversationId = res.conversation_id;
    renderMessage({
      role: "assistant",
      content: res.answer,
      citations: res.citations,
    });
  } catch (err) {
    removeThinkingIndicator();
    renderMessage({
      role: "assistant",
      content: `Error: ${err.message}`,
      citations: null,
    });
  } finally {
    state.isSending = false;
    const doc = activeDoc();
    setComposerEnabled(!!doc && doc.status === "ready");
    questionInput.focus();
  }
}

// Event Listeners
sidebarUploadBtn.addEventListener("click", triggerUploadPicker);
composerUploadBtn.addEventListener("click", triggerUploadPicker);
fileInput.addEventListener("change", handleFileSelected);

sidebarCollapseBtn.addEventListener("click", () => {
  layoutEl.classList.add("sidebar-collapsed");
  sidebarExpandBtn.classList.remove("hidden");
});

sidebarExpandBtn.addEventListener("click", () => {
  layoutEl.classList.remove("sidebar-collapsed");
  sidebarExpandBtn.classList.add("hidden");
});

openDocBtn.addEventListener("click", () => {
  const doc = activeDoc();
  if (doc && isPdf(doc)) {
    openPdfViewer(doc, state.activeViewerPage || 1);
  }
});

viewerCloseBtn.addEventListener("click", closeViewer);

messagesEl.addEventListener("scroll", updateScrollBottomBtn);
scrollBottomBtn.addEventListener("click", () => scrollToBottom(true));

questionInput.addEventListener("input", () => {
  autoResizeTextarea();
  updateSendButtonState();
});

questionInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    submitQuestion();
  }
});

chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  submitQuestion();
});

(async function init() {
  try {
    state.docs = await api("/documents");
    const initial = state.docs.find((d) => d.status === "ready") || state.docs[0] || null;
    await selectDocument(initial ? initial.id : null);
  } catch (err) {
    renderEmptyMessages(`Failed to load documents: ${err.message}`);
  }
})();
