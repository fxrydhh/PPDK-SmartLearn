(() => {
    const el = id => document.getElementById(id);
    const _tabId = new URLSearchParams(location.search).get("tab");
    const _withTab = url => _tabId ? `${url}${url.includes("?") ? "&" : "?"}tab=${encodeURIComponent(_tabId)}` : url;
    const {info, groups, token} = JSON.parse(el("config").textContent);
    const fields = Object.assign({}, ...Object.values(groups));
    const presets = [
        ["Aa", "Reading Support", {font_size:"large", spacing:"wide", lines:"1.5", instructions:1, speech_enabled:1}],
        ["◐", "High Visibility", {contrast:1, buttons:"large", bold:1}],
        ["☁", "Calm Mode", {calm:1, theme:"soft pastel", motion:1, effects:0, music:0}],
        ["◎", "Focus Mode", {focus:1, simplified_layout:1, steps:1}],
        ["♫", "Audio Support", {instructions:1, speech_enabled:1, feedback:1, speech_rate:.75, volume:75}],
        ["☝", "Easy Touch", {buttons:"extra large", gap:"wide", method:"tap", guard:1}]
    ];
    let draft = {...info.values};
    const size = new URLSearchParams(location.search).get("size");
    if (fields.font_size[1].includes(size)) draft.font_size = size;
    let dispose = () => {};
    let busy = false;
    const choices = () => Number(el("choices")?.value || info.choices);
    function sample(id="sample"){
        dispose();
        dispose = SmartAccess.practice(el(id), draft, choices());
    }
    function sync(){
        for (const [key, value] of Object.entries(draft)) {
            const input = el(key);
            if (input.type === "checkbox") input.checked = !!value;
            else input.value = value;
        }
        document.querySelector('output[for="volume"]').textContent = draft.volume + "%";
        sample();
    }
    for (const [icon, label, values] of presets) {
        const button = document.createElement("button");
        const badge = document.createElement("span");
        badge.ariaHidden = "true";
        badge.textContent = icon;
        button.append(badge, label);
        button.onclick = () => {
            Object.assign(draft, values);
            sync();
            el("notice").textContent = label + " applied to the sample. You can still edit it.";
        };
        el("presets").append(button);
    }
    if (el("choices")) {
        el("choices").value = info.choices;
        el("choices").onchange = () => sample();
    }
    for (const [key, [, options]] of Object.entries(fields)) {
        const input = el(key);
        input.oninput = () => {
            draft[key] = input.type === "checkbox" ? Number(input.checked)
                : typeof options[0] === "number" ? Number(input.value) : input.value;
            el("notice").textContent = "";
            sync();
        };
    }
    el("reset").onclick = () => {
        draft = {...info.defaults};
        if (el("choices")) el("choices").value = 3;
        sync();
        el("notice").textContent = "Defaults loaded for preview.";
    };
    function review(active){
        if (busy) return;
        for (const id of ["editor","next","reset"]) el(id).hidden = active;
        for (const id of ["review","back","confirm"]) el(id).hidden = !active;
        el("notice").textContent = "";
        el("stage").textContent = active ? "Step 2 of 2" : "Step 1 of 2";
        const title = document.querySelector("h1");
        title.textContent = active ? "Preview your settings" : "Accessibility settings";
        document.title = title.textContent + " · SmartLearn";
        title.focus();
        window.scrollTo(0,0);
        sample(active ? "trial" : "sample");
        const list = el("changes");
        list.replaceChildren();
        const add = text => {
            const item = document.createElement("li");
            item.textContent = text;
            list.append(item);
        };
        for(const [key, [name]] of Object.entries(fields)){
            const format = value => el(key).type === "checkbox" ? (value ? "On" : "Off")
                : value + (key === "volume" ? "%" : key === "speech_rate" ? "×" : "");
            if(draft[key] !== info.values[key]) add(name + " · " + format(info.values[key]) + " → " + format(draft[key]));
        }
        if(choices() !== info.choices) add("Answer choices · " + info.choices + " → " + choices());
        if(!list.children.length) add("No settings changed.");
    }
    el("next").onclick = () => review(true);
    el("back").onclick = () => review(false);
    el("cancel").onclick = () => location.assign(_withTab("/dashboard"));
    el("confirm").onclick = async () => {
        if (busy || el("review").hidden) return;
        busy = true;
        const payload = {values:draft};
        if(el("choices")) payload.choices = choices();
        const buttons = document.querySelectorAll("footer button");
        buttons.forEach(button => button.disabled = true);
        el("notice").textContent = "Saving…";
        try {
            const response = await fetch(_withTab(location.pathname), {
                method:"POST", headers:{"Content-Type":"application/json","X-Access-Token":token},
                body:JSON.stringify(payload), signal:AbortSignal.timeout?.(15000)
            });
            if (!response.ok || !(await response.json()).saved) throw Error();
            location.replace(_withTab("/dashboard"));
        } catch {
            el("notice").textContent = "Save could not be confirmed. Check your connection and try again.";
            busy = false;
            buttons.forEach(button => button.disabled = false);
        }
    };
    sync();
})();
