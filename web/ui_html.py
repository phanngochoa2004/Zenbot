"""Embedded HTML for the OptiBot Web UI (ensures reliable bundling on serverless platforms)."""

INDEX_HTML = r'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>OptiBot</title>
  <style>
    :root {
      --green-600: #16a34a;
      --green-700: #15803d;
      --green-50: #f0fdf4;
      --green-100: #dcfce7;
      --slate-900: #0f172a;
      --slate-700: #334155;
      --slate-500: #64748b;
      --slate-200: #e2e8f0;
      --slate-100: #f1f5f9;
      --slate-50: #f8fafc;
      --white: #ffffff;
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }

    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background: var(--slate-100);
      color: var(--slate-900);
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 20px;
    }

    .chat-card {
      width: 100%;
      max-width: 460px;
      height: min(85vh, 680px);
      background: var(--white);
      border-radius: 16px;
      border: 1px solid var(--slate-200);
      box-shadow: 0 16px 40px rgba(15, 23, 42, 0.08);
      display: flex;
      flex-direction: column;
      overflow: hidden;
    }

    /* Header */
    .header {
      background: var(--green-600);
      color: var(--white);
      padding: 14px 18px;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 10px;
    }

    .avatar {
      width: 34px;
      height: 34px;
      border-radius: 50%;
      background: rgba(255, 255, 255, 0.2);
      display: grid;
      place-items: center;
      font-size: 18px;
    }

    .brand h1 {
      font-size: 16px;
      font-weight: 700;
    }

    .btn-new {
      background: rgba(255, 255, 255, 0.18);
      color: var(--white);
      border: none;
      border-radius: 8px;
      padding: 6px 10px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      transition: background 0.15s;
    }

    .btn-new:hover { background: rgba(255, 255, 255, 0.3); }

    /* Support banner */
    .support-banner {
      background: var(--green-50);
      border-bottom: 1px solid var(--green-100);
      padding: 8px 18px;
      font-size: 12px;
      color: var(--slate-700);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }

    .support-banner a {
      color: var(--green-700);
      font-weight: 600;
      text-decoration: none;
    }

    .support-banner a:hover { text-decoration: underline; }

    /* Messages */
    .messages {
      flex: 1;
      overflow-y: auto;
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 14px;
      background: var(--slate-50);
    }

    .msg-row {
      display: flex;
      flex-direction: column;
      max-width: 88%;
    }

    .msg-row.user {
      align-self: flex-end;
      align-items: flex-end;
    }

    .msg-row.bot {
      align-self: flex-start;
      align-items: flex-start;
    }

    .bubble {
      padding: 10px 14px;
      border-radius: 14px;
      font-size: 14px;
      line-height: 1.5;
      word-break: break-word;
    }

    .msg-row.user .bubble {
      background: var(--green-600);
      color: var(--white);
      border-bottom-right-radius: 4px;
    }

    .msg-row.bot .bubble {
      background: var(--white);
      color: var(--slate-900);
      border: 1px solid var(--slate-200);
      border-bottom-left-radius: 4px;
    }

    .bubble ul {
      margin: 6px 0 6px 18px;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }

    .bubble p + p { margin-top: 6px; }

    .bubble code {
      background: var(--slate-100);
      padding: 1px 5px;
      border-radius: 4px;
      font-size: 12.5px;
    }

    .bubble a {
      color: var(--green-700);
      font-weight: 600;
      text-decoration: underline;
    }

    .meta-row {
      margin-top: 4px;
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: 11px;
      color: var(--slate-500);
    }

    .fb-btn {
      background: transparent;
      border: none;
      padding: 2px 4px;
      font-size: 12px;
      cursor: pointer;
      color: var(--slate-500);
      opacity: 0.75;
    }

    .fb-btn:hover:not(:disabled) { opacity: 1; }
    .fb-btn.active { color: var(--green-700); opacity: 1; }

    /* Suggestions */
    .suggestions {
      padding: 10px 16px 4px;
      background: var(--white);
      border-top: 1px solid var(--slate-200);
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }

    .pill {
      background: var(--green-50);
      color: var(--green-700);
      border: 1px solid var(--green-100);
      border-radius: 999px;
      padding: 5px 11px;
      font-size: 12px;
      font-weight: 500;
      cursor: pointer;
      transition: all 0.15s;
    }

    .pill:hover {
      background: var(--green-100);
      border-color: var(--green-600);
    }

    /* Composer */
    .composer {
      padding: 10px 16px 14px;
      background: var(--white);
      display: flex;
      gap: 8px;
      align-items: center;
    }

    .composer input {
      flex: 1;
      padding: 10px 13px;
      border: 1px solid var(--slate-200);
      border-radius: 10px;
      font-size: 14px;
      outline: none;
    }

    .composer input:focus { border-color: var(--green-600); }

    .composer button {
      background: var(--green-600);
      color: var(--white);
      border: none;
      border-radius: 10px;
      padding: 10px 16px;
      font-size: 14px;
      font-weight: 600;
      cursor: pointer;
    }

    .composer button:hover:not(:disabled) { background: var(--green-700); }
    .composer button:disabled { opacity: 0.5; cursor: not-allowed; }

    .typing {
      font-style: italic;
      color: var(--slate-500);
      font-size: 13px;
    }
  </style>
</head>
<body>
  <div class="chat-card">
    <header class="header">
      <div class="brand">
        <div class="avatar" aria-hidden="true">🤖</div>
        <h1>OptiBot</h1>
      </div>
      <button class="btn-new" id="newChatBtn" type="button">+ New Chat</button>
    </header>

    <div class="support-banner">
      <span>Contact Support Team: <a href="mailto:support@optisigns.com">support@optisigns.com</a></span>
      <span>Mon–Fri 7AM–7PM CDT</span>
    </div>

    <main class="messages" id="messages"></main>

    <div class="suggestions">
      <button class="pill" data-q="How do I add a YouTube video?">How do I add a YouTube video?</button>
      <button class="pill" data-q="How does caching work?">How does caching work?</button>
      <button class="pill" data-q="How do I create a playlist?">How do I create a playlist?</button>
    </div>

    <form class="composer" id="chatForm">
      <input
        id="chatInput"
        type="text"
        placeholder="Ask me anything..."
        maxlength="2000"
        autocomplete="off"
        required
      />
      <button id="sendBtn" type="submit">Send</button>
    </form>
  </div>

  <script>
    const messagesEl = document.getElementById("messages");
    const chatForm = document.getElementById("chatForm");
    const chatInput = document.getElementById("chatInput");
    const sendBtn = document.getElementById("sendBtn");
    const newChatBtn = document.getElementById("newChatBtn");

    let history = [];
    let isLoading = false;

    function escapeHtml(str) {
      return str
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function formatInline(text) {
      let safe = escapeHtml(text);
      safe = safe.replace(
        /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,
        '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>'
      );
      safe = safe.replace(
        /(^|[\s(])(https?:\/\/[^\s<)]+)/g,
        '$1<a href="$2" target="_blank" rel="noopener noreferrer">$2</a>'
      );
      safe = safe.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
      safe = safe.replace(/`([^`]+)`/g, "<code>$1</code>");
      return safe;
    }

    function renderMarkdown(md) {
      const lines = md.split(/\r?\n/);
      let html = "";
      let inList = false;

      for (const rawLine of lines) {
        const line = rawLine.trim();
        if (!line) {
          if (inList) { html += "</ul>"; inList = false; }
          continue;
        }
        const bulletMatch = line.match(/^[-*•]\s+(.*)$/);
        if (bulletMatch) {
          if (!inList) { html += "<ul>"; inList = true; }
          html += `<li>${formatInline(bulletMatch[1])}</li>`;
        } else {
          if (inList) { html += "</ul>"; inList = false; }
          html += `<p>${formatInline(line)}</p>`;
        }
      }
      if (inList) html += "</ul>";
      return html || `<p>${escapeHtml(md)}</p>`;
    }

    function nowTime() {
      return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    }

    function appendMessage(role, text, showFeedback = false) {
      const row = document.createElement("div");
      row.className = `msg-row ${role}`;

      const bubble = document.createElement("div");
      bubble.className = "bubble";
      bubble.innerHTML = role === "bot" ? renderMarkdown(text) : `<p>${escapeHtml(text)}</p>`;
      row.appendChild(bubble);

      const metaRow = document.createElement("div");
      metaRow.className = "meta-row";
      if (role === "bot" && showFeedback) {
        metaRow.innerHTML = `
          <span>${nowTime()}</span>
          <button class="fb-btn" type="button" title="Helpful">👍</button>
          <button class="fb-btn" type="button" title="Not helpful">👎</button>
        `;
        metaRow.querySelectorAll(".fb-btn").forEach((btn) => {
          btn.addEventListener("click", () => {
            btn.classList.add("active");
            metaRow.querySelectorAll(".fb-btn").forEach((b) => (b.disabled = true));
          });
        });
      } else {
        metaRow.textContent = nowTime();
      }
      row.appendChild(metaRow);

      messagesEl.appendChild(row);
      messagesEl.scrollTop = messagesEl.scrollHeight;
    }

    function resetChat() {
      history = [];
      messagesEl.innerHTML = "";
      appendMessage(
        "bot",
        "Hi! I'm OptiBot, your AI assistant for OptiSigns. How can I help you today?"
      );
    }

    async function sendMessage(text) {
      const trimmed = text.trim();
      if (!trimmed || isLoading) return;

      isLoading = true;
      sendBtn.disabled = true;
      chatInput.value = "";

      appendMessage("user", trimmed);

      const typingRow = document.createElement("div");
      typingRow.className = "msg-row bot";
      typingRow.innerHTML = '<div class="bubble typing">Searching articles...</div>';
      messagesEl.appendChild(typingRow);
      messagesEl.scrollTop = messagesEl.scrollHeight;

      try {
        const res = await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: trimmed, history }),
        });
        const data = await res.json();
        typingRow.remove();
        if (!res.ok) throw new Error(data.detail || "Request failed");

        appendMessage("bot", data.answer, true);
        history.push({ role: "user", text: trimmed });
        history.push({ role: "model", text: data.answer });
      } catch (err) {
        typingRow.remove();
        appendMessage("bot", `Sorry, something went wrong: ${err.message}`);
      } finally {
        isLoading = false;
        sendBtn.disabled = false;
        chatInput.focus();
      }
    }

    chatForm.addEventListener("submit", (e) => {
      e.preventDefault();
      sendMessage(chatInput.value);
    });

    document.querySelectorAll(".pill").forEach((pill) => {
      pill.addEventListener("click", () => sendMessage(pill.dataset.q));
    });

    newChatBtn.addEventListener("click", resetChat);

    resetChat();
  </script>
</body>
</html>
'''

