(() => {
    const selector = document.querySelector(".modes");
    const status = document.getElementById("mode-status");
    const buttons = selector.querySelectorAll("button");
    let pending, saving = false;

    // Serialize writes so rapid taps cannot save an older choice last.
    async function persist() {
        saving = true;
        const {token} = await window.accessProfile;
        while (pending) {
            const mode = pending;
            pending = null;
            try {
                const response = await fetch(selector.dataset.url, {
                    method: "POST",
                    headers: {"Content-Type": "application/json", "X-Access-Token": token},
                    body: JSON.stringify({mode}),
                    keepalive: true,
                    signal: AbortSignal.timeout?.(8000)
                });
                if (!response.ok || !(await response.json()).saved) throw Error();
                status.textContent = "";
            } catch {
                if (!pending) status.textContent = "Mode changed here. Choose it again when online to save.";
            }
        }
        saving = false;
    }

    selector.addEventListener("click", event => {
        const selected = event.target.closest("button");
        if (!selected || (selected.getAttribute("aria-pressed") === "true" && !status.textContent)) return;
        pending = selected.dataset.mode;
        document.body.dataset.mode = pending;
        buttons.forEach(button => button.setAttribute("aria-pressed", String(button === selected)));
        status.textContent = "";
        if (!saving) persist();
    });
})();
