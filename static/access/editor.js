(() => {
    const el = id => document.getElementById(id);
    const _tabId = new URLSearchParams(location.search).get("tab");
    const _withTab = url => _tabId ? `${url}${url.includes("?") ? "&" : "?"}tab=${encodeURIComponent(_tabId)}` : url;
    const {info, groups, token, backUrl, isTeacherSelf} = JSON.parse(el("config").textContent);
    const fields = Object.assign({}, ...Object.values(groups));
    const presets = isTeacherSelf
        ? [
            ["Aa", "Reading Support", "Larger text, wide spacing, and reading bar", {font_size:"large", spacing:"wide", lines:"1.5", speech_enabled:1, hover_reading:1}],
            ["\u25d0", "High Visibility", "Ivory on navy with bold text", {contrast:1, buttons:"large", bold:1}],
            ["Ab", "Dyslexia Support", "OpenDyslexic on warm paper", {font_style:"OpenDyslexic", theme:"warm paper", spacing:"wide", lines:"1.5"}],
            ["\u25ce", "Calm & Simple", "Less decoration and reduced motion", {motion:1, simplified_layout:1, theme:"warm paper"}],
            ["+", "Larger Controls", "Bigger buttons with extra spacing", {buttons:"extra large", gap:"wide", font_size:"large"}]
        ]
        : [
            ["Aa", "Reading Support", "Larger text and wider spacing", {font_size:"large", spacing:"wide", lines:"1.5", speech_enabled:1, hover_reading:1}],
            ["\u25d0", "High Visibility", "Ivory on navy with bold text", {contrast:1, buttons:"large", bold:1}],
            ["Ab", "Dyslexia Support", "OpenDyslexic on warm paper", {font_style:"OpenDyslexic", theme:"warm paper", spacing:"wide", lines:"1.5"}],
            ["\u25ce", "Focus Mode", "Less detail, one step at a time", {focus:1, simplified_layout:1, steps:1}],
            ["\u266b", "Audio Support", "Read instructions and results on request", {instructions:1, speech_enabled:1, hover_reading:1, feedback:1, speech_rate:.75, volume:75}],
            ["+", "Easy Touch", "Bigger buttons with more space", {buttons:"extra large", gap:"wide", method:"tap", guard:1}]
        ];
    let draft = {...info.values};
    const size = new URLSearchParams(location.search).get("size");
    if (fields.font_size[1].includes(size)) draft.font_size = size;
    let dispose = () => {};
    let busy = false;
    let answerCount = info.choices ?? 3;
    let activityDifficulty = info.difficulty || "standard";
    let activityDuration = info.duration || "standard";
    const choices = () => answerCount;
    const formatWord = value => value ? value.charAt(0).toUpperCase() + value.slice(1) : "";
    // Replay presets in selection order so removing one preserves overlapping choices.
    let base = {...draft}, layers = [];
    function matches(values) {
        return Object.entries(values).every(([key, value]) => draft[key] === value);
    }
    presets.forEach(([, label, , values]) => {
        if (!matches(values)) return;
        layers.push({label, values:{...values}});
        // Saved profiles contain final values only, without the previous custom settings.
        for (const key of Object.keys(values)) base[key] = info.defaults[key];
    });
    const history = [];
    function remember(){
        history.push(structuredClone({base, layers, values:draft, count:answerCount, difficulty:activityDifficulty, duration:activityDuration}));
        if (history.length > 50) history.shift();
    }
    function updateColours(){
        const {paper, ink, theme} = SmartAccess.appearance(draft);
        const body = document.body;
        body.dataset.theme = body.dataset.personal === "yes" ? theme : "default";
        SmartAccess.applyColourFilter(document.documentElement, draft.colour_filter);
        body.style.setProperty("--paper", paper);
        body.style.setProperty("--ink", ink);
        el("colour-note").hidden = !draft.contrast;
        el("contrast").setAttribute("aria-describedby","colour-note");
    }
    let testVoice;
    function stopTest(){
        if (testVoice) {
            testVoice = null;
            window.speechSynthesis?.cancel();
        }
        el("test-voice").textContent = "Test voice";
        el("voice-status").textContent = "";
    }
    el("test-voice").onclick = () => {
        if (testVoice) return stopTest();
        const status = el("voice-status");
        if (!draft.volume) { status.textContent = "Increase the volume to hear a sample."; return; }
        if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) {
            status.textContent = "Speech is unavailable on this device.";
            return;
        }
        PageReader.stop();
        speechSynthesis.cancel();
        const voice = testVoice = new SpeechSynthesisUtterance("Hello! What would you like to learn today?");
        voice.lang = "en-US";
        voice.rate = draft.speech_rate;
        voice.volume = draft.volume / 100;
        voice.onend = voice.onerror = event => {
            if (voice !== testVoice) return;
            testVoice = null;
            stopTest();
            if (event.error && !["interrupted","canceled"].includes(event.error))
                status.textContent = "Speech unavailable. Check your device voice settings.";
        };
        el("test-voice").textContent = "Stop voice";
        speechSynthesis.resume();
        speechSynthesis.speak(voice);
    };
    window.addEventListener("pagehide", () => {stopTest(); dispose();});
    window.addEventListener("pageshow", e => { if (e.persisted) location.reload(); });
    const preview = el("live-preview");
    const home = el("preview-home");
    const screens = preview.querySelectorAll("[data-screen]");
    let screen = "home";
    function sample() {
        dispose();
        dispose = () => {};
        home.hidden = !isTeacherSelf && screen !== "home";
        if (el("sample")) el("sample").hidden = !home.hidden;
        for (const button of screens) button.setAttribute("aria-pressed", String(button.dataset.screen === screen));
        if (home.hidden && el("sample")) {
            dispose = SmartAccess.practice(el("sample"), draft, choices());
        } else {
            SmartAccess.apply(home, draft);
            if (!isTeacherSelf) {
                const changed = draft.focus !== info.values.focus || draft.calm !== info.values.calm;
                home.dataset.mode = changed ? (draft.focus ? "focus" : draft.calm ? "calm" : "default") : info.mode;
            }
            home.dataset.font = draft.font_style;
        }
    }
    function changeScreen(name){
        stopTest();
        PageReader.stop();
        screen = name;
        sample();
        preview.scrollTop = 0;
    }
    for (const button of screens) button.onclick = () => changeScreen(button.dataset.screen);
    if (el("try-counting")) {
        el("try-counting").onclick = () => {
            changeScreen("practice");
            screens[1]?.focus();
        };
    }
    if (!isTeacherSelf && document.body.dataset.personal === "yes" && el("preview-stats")) {
        fetch(_withTab("/api/child/progress"), {cache:"no-store"}).then(response => {
            if (response.ok) return response.json();
        }).then(summary => {
            if (summary) el("preview-stats").textContent =
                `${summary.completed_count} completed · ${summary.total_stars} stars`;
        }).catch(() => {}); // The preview is usable without progress data.
    }
    function sync(){
        stopTest();
        updateColours();
        el("undo").disabled = !history.length;
        if (el("choices")) el("choices").value = answerCount;
        if (el("difficulty")) el("difficulty").value = activityDifficulty;
        if (el("duration")) el("duration").value = activityDuration;
        PageReader.configure(draft);
        const presetButtons = el("presets").children;
        presets.forEach(([, label, , values], i) => {
            const active = layers.some(layer => layer.label === label);
            presetButtons[i].setAttribute("aria-pressed", String(active));
            presetButtons[i].querySelector(".applied-label").textContent =
                matches(values) ? "\u2713 Applied \u00b7 Remove" : "Customised \u00b7 Remove";
            presetButtons[i].classList.toggle("applied", active);
            presetButtons[i].querySelector(".applied-label").hidden = !active;
        });
        for (const key of Object.keys(fields)) {
            const value = draft[key];
            const input = el(key);
            if (input.type === "checkbox") input.checked = !!value;
            else input.value = value;
        }
        document.querySelector('output[for="volume"]').textContent = draft.volume + "%";
        sample();
    }
    for (const [icon, label, description, values] of presets) {
        const button = document.createElement("button");
        const badge = document.createElement("span");
        badge.ariaHidden = "true";
        badge.textContent = icon;
        const copy = document.createElement("div");
        const title = document.createElement("strong");
        title.textContent = label;
        const hint = document.createElement("small");
        hint.textContent = description;
        const state = document.createElement("small");
        state.className = "applied-label";
        copy.append(title, hint, state);
        button.append(badge, copy);
        button.onclick = () => {
            remember();
            const removing = layers.some(layer => layer.label === label);
            if (removing) layers = layers.filter(layer => layer.label !== label);
            else layers.push({label, values:{...values}});
            draft = Object.assign({}, base, ...layers.map(layer => layer.values));
            sync();
            el("notice").textContent = label + (removing ? " removed from the preview." : " applied to the preview.");
        };
        el("presets").append(button);
    }
    if (el("choices")) {
        el("choices").value = info.choices;
        el("choices").onchange = () => {
            remember();
            answerCount = Number(el("choices").value);
            sync();
        };
    }
    if (el("difficulty")) {
        el("difficulty").value = activityDifficulty;
        el("difficulty").onchange = () => {
            remember();
            activityDifficulty = el("difficulty").value;
            sync();
        };
    }
    if (el("duration")) {
        el("duration").value = activityDuration;
        el("duration").onchange = () => {
            remember();
            activityDuration = el("duration").value;
            sync();
        };
    }
    for (const [key, [, options]] of Object.entries(fields)) {
        const input = el(key);
        if (key === "volume") {
            input.oninput = () => {
                stopTest();
                document.querySelector('output[for="volume"]').textContent = input.value + "%";
            };
        }
        input.onchange = () => {
            remember();
            draft[key] = input.type === "checkbox" ? Number(input.checked)
                : typeof options[0] === "number" ? Number(input.value) : input.value;
            base[key] = draft[key];
            for (const layer of layers) delete layer.values[key];
            layers = layers.filter(layer => Object.keys(layer.values).length);
            el("notice").textContent = "";
            sync();
        };
    }
    el("undo").onclick = () => {
        const last = history.pop();
        if (!last) return;
        draft = last.values;
        base = last.base;
        layers = last.layers;
        answerCount = last.count;
        activityDifficulty = last.difficulty || "standard";
        activityDuration = last.duration || "standard";
        sync();
        el("notice").textContent = "Last change undone.";
    };
    el("reset").onclick = () => {
        remember();
        draft = {...info.defaults};
        base = {...draft};
        layers = [];
        if (el("choices")) answerCount = 3;
        if (el("difficulty")) activityDifficulty = "standard";
        if (el("duration")) activityDuration = "standard";
        sync();
        el("notice").textContent = "Defaults loaded for preview.";
    };
    function review(active){
        if (busy) return;
        stopTest();
        PageReader.stop();
        for (const id of ["editor","next","reset","undo"]) el(id).hidden = active;
        for (const id of ["review","back","confirm"]) el(id).hidden = !active;
        el("notice").textContent = "";
        el("stage").textContent = active ? "Step 2 of 2" : "Step 1 of 2";
        const title = document.querySelector("h1");
        title.textContent = active ? "Preview your settings" : "Accessibility settings";
        document.title = title.textContent + " · SmartLearn";
        title.focus();
        window.scrollTo(0,0);
        const holder = active ? el("trial") : document.querySelector("#editor .layout");
        holder.append(preview);
        sample();
        const list = el("changes");
        list.replaceChildren();
        const add = text => {
            const item = document.createElement("li");
            item.textContent = text;
            list.append(item);
        };
        for(const [key, [name]] of Object.entries(fields)){
            const format = value => el(key).type === "checkbox" ? (value ? "On" : "Off")
                : key === "volume" ? value + "%"
                : Array.from(el(key).options).find(option => option.value === String(value))?.textContent || value;
            if(draft[key] !== info.values[key]) add(name + " · " + format(info.values[key]) + " → " + format(draft[key]));
        }
        if(el("choices") && choices() !== info.choices) add("Answer choices · " + info.choices + " → " + choices());
        if(el("difficulty") && activityDifficulty !== (info.difficulty || "standard"))
            add("Learning activity difficulty · " + formatWord(info.difficulty || "standard") + " → " + formatWord(activityDifficulty));
        if(el("duration") && activityDuration !== (info.duration || "standard"))
            add("Learning activity duration · " + formatWord(info.duration || "standard") + " → " + formatWord(activityDuration));
        if(!list.children.length) add("No settings changed.");
    }
    el("next").onclick = () => review(true);
    el("back").onclick = () => review(false);
    el("cancel").onclick = () => location.assign(_withTab(backUrl || "/dashboard"));
    el("confirm").onclick = async () => {
        if (busy || el("review").hidden) return;
        busy = true;
        const payload = {values:draft};
        if(el("choices")) payload.choices = choices();
        if(el("difficulty")) payload.difficulty = activityDifficulty;
        if(el("duration")) payload.duration = activityDuration;
        const buttons = document.querySelectorAll("footer button");
        buttons.forEach(button => button.disabled = true);
        el("notice").textContent = "Saving…";
        try {
            const response = await fetch(_withTab(location.pathname), {
                method:"POST", headers:{"Content-Type":"application/json","X-Access-Token":token},
                body:JSON.stringify(payload), signal:AbortSignal.timeout?.(15000)
            });
            if (!response.ok || !(await response.json()).saved) throw Error();
            location.replace(_withTab(backUrl || "/dashboard"));
        } catch {
            el("notice").textContent = "Save could not be confirmed. Check your connection and try again.";
            busy = false;
            buttons.forEach(button => button.disabled = false);
            el("undo").disabled = !history.length;
        }
    };
    sync();
})();
