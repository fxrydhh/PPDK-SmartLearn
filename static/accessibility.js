const loginPage = document.body.classList.contains("login-page");
const touchReader = window.matchMedia("(pointer: coarse)");
const _tabId = new URLSearchParams(location.search).get("tab");
function _withTab(path, params = {}) {
    const url = new URL(path, location.href);
    if (_tabId) url.searchParams.set("tab", _tabId);
    for (const [key, value] of Object.entries(params)) url.searchParams.set(key, value);
    return url.pathname + url.search + url.hash;
}
// Read text in DOM order. Treat controls and labelled pictures as single units.
function readingLines(root, splitWrapped = true) {
    const lines = [];
    function visit(element) {
        if (element.matches("script,style,template,[hidden],[aria-hidden=true],#reading-progress")) return;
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
            if (!splitWrapped || element.closest("button,a,summary,kbd") || range.getClientRects().length <= 1) {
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
            if (touchReader.matches) {
                if (field.type === "checkbox") return add(name + (field.checked ? ", on" : ", off"));
                const value = field.selectedOptions?.[0]?.textContent || (field.type === "range" ? field.value : "");
                return add(value ? name + ", " + value : name);
            }
            if (loginPage || field.type === "password") return add(name + ". Enter to edit.");
            if (field.type === "checkbox") {
                return add(name + ", checkbox, " + (field.checked ? "on" : "off") + ". Enter to toggle.");
            }
            const value = field.selectedOptions?.[0]?.textContent || field.value;
            return add(name + ", " + value + ". Enter to edit. Tab to leave.");
        }
        if (element.matches("summary")) {
            return add(element.innerText.trim() + (element.parentElement.open ? ", expanded" : ", collapsed") +
                (touchReader.matches ? ". Tap to toggle." : ". Enter to toggle."));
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
        if (element.matches("[role=img],.target-frame,.round-step,.choice-card,.feedback-banner,.result,.counting-item")) {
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
    if (!target || target.closest("#reading-progress,[contenteditable],textarea")) return [];
    // Resolve nested emoji and SVG paths to the labelled object before skipping decorative nodes.
    const control = target.closest(".choice-card,.target-frame,.counting-item,.round-step,button,a[href],summary,label,#shortcuts dt,#shortcuts dd");
    const object = control || target.closest("[role=img],img[alt],svg[aria-label]");
    if (object) {
        const item = object.matches("#shortcuts dd") ? object.previousElementSibling : object;
        const parts = readingLines(item);
        if (parts.length) return parts;
        const label = item.getAttribute("aria-label");
        if (label) return [{element:item, text:label}];
    }
    if (target.closest("[aria-hidden=true],input,select")) return [];
    const root = target.closest("p,h1,h2,h3,h4,h5,h6,li,dt,dd,button,a,label,summary,td,th,figcaption,.reader-hint") || target;
    if (root.matches("html,body,header,nav,main,footer,section,article,.controls,.grid")) return [];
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
                parts.push({node, element, offset:match.index, text:match[0], rect});
            }
        }
    }
    // A shared baseline can contain separate columns. Anchor to the pointer
    // and expand only through adjacent words, including inline formatting.
    const hit = parts.findIndex(({rect}) => x >= rect.left - 5 && x <= rect.right + 5);
    if (hit < 0) return [];
    function adjacent(a, b) {
        const gap = Math.max(a.left - b.right, b.left - a.right);
        return gap <= Math.max(a.height, b.height);
    }
    let first = hit, last = hit;
    while (first > 0 && adjacent(parts[first - 1].rect, parts[first].rect)) first--;
    while (last + 1 < parts.length && adjacent(parts[last].rect, parts[last + 1].rect)) last++;
    return parts.slice(first, last + 1);
}

window.PageReader = (() => {
    const toolbar = document.querySelector(".reader-tools");
    const preview = toolbar.closest("#live-preview");
    const readerState = document.getElementById("reader-state");
    const status = document.getElementById("reading-progress");
    const synth = window.speechSynthesis;
    const accessUrl = document.body.dataset.accessUrl || "/accessibility";
    let prefs, profileToken = null, lines = [], index = 0, voice, paused = false, highlighted;
    const help = document.getElementById("shortcuts");
    const hoverToggle = document.getElementById("toggle-hover-reading");
    const settings = document.body.classList.contains("settings");
    const hint = document.getElementById("reader-hint");
    const desktopHint = hint.textContent;
    function updateHints() {
        hint.textContent = touchReader.matches
            ? "Tap text to hear it. Swipe right for the next line or left for the previous line. Hold a button, link or setting and release to hear its label. Turn off Tap to Read to stop."
            : desktopHint;
        for (const note of document.querySelectorAll("[data-touch-help]")) {
            note.dataset.desktopHelp ??= note.textContent;
            note.textContent = touchReader.matches ? note.dataset.touchHelp : note.dataset.desktopHelp;
        }
        updateControls();
    }
    touchReader.addEventListener("change", updateHints);
    let release, done, navigating = false;
    updateHints();
    function focusLine(element) {
        const target = element.closest("a[href],button,summary,label,[role=button]");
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
        if (hoverToggle && prefs) {
            const on = prefs.hover_reading !== 0;
            const active = navigating || (prefs.speech_enabled && on);
            (preview || document.body).classList.toggle("touch-reading", !!(active && on && prefs.volume));
            const message = active ? "Reading Support is on" : "Reading Support is off";
            if (readerState && readerState.textContent !== message) readerState.textContent = message;
            hoverToggle.setAttribute("aria-pressed", on ? "true" : "false");
            hoverToggle.textContent = (touchReader.matches ? "Tap to Read" : "Hover Read") + (on ? ": On" : ": Off");
        }
    }
    function finishSpeech() {
        release?.();
        release = null;
        done = null;
    }
    // A fixed frame follows wrapped text without changing its layout or intercepting clicks.
    const frame = document.createElement("div");
    frame.className = "reader-frame";
    frame.setAttribute("aria-hidden", "true");
    frame.hidden = true;
    document.body.append(frame);
    let framed = [], outlinedElement;
    function positionFrame() {
        if (!framed.length) return;
        const boxes = framed.map(item => item.getBoundingClientRect()).filter(r => r.width && r.height);
        frame.hidden = !boxes.length;
        if (frame.hidden) return;
        const left = Math.max(0, Math.min(...boxes.map(r => r.left)) - 4);
        const right = Math.min(document.documentElement.clientWidth, Math.max(...boxes.map(r => r.right)) + 4);
        const top = Math.max(0, Math.min(...boxes.map(r => r.top)) - 3);
        const bottom = Math.min(innerHeight, Math.max(...boxes.map(r => r.bottom)) + 3);
        if (bottom <= top || right <= left) { frame.hidden = true; return; }
        Object.assign(frame.style, {left:left+"px", top:top+"px", width:Math.max(0,right-left)+"px",
            height:(bottom-top)+"px"});
    }
    function outline(parts) {
        // Use the control's own outline so keyboard focus and speech share one ring.
        const first = parts[0];
        if (parts.length === 1 && !first.node && !first.element.matches("#shortcuts dt")) {
            outlinedElement = first.element;
            outlinedElement.classList.add("reader-outlined");
            return;
        }
        framed = parts.map(({element,node,offset,text}) => {
            if (!node || !node.isConnected) return element;
            const range = new Range();
            range.setStart(node, offset);
            range.setEnd(node, offset + text.length);
            return range;
        });
        if (parts[0].element.matches("#shortcuts dt")) framed.push(parts[0].element.nextElementSibling);
        positionFrame();
    }
    window.addEventListener("resize", positionFrame);
    document.addEventListener("scroll", positionFrame, true);
    function clearHighlight() {
        outlinedElement?.classList.remove("reader-outlined");
        outlinedElement = null;
        framed = [];
        frame.hidden = true;
        highlighted?.classList.remove("access-reading-highlight");
        window.CSS?.highlights?.delete("spoken-word");
        window.CSS?.highlights?.delete("spoken-line");
    }
    // Keep the last spoken position independently of the transient pointer highlight.
    let hoverPosition;
    function resumeFromHover(delta) {
        const anchor = delta > 0 ? hoverPosition.last : hoverPosition.first;
        hoverPosition = null;
        if (!anchor.element.isConnected) return false;
        const updated = pageLines();
        let position = updated.findIndex(line => line.node && line.node === anchor.node &&
            line.offset <= anchor.offset && anchor.offset < line.offset + line.text.length);
        if (position < 0) position = updated.findIndex(line => line.element === anchor.element);
        if (position < 0) return false;
        lines = updated;
        index = position;
        navigating = true;
        setKeyboardActive(true);
        move(delta);
        return true;
    }
    let pointerX, pointerY, pointerTarget, hoverTimer, lastLine, hoverVoice, hoverSuppressedControl = null;
    function resetHover() {
        clearTimeout(hoverTimer);
        hoverTimer = null;
        lastLine = null;
        if (hoverVoice) {
            hoverVoice = null;
            synth.cancel();
            clearHighlight();
        }
    }
    function readParts(parts, force = false) {
        const first = parts[0];
        if (!first || !synth || !window.SpeechSynthesisUtterance) return resetHover();
        if (!force && lastLine?.element === first.element && lastLine.node === first.node && lastLine.offset === first.offset && lastLine.text === first.text) return;
        resetHover();
        lastLine = first;
        hoverPosition = {first, last:parts[parts.length - 1]};
        document.dispatchEvent(new Event("reader-stop-preview"));
        let text = "";
        for (const part of parts) {
            if (text) text += " ";
            part.start = text.length;
            text += part.text;
        }
        // Interrupt speech without moving keyboard focus or the line cursor.
        voice = null;
        if (synth.speaking || synth.pending) synth.cancel();
        finishSpeech();
        clearHighlight();
        updateControls();
        status.hidden = true;
        outline(parts);
        const current = hoverVoice = new SpeechSynthesisUtterance(text);
        if (prefs.word_highlighting && window.CSS?.highlights && window.Highlight) {
            current.onboundary = event => {
                if (hoverVoice !== current || event.name !== "word") return;
                const part = parts.find(item => event.charIndex >= item.start &&
                    event.charIndex < item.start + item.text.length);
                CSS.highlights.delete("spoken-word");
                if (!part?.node) return;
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
        current.onend = current.onerror = event => {
            if (current !== hoverVoice) return;
            hoverVoice = null;
            clearHighlight();
            if (event?.type === "end") first.element.dispatchEvent(new Event("reader-line-end", {bubbles:true}));
        };
        synth.resume();
        synth.speak(current);
    }
    function readHoverLine(x, y) {
        if (!(prefs?.speech_enabled || navigating) || !prefs.hover_reading || !prefs.volume || paused || (voice && !navigating)) return;
        readParts(lineAtPointer(x, y));
    }
    document.addEventListener("pointermove", event => {
        if (event.pointerType !== "mouse" || !(prefs?.speech_enabled || navigating) || !prefs.hover_reading) return;
        if (event.buttons || (voice && !navigating)) return;
        if (hoverSuppressedControl) {
            if (hoverSuppressedControl.contains(event.target)) return;
            hoverSuppressedControl = null;
        }
        if (preview && !preview.contains(event.target)) return resetHover();
        pointerTarget = event.target;
        pointerX = event.clientX;
        pointerY = event.clientY;
        if (!hoverTimer) hoverTimer = setTimeout(() => {
            hoverTimer = null;
            readHoverLine(pointerX, pointerY);
        }, 35);
    });
    document.addEventListener("pointerleave", event => {
        if (event.pointerType === "mouse") resetHover();
    });
    document.addEventListener("pointerdown", event => {
        resetHover();
        if (event.pointerType === "mouse") {
            hoverSuppressedControl = event.target.closest?.("button,a[href],summary,label,.choice-card,.target-frame,.counting-item") || null;
        }
    });
    const controlSelector = "button,a[href],input,select,textarea,summary,label,[role=button],[contenteditable=true],.choice-card,.target-frame,.counting-item[tabindex]";
    function canReadTouch(target) {
        return (prefs?.speech_enabled || navigating) && prefs.hover_reading && prefs.volume && !paused &&
            (!preview || preview.contains(target));
    }
    // Use the spoken position without focusing controls or entering keyboard mode.
    function swipeLine(delta) {
        const items = readingLines(preview || document.body);
        const anchor = hoverPosition ? (delta > 0 ? hoverPosition.last : hoverPosition.first) : lines[index];
        let position = -1;
        if (anchor) {
            // A tapped paragraph may span several displayed lines.
            const matches = items.map((item, i) => ({item, i})).filter(({item}) =>
                anchor.node ? item.node === anchor.node : item.element === anchor.element);
            const exact = matches.find(({item}) => item.offset === anchor.offset && item.text === anchor.text);
            position = (exact || matches.at(delta > 0 ? -1 : 0))?.i ?? -1;
        }
        const next = items[position < 0 ? (delta > 0 ? 0 : items.length - 1) : position + delta];
        if (!next) return;
        next.element.scrollIntoView({block:"nearest", behavior:"instant"});
        readParts([next], true);
    }
    let gesture;
    document.addEventListener("touchstart", event => {
        gesture = null;
        if (event.touches.length !== 1 || !canReadTouch(event.target)) return;
        const {clientX:x, clientY:y} = event.touches[0];
        const control = event.target.closest(controlSelector);
        if (control?.matches("input[type=range],textarea,[contenteditable=true]")) return;
        gesture = {x, y, control, start:performance.now()};
    }, {passive:true});
    document.addEventListener("touchcancel", () => { gesture = null; });
    document.addEventListener("contextmenu", event => {
        if (gesture?.control?.contains(event.target)) event.preventDefault();
    });
    document.addEventListener("touchend", event => {
        const start = gesture;
        gesture = null;
        if (!start || !canReadTouch(event.target)) return;
        const dx = event.changedTouches[0].clientX - start.x;
        const dy = event.changedTouches[0].clientY - start.y;
        if (Math.abs(dx) >= 48 && Math.abs(dx) > 2 * Math.abs(dy)) {
            if (event.cancelable) event.preventDefault();
            swipeLine(Math.sign(dx));
        } else if (start.control && performance.now() - start.start >= 450 && Math.hypot(dx, dy) < 12) {
            event.preventDefault();
            const label = start.control.closest("label") || start.control.labels?.[0] || start.control;
            readParts(readingLines(label, false), true);
        }
    }, {passive:false});
    document.addEventListener("click", event => {
        if (!(prefs?.speech_enabled || navigating) || !prefs.hover_reading || !prefs.volume || paused) return;
        if (window.getSelection?.().toString().trim()) return;
        const target = event.target instanceof Element ? event.target : event.target?.parentElement;
        if (!target || (preview && !preview.contains(target))) return;
        if (target.closest(controlSelector)) return;
        const block = target.closest("p,h1,h2,h3,h4,h5,h6,li,dt,dd,td,th,figcaption,.feedback-banner,.result,.reader-hint,.reward-stat,[role=img],img[alt],.counting-item");
        const isCardListItem = block?.matches("li") && block.querySelector("h1,h2,h3,h4,h5,h6,p,button,a[href]");
        const parts = block && !isCardListItem ? readingLines(block, false) : lineAtPointer(event.clientX, event.clientY);
        if (parts.length) readParts(parts, true);
    });
    document.addEventListener("scroll", () => {
        // A scroll event can arrive after pointermove as a card comes into view.
        if (hoverTimer && document.elementFromPoint(pointerX, pointerY) === pointerTarget) return;
        if (!touchReader.matches) resetHover();
    }, true);
    window.addEventListener("blur", resetHover);
    function stop(message = "") {
        hoverPosition = null;
        document.dispatchEvent(new Event("reader-stop-preview"));
        resetHover();
        const active = voice;
        voice = null;
        if (active) { synth.cancel(); synth.resume(); }
        clearHighlight();
        paused = false;
        navigating = false;
        lines = [];
        index = 0;
        status.hidden = !message;
        status.textContent = message;
        finishSpeech();
        updateControls();
    }
    function speakLine() {
        hoverPosition = null;
        document.dispatchEvent(new Event("reader-stop-preview"));
        resetHover();
        clearHighlight();
        voice = null;
        if (synth.speaking || synth.pending) synth.cancel();
        synth.resume();
        paused = false;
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
        outline([lines[index]]);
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
            element.dispatchEvent(new Event("reader-line-end", {bubbles:true}));
            if (!navigating && index + 1 < lines.length) {
                index += 1;
                speakLine();
                return;
            }
            if (!navigating) {
                lines = [];
                index = 0;
                status.hidden = true;
                status.textContent = "";
                clearHighlight();
                finishSpeech();
                updateControls();
                return;
            }
            finishSpeech();
            updateControls();
            status.textContent = index + 1 === lines.length
                ? "Last line. Repeat it or choose Stop reading."
                : `Line ${index + 1} of ${lines.length}. Press Down for the next line.`;
        };
        current.onerror = () => {
            if (voice === current) stop("Reading interrupted. Press Alt + R to try again.");
        };
        synth.speak(current);
    }
    function pageLines() {
        toolbar.hidden = help.hidden = false;
        return readingLines(preview || document.body);
    }
    function read(root = document.body, fromHelp = false) {
        stop();
        if (!prefs) return;
        if (!synth || !window.SpeechSynthesisUtterance) return stop("Speech unavailable on this device.");
        if (!prefs.volume) return stop("Audio volume is set to zero.");
        navigating = root === document.body;
        lines = navigating ? pageLines() : readingLines(root, false);
        if (navigating) setKeyboardActive(true);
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
            status.hidden = false;
            status.textContent = "Could not save hover reading setting. Reload to try again.";
        }
    }
    // Navigation stops the current utterance. Resume only on an explicit arrow key.
    const readerKey = "reader:" + toolbar.dataset.readerUser + ":" + (_tabId || "");
    let keyboardActive = false;
    try { keyboardActive = sessionStorage.getItem(readerKey) === "on"; } catch {}
    function setKeyboardActive(active) {
        keyboardActive = active;
        try {
            if (active) sessionStorage.setItem(readerKey, "on");
            else sessionStorage.removeItem(readerKey);
        } catch { /* Storage may be disabled. */ }
    }
    function setHover(enabled) {
        const field = settings && document.getElementById("hover_reading");
        if (field) {
            field.checked = enabled;
            field.dispatchEvent(new Event("change", {bubbles:true}));
        } else {
            prefs.hover_reading = Number(enabled);
            persistHoverPreference();
        }
        updateControls();
    }
    function stopReading() {
        setKeyboardActive(false);
        stop();
        if (prefs.hover_reading) setHover(false);
    }
    hoverToggle.onclick = () => {
        if (!prefs) return;
        if (prefs.hover_reading) stopReading();
        else setHover(true);
    };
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
            if (!event.repeat) {
                if (!prefs.hover_reading) setHover(true);
                read();
            }
        } else if (event.altKey && key === "/") {
            help.hidden = false;
            help.open = !help.open;
            if (help.open) help.querySelector("summary").focus();
        } else if (event.altKey && key === "l" && hoverPosition) resumeFromHover(0);
        else if (event.altKey && key === "l" && lines.length) move(0);
        else if (event.altKey && key === "p" && voice) togglePause();
        else if (key === "escape" && (lines.length || keyboardActive || (prefs.speech_enabled && prefs.hover_reading))) stopReading();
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
        else if (event.altKey && key === "a" && !settings && !loginPage) location.assign(_withTab(accessUrl));
        else if (event.altKey && ["+", "=", "-"].includes(key) && !settings && !loginPage) {
            const sizes = ["small","medium","large","extra large"];
            const size = sizes[sizes.indexOf(prefs.font_size) + (key === "-" ? -1 : 1)];
            if (size) location.assign(_withTab(accessUrl, {size}));
        } else if (!event.altKey && hoverPosition && ["arrowdown","arrowright","arrowup","arrowleft"].includes(key)) {
            if (!event.repeat && !resumeFromHover(["arrowdown","arrowright"].includes(key) ? 1 : -1)) return;
        } else if (!event.altKey && keyboardActive && !lines.length &&
                ["arrowdown","arrowright","arrowup","arrowleft"].includes(key)) {
            if (!event.repeat) read();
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
    return {read, stop, whenIdle,
        get hoverEnabled() { return Boolean((prefs?.speech_enabled || navigating) && prefs?.hover_reading && prefs?.volume); },
        get navigating() { return navigating; },
        configure(values, token = null) {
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
window.accessProfile = loginPage ? null : embeddedProfile ? Promise.resolve(JSON.parse(embeddedProfile.textContent))
    : document.body.classList.contains("settings") ? null : fetch(_withTab(_initialAccessUrl, {format:"json"}), {
    cache:"no-store", signal:AbortSignal.timeout?.(8000)
}).then(response => response.ok ? response.json() : null).catch(() => null);

document.addEventListener("DOMContentLoaded", async () => {
    if (loginPage) {
        PageReader.configure({speech_enabled:1, hover_reading:1, volume:75, speech_rate:1, word_highlighting:0});
        return;
    }
    if (!window.accessProfile) return;
    const data = await window.accessProfile;
    if (!data) {
        document.querySelector(".reader-tools").hidden = false;
        document.getElementById("reading-progress").hidden = false;
        document.getElementById("reading-progress").textContent = "Could not load settings. Reload to try again.";
        return;
    }
    // Apply the same typography on role dashboards, reports and profiles.
    const {font_style, spacing, lines} = data.values;
    Object.assign(document.body.dataset, {font:font_style, spacing, lines});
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
