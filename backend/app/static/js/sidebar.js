const sidebarLayout = window.matchMedia("(max-width: 900px)");
const sidebarPreferenceKey = "gptictionary.sidebarExpanded";
let sidebarExpandedPreference = null;

function restoreSidebarPreference() {
    try {
        const stored = window.localStorage.getItem(sidebarPreferenceKey);
        sidebarExpandedPreference = stored === "true" ? true : stored === "false" ? false : null;
    } catch {
        // The menu still works for the current page if storage is unavailable.
    }
    applySidebarPreference();
}

function applySidebarPreference() {
    const sidebar = document.getElementById("sidebar");
    const expanded = sidebarExpandedPreference ?? !sidebarLayout.matches;
    sidebar.classList.toggle("open", sidebarLayout.matches && expanded);
    sidebar.classList.toggle("collapsed", !sidebarLayout.matches && !expanded);
    sidebar.querySelector(".sidebar-toggle").setAttribute("aria-expanded", String(expanded));
}

function toggleSidebar() {
    setSidebarPreference(!(sidebarExpandedPreference ?? !sidebarLayout.matches));
}

function setSidebarPreference(expanded) {
    sidebarExpandedPreference = expanded;
    applySidebarPreference();
    try {
        window.localStorage.setItem(sidebarPreferenceKey, String(sidebarExpandedPreference));
    } catch {
        // Keep the current page usable if storage is unavailable.
    }
}

restoreSidebarPreference();
window.addEventListener("pageshow", restoreSidebarPreference);
sidebarLayout.addEventListener("change", applySidebarPreference);

document.getElementById("sidebar").addEventListener("click", (event) => {
    const link = event.target.closest("a[href]");
    if (!sidebarLayout.matches || !link || event.defaultPrevented ||
        event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) {
        return;
    }
    setSidebarPreference(false);
});

(() => {
    if (!document.querySelector('.nd-index, .nd-page')) return;
    const sidebar = document.getElementById('sidebar');
    const mobile = window.matchMedia('(max-width: 900px)');
    const body = document.body;
    let turningPoint = Math.max(0, window.scrollY);
    let hidden = false;

    function setHidden(value, position) {
        hidden = value;
        turningPoint = position;
        body.classList.toggle('mobile-nav-hidden', value);
    }

    window.addEventListener('scroll', () => {
        const maxScroll = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
        const position = Math.min(maxScroll, Math.max(0, window.scrollY));
        if (!mobile.matches || position <= 8 || sidebar.classList.contains('open')) {
            setHidden(false, position);
        } else if (hidden) {
            turningPoint = Math.max(turningPoint, position);
            if (turningPoint - position >= 12) setHidden(false, position);
        } else {
            turningPoint = Math.min(turningPoint, position);
            if (position - turningPoint >= 16 && position >= sidebar.offsetHeight) {
                setHidden(true, position);
            }
        }
    }, {passive: true});

    mobile.addEventListener('change', () => setHidden(false, Math.max(0, window.scrollY)));
})();

(() => {
    const sidebar = document.getElementById("sidebar");
    let start = null;

    document.addEventListener("touchstart", (event) => {
        start = null;
        if (!sidebarLayout.matches || event.touches.length !== 1) return;
        if (event.target.closest("input, textarea, select, [contenteditable]")) return;

        const touch = event.touches[0];
        const open = sidebar.classList.contains("open");
        if (!open && touch.clientX > window.innerWidth / 2) return;
        start = { id: touch.identifier, x: touch.clientX, y: touch.clientY, open };
    }, { passive: true });

    document.addEventListener("touchmove", (event) => {
        if (!start || event.touches.length !== 1) return;
        const touch = event.touches[0];
        const dx = touch.clientX - start.x;
        const dy = Math.abs(touch.clientY - start.y);
        if (dy > 14 && dy > Math.abs(dx)) start = null;
        else if (event.cancelable && (start.open ? -dx : dx) > 14 && Math.abs(dx) > dy * 1.5) {
            event.preventDefault();
        }
    }, { passive: false });

    document.addEventListener("touchcancel", () => { start = null; }, { passive: true });
    document.addEventListener("touchend", (event) => {
        const swipe = start;
        start = null;
        if (!swipe || !sidebarLayout.matches || event.touches.length) return;
        const touch = Array.from(event.changedTouches).find(item => item.identifier === swipe.id);
        if (!touch) return;
        const dx = touch.clientX - swipe.x;
        const dy = Math.abs(touch.clientY - swipe.y);
        if ((swipe.open ? -dx : dx) >= 48 && Math.abs(dx) > dy * 1.5) {
            setSidebarPreference(!swipe.open);
        }
    }, { passive: true });
})();
