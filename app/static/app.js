(() => {
  const MAX_HISTORY_TURNS = 10;
  const MAX_CHARS = 1000;

  const state = {
    cv: null,
    history: [],
    sending: false,
  };

  const els = {
    badge: document.getElementById("cv-badge"),
    name: document.getElementById("cv-name"),
    headline: document.getElementById("cv-headline"),
    location: document.getElementById("cv-location"),
    email: document.getElementById("cv-email"),
    availability: document.getElementById("cv-availability"),
    links: document.getElementById("cv-links"),
    sections: document.getElementById("cv-sections"),
    printBtn: document.getElementById("print-btn"),
    clearBtn: document.getElementById("clear-chat-btn"),
    quickPrompts: document.getElementById("quick-prompts"),
    messages: document.getElementById("chat-messages"),
    form: document.getElementById("chat-form"),
    input: document.getElementById("chat-input"),
    counter: document.getElementById("char-counter"),
    sendBtn: document.getElementById("send-btn"),
  };

  function escapeHtml(text) {
    return String(text)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function formatInline(text) {
    const escaped = escapeHtml(text);
    return escaped
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");
  }

  function renderRichText(text) {
    const lines = String(text || "").split(/\r?\n/);
    const htmlParts = [];
    let inList = false;

    for (const rawLine of lines) {
      const line = rawLine.trim();
      const bulletMatch = line.match(/^[-*•]\s+(.*)$/);
      if (bulletMatch) {
        if (!inList) {
          htmlParts.push("<ul>");
          inList = true;
        }
        htmlParts.push(`<li>${formatInline(bulletMatch[1])}</li>`);
      } else {
        if (inList) {
          htmlParts.push("</ul>");
          inList = false;
        }
        if (line) {
          htmlParts.push(`<p>${formatInline(line)}</p>`);
        }
      }
    }

    if (inList) {
      htmlParts.push("</ul>");
    }

    return htmlParts.join("") || `<p>${escapeHtml(text)}</p>`;
  }

  function createEl(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = text;
    return el;
  }

  function renderCv(cv) {
    state.cv = cv;
    document.title = `${cv.name || "CV"} — Interactive CV & Resume Assistant`;

    els.badge.textContent = cv.badge || "CV PROFILE";
    els.name.textContent = cv.name || "";
    els.headline.textContent = cv.headline || "";
    els.location.textContent = cv.location || "";

    if (cv.email) {
      els.email.textContent = cv.email;
      els.email.href = `mailto:${cv.email}`;
    } else {
      els.email.textContent = "";
      els.email.removeAttribute("href");
    }

    els.availability.textContent = cv.availability || "";

    els.links.innerHTML = "";
    (cv.links || []).forEach((link) => {
      if (!link || !link.url) return;
      const a = createEl("a", "", link.label || link.url);
      a.href = link.url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      els.links.appendChild(a);
    });

    els.sections.innerHTML = "";

    // Summary
    if (cv.summary) {
      const sec = createEl("section", "cv-section");
      sec.appendChild(createEl("h2", "cv-section-title", "Özet"));
      sec.appendChild(createEl("p", "cv-summary", cv.summary));
      els.sections.appendChild(sec);
    }

    // Experience
    if (Array.isArray(cv.experience) && cv.experience.length) {
      const sec = createEl("section", "cv-section");
      sec.appendChild(createEl("h2", "cv-section-title", "Deneyim"));

      cv.experience.forEach((item) => {
        const entry = createEl("article", "entry");
        const head = createEl("div", "entry-head");
        head.appendChild(createEl("h3", "entry-title", item.role || ""));
        head.appendChild(createEl("span", "entry-period", item.period || ""));
        entry.appendChild(head);

        const subParts = [item.organization, item.location].filter(Boolean);
        if (subParts.length) {
          entry.appendChild(createEl("p", "entry-sub", subParts.join(" · ")));
        }

        if (Array.isArray(item.highlights) && item.highlights.length) {
          const ul = createEl("ul", "entry-list");
          item.highlights.forEach((h) => ul.appendChild(createEl("li", "", h)));
          entry.appendChild(ul);
        }

        sec.appendChild(entry);
      });

      els.sections.appendChild(sec);
    }

    // Projects
    if (Array.isArray(cv.projects) && cv.projects.length) {
      const sec = createEl("section", "cv-section");
      sec.appendChild(createEl("h2", "cv-section-title", "Projeler"));

      cv.projects.forEach((proj) => {
        const entry = createEl("article", "entry");
        const head = createEl("div", "entry-head");
        head.appendChild(createEl("h3", "entry-title", proj.name || ""));
        head.appendChild(createEl("span", "entry-period", proj.period || ""));
        entry.appendChild(head);

        if (proj.description) {
          entry.appendChild(createEl("p", "entry-desc", proj.description));
        }

        if (Array.isArray(proj.tech) && proj.tech.length) {
          const pills = createEl("div", "pill-row");
          proj.tech.forEach((t) => pills.appendChild(createEl("span", "pill", t)));
          entry.appendChild(pills);
        }

        if (Array.isArray(proj.highlights) && proj.highlights.length) {
          const ul = createEl("ul", "entry-list");
          proj.highlights.forEach((h) => ul.appendChild(createEl("li", "", h)));
          entry.appendChild(ul);
        }

        sec.appendChild(entry);
      });

      els.sections.appendChild(sec);
    }

    // Education
    if (Array.isArray(cv.education) && cv.education.length) {
      const sec = createEl("section", "cv-section");
      sec.appendChild(createEl("h2", "cv-section-title", "Eğitim"));

      cv.education.forEach((edu) => {
        const entry = createEl("article", "entry");
        const head = createEl("div", "entry-head");
        head.appendChild(createEl("h3", "entry-title", edu.degree || ""));
        head.appendChild(createEl("span", "entry-period", edu.period || ""));
        entry.appendChild(head);

        const subParts = [edu.institution, edu.location, edu.gpa ? `GPA: ${edu.gpa}` : ""].filter(Boolean);
        if (subParts.length) {
          entry.appendChild(createEl("p", "entry-sub", subParts.join(" · ")));
        }

        if (Array.isArray(edu.coursework) && edu.coursework.length) {
          const pills = createEl("div", "pill-row");
          edu.coursework.forEach((c) => pills.appendChild(createEl("span", "pill", c)));
          entry.appendChild(pills);
        }

        sec.appendChild(entry);
      });

      els.sections.appendChild(sec);
    }

    // Activities & Community
    if (Array.isArray(cv.activities) && cv.activities.length) {
      const sec = createEl("section", "cv-section");
      sec.appendChild(createEl("h2", "cv-section-title", "Sektör Etkinlikleri & Topluluk"));

      cv.activities.forEach((act) => {
        const entry = createEl("article", "entry");
        const head = createEl("div", "entry-head");
        head.appendChild(createEl("h3", "entry-title", act.name || ""));
        head.appendChild(createEl("span", "entry-period", act.period || ""));
        entry.appendChild(head);

        if (act.description) {
          entry.appendChild(createEl("p", "entry-desc", act.description));
        }

        sec.appendChild(entry);
      });

      els.sections.appendChild(sec);
    }

    // Skills
    if (cv.skills && typeof cv.skills === "object") {
      const entries = Object.entries(cv.skills);
      if (entries.length) {
        const sec = createEl("section", "cv-section");
        sec.appendChild(createEl("h2", "cv-section-title", "Teknik Beceriler & Diller"));
        const grid = createEl("div", "skills-grid");

        entries.forEach(([category, values]) => {
          const row = createEl("div", "skill-group");
          row.appendChild(createEl("span", "skill-label", `${category}:`));
          row.appendChild(
            createEl("span", "skill-values", Array.isArray(values) ? values.join(", ") : String(values))
          );
          grid.appendChild(row);
        });

        sec.appendChild(grid);
        els.sections.appendChild(sec);
      }
    }

    // Quick Prompts
    renderQuickPrompts(cv.quick_prompts || []);
  }

  function renderQuickPrompts(prompts) {
    els.quickPrompts.innerHTML = "";
    prompts.forEach((item) => {
      if (!item || !item.label || !item.prompt) return;
      const btn = createEl("button", "prompt-chip", item.label);
      btn.type = "button";
      btn.addEventListener("click", () => {
        if (state.sending) return;
        sendMessage(item.prompt);
      });
      els.quickPrompts.appendChild(btn);
    });
  }

  function appendMessage(role, content, { model = "", isError = false } = {}) {
    const wrapper = createEl("div", `message ${role}${isError ? " error" : ""}`);
    const bubble = createEl("div", "bubble");

    if (role === "assistant" && !isError) {
      bubble.innerHTML = renderRichText(content);
    } else {
      bubble.textContent = content;
    }

    wrapper.appendChild(bubble);

    if (model) {
      wrapper.appendChild(createEl("span", "model-tag", model));
    }

    els.messages.appendChild(wrapper);
    els.messages.scrollTop = els.messages.scrollHeight;
    return wrapper;
  }

  function appendTypingIndicator() {
    const wrapper = createEl("div", "message assistant");
    const bubble = createEl("div", "bubble");
    bubble.innerHTML = '<span class="typing-dots" aria-label="Assistant is typing"><span></span><span></span><span></span></span>';
    wrapper.appendChild(bubble);
    els.messages.appendChild(wrapper);
    els.messages.scrollTop = els.messages.scrollHeight;
    return wrapper;
  }

  function showWelcomeMessage() {
    els.messages.innerHTML = "";
    const candidateName = state.cv?.name || "this candidate";
    appendMessage(
      "assistant",
      `Merhaba! ${candidateName} için yapay zeka destekli CV asistanıyım. Deneyim, Itera, projeler, teknik beceriler veya eğitim hakkında Türkçe ya da İngilizce soru sorabilirsiniz.`
    );
  }

  function setBusy(busy) {
    state.sending = busy;
    els.sendBtn.disabled = busy;
    els.input.disabled = busy;
    els.quickPrompts.querySelectorAll("button").forEach((btn) => {
      btn.disabled = busy;
    });
  }

  function updateCounter() {
    els.counter.textContent = `${els.input.value.length} / ${MAX_CHARS}`;
  }

  async function sendMessage(rawText) {
    const text = rawText.trim();
    if (!text || state.sending) return;

    appendMessage("user", text);
    els.input.value = "";
    updateCounter();
    setBusy(true);

    const typingNode = appendTypingIndicator();
    const recentHistory = state.history.slice(-MAX_HISTORY_TURNS);

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: text,
          history: recentHistory,
        }),
      });

      let payload = null;
      try {
        payload = await res.json();
      } catch {
        payload = null;
      }

      typingNode.remove();

      if (!res.ok) {
        const detail = payload?.detail || `Request failed (HTTP ${res.status}).`;
        appendMessage("assistant", detail, { isError: true });
        return;
      }

      const reply = payload?.reply || "No reply returned.";
      const modelLabel = payload?.cached ? `${payload.model} · cached` : (payload?.model || "");
      appendMessage("assistant", reply, { model: modelLabel });

      state.history.push({ role: "user", content: text });
      state.history.push({ role: "assistant", content: reply });
      if (state.history.length > MAX_HISTORY_TURNS) {
        state.history = state.history.slice(-MAX_HISTORY_TURNS);
      }
    } catch {
      typingNode.remove();
      appendMessage(
        "assistant",
        "Network error while contacting the assistant. Please try again.",
        { isError: true }
      );
    } finally {
      setBusy(false);
      els.input.focus();
    }
  }

  // Event bindings
  els.printBtn.addEventListener("click", () => window.print());

  els.clearBtn.addEventListener("click", () => {
    state.history = [];
    showWelcomeMessage();
    els.input.focus();
  });

  els.input.addEventListener("input", updateCounter);

  els.input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      els.form.requestSubmit();
    }
  });

  els.form.addEventListener("submit", (event) => {
    event.preventDefault();
    sendMessage(els.input.value);
  });

  // Bootstrap
  async function init() {
    try {
      const res = await fetch("/api/cv");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      renderCv(data);
    } catch {
      els.name.textContent = "Unable to load CV";
      els.headline.textContent = "Please refresh the page or check the server logs.";
    } finally {
      showWelcomeMessage();
      updateCounter();
    }
  }

  init();
})();
