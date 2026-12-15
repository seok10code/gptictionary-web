(() => {
    const form = document.getElementById("chat-form");
    const messages = document.getElementById("chat-messages");
    const status = document.getElementById("chat-status");
    const input = form.elements.question;
    const button = form.querySelector("button");
    const shell = form.closest(".chat-shell");
    const historyList = document.getElementById("chat-history-list");
    const embedded = form.dataset.embedded === "true";
    function updatePanelLocation() {
        if (!embedded) return;
        try {
            sessionStorage.setItem("gptictionary.chatPanelConversation", form.dataset.conversation);
        } catch {
            // The chat still works when browser storage is disabled.
        }
    }
    updatePanelLocation();
    const historyTab = historyList.closest("details");
    const mobileLayout = window.matchMedia("(max-width: 900px) and (any-pointer: coarse)");
    if (mobileLayout.matches) historyTab.open = false;

    let historySwipe = null;
    document.addEventListener("touchstart", (event) => {
        historySwipe = null;
        if (!mobileLayout.matches || historyTab.open || event.touches.length !== 1) return;
        if (!event.target.closest(".chat-shell, .chat-rail")) return;
        if (event.target.closest("input, textarea, select, button, a, [contenteditable]")) return;

        const touch = event.touches[0];
        // Accept swipes starting anywhere in the left half of the chat.
        if (touch.clientX > window.innerWidth / 2) return;
        historySwipe = { id: touch.identifier, x: touch.clientX, y: touch.clientY };
    }, { passive: true });

    document.addEventListener("touchcancel", () => {
        historySwipe = null;
    }, { passive: true });

    document.addEventListener("touchend", (event) => {
        const start = historySwipe;
        historySwipe = null;
        if (!start || !mobileLayout.matches || event.touches.length) return;

        const touch = Array.from(event.changedTouches).find((item) => item.identifier === start.id);
        if (!touch) return;
        const horizontal = touch.clientX - start.x;
        const vertical = Math.abs(touch.clientY - start.y);
        if (horizontal < 48 || horizontal < vertical * 1.5) return;

        historyTab.open = true;
        const summary = historyTab.querySelector("summary");
        const top = summary.getBoundingClientRect().top;
        if (top < 0 || top >= window.innerHeight) summary.scrollIntoView({ block: "nearest" });
    }, { passive: true });

    function resizeInput() {
        input.style.height = "auto";
        input.style.height = input.scrollHeight + "px";
    }

    input.addEventListener("input", resizeInput);
    input.addEventListener("keydown", (key) => {
        if (key.key !== "Enter" || key.shiftKey || key.isComposing || key.keyCode === 229) return;
        key.preventDefault();
        if (!button.disabled && input.value.trim()) form.requestSubmit();
    });

    async function ensureConversation() {
        if (form.dataset.conversation) return;
        const response = await fetch("/chat/new", {
            method: "POST",
            headers: {"Accept": "application/json"},
        });
        if (response.redirected) throw new Error("로그인한 뒤 다시 보내 주세요.");
        if (!response.ok) throw new Error("새 대화를 열지 못했어요.");
        const {id} = await response.json();
        form.dataset.conversation = id;
        history.replaceState(null, "", "/chat/" + id + (embedded ? "?panel=1" : ""));
        updatePanelLocation();
    }

    function addHistoryLink(question) {
        const path = "/chat/" + form.dataset.conversation + (embedded ? "?panel=1" : "");
        if (Array.from(historyList.querySelectorAll("a")).some(link =>
            link.getAttribute("href") === path
        )) return;
        const link = document.createElement("a");
        link.href = path;
        const label = document.createElement("span");
        label.textContent = Array.from(question.split("\n")[0]).slice(0, 100).join("");
        link.title = label.textContent;
        link.append(label);
        const newChat = document.querySelector('.chat-new-link[aria-current="page"]');
        if (newChat) newChat.removeAttribute("aria-current");
        link.setAttribute("aria-current", "page");
        historyList.prepend(link);
    }

    function linkStudyRecords(message) {
        const lines = message.textContent.split("\n");
        if (!lines.some(line => /^\/(?:notes\/\d+|words\?keyword=[^\s]+)$/.test(line))) return;
        message.replaceChildren();
        for (const [index, line] of lines.entries()) {
            if (index) message.append("\n");
            if (!/^\/(?:notes\/\d+|words\?keyword=[^\s]+)$/.test(line)) {
                message.append(line);
                continue;
            }
            const link = document.createElement("a");
            link.href = line;
            if (embedded) {
                link.target = "_blank";
                link.rel = "noopener";
            }
            link.textContent = line.startsWith("/notes/") ? "노트 열기" : "단어장 열기";
            message.append(link);
        }
    }

    async function copyText(text) {
        if (navigator.clipboard?.writeText) {
            try {
                await navigator.clipboard.writeText(text);
                return;
            } catch {
                // The selection fallback also supports private NAS pages served over HTTP.
            }
        }
        const selection = document.createElement("textarea");
        const previousFocus = document.activeElement;
        selection.value = text;
        selection.className = "chat-copy-buffer";
        document.body.append(selection);
        try {
            selection.select();
            if (!document.execCommand("copy")) throw new Error("Clipboard unavailable");
        } finally {
            selection.remove();
            previousFocus?.focus();
        }
    }

    function addCopyButton(message) {
        const text = message.textContent;
        const kind = message.classList.contains("chat-question") ? "질문" : "답변";
        const button = document.createElement("button");
        button.type = "button";
        button.className = "chat-copy";
        button.title = kind + " 복사";
        button.setAttribute("aria-label", kind + " 복사");
        button.addEventListener("click", async () => {
            try {
                await copyText(text);
                status.textContent = kind + "을 복사했어요.";
            } catch {
                status.textContent = "복사하지 못했어요.";
            }
        });
        message.after(button);
    }

    messages.querySelectorAll(".chat-question, .chat-answer").forEach(message => {
        addCopyButton(message);
        if (message.classList.contains("chat-answer")) linkStudyRecords(message);
    });

    function appendMessage(kind, text) {
        const message = document.createElement("p");
        message.className = kind;
        message.textContent = text;
        messages.append(message);
        return message;
    }

    function requestId() {
        const bytes = crypto.getRandomValues(new Uint8Array(16));
        bytes[6] = (bytes[6] & 15) | 64;
        bytes[8] = (bytes[8] & 63) | 128;
        const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
        return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16),
            hex.slice(16, 20), hex.slice(20)].join("-");
    }

    messages.scrollTop = messages.scrollHeight;
    form.addEventListener("submit", async (submit) => {
        submit.preventDefault();
        const draft = input.value;
        const question = draft.trim();
        if (!question || button.disabled) return;

        shell.classList.remove("chat-welcome");
        button.disabled = true;
        input.readOnly = true;
        input.value = "";
        resizeInput();
        status.textContent = "답변 생성 중…";
        const sent = appendMessage("chat-question", question);
        const reply = appendMessage("chat-answer", "");
        messages.scrollTop = messages.scrollHeight;
        let saved = false;

        try {
            await ensureConversation();
            const response = await fetch("/api/chat/" + form.dataset.conversation + "/turns", {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({question, request_id: requestId()}),
            });
            if (response.redirected) throw new Error("로그인한 뒤 다시 보내 주세요.");
            if (!response.ok) {
                const error = await response.json();
                throw new Error(typeof error.detail === "string" ? error.detail : "질문을 보내지 못했어요.");
            }

            const reader = response.body.getReader();
            const decoder = new TextDecoder();
            let buffer = "";
            try {
                while (true) {
                    const {value, done} = await reader.read();
                    if (done) break;
                    buffer += decoder.decode(value, {stream: true});
                    const frames = buffer.split("\n\n");
                    buffer = frames.pop();
                    for (const frame of frames) {
                        const data = JSON.parse(frame.slice(6));
                        if (data.kind === "delta") reply.append(data.text);
                        if (data.kind === "saved") saved = true;
                        if (data.kind === "error") throw new Error(data.text);
                    }
                    messages.scrollTop = messages.scrollHeight;
                }
            } finally {
                reader.releaseLock();
            }
            if (!saved) throw new Error("저장을 확인할 수 없어요. 새로고침해 주세요.");
            addCopyButton(sent);
            addCopyButton(reply);
            linkStudyRecords(reply);
            addHistoryLink(question);
            status.textContent = "대화 저장됨";
        } catch (error) {
            if (!saved) {
                input.value = draft;
                resizeInput();
                reply.remove();
                sent.remove();
                if (!messages.children.length) shell.classList.add("chat-welcome");
            }
            status.textContent = error.message;
        } finally {
            button.disabled = false;
            input.readOnly = false;
            input.focus();
        }
    });
})();
