(() => {
    const toggle = document.getElementById("desktop-chat-toggle");
    const panel = document.getElementById("desktop-chat-panel");
    const close = document.getElementById("desktop-chat-close");
    const frame = document.getElementById("desktop-chat-frame");
    const full = document.getElementById("desktop-chat-full");
    const desktop = window.matchMedia("(min-width: 1100px)");
    const openKey = "gptictionary.chatPanelOpen";
    const conversationKey = "gptictionary.chatPanelConversation";

    function stored(key) {
        try {
            return sessionStorage.getItem(key);
        } catch {
            return null;
        }
    }

    function chatPath() {
        const conversation = stored(conversationKey);
        return conversation && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(conversation)
            ? "/chat/" + conversation : "/chat";
    }

    function showPanel(open) {
        panel.hidden = !open;
        toggle.setAttribute("aria-expanded", String(open));
        document.body.classList.toggle("desktop-chat-open", open);
        if (open && !frame.getAttribute("src")) frame.src = chatPath() + "?panel=1";
        full.href = chatPath();
    }

    function remember(open) {
        try {
            sessionStorage.setItem(openKey, String(open));
        } catch {
            // Panel preferences are optional.
        }
        showPanel(open);
    }

    toggle.addEventListener("click", () => {
        remember(true);
        close.focus();
    });
    close.addEventListener("click", () => {
        remember(false);
        toggle.focus();
    });
    full.addEventListener("click", () => { full.href = chatPath(); });
    desktop.addEventListener("change", () => showPanel(desktop.matches && stored(openKey) === "true"));
    showPanel(desktop.matches && stored(openKey) === "true");
})();
