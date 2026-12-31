const _tabId = new URLSearchParams(location.search).get("tab");
const _withTab = url => _tabId ? `${url}${url.includes("?") ? "&" : "?"}tab=${encodeURIComponent(_tabId)}` : url;

window.accessProfile = fetch(_withTab("/accessibility?format=json"), {
    cache:"no-store", signal:AbortSignal.timeout?.(8000)
}).then(response => response.ok ? response.json() : null).catch(() => null);

document.addEventListener("DOMContentLoaded", async () => {
    const toolbar = document.querySelector(".access-tools");
    const readingProgress = document.getElementById("reading-progress");
    const status = readingProgress;
    let preferences, currentUtterance = null, isPaused = false, isReading = false;
    let readingElements = [], currentReadingIndex = -1;
    let dispose;
    try {
        const data = await window.accessProfile;
        preferences = data.values;
        SmartAccess.apply(document.body, preferences);
        const area = document.getElementById("practice-area");
        if (!area) return;
        area.hidden = false;
        area.ontoggle = () => {
            dispose?.();
            dispose = null;
            if (area.open) {
                stopReading();
                readingProgress.textContent = "";
                dispose = SmartAccess.practice(document.getElementById("exercise"), preferences, data.choices);
            }
        };
    } catch {
        if (status) status.textContent = "Could not load settings. Reload the page to try again.";
        return;
    }
    if (preferences.speech_enabled) {
        document.getElementById("read-page").hidden = false;
        document.getElementById("stop-reading").hidden = false;
        readingProgress.textContent = "Use ↑ and ↓ to read, Space to pause and Escape to stop.";
    }
    window.addEventListener("pagehide", () => { stopReading(); dispose?.(); });
    window.addEventListener("pageshow", event => { if(event.persisted) location.reload(); });

    function stopReading() {
        isReading = false;
        isPaused = false;
        currentUtterance = null;

        window.speechSynthesis?.cancel();
        window.CSS?.highlights?.delete("spoken-word");

        document.querySelectorAll(".access-reading-highlight")
            .forEach(element => {
                element.classList.remove("access-reading-highlight");
            });

        readingProgress.textContent = "Reading stopped.";
    }

    // ------------------------------------------
    // READ CURRENT LINE
    // ------------------------------------------

    function readCurrentLine() {
        if (!isReading) return;

        currentUtterance = null;
        window.speechSynthesis.cancel();

        window.CSS?.highlights?.delete("spoken-word");

        if (
            currentReadingIndex < 0 ||
            currentReadingIndex >= readingElements.length
        ) {
            stopReading();
            readingProgress.textContent = "Reading completed.";
            return;
        }

        const element = readingElements[currentReadingIndex];
        const raw = element.textContent;
        const text = raw.trim();

        if (!text) {
            moveToNextLine();
            return;
        }

        document.querySelectorAll(".access-reading-highlight")
            .forEach(item => {
                item.classList.remove("access-reading-highlight");
            });

        if (preferences.word_highlighting) {
            element.classList.add("access-reading-highlight");
        }

        element.scrollIntoView({
            behavior: preferences.motion || preferences.calm ? "instant" : "smooth",
            block: "center"
        });

        readingProgress.textContent =
            `Reading ${currentReadingIndex + 1} of ${readingElements.length}`;

        currentUtterance = new SpeechSynthesisUtterance(text);
        currentUtterance.volume = preferences.volume / 100;
        currentUtterance.lang = "en-US";
        currentUtterance.rate = preferences.speech_rate;

        const utterance = currentUtterance;

        // Word highlighting, where supported by the browser.
        if (
            preferences.word_highlighting &&
            window.CSS?.highlights &&
            window.Highlight
        ) {
            utterance.onboundary = event => {
                if (
                    utterance !== currentUtterance ||
                    event.name !== "word"
                ) {
                    return;
                }

                const offset = raw.indexOf(text) + event.charIndex;
                const walker = document.createTreeWalker(
                    element,
                    NodeFilter.SHOW_TEXT
                );

                let start = offset;

                while (walker.nextNode()) {
                    const node = walker.currentNode;

                    if (start >= node.length) {
                        start -= node.length;
                        continue;
                    }

                    const remainingText = node.data.slice(start);
                    const whitespaceIndex = remainingText.search(/\s/);

                    const length = event.charLength ||
                        (whitespaceIndex === -1
                            ? remainingText.length
                            : whitespaceIndex);

                    if (!length) return;

                    const range = new Range();
                    range.setStart(node, start);
                    range.setEnd(
                        node,
                        Math.min(node.length, start + length)
                    );

                    element.classList.remove(
                        "access-reading-highlight"
                    );

                    CSS.highlights.set(
                        "spoken-word",
                        new Highlight(range)
                    );

                    break;
                }
            };
        }

        utterance.onend = () => {
            if (utterance !== currentUtterance || !isReading) return;

            currentUtterance = null;
            moveToNextLine();
        };

        utterance.onerror = event => {
            if (currentUtterance !== utterance) return;
            if (event.error !== "canceled" && event.error !== "interrupted") {
                stopReading();
                status.textContent = "Speech unavailable. Check your device voice settings.";
            }
        };

        window.speechSynthesis.resume();
        window.speechSynthesis.speak(utterance);
    }

    // ------------------------------------------
    // START READING
    // ------------------------------------------

    function readPage() {
        if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) {
            status.textContent =
                "Speech reading is not supported by this browser.";
            return;
        }

        if (!preferences.volume) { status.textContent = "Audio volume is set to zero."; return; }
        if (!preferences.speech_enabled) {
            status.textContent =
                "Please enable Speech Reading first.";
            return;
        }

        stopReading();

        const content = document.querySelector("main") || document.body;

        readingElements = Array.from(
            content.querySelectorAll("h1, h2, h3, p, li, button, a")
        ).filter(element => {
            return (
                !toolbar.contains(element) && element.getClientRects().length > 0 &&
                element.innerText.trim().length > 0 &&
                !element.closest("[hidden]") &&
                element.getAttribute("aria-hidden") !== "true"
            );
        });

        if (readingElements.length === 0) {
            readingProgress.textContent = "No readable content found.";
            return;
        }

        currentReadingIndex = 0;
        isReading = true;
        isPaused = false;

        readCurrentLine();
    }

    // ------------------------------------------
    // NEXT LINE
    // ------------------------------------------

    function moveToNextLine() {
        if (!isReading) return;

        if (currentReadingIndex < readingElements.length - 1) {
            currentReadingIndex++;
            isPaused = false;
            readCurrentLine();
        } else {
            stopReading();
            readingProgress.textContent = "You have reached the end.";
        }
    }

    // ------------------------------------------
    // PREVIOUS LINE
    // ------------------------------------------

    function moveToPreviousLine() {
        if (!isReading) return;

        if (currentReadingIndex > 0) {
            currentReadingIndex--;
            isPaused = false;
            readCurrentLine();
        } else {
            readingProgress.textContent = "You are at the first line.";
        }
    }

    // ------------------------------------------
    // PAUSE / RESUME
    // ------------------------------------------

    function toggleSpeechPause() {
        if (!isReading) return;

        if (isPaused) {
            isPaused = false;
            window.speechSynthesis.resume();
            readingProgress.textContent = "Reading resumed.";
        } else {
            isPaused = true;
            window.speechSynthesis.pause();
            readingProgress.textContent = "Reading paused.";
        }
    }

    // ------------------------------------------
    // KEYBOARD NAVIGATION + SHORTCUTS
    // ------------------------------------------

    document.addEventListener("keydown", event => {
        const target = event.target;

        // Do not interfere with typing or selecting form controls.
        if (
            target.matches(
                "input, textarea, select, [contenteditable='true']"
            )
        ) {
            return;
        }

        if (event.altKey && event.key.toLowerCase() === "a") {
            event.preventDefault();
            location.assign(_withTab("/accessibility"));
            return;
        }
        if (event.altKey && event.key.toLowerCase() === "r") {
            event.preventDefault();
            readPage();
            return;
        }
        if (event.altKey && ["+", "=", "-"].includes(event.key)) {
            event.preventDefault();
            const sizes = ["small", "medium", "large", "extra large"];
            const next = sizes[sizes.indexOf(preferences.font_size) + (event.key === "-" ? -1 : 1)];
            if (next) location.assign(_withTab("/accessibility?size=" + encodeURIComponent(next)));
            return;
        }
        // The following shortcuts only work while reading.
        if (!isReading) return;

        switch (event.key) {
            case "ArrowDown":
                event.preventDefault();
                moveToNextLine();
                break;

            case "ArrowUp":
                event.preventDefault();
                moveToPreviousLine();
                break;

            case " ":
                if (target.tagName === "BUTTON") return;

                event.preventDefault();
                toggleSpeechPause();
                break;

            case "Escape":
                event.preventDefault();
                stopReading();
                break;
        }
    });

    // ------------------------------------------
    // SPEECH BUTTON EVENTS
    // ------------------------------------------

    document.getElementById("read-page")
        .addEventListener("click", readPage);

    document.getElementById("stop-reading")
        .addEventListener("click", stopReading);


});
