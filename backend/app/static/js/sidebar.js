function toggleSidebar() {
    const sidebar = document.getElementById("sidebar");

    if (window.innerWidth <= 900) {
        sidebar.classList.toggle("open");
    } else {
        sidebar.classList.toggle("collapsed");
    }
}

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
