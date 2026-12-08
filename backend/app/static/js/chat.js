(() => {
    const form = document.getElementById("chat-form");
    const messages = document.getElementById("chat-messages");
    const status = document.getElementById("chat-status");
    const input = form.elements.question;
    const button = form.querySelector("button");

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
        const question = input.value.trim();
        if (!question || button.disabled) return;

        button.disabled = true;
        input.readOnly = true;
        status.textContent = "답변 생성 중…";
        const sent = appendMessage("chat-question", question);
        const reply = appendMessage("chat-answer", "");
        messages.scrollTop = messages.scrollHeight;
        let saved = false;

        try {
            const response = await fetch(form.dataset.endpoint, {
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
            input.value = "";
            status.textContent = "대화 저장됨";
        } catch (error) {
            if (!saved) {
                reply.remove();
                sent.remove();
            }
            status.textContent = error.message;
        } finally {
            button.disabled = false;
            input.readOnly = false;
            input.focus();
        }
    });
})();
