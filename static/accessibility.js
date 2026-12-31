const _tabId = new URLSearchParams(location.search).get("tab");
const _withTab = url => _tabId ? `${url}${url.includes("?") ? "&" : "?"}tab=${encodeURIComponent(_tabId)}` : url;

// Read text in DOM order. Treat controls and labelled pictures as single units.
function readingLines(root) {
    const lines = [];
    function visit(element) {
        if (element.matches("script,style,template,[hidden],[aria-hidden=true],#reading-progress,#read-shortcuts")) return;
        const style = getComputedStyle(element);
        if (style.display === "none" || style.visibility === "hidden") return;
        function add(text, node = null, offset = 0) {
            text = text?.trim();
            if (!text || !element.getClientRects().length) return;
            const spoken = text.replace(/(\d+)\s*\/\s*(\d+)/g, "$1 out of $2")
                .replace(/(\d+)\s*\u2b50/g, (_, n) => n + (n === "1" ? " star" : " stars"));
            lines.push({element, text:spoken, node:spoken === text ? node : null, offset});
        }
        function addText(node) {
            const text = node.data.trim();
            if (!text) return;
            let start = node.data.indexOf(text);
            const range = new Range();
            range.selectNodeContents(node);
            if (element.closest("button,a,summary,kbd") || range.getClientRects().length <= 1) {
                return add(text, node, start);
            }
            // Split wrapped prose at word boundaries using the current font and viewport.
            let bottom;
            for (const word of node.data.matchAll(/\S+/g)) {
                range.setStart(node, word.index);
                range.setEnd(node, word.index + word[0].length);
                const rect = range.getBoundingClientRect();
                if (bottom !== undefined && rect.top >= bottom - 1) {
                    add(node.data.slice(start, word.index), node, start);
                    start = word.index;
                }
                bottom = rect.bottom;
            }
            add(node.data.slice(start), node, start);
        }
        if (element.matches(".reader-tools")) {
            return add("Reading controls. Restart reading, previous line, repeat line, next line, pause reading and stop reading. One line at a time. Use up and down arrows to move. Press Enter to use the current control.");
        }
        if (element.matches("#shortcuts dd")) return;
        if (element.matches("#shortcuts dt")) {
            const keys = element.textContent.replaceAll("\u2193", "Down arrow")
                .replaceAll("\u2192", "Right arrow").replaceAll("\u2191", "Up arrow")
                .replaceAll("\u2190", "Left arrow").replace("Esc", "Escape")
                .replaceAll("Alt + ", "Alt plus ").replace("/", "slash")
                .replace("+", "the plus key").replace("-", "the minus key");
            return add(keys + ". " + element.nextElementSibling.textContent);
        }
        if (element.matches("#shortcuts p")) return add(element.textContent.replace("Alt + R", "Alt plus R"));
        if (element.matches("label") && element.control) {
            const field = element.control;
            const name = element.firstChild.textContent.trim();
            if (field.type === "checkbox") {
                return add(name + ", checkbox, " + (field.checked ? "on" : "off") + ". Enter to toggle.");
            }
            const value = field.selectedOptions?.[0]?.textContent || field.value;
            return add(name + ", " + value + ". Enter to edit. Tab to leave.");
        }
        if (element.matches("summary")) {
            return add(element.innerText.trim() + (element.parentElement.open ? ", expanded" : ", collapsed") + ". Enter to toggle.");
        }
        if (element.matches(".modes button")) {
            return add(element.textContent + ", button" + (element.getAttribute("aria-pressed") === "true" ? ", selected" : ""));
        }
        if (element.matches("a[href]")) {
            return add((element.getAttribute("aria-label") || element.innerText.trim()) + ", link.");
        }
        if (element.matches("button") && !element.matches(".choice-card")) {
            const name = element.getAttribute("aria-label") || element.innerText.trim();
            return add(name + (element.disabled ? ", unavailable button." : ", button."));
        }
        if (element.matches("select")) return add(element.selectedOptions[0]?.textContent);
        if (element.matches("input")) {
            if (element.type === "checkbox") return add(element.checked ? "On" : "Off");
            if (element.type === "range" && !element.labels?.[0]?.querySelector("output")) add(element.value);
            return;
        }
        if (element.matches("img")) return add(element.alt);
        if (element.matches("[role=img],.round-step,.choice-card,.feedback-banner,.result,.counting-item")) {
            const label = element.getAttribute("aria-label");
            if (label) {
                add(label);
                const status = element.querySelector(".choice-status");
                if (status) add(status.textContent);
                return;
            }
        }
        if (element.matches("details:not([open])")) {
            const summary = element.querySelector("summary");
            if (summary) visit(summary);
            return;
        }
        for (const child of element.childNodes) {
            if (child.nodeType === Node.TEXT_NODE) addText(child);
            else if (child.nodeType === Node.ELEMENT_NODE) visit(child);
        }
    }
    visit(root);
    return lines;
}

// Use rendered word positions so zoom, font changes and inline markup follow the visible line.
function lineAtPointer(x, y) {
    const target = document.elementFromPoint(x, y);
    if (!target || target.closest("#reading-progress,[contenteditable],input,select,textarea,[aria-hidden=true]")) return [];
    const root = target.closest("p,h1,h2,h3,h4,h5,h6,li,dt,dd,button,a,label,summary,td,th,figcaption,.reader-hint") || target;
    if (root === document.body || root === document.documentElement) return [];
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const range = new Range();
    const parts = [];
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const element = node.parentElement;
        if (element.closest("[hidden],[aria-hidden=true],script,style,svg,#reading-progress") ||
                getComputedStyle(element).visibility !== "visible") continue;
        if (![...element.getClientRects()].some(r => y >= r.top && y < r.bottom)) continue;
        for (const match of node.data.matchAll(/\S+/g)) {
            range.setStart(node, match.index);
            range.setEnd(node, match.index + match[0].length);
            const rect = range.getBoundingClientRect();
            if (rect.width && y >= rect.top && y < rect.bottom) {
                parts.push({node, element, offset:match.index, text:match[0]});
            }
        }
    }
    return parts;
}

window.PageReader = (() => {
    const toolbar = document.querySelector(".reader-tools");
    const status = document.getElementById("reading-progress");
    const pause = document.getElementById("pause-reading");
    const synth = window.speechSynthesis;
    const accessUrl = document.body.dataset.accessUrl || "/accessibility";
    let prefs, profileToken = null, lines = [], index = 0, voice, paused = false, highlighted;
    const help = document.getElementById("shortcuts");
    const start = document.getElementById("read-page");
    const previous = document.getElementById("previous-line");
    const next = document.getElementById("next-line");
    const repeat = document.getElementById("repeat-line");
    const end = document.getElementById("stop-reading");
    const hoverToggle = document.getElementById("toggle-hover-reading");
    const settings = document.body.classList.contains("settings");
    let release, done, navigating = false;
    function focusLine(element) {
        const target = element.closest("a[href],button,summary,label");
        if (target?.matches("label")) target.tabIndex = -1;
        if (target && !target.matches(":disabled")) target.focus({preventScroll:true});
        else document.activeElement?.blur();
    }
    // Keep the cursor on the same element when a disclosure or setting changes.
    function refreshLines() {
        if (!navigating) return;
        const current = lines[index];
        const updated = pageLines();
        const position = updated.findIndex(line => line.element === current.element &&
            line.node === current.node && line.offset === current.offset);
        if (position < 0) return stop();
        lines = updated;
        index = position;
        updateControls();
    }
    function updateControls() {
        toolbar.hidden = !(prefs?.speech_enabled || lines.length || status.textContent);
        if (!settings && !help.open) help.hidden = toolbar.hidden;
        previous.hidden = next.hidden = lines.length < 2;
        previous.disabled = index === 0;
        next.disabled = index === lines.length - 1;
        repeat.hidden = end.hidden = !lines.length;
        pause.hidden = !voice;
        start.textContent = lines.length ? "Restart reading" : "Start reading";
        if (hoverToggle && prefs) {
            const on = prefs.hover_reading !== 0;
            hoverToggle.setAttribute("aria-pressed", on ? "true" : "false");
            hoverToggle.textContent = on ? "Hover read: On" : "Hover read: Off";
        }
    }
    function finishSpeech() {
        release?.();
        release = null;
        done = null;
    }
    function clearHighlight() {
        highlighted?.classList.remove("access-reading-highlight");
        window.CSS?.highlights?.delete("spoken-word");
        window.CSS?.highlights?.delete("spoken-line");
    }
    let hoverTimer, lastLine, hoverVoice;
    function resetHover() {
        clearTimeout(hoverTimer);
        lastLine = null;
        if (hoverVoice) {
            hoverVoice = null;
            synth.cancel();
            clearHighlight();
        }
    }
    function readHoverLine(x, y) {
        if (!prefs?.speech_enabled || !prefs.hover_reading || !prefs.volume || paused) return;
        const parts = lineAtPointer(x, y);
        const first = parts[0];
        if (!first || first.element.closest(".reader-tools, #shortcuts")) return resetHover();
        if (lastLine?.node === first.node && lastLine.offset === first.offset) return;
        resetHover();
        lastLine = first;
        let text = "";
        for (const part of parts) {
            if (text) text += " ";
            part.start = text.length;
            text += part.text;
        }
        // Interrupt speech without moving keyboard focus or the line cursor.
        voice = null;
        synth?.cancel();
        finishSpeech();
        clearHighlight();
        updateControls();
        status.textContent = navigating
            ? "Line " + (index + 1) + ". Alt + L repeats this line."
            : "Reading hovered line.";
        const current = hoverVoice = new SpeechSynthesisUtterance(text);
        if (prefs.word_highlighting && window.CSS?.highlights && window.Highlight) {
            current.onboundary = event => {
                if (hoverVoice !== current || event.name !== "word") return;
                const part = parts.find(item => event.charIndex >= item.start &&
                    event.charIndex < item.start + item.text.length);
                clearHighlight();
                if (!part) return;
                const start = part.offset + event.charIndex - part.start;
                const length = event.charLength || text.slice(event.charIndex).split(/\s/)[0].length;
                if (!part.node.isConnected || start >= part.node.length) return;
                const range = new Range();
                range.setStart(part.node, start);
                range.setEnd(part.node, Math.min(part.node.length, start + length));
                CSS.highlights.set("spoken-word", new Highlight(range));
            };
        }
        current.lang = "en-US";
        current.rate = prefs.speech_rate;
        current.volume = prefs.volume / 100;
        current.onend = current.onerror = () => {
            if (current !== hoverVoice) return;
            hoverVoice = null;
            clearHighlight();
            if (!navigating && status.textContent === "Reading hovered line.") {
                status.textContent = "";
            }
        };
        synth.resume();
        synth.speak(current);
    }
    document.addEventListener("pointermove", event => {
        if (event.pointerType !== "mouse" || !prefs?.speech_enabled || !prefs.hover_reading) return;
        clearTimeout(hoverTimer);
        if (!event.buttons) hoverTimer = setTimeout(() => readHoverLine(event.clientX, event.clientY), 180);
    });
    document.addEventListener("pointerleave", resetHover);
    document.addEventListener("pointerdown", resetHover);
    document.addEventListener("scroll", resetHover, true);
    window.addEventListener("blur", resetHover);
    function stop(message = "") {
        resetHover();
        const active = voice;
        voice = null;
        if (active) { synth.cancel(); synth.resume(); }
        clearHighlight();
        paused = false;
        navigating = false;
        lines = [];
        index = 0;
        status.textContent = message;
        finishSpeech();
        updateControls();
    }
    function speakLine() {
        resetHover();
        clearHighlight();
        voice = null;
        synth.cancel();
        synth.resume();
        paused = false;
        pause.textContent = "Pause reading";
        if (!done) done = new Promise(resolve => {release = resolve;});
        const {element, text, node, offset} = lines[index];
        if (navigating) focusLine(element);
        highlighted = prefs.word_highlighting ? element : null;
        if (highlighted && node && node.isConnected && window.CSS?.highlights && window.Highlight &&
                node.data.slice(offset, offset + text.length) === text) {
            const line = new Range();
            line.setStart(node, offset);
            line.setEnd(node, offset + text.length);
            CSS.highlights.set("spoken-line", new Highlight(line));
        } else if (highlighted) {
            element.classList.add("access-reading-highlight");
        }
        element.scrollIntoView({block:"nearest", behavior:"instant"});
        status.textContent = `Reading ${index + 1} of ${lines.length}`;
        const current = voice = new SpeechSynthesisUtterance(text);
        updateControls();
        current.rate = prefs.speech_rate;
        current.volume = prefs.volume / 100;
        current.lang = "en-US";
        if (prefs.word_highlighting && node && window.CSS?.highlights && window.Highlight) {
            current.onboundary = event => {
                if (voice !== current || event.name !== "word" || !node.isConnected) return;
                const start = offset + event.charIndex;
                const length = event.charLength || text.slice(event.charIndex).split(/\s/)[0].length;
                if (start < 0 || start >= node.length || !length) return;
                const range = new Range();
                range.setStart(node, start);
                range.setEnd(node, Math.min(node.length, start + length));
                element.classList.remove("access-reading-highlight");
                CSS.highlights.set("spoken-word", new Highlight(range));
            };
        }
        current.onend = () => {
            if (voice !== current) return;
            voice = null;
            finishSpeech();
            updateControls();
            status.textContent = index + 1 === lines.length
                ? "Last line. Repeat it or choose Stop reading."
                : `Line ${index + 1} of ${lines.length}. Press Down for the next line.`;
        };
        current.onerror = () => {
            if (voice === current) stop("Reading interrupted. Try Start reading again.");
        };
        synth.speak(current);
    }
    function pageLines() {
        toolbar.hidden = help.hidden = false;
        return readingLines(document.body);
    }
    function read(root = document.body, fromHelp = false) {
        stop();
        if (!prefs) return;
        if (!synth || !window.SpeechSynthesisUtterance) return stop("Speech unavailable on this device.");
        if (!prefs.volume) return stop("Audio volume is set to zero.");
        navigating = root === document.body;
        lines = navigating ? pageLines() : readingLines(root);
        if (fromHelp) index = Math.max(0, lines.findIndex(line => help.contains(line.element)));
        if (!lines.length) return stop("No text to read.");
        speakLine();
        return done;
    }
    function move(delta) {
        const target = index + delta;
        if (target < 0 || target >= lines.length) return;
        index = target;
        speakLine();
    }
    function togglePause() {
        if (!voice) return;
        paused = !paused;
        pause.textContent = paused ? "Resume reading" : "Pause reading";
        if (paused) synth.pause();
        else synth.resume();
        status.textContent = paused ? "Reading paused." : "Reading resumed.";
    }
    document.getElementById("read-shortcuts").onclick = () => read(document.body, true);
    help.addEventListener("toggle", () => {
        if (!lines.length) return;
        // Rebuild the page after disclosure, waiting for a manual command to speak.
        stop();
        navigating = true;
        lines = pageLines();
        index = Math.max(0, lines.findIndex(line => help.contains(line.element)));
        status.textContent = help.open ? "Press Down to read the shortcuts." : "Keyboard shortcuts closed.";
        updateControls();
    });
    document.addEventListener("toggle", event => {
        if (event.target.matches("details") && event.target !== help) refreshLines();
    }, true);
    new MutationObserver(refreshLines).observe(document.body, {attributes:true, attributeFilter:["data-mode"]});
    async function persistHoverPreference() {
        if (settings || !profileToken || !prefs) return;
        try {
            const response = await fetch(_withTab(accessUrl), {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-Access-Token": profileToken
                },
                body: JSON.stringify({values: prefs}),
                signal: AbortSignal.timeout?.(8000)
            });
            if (!response.ok) throw new Error("Save failed");
        } catch {
            status.textContent = "Could not save hover reading setting. Reload to try again.";
        }
    }
    start.onclick = () => read();
    end.onclick = () => stop();
    previous.onclick = () => move(-1);
    next.onclick = () => move(1);
    repeat.onclick = () => move(0);
    pause.onclick = togglePause;
    if (hoverToggle) {
        hoverToggle.onclick = () => {
            if (!prefs) return;
            prefs.hover_reading = prefs.hover_reading ? 0 : 1;
            if (!prefs.hover_reading) resetHover();
            updateControls();
            persistHoverPreference();
        };
    }
    window.addEventListener("pagehide", () => stop());
    window.addEventListener("beforeunload", () => stop());
    document.addEventListener("click", event => {
        const link = event.target.closest?.("a[href]");
        if (!link) return;
        const href = link.getAttribute("href") || "";
        if (!href || href.startsWith("#") || link.target === "_blank") return;
        stop();
    }, true);
    document.addEventListener("keydown", event => {
        if (!prefs || event.ctrlKey || event.metaKey || event.defaultPrevented) return;
        const key = event.key.toLowerCase();
        if (event.altKey && key === "r") {
            if (!event.repeat) read();
        } else if (event.altKey && key === "/") {
            help.hidden = false;
            help.open = !help.open;
            if (help.open) help.querySelector("summary").focus();
        } else if (event.altKey && key === "l" && lines.length) move(0);
        else if (event.altKey && key === "p" && voice) togglePause();
        else if (key === "escape" && lines.length) stop();
        else if (key === "enter" && !event.altKey && navigating && event.target.matches("label") &&
                event.target === lines[index].element && event.target.control) {
            const field = event.target.control;
            if (!event.repeat && !field.disabled) {
                if (field.type === "checkbox") field.click();
                else field.focus();
            }
        }
        else if (key === "tab" && navigating && lines[index].element.control === event.target) {
            lines[index].element.focus();
        }
        else if (event.target.matches("input,textarea,select,[contenteditable=true]")) return;
        else if (event.altKey && key === "a" && !settings) location.assign(_withTab(accessUrl));
        else if (event.altKey && ["+", "=", "-"].includes(key) && !settings) {
            const sizes = ["small","medium","large","extra large"];
            const size = sizes[sizes.indexOf(prefs.font_size) + (key === "-" ? -1 : 1)];
            if (size) location.assign(_withTab(accessUrl + "?size=" + encodeURIComponent(size)));
        } else if (event.altKey || !lines.length) return;
        else if (key === " " && !event.target.matches("button,summary")) togglePause();
        else if (["arrowup","arrowdown","arrowleft","arrowright"].includes(key)) {
            if (!event.repeat) move(["arrowdown","arrowright"].includes(key) ? 1 : -1);
        } else return;
        event.preventDefault();
    });
    async function whenIdle() {
        while (done) await done;
    }
    return {read, stop, whenIdle, configure(values, token = null) {
        if (token) profileToken = token;
        resetHover();
        if (navigating && values.volume) {
            prefs = values;
            clearHighlight();
            highlighted = null;
            if (voice) voice.onboundary = null;
            queueMicrotask(refreshLines);
            return;
        }
        stop();
        prefs = values;
        updateControls();
    }};
})();

const embeddedProfile = document.getElementById("dashboard-profile");
const _initialAccessUrl = document.body?.dataset.accessUrl || "/accessibility";
window.accessProfile = embeddedProfile ? Promise.resolve(JSON.parse(embeddedProfile.textContent))
    : document.body.classList.contains("settings") ? null : fetch(_withTab(_initialAccessUrl + "?format=json"), {
    cache:"no-store", signal:AbortSignal.timeout?.(8000)
}).then(response => response.ok ? response.json() : null).catch(() => null);

document.addEventListener("DOMContentLoaded", async () => {
    if (!window.accessProfile) return;
    const data = await window.accessProfile;
    if (!data) {
        document.querySelector(".reader-tools").hidden = false;
        document.getElementById("reading-progress").textContent = "Could not load settings. Reload to try again.";
        return;
    }
    SmartAccess.apply(document.body, data.values);
    PageReader.configure(data.values, data.token || null);
    const area = document.getElementById("practice-area");
    if (!area) return;
    let dispose;
    area.hidden = false;
    area.ontoggle = () => {
        PageReader.stop();
        dispose?.();
        dispose = area.open ? SmartAccess.practice(document.getElementById("exercise"), data.values, data.choices) : null;
    };
    window.addEventListener("pagehide", () => dispose?.());
    window.addEventListener("pageshow", event => { if(event.persisted) location.reload(); });
});
