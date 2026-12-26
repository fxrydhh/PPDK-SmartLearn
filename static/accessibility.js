
document.addEventListener("DOMContentLoaded", () => {
    const API_URL = "/api/accessibility-preferences";

    const defaults = {
        font_style: "default",
        font_size: "medium",
        theme: "default",
        speech_enabled: 0,
        word_highlighting: 0,
        simplified_layout: 0,
        speech_rate: 1.0
    };

    let preferences = { ...defaults };
    let currentUtterance = null;
    let isPaused = false;
    let isReading = false;

    // -----------------------------------------
    // 1. CREATE ACCESSIBILITY TOOLBAR
    // -----------------------------------------

    const toolbar = document.createElement("div");
    toolbar.id = "accessibility-toolbar";

    toolbar.innerHTML = `
        <button
            type="button"
            id="accessibility-toggle"
            aria-expanded="false"
            aria-controls="accessibility-panel"
        >
            ♿ Accessibility
        </button>

        <section id="accessibility-panel" hidden>
            <h2>Accessibility Settings</h2>

            <label for="font-style">Font Style</label>
            <select id="font-style">
                <option value="default">Default</option>
                <option value="arial">Arial</option>
                <option value="verdana">Verdana</option>
                <option value="trebuchet">Trebuchet MS</option>
            </select>

            <label for="font-size">Font Size</label>
            <select id="font-size">
                <option value="small">Small</option>
                <option value="medium">Medium</option>
                <option value="large">Large</option>
            </select>

            <label for="theme">Display Theme</label>
            <select id="theme">
                <option value="default">Default</option>
                <option value="light">Light</option>
                <option value="dark">Dark</option>
                <option value="high-contrast">High Contrast</option>
            </select>

            <div class="accessibility-option">
                <label for="speech-enabled">
                    Speech Reading
                </label>
                <input type="checkbox" id="speech-enabled">
            </div>

            <div class="accessibility-option">
                <label for="speech-rate">Reading Pace</label>
                <span id="speech-rate-value">1.0×</span>
            </div>

            <input
                type="range"
                id="speech-rate"
                min="0.5"
                max="2.0"
                step="0.1"
                value="1.0"
                aria-label="Adjust speech reading pace"
            >

            <p id="reading-progress" aria-live="polite">
                Ready to read.
            </p>

            <p>
                Use ↑ and ↓ arrow keys to navigate reading.
                Press Space to pause or resume.
                Press Escape to stop.
            </p>

            <button type="button" id="read-page">
                🔊 Read Page
            </button>

            <button type="button" id="stop-reading">
                ⏹ Stop Reading
            </button>

            <div class="accessibility-option">
                <label for="word-highlighting">
                    Word Highlighting
                </label>
                <input type="checkbox" id="word-highlighting">
            </div>

            <div class="accessibility-option">
                <label for="simplified-layout">
                    Simplified Layout
                </label>
                <input type="checkbox" id="simplified-layout">
            </div>

            <button type="button" id="reset-accessibility">
                Reset Settings
            </button>

            <p id="accessibility-status"
               role="status"
               aria-live="polite"></p>
        </section>
    `;

    document.body.appendChild(toolbar);

    const panel = document.getElementById("accessibility-panel");
    const status = document.getElementById("accessibility-status");

    // -----------------------------------------
    // 2. ACCESSIBILITY TOOLBAR STYLING
    // -----------------------------------------

    const style = document.createElement("style");

    style.textContent = `
        #accessibility-toolbar {
            position: fixed;
            top: 15px;
            right: 15px;
            z-index: 9999;
            font-family: Arial, sans-serif;
        }

        #accessibility-toggle {
            padding: 12px 18px;
            border: 2px solid #333;
            border-radius: 10px;
            background: #ffffff;
            color: #222;
            cursor: pointer;
            font-size: 15px;
            font-weight: bold;
        }

        #accessibility-panel {
            width: 260px;
            max-width: calc(100vw - 30px);
            max-height: 80vh;
            overflow-y: auto;
            margin-top: 8px;
            padding: 18px;
            border: 2px solid #555;
            border-radius: 12px;
            background: white;
            color: #222;
            box-shadow: 0 4px 15px rgba(0,0,0,0.2);
        }

        #accessibility-panel[hidden] {
            display: none;
        }

        #accessibility-panel h2 {
            font-size: 19px;
            margin-top: 0;
        }

        #accessibility-panel label {
            display: block;
            margin-top: 12px;
            font-weight: bold;
        }

        #accessibility-panel select {
            width: 100%;
            padding: 9px;
            margin-top: 5px;
        }

        #accessibility-panel button {
            width: 100%;
            padding: 10px;
            margin-top: 12px;
            border: none;
            border-radius: 7px;
            background: #6355a5;
            color: white;
            cursor: pointer;
        }

        .accessibility-option {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 10px;
            margin-top: 12px;
        }

        .accessibility-option label {
            margin: 0;
        }

        .accessibility-option input {
            width: 20px;
            height: 20px;
        }

        body.access-small {
            font-size: 14px !important;
        }

        body.access-medium {
            font-size: 18px !important;
        }

        body.access-large {
            font-size: 22px !important;
        }

        body.access-medium p,
        body.access-medium li,
        body.access-medium label,
        body.access-large p,
        body.access-large li,
        body.access-large label {
            font-size: inherit;
        }

        body.access-font-arial {
            font-family: Arial, sans-serif !important;
        }

        body.access-font-verdana {
            font-family: Verdana, sans-serif !important;
        }

        body.access-font-trebuchet {
            font-family: "Trebuchet MS", sans-serif !important;
        }

        body.access-theme-light {
            background: #ffffff !important;
            color: #222222 !important;
        }

        body.access-theme-dark {
            background: #222222 !important;
            color: #ffffff !important;
        }

        body.access-theme-dark .activity-card,
        body.access-theme-dark .progress-card,
        body.access-theme-dark .welcome-card {
            background: #383838 !important;
            color: #ffffff !important;
        }

        body.access-theme-high-contrast {
            background: #000000 !important;
            color: #ffff00 !important;
        }

        body.access-theme-high-contrast p,
        body.access-theme-high-contrast h1,
        body.access-theme-high-contrast h2,
        body.access-theme-high-contrast h3,
        body.access-theme-high-contrast span {
            color: #ffff00 !important;
        }

        body.access-theme-high-contrast .activity-card,
        body.access-theme-high-contrast .progress-card,
        body.access-theme-high-contrast .welcome-card {
            background: #000000 !important;
            border: 2px solid #ffff00 !important;
        }

        .access-simplified .welcome-mascot,
        .access-simplified .activity-icon {
            display: none !important;
        }

        .access-simplified .activity-card,
        .access-simplified .progress-card,
        .access-simplified .welcome-card {
            box-shadow: none !important;
            border: 2px solid #777 !important;
        }

        ::highlight(spoken-word) {
            background-color: #fff3a0;
            color: #222;
        }

        .access-reading-highlight {
            outline: 3px solid #ff9800 !important;
            background: #fff3a0 !important;
            color: #222 !important;
            border-radius: 4px;
        }

        #accessibility-panel button:focus,
        #accessibility-panel select:focus,
        #accessibility-panel input:focus,
        #accessibility-toggle:focus {
            outline: 3px solid #ff9800;
            outline-offset: 3px;
        }
    `;

    document.head.appendChild(style);

    // -----------------------------------------
    // 3. APPLY PREFERENCES
    // -----------------------------------------

    function applyPreferences() {

        speechRateInput.value = preferences.speech_rate;
        speechRateValue.textContent = preferences.speech_rate.toFixed(1) + "×";
        const body = document.body;

        body.classList.remove(
            "access-small",
            "access-medium",
            "access-large",
            "access-font-arial",
            "access-font-verdana",
            "access-font-trebuchet",
            "access-theme-light",
            "access-theme-dark",
            "access-theme-high-contrast",
            "access-simplified"
        );

        body.classList.add(`access-${preferences.font_size}`);

        if (preferences.font_style !== "default") {
            body.classList.add(
                `access-font-${preferences.font_style}`
            );
        }

        if (preferences.theme !== "default") {
            body.classList.add(
                `access-theme-${preferences.theme}`
            );
        }

        if (preferences.simplified_layout) {
            body.classList.add("access-simplified");
        }

        stopReading();

        document.getElementById("font-style").value =
            preferences.font_style;

        document.getElementById("font-size").value =
            preferences.font_size;

        document.getElementById("theme").value =
            preferences.theme;

        document.getElementById("speech-enabled").checked =
            Boolean(preferences.speech_enabled);

        document.getElementById("word-highlighting").checked =
            Boolean(preferences.word_highlighting);

        document.getElementById("simplified-layout").checked =
            Boolean(preferences.simplified_layout);

    }

    // -----------------------------------------
    // 4. LOAD PREFERENCES FROM DATABASE
    // -----------------------------------------

    async function loadPreferences() {

        try {
            const response = await fetch(API_URL);

            if (!response.ok) {
                throw new Error("Unable to load accessibility settings.");
            }

            const data = await response.json();

            preferences = {
                ...defaults,
                ...data
            };

            applyPreferences();

            status.textContent = "Settings loaded successfully.";

        } catch (error) {
            console.error("Accessibility loading error:", error);
            status.textContent = "Could not load saved settings.";
            applyPreferences();
        }
    }

    // -----------------------------------------
    // 5. SAVE PREFERENCES TO DATABASE
    // -----------------------------------------

    // Serialize snapshots so an earlier request cannot overwrite a later edit.
    let pendingSave = Promise.resolve();

    function savePreferences() {
        const body = JSON.stringify(preferences);
        pendingSave = pendingSave.then(() => postPreferences(body));
        return pendingSave;
    }

    async function postPreferences(body) {

        try {
            status.textContent = "Saving settings...";

            const response = await fetch(API_URL, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body
            });

            const result = await response.json();

            if (!response.ok) {
                throw new Error(
                    result.message || "Unable to save settings."
                );
            }

            status.textContent = "Settings saved successfully.";

        } catch (error) {
            console.error("Accessibility saving error:", error);
            status.textContent =
                "Settings could not be saved. Please try again.";
        }
    }

    // -----------------------------------------
    // 6. UPDATE PREFERENCES
    // -----------------------------------------

    function updatePreference(key, value) {

        preferences[key] = value;

        applyPreferences();

        savePreferences();
    }

    document.getElementById("font-style").addEventListener(
        "change",
        event => updatePreference("font_style", event.target.value)
    );

    document.getElementById("font-size").addEventListener(
        "change",
        event => updatePreference("font_size", event.target.value)
    );

    document.getElementById("theme").addEventListener(
        "change",
        event => updatePreference("theme", event.target.value)
    );

    document.getElementById("speech-enabled").addEventListener(
        "change",
        event => updatePreference(
            "speech_enabled",
            event.target.checked ? 1 : 0
        )
    );

    document.getElementById("word-highlighting").addEventListener(
        "change",
        event => updatePreference(
            "word_highlighting",
            event.target.checked ? 1 : 0
        )
    );

    document.getElementById("simplified-layout").addEventListener(
        "change",
        event => updatePreference(
            "simplified_layout",
            event.target.checked ? 1 : 0
        )
    );

    
    // ==========================================
    // SPEECH READER: ADJUSTABLE PACE + NAVIGATION
    // ==========================================

    let readingElements = [];
    let currentReadingIndex = -1;

    const speechRateInput = document.getElementById("speech-rate");
    const speechRateValue = document.getElementById("speech-rate-value");
    const readingProgress = document.getElementById("reading-progress");


    // ------------------------------------------
    // ADJUST READING PACE
    // ------------------------------------------

    speechRateInput.addEventListener("input", event => {

        preferences.speech_rate = event.target.valueAsNumber;
        speechRateValue.textContent = preferences.speech_rate.toFixed(1) + "×";
        if (currentUtterance) currentUtterance.rate = preferences.speech_rate;
    });
    speechRateInput.addEventListener("change", savePreferences);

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
            behavior: "smooth",
            block: "center"
        });

        readingProgress.textContent =
            `Reading ${currentReadingIndex + 1} of ${readingElements.length}`;

        currentUtterance = new SpeechSynthesisUtterance(text);

        currentUtterance.lang = "en-US";
        currentUtterance.rate = preferences.speech_rate;
        const utterance = currentUtterance;

        // Keep line highlighting as fallback for voices without word events.
        if (preferences.word_highlighting && window.CSS?.highlights && window.Highlight) {
            utterance.onboundary = event => {
                if (utterance !== currentUtterance || event.name !== "word") return;
                const offset = raw.indexOf(text) + event.charIndex;
                const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
                let start = offset;
                while (walker.nextNode()) {
                    const node = walker.currentNode;
                    if (start >= node.length) {
                        start -= node.length;
                        continue;
                    }
                    const length = event.charLength || node.data.slice(start).search(/\s|$/);
                    if (!length) return;
                    const range = new Range();
                    range.setStart(node, start);
                    range.setEnd(node, Math.min(node.length, start + length));
                    element.classList.remove("access-reading-highlight");
                    CSS.highlights.set("spoken-word", new Highlight(range));
                    return;
                }
            };
        }

        currentUtterance.onend = () => {

            if (utterance !== currentUtterance || !isReading || isPaused) return;
            window.CSS?.highlights?.delete("spoken-word");
            element.classList.remove("access-reading-highlight");

            // Do not automatically advance.
            // Wait for the child's ArrowDown command.
            readingProgress.textContent =
                `Line ${currentReadingIndex + 1} completed. Press ↓ for next line.`;

        };

        currentUtterance.onerror = event => {
            if (utterance !== currentUtterance) return;

            if (event.error !== "canceled" && event.error !== "interrupted") {
                readingProgress.textContent = "Speech reading error.";
            }

        };

        window.speechSynthesis.speak(currentUtterance);

    }


    // ------------------------------------------
    // START READING
    // ------------------------------------------

    function readPage() {

        if (!("speechSynthesis" in window)) {
            status.textContent =
                "Speech reading is not supported by this browser.";
            return;
        }

        if (!preferences.speech_enabled) {
            status.textContent =
                "Please enable Speech Reading first.";
            return;
        }

        stopReading();

        const content = document.querySelector("main") || document.body;

        readingElements = Array.from(
            content.querySelectorAll("h1, h2, h3, p, li, button")
        ).filter(element => {

            return (
                !toolbar.contains(element) &&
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
    // KEYBOARD NAVIGATION
    // ------------------------------------------

    document.addEventListener("keydown", event => {

        if (!isReading) return;

        // Do not interfere with form inputs.
        if (
            event.target.matches(
                "input, textarea, select, [contenteditable='true']"
            )
        ) {
            return;
        }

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

                if (event.target.tagName === "BUTTON") return;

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


    // -----------------------------------------
    // 8. OPEN AND CLOSE TOOLBAR
    // -----------------------------------------

    document.getElementById("accessibility-toggle")
        .addEventListener("click", event => {

            const isHidden = panel.hidden;

            panel.hidden = !isHidden;

            event.currentTarget.setAttribute(
                "aria-expanded",
                String(isHidden)
            );
        });

    // -----------------------------------------
    // 9. RESET SETTINGS
    // -----------------------------------------

    document.getElementById("reset-accessibility")
        .addEventListener("click", async () => {

            stopReading();

            preferences = { ...defaults };

            applyPreferences();

            await savePreferences();
        });

    // -----------------------------------------
    // 10. INITIALIZE
    // -----------------------------------------

    // Avoid overwriting edits with a slow initial response.
    const controls = panel.querySelectorAll("input, select, button");
    controls.forEach(control => control.disabled = true);
    loadPreferences().finally(() => {
        controls.forEach(control => control.disabled = false);
    });

});
