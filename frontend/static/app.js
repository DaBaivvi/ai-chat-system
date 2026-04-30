let currentSessionId = null;
let isSending = false;

let activeCitations = [];
let activeCitationIndex = 0;
let activeCitationQuery = "";
let editingSessionId = null;

let isResizingCitationPanel = false;
let citationPanelWidth = null;

let isResizingCitationVertical = false;
let citationPanelTopHeight = null;

const chatBox = document.getElementById("chatBox");
const messageInput = document.getElementById("messageInput");
const sendBtn = document.getElementById("sendBtn");
const newChatBtn = document.getElementById("newChatBtn");
const sessionList = document.getElementById("sessionList");
const fileInput = document.getElementById("fileInput");
const documentList = document.getElementById("documentList");

const sidebar = document.getElementById("sidebar");
const sidebarToggleBtn = document.getElementById("sidebarToggleBtn");

const chatsTitle = document.getElementById("chatsTitle");
const documentsTitle = document.getElementById("documentsTitle");

const toolPlusBtn = document.getElementById("toolPlusBtn");
const toolMenu = document.getElementById("toolMenu");
const uploadMenuBtn = document.getElementById("uploadMenuBtn");


const citationPanel = document.getElementById("citationPanel");
const citationPanelTitle = document.getElementById("citationPanelTitle");
const citationPanelMeta = document.getElementById("citationPanelMeta");
const citationPanelList = document.getElementById("citationPanelList");
const citationPanelSnippet = document.getElementById("citationPanelSnippet");
const citationPdfFrame = document.getElementById("citationPdfFrame");
const citationPanelCounter = document.getElementById("citationPanelCounter");
const citationPrevBtn = document.getElementById("citationPrevBtn");
const citationNextBtn = document.getElementById("citationNextBtn");
const citationCloseBtn = document.getElementById("citationCloseBtn");
const citationResizeHandle = document.getElementById("citationResizeHandle");

const citationPanelTop = document.getElementById("citationPanelTop");
const citationPanelBottom = document.getElementById("citationPanelBottom");
const citationVerticalResizeHandle = document.getElementById("citationVerticalResizeHandle");

marked.setOptions({
  breaks: true,
  highlight: function (code, lang) {
    if (lang && hljs.getLanguage(lang)) {
      return hljs.highlight(code, { language: lang }).value;
    }
    return hljs.highlightAuto(code).value;
  }
});

function createSessionId() {
  return "session-" + Date.now();
}

function renderMarkdown(content) {
  return marked.parse(content || "");
}

function scrollToBottom() {
  chatBox.scrollTop = chatBox.scrollHeight;
}

function escapeHtml(text) {
  return (text || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function highlightQuery(text, query) {
  if (!query || !text) return escapeHtml(text);

  let escaped = escapeHtml(text);
  const keywords = query
    .split(/\s+/)
    .map((k) => k.trim())
    .filter((k) => k.length > 2);

  keywords.forEach((keyword) => {
    const escapedKeyword = keyword.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const regex = new RegExp(`(${escapedKeyword})`, "gi");
    escaped = escaped.replace(regex, "<mark>$1</mark>");
  });

  return escaped;
}

function getCitationPreviewText(citation) {
  return citation?.snippet || citation?.full_text || "";
}


function formatCitationHeaderLine(citation) {
  const parts = [];

  if (citation.page != null) {
    parts.push(`p.${citation.page}`);
  }

  if (citation.source_type) {
    parts.push(citation.source_type.replaceAll("_", " "));
  }

  if (citation.figure_id) {
    parts.push(citation.figure_id);
  }

  return parts.join(" · ");
}



function truncateText(text, maxLength = 140) {
  const normalized = (text || "").replace(/\s+/g, " ").trim();
  if (normalized.length <= maxLength) return normalized;
  return normalized.slice(0, maxLength).trim() + "...";
}

function joinBadgeText(items = [], maxItems = 4) {
  if (!items || items.length === 0) return "";
  return items.slice(0, maxItems).join(" · ");
}

function formatEvidenceMetaLine(citation) {
  const parts = [];

  if (citation.page != null) {
    parts.push(`p.${citation.page}`);
  }

  if (citation.source_type) {
    parts.push(citation.source_type.replaceAll("_", " "));
  }

  if (citation.figure_id) {
    parts.push(citation.figure_id);
  }

  return parts.join(" · ");
}

/* =========================
   Citation side panel logic
========================= */

function openCitationPanel(citations, query, startIndex = 0) {
  activeCitations = citations || [];
  activeCitationIndex = startIndex;
  activeCitationQuery = query || "";

  if (activeCitations.length === 0) return;

  applySavedCitationPanelWidth();
  applySavedCitationPanelTopHeight();

  citationPanel.classList.remove("hidden");
  renderCitationPanel();
}

function renderCitationList() {
  citationPanelList.innerHTML = "";

  activeCitations.forEach((citation, index) => {
    const item = document.createElement("button");
    item.type = "button";
    item.className = "citation-list-item";
    if (index === activeCitationIndex) {
      item.classList.add("active");
    }

    const preview = truncateText(getCitationPreviewText(citation), 140);
    const metaLine = formatEvidenceMetaLine(citation);
    const evidenceKind = joinBadgeText(citation.evidence_kind || [], 2);

    item.innerHTML = `
      <div class="citation-list-item-top">
        <span class="citation-list-item-index">Source ${index + 1}</span>
        <span class="citation-list-item-page">${escapeHtml(metaLine || "-")}</span>
      </div>
      <div class="citation-list-item-title">${escapeHtml(citation.title || "Untitled source")}</div>
      ${evidenceKind ? `<div class="citation-list-item-kind">${escapeHtml(evidenceKind)}</div>` : ""}
      <div class="citation-list-item-snippet">${escapeHtml(preview)}</div>
    `;

    item.addEventListener("click", () => {
      activeCitationIndex = index;
      renderCitationPanel();
    });

    citationPanelList.appendChild(item);
  });
}

function renderCitationPanel() {
  
  const citation = activeCitations[activeCitationIndex];

  if (!citation) return;
  
 
  citationPanelTitle.textContent = citation.title || "Citation";
  const headerLine = formatCitationHeaderLine(citation);
  
  const metaRows = [];

  if (headerLine) {
    metaRows.push(`<div><strong>Location:</strong> ${escapeHtml(headerLine)}</div>`);
  }

  if (citation.source) {
    metaRows.push(`<div><strong>Source:</strong> ${escapeHtml(citation.source)}</div>`);
  }

  if (citation.section) {
    metaRows.push(`<div><strong>Section:</strong> ${escapeHtml(citation.section)}</div>`);
  }

  if (citation.channels && citation.channels.length > 0) {
    metaRows.push(
      `<div><strong>Retrieval channels:</strong> ${escapeHtml(citation.channels.join(" + "))}</div>`
    );
  }

  if (citation.material_tags && citation.material_tags.length > 0) {
    metaRows.push(
      `<div><strong>Materials:</strong> ${escapeHtml(citation.material_tags.join(", "))}</div>`
    );
  }

  if (citation.parameter_tags && citation.parameter_tags.length > 0) {
    metaRows.push(
      `<div><strong>Parameters:</strong> ${escapeHtml(citation.parameter_tags.join(", "))}</div>`
    );
  }

  if (citation.result_tags && citation.result_tags.length > 0) {
    metaRows.push(
      `<div><strong>Results:</strong> ${escapeHtml(citation.result_tags.join(", "))}</div>`
    );
  }

  citationPanelMeta.innerHTML = metaRows.join("");

  citationPanelSnippet.innerHTML = highlightQuery(
    citation.full_text || citation.snippet || "",
    activeCitationQuery
  );

  citationPdfFrame.src = citation.pdf_url || "";

  citationPanelCounter.textContent = `${activeCitationIndex + 1} / ${activeCitations.length}`;
  citationPrevBtn.disabled = activeCitationIndex === 0;
  citationNextBtn.disabled = activeCitationIndex === activeCitations.length - 1;

  renderCitationList();
}

function showPrevCitation() {
  if (activeCitationIndex > 0) {
    activeCitationIndex -= 1;
    renderCitationPanel();
  }
}

function showNextCitation() {
  if (activeCitationIndex < activeCitations.length - 1) {
    activeCitationIndex += 1;
    renderCitationPanel();
  }
}

function closeCitationPanel() {
  citationPanel.classList.add("hidden");
}

function applySavedCitationPanelWidth() {
  if (window.innerWidth <= 960) {
    citationPanel.style.width = "";
    return;
  }

  const savedWidth = localStorage.getItem("citationPanelWidth");
  const parsedWidth = Number(savedWidth);

  console.log("saved citationPanelWidth =", savedWidth);

  if (!Number.isNaN(parsedWidth) && parsedWidth >= 420 && parsedWidth <= 980) {
    citationPanelWidth = parsedWidth;
    citationPanel.style.width = `${parsedWidth}px`;
  } else {
    citationPanelWidth = 620;
    citationPanel.style.width = "620px";
  }
}

function applySavedCitationPanelTopHeight() {
  if (window.innerWidth <= 960) {
    citationPanelTop.style.flex = "0 0 48%";
    return;
  }

  const savedHeight = localStorage.getItem("citationPanelTopHeight");
  const parsedHeight = Number(savedHeight);

  console.log("saved citationPanelTopHeight =", savedHeight);

  if (!Number.isNaN(parsedHeight) && parsedHeight >= 180) {
    citationPanelTopHeight = parsedHeight;
    citationPanelTop.style.flex = `0 0 ${parsedHeight}px`;
  } else {
    citationPanelTopHeight = 320;
    citationPanelTop.style.flex = "0 0 320px";
  }
}


function startCitationPanelResize(e) {
  if (window.innerWidth <= 960) return;

  isResizingCitationPanel = true;
  document.body.style.cursor = "col-resize";
  document.body.style.userSelect = "none";
  e.preventDefault();
}

function handleCitationPanelResize(e) {
  if (!isResizingCitationPanel) return;

  const viewportWidth = window.innerWidth;
  const nextWidth = viewportWidth - e.clientX;

  const minWidth = 420;
  const maxWidth = 980;
  const clampedWidth = Math.max(minWidth, Math.min(maxWidth, nextWidth));

  citationPanelWidth = clampedWidth;
  citationPanel.style.width = `${clampedWidth}px`;
}

function stopCitationPanelResize() {
  if (!isResizingCitationPanel) return;

  isResizingCitationPanel = false;
  document.body.style.cursor = "";
  document.body.style.userSelect = "";

  if (citationPanelWidth) {
    localStorage.setItem("citationPanelWidth", String(citationPanelWidth));
  }
}

function startCitationPanelResize(e) {
  if (window.innerWidth <= 960) return;

  isResizingCitationPanel = true;
  document.body.style.cursor = "col-resize";
  document.body.style.userSelect = "none";
  e.preventDefault();
}

function handleCitationPanelResize(e) {
  if (!isResizingCitationPanel) return;

  const viewportWidth = window.innerWidth;
  const nextWidth = viewportWidth - e.clientX;

  const minWidth = 420;
  const maxWidth = 980;
  const clampedWidth = Math.max(minWidth, Math.min(maxWidth, nextWidth));

  citationPanelWidth = clampedWidth;
  citationPanel.style.width = `${clampedWidth}px`;
  localStorage.setItem("citationPanelWidth", String(clampedWidth));
}

function stopCitationPanelResize() {
  if (!isResizingCitationPanel) return;

  isResizingCitationPanel = false;
  document.body.style.cursor = "";
  document.body.style.userSelect = "";

  if (citationPanelWidth) {
    localStorage.setItem("citationPanelWidth", String(citationPanelWidth));
  }
}

function startCitationVerticalResize(e) {
  if (window.innerWidth <= 960) return;

  isResizingCitationVertical = true;
  document.body.style.cursor = "row-resize";
  document.body.style.userSelect = "none";
  e.preventDefault();
}

function handleCitationVerticalResize(e) {
  if (!isResizingCitationVertical) return;

  const bodyRect = document.querySelector(".citation-panel-body").getBoundingClientRect();
  const relativeHeight = e.clientY - bodyRect.top;

  const minTopHeight = 180;
  const maxTopHeight = bodyRect.height - 150;

  const clampedHeight = Math.max(minTopHeight, Math.min(maxTopHeight, relativeHeight));

  citationPanelTopHeight = clampedHeight;
  citationPanelTop.style.flex = `0 0 ${clampedHeight}px`;
  localStorage.setItem("citationPanelTopHeight", String(clampedHeight));
}

function stopCitationVerticalResize() {
  if (!isResizingCitationVertical) return;

  isResizingCitationVertical = false;
  document.body.style.cursor = "";
  document.body.style.userSelect = "";

  if (citationPanelTopHeight) {
    localStorage.setItem("citationPanelTopHeight", String(citationPanelTopHeight));
  }
}

window.closeCitationPanel = closeCitationPanel;
window.showPrevCitation = showPrevCitation;
window.showNextCitation = showNextCitation;

/* =========================
   Citation trigger
========================= */

function createCitationTrigger(citations = [], query = "") {
  if (!citations || citations.length === 0) return null;

  const wrapper = document.createElement("div");
  wrapper.className = "citation-trigger-wrapper";

  const button = document.createElement("button");
  button.className = "citation-trigger";
  button.type = "button";
  button.innerHTML = `
    <span class="citation-trigger-icon">🔗</span>
    <span class="citation-trigger-label">Sources</span>
    <span class="citation-trigger-count">· ${citations.length}</span>
  `;

  button.addEventListener("click", () => {
    openCitationPanel(citations, query, 0);
  });

  wrapper.appendChild(button);
  return wrapper;
}

/* =========================
   Message rendering
========================= */

function appendMessage(role, content = "", citations = [], query = "") {
  const row = document.createElement("div");
  row.className = `message-row ${role}`;

  const bubble = document.createElement("div");
  bubble.className = `message ${role}`;

  if (role === "assistant") {
    bubble.innerHTML = renderMarkdown(content);
  } else {
    bubble.textContent = content;
  }

  row.appendChild(bubble);

  if (role === "assistant" && citations.length > 0) {
    const trigger = createCitationTrigger(citations, query);
    if (trigger) {
      bubble.appendChild(trigger);
    }
  }

  chatBox.appendChild(row);
  scrollToBottom();

  bubble.querySelectorAll("pre code").forEach((block) => {
    hljs.highlightElement(block);
  });

  return bubble;
}

function appendLoadingMessage() {
  const row = document.createElement("div");
  row.className = "message-row assistant";

  const bubble = document.createElement("div");
  bubble.className = "message assistant";
  bubble.textContent = "Qwen is thinking...";

  row.appendChild(bubble);
  chatBox.appendChild(row);
  scrollToBottom();

  return row;
}

function renderMessages(messages) {
  chatBox.innerHTML = "";

  for (const msg of messages) {
    if (msg.role === "system") continue;

    let citations = [];

    if (msg.meta_json) {
      try {
        const meta =
          typeof msg.meta_json === "string"
            ? JSON.parse(msg.meta_json)
            : msg.meta_json;

        citations = meta.citations || [];
      } catch (e) {
        citations = [];
      }
    }

    appendMessage(msg.role, msg.content, citations, "");
  }

  scrollToBottom();
}

/* =========================
   Sessions
========================= */

function createSessionItem(session) {
  const wrapper = document.createElement("div");
  wrapper.className = "session-item-wrapper";

  const item = document.createElement("div");
  item.className = "session-item";
  if (session.id === currentSessionId) {
    item.classList.add("active");
  }

  const title = document.createElement("div");
  title.className = "session-item-title";
  title.textContent = session.title || session.id;
  title.title = "Double click to rename";

  const deleteBtn = document.createElement("button");
  deleteBtn.className = "session-delete-btn";
  deleteBtn.type = "button";
  deleteBtn.title = "Delete chat";
  deleteBtn.setAttribute("aria-label", "Delete chat");
  deleteBtn.innerHTML = "🗑";

  deleteBtn.addEventListener("click", async (e) => {
    e.stopPropagation();
    const confirmed = window.confirm(`Delete "${session.title || session.id}"?`);
    if (!confirmed) return;
    await deleteSessionById(session.id);
  });

  title.addEventListener("dblclick", async (e) => {
    e.stopPropagation();
    await startRenameSession(session);
  });

  item.appendChild(title);
  item.appendChild(deleteBtn);

  item.addEventListener("click", async () => {
    currentSessionId = session.id;
    await loadSessions();
    await loadSessionMessages(session.id);
  });

  wrapper.appendChild(item);

  return wrapper;
}

async function fetchSessions() {
  const res = await fetch("/api/sessions");
  if (!res.ok) {
    throw new Error("Failed to load sessions");
  }
  const data = await res.json();
  return data.sessions || [];
}

async function loadSessions() {
  const sessions = await fetchSessions();
  sessionList.innerHTML = "";

  for (const session of sessions) {
    sessionList.appendChild(createSessionItem(session));
  }
}

async function loadSessionMessages(sessionId) {
  const res = await fetch(`/api/sessions/${sessionId}`);
  if (!res.ok) {
    throw new Error("Failed to load session messages");
  }

  const data = await res.json();
  renderMessages(data.messages || []);
}

async function renameSession(sessionId, title) {
  const normalizedTitle = (title || "").trim();
  if (!normalizedTitle) {
    throw new Error("Title cannot be empty");
  }

  const res = await fetch(`/api/sessions/${sessionId}`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify({
      title: normalizedTitle
    })
  });

  const data = await res.json();

  if (!res.ok) {
    throw new Error(data.detail || "Failed to rename session");
  }

  return data;
}

async function startRenameSession(session) {
  if (editingSessionId) return;

  editingSessionId = session.id;

  try {
    const nextTitle = window.prompt("Enter new chat title", session.title || "");
    if (nextTitle === null) return;

    const normalizedTitle = nextTitle.trim();
    if (!normalizedTitle) {
      alert("Title cannot be empty");
      return;
    }

    await renameSession(session.id, normalizedTitle);
    await loadSessions();
  } catch (error) {
    alert("Rename failed: " + error.message);
  } finally {
    editingSessionId = null;
  }
}

async function createNewSession() {
  currentSessionId = createSessionId();

  const res = await fetch("/api/sessions", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify({
      session_id: currentSessionId,
      title: "New Chat"
    })
  });

  if (!res.ok) {
    throw new Error("Failed to create session");
  }

  chatBox.innerHTML = "";
  closeCitationPanel();
  await loadSessions();
  messageInput.focus();
}

async function deleteSessionById(sessionId) {
  const res = await fetch(`/api/sessions/${sessionId}`, {
    method: "DELETE"
  });

  if (!res.ok) {
    alert("Failed to delete session");
    return;
  }

  if (currentSessionId === sessionId) {
    currentSessionId = null;
    chatBox.innerHTML = "";
    closeCitationPanel();
  }

  const sessions = await fetchSessions();
  sessionList.innerHTML = "";

  for (const session of sessions) {
    sessionList.appendChild(createSessionItem(session));
  }

  if (!currentSessionId && sessions.length > 0) {
    currentSessionId = sessions[0].id;
    await loadSessions();
    await loadSessionMessages(currentSessionId);
  }
}

/* =========================
   Chat
========================= */

async function sendMessage() {
  if (isSending) return;

  const text = messageInput.value.trim();
  if (!text) return;

  if (!currentSessionId) {
    await createNewSession();
  }

  appendMessage("user", text);
  messageInput.value = "";

  isSending = true;
  sendBtn.disabled = true;

  const loadingRow = appendLoadingMessage();

  try {
    const response = await fetch("/api/chat_json", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        session_id: currentSessionId,
        message: text
      })
    });

    const data = await response.json();

    loadingRow.remove();

    if (!response.ok || data.error) {
      appendMessage("assistant", "Request failed: " + (data.error || "Unknown error"));
    } else {
      appendMessage("assistant", data.answer || "", data.citations || [], text);
    }

    await loadSessions();
  } catch (error) {
    loadingRow.remove();
    appendMessage("assistant", "Request failed: " + error.message);
  } finally {
    isSending = false;
    sendBtn.disabled = false;
    messageInput.focus();
  }
}

/* =========================
   Documents
========================= */

async function loadDocuments() {
  const res = await fetch("/api/documents");
  if (!res.ok) {
    throw new Error("Failed to load documents");
  }

  const data = await res.json();
  documentList.innerHTML = "";

  for (const doc of data.documents || []) {
    const item = document.createElement("div");
    item.className = "document-item";
    item.textContent = doc.filename;
    documentList.appendChild(item);
  }
}

function toggleToolMenu() {
  toolMenu.classList.toggle("hidden");
}

function closeToolMenu() {
  toolMenu.classList.add("hidden");
}

uploadMenuBtn.onclick = () => {
  closeToolMenu();
  fileInput.click();
};

fileInput.onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;

  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await fetch("/api/documents/upload", {
      method: "POST",
      body: formData
    });

    if (!res.ok) {
      throw new Error("Upload failed");
    }

    await loadDocuments();
  } catch (error) {
    alert("Upload failed: " + error.message);
  } finally {
    fileInput.value = "";
  }
};

/* =========================
   Events
========================= */

newChatBtn.onclick = async () => {
  try {
    await createNewSession();
  } catch (error) {
    alert(error.message);
  }
};

sidebarToggleBtn.onclick = () => {
  sidebar.classList.toggle("collapsed");
  const isCollapsed = sidebar.classList.contains("collapsed");
  localStorage.setItem("sidebarCollapsed", isCollapsed ? "1" : "0");
};

chatsTitle?.addEventListener("click", () => {
  sessionList.classList.toggle("hidden");
});

documentsTitle?.addEventListener("click", () => {
  documentList.classList.toggle("hidden");
});

messageInput.addEventListener("keydown", function (e) {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
});

sendBtn.onclick = sendMessage;
toolPlusBtn.onclick = toggleToolMenu;
citationCloseBtn.onclick = closeCitationPanel;
citationPrevBtn.onclick = showPrevCitation;
citationNextBtn.onclick = showNextCitation;

citationResizeHandle.addEventListener("mousedown", startCitationPanelResize);
citationVerticalResizeHandle.addEventListener("mousedown", startCitationVerticalResize);

document.addEventListener("mousemove", (e) => {
  handleCitationPanelResize(e);
  handleCitationVerticalResize(e);
});

document.addEventListener("mouseup", () => {
  stopCitationPanelResize();
  stopCitationVerticalResize();
});

window.addEventListener("resize", () => {
  if (window.innerWidth <= 960) {
    citationPanel.style.width = "";
    citationPanelTop.style.flex = "0 0 48%";
  } else {
    applySavedCitationPanelWidth();
    applySavedCitationPanelTopHeight();
  }
});

document.addEventListener("click", (e) => {
  const clickedInsideMenu = toolMenu.contains(e.target);
  const clickedPlus = toolPlusBtn.contains(e.target);

  if (!clickedInsideMenu && !clickedPlus) {
    closeToolMenu();
  }
});

/* =========================
   Init
========================= */

async function init() {
  try {
    const savedSidebarState = localStorage.getItem("sidebarCollapsed");
    if (savedSidebarState === "1") {
      sidebar.classList.add("collapsed");
    }

    applySavedCitationPanelWidth();
    applySavedCitationPanelTopHeight();
    messageInput.placeholder = "Ask Qwen";

    await loadSessions();
    await loadDocuments();

    const sessions = await fetchSessions();

    if (sessions.length > 0) {
      currentSessionId = sessions[0].id;
      await loadSessions();
      await loadSessionMessages(currentSessionId);
    }
  } catch (error) {
    console.error(error);
  }
}

init();