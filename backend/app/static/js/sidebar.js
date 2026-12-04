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
