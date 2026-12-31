/* Person 2: Learning Activity emoji visuals, instant feedback player, and progress handoff. */
(function () {
    "use strict";

    const PENDING_KEY = "smartlearn_pending_results_" + document.body.dataset.child;
    const _tabId = new URLSearchParams(location.search).get("tab");
    const withTab = url => _tabId ? `${url}${url.includes("?") ? "&" : "?"}tab=${encodeURIComponent(_tabId)}` : url;

    const EMOJIS = {
        hippo: "🦛",
        lion: "🦁",
        turtle: "🐢",
        apple: "🍎",
        sun: "☀️",
        boat: "⛵",
        butterfly: "🦋",
        flower: "🌸",
        elephant: "🐘",
        frog: "🐸",
        penguin: "🐧",
        whale: "🐳",
        monkey: "🐵",
        panda: "🐼",
        banana: "🍌",
        strawberry: "🍓",
        watermelon: "🍉",
        car: "🚗",
        airplane: "✈️",
        train: "🚂",
        rocket: "🚀",
        rainbow: "🌈",
        balloon: "🎈",
        umbrella: "☂️",
        crab: "🦀",
        star: "⭐",
        fish: "🐟",
        dog: "🐶",
        cat: "🐱",
        cow: "🐄",
        duck: "🦆",
        bell: "🔔",
        drum: "🥁",
        correct: "🎉",
        retry: "💛",
        check: "✅",
        tryIcon: "🔁",
        starFilled: "⭐",
        starEmpty: "☆",
    };

    function emojiHtml(key, extraClass) {
        const cls = extraClass ? `emoji-art ${extraClass}` : "emoji-art";
        return `<span class="${cls}" aria-hidden="true">${EMOJIS[key] || "⭐"}</span>`;
    }

    function readPending() {
        try {
            const parsed = JSON.parse(localStorage.getItem(PENDING_KEY) || "[]");
            return Array.isArray(parsed) ? parsed : [];
        } catch (_err) {
            return [];
        }
    }

    function writePending(items) {
        try {
            localStorage.setItem(PENDING_KEY, JSON.stringify(items));
        } catch (_err) {
            // Storage may be unavailable in private mode.
        }
    }

    async function postCompletion(activityId, payload) {
        const response = await fetch(withTab(`/api/activities/${encodeURIComponent(activityId)}/complete`), {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        if (!response.ok) {
            throw new Error(`Save failed (${response.status})`);
        }
        return response.json();
    }

    async function syncPendingResults() {
        const pending = readPending();
        if (!pending.length) return;
        const remaining = [];
        let syncedCount = 0;
        for (const item of pending) {
            try {
                await postCompletion(item.activity_id, item.payload);
                syncedCount += 1;
            } catch (_err) {
                remaining.push(item);
            }
        }
        writePending(remaining);
        if (syncedCount > 0) {
            const banner = document.getElementById("sync-banner");
            if (banner) {
                banner.textContent = `Saved ${syncedCount} pending activity result${syncedCount === 1 ? "" : "s"}.`;
                banner.hidden = false;
            }
            window.location.reload();
        }
    }

    const SOUND_FILES = {
        dog: "/static/sounds/dog.ogg",
        cat: "/static/sounds/cat.ogg",
        cow: "/static/sounds/cow.ogg",
        duck: "/static/sounds/duck.ogg",
        frog: "/static/sounds/frog.ogg",
        lion: "/static/sounds/lion.ogg",
        car: "/static/sounds/car.ogg",
        train: "/static/sounds/train.ogg",
        bell: "/static/sounds/bell.ogg",
        drum: "/static/sounds/drum.ogg",
    };

    function createSoundEffectPlayer(prefs) {
        const failedClips = new Set();
        let activeAudio = null;
        let activeCtx = null;
        let clipTimer = null;
        let beatTimers = [];
        let lastExploredBtn = null;

        function clearExploreHighlight() {
            if (lastExploredBtn) {
                lastExploredBtn.classList.remove("is-exploring");
                lastExploredBtn = null;
            }
        }

        function stopPreview() {
            if (clipTimer !== null) {
                clearTimeout(clipTimer);
                clipTimer = null;
            }
            beatTimers.forEach((id) => clearTimeout(id));
            beatTimers = [];
            if (activeAudio) {
                activeAudio.pause();
                activeAudio.currentTime = 0;
                activeAudio = null;
            }
            if (activeCtx) {
                try { activeCtx.close(); } catch (_err) { /* ignore */ }
                activeCtx = null;
            }
        }

        function stopAll() {
            stopPreview();
            window.speechSynthesis?.cancel();
            if (window.PageReader?.stop) PageReader.stop();
        }

        function synthTone(type, startFreq, endFreq, dur, delay, vol, gainScale) {
            const Ctx = window.AudioContext || window.webkitAudioContext;
            if (!Ctx || !vol) return;
            activeCtx = activeCtx || new Ctx();
            const now = activeCtx.currentTime + (delay || 0);
            const osc = activeCtx.createOscillator();
            const gain = activeCtx.createGain();
            osc.type = type;
            osc.frequency.setValueAtTime(startFreq, now);
            if (endFreq && endFreq !== startFreq) {
                osc.frequency.exponentialRampToValueAtTime(Math.max(40, endFreq), now + dur);
            }
            const peak = Math.max(0.01, (vol / 100) * (gainScale || 0.2));
            gain.gain.setValueAtTime(0.0001, now);
            gain.gain.linearRampToValueAtTime(peak, now + Math.min(0.04, dur / 4));
            gain.gain.exponentialRampToValueAtTime(0.0001, now + dur);
            osc.connect(gain).connect(activeCtx.destination);
            osc.start(now);
            osc.stop(now + dur + 0.02);
        }

        function synthNoise(dur, delay, vol, filterFreq, gainScale) {
            const Ctx = window.AudioContext || window.webkitAudioContext;
            if (!Ctx || !vol) return;
            activeCtx = activeCtx || new Ctx();
            const length = Math.max(1, Math.floor(activeCtx.sampleRate * dur));
            const buffer = activeCtx.createBuffer(1, length, activeCtx.sampleRate);
            const data = buffer.getChannelData(0);
            for (let i = 0; i < length; i += 1) data[i] = Math.random() * 2 - 1;
            const source = activeCtx.createBufferSource();
            source.buffer = buffer;
            const filter = activeCtx.createBiquadFilter();
            filter.type = "bandpass";
            filter.frequency.value = filterFreq || 600;
            const gain = activeCtx.createGain();
            const now = activeCtx.currentTime + (delay || 0);
            const peak = Math.max(0.01, (vol / 100) * (gainScale || 0.16));
            gain.gain.setValueAtTime(0.0001, now);
            gain.gain.linearRampToValueAtTime(peak, now + 0.02);
            gain.gain.exponentialRampToValueAtTime(0.0001, now + dur);
            source.connect(filter).connect(gain).connect(activeCtx.destination);
            source.start(now);
            source.stop(now + dur + 0.02);
        }

        function playSynth(itemId) {
            const vol = prefs.volume ?? 75;
            if (!vol) return;
            const patterns = {
                dog: () => { synthTone("sawtooth", 340, 190, 0.12, 0, vol, 0.16); synthNoise(0.1, 0, vol, 700, 0.12); synthTone("sawtooth", 320, 175, 0.14, 0.22, vol, 0.15); },
                cat: () => { synthTone("triangle", 540, 820, 0.22, 0, vol, 0.18); synthTone("triangle", 820, 440, 0.32, 0.2, vol, 0.16); },
                cow: () => { synthTone("sawtooth", 145, 118, 0.72, 0, vol, 0.13); synthTone("triangle", 290, 236, 0.72, 0, vol, 0.1); },
                duck: () => { synthTone("square", 460, 320, 0.13, 0, vol, 0.09); synthNoise(0.12, 0, vol, 950, 0.12); synthTone("square", 440, 300, 0.13, 0.2, vol, 0.09); },
                frog: () => { synthTone("square", 190, 130, 0.16, 0, vol, 0.09); synthTone("square", 210, 135, 0.18, 0.26, vol, 0.09); },
                lion: () => { synthTone("sawtooth", 130, 68, 0.6, 0, vol, 0.14); synthNoise(0.55, 0.02, vol, 320, 0.16); },
                car: () => { synthTone("square", 415, 415, 0.18, 0, vol, 0.08); synthTone("square", 523, 523, 0.18, 0, vol, 0.08); synthTone("square", 415, 415, 0.24, 0.26, vol, 0.08); synthTone("square", 523, 523, 0.24, 0.26, vol, 0.08); },
                train: () => { synthTone("triangle", 523, 523, 0.3, 0, vol, 0.15); synthTone("triangle", 659, 659, 0.3, 0, vol, 0.13); synthNoise(0.14, 0.38, vol, 1400, 0.08); synthNoise(0.14, 0.56, vol, 1400, 0.08); },
                bell: () => { synthTone("sine", 1046, 1046, 0.55, 0, vol, 0.18); synthTone("sine", 2093, 2093, 0.38, 0, vol, 0.08); synthTone("sine", 1318, 1318, 0.55, 0.28, vol, 0.16); },
                drum: () => { synthTone("sine", 140, 48, 0.24, 0, vol, 0.26); synthNoise(0.08, 0, vol, 260, 0.12); synthTone("sine", 135, 46, 0.26, 0.28, vol, 0.24); },
            };
            (patterns[itemId] || (() => synthTone("sine", 520, 660, 0.2, 0, vol, 0.18)))();
        }

        function playItem(itemId, afterReading = false) {
            if (afterReading) stopPreview();
            else stopAll();
            const vol = prefs.volume ?? 75;
            if (!vol || !itemId) return;
            const url = SOUND_FILES[itemId];
            if (!url || failedClips.has(itemId)) {
                playSynth(itemId);
                return;
            }
            const clip = new Audio(url);
            clip.volume = vol / 100;
            activeAudio = clip;
            clip.addEventListener("error", () => {
                failedClips.add(itemId);
                if (activeAudio === clip) {
                    activeAudio = null;
                    playSynth(itemId);
                }
            }, { once: true });
            clip.play().then(() => {
                if (activeAudio === clip) {
                    // Cap longer wildlife recordings so hover/touch exploration stays responsive.
                    clipTimer = setTimeout(() => {
                        if (activeAudio === clip) stopPreview();
                    }, 2600);
                }
            }).catch(() => {
                if (activeAudio === clip) {
                    activeAudio = null;
                    playSynth(itemId);
                }
            });
        }

        function playTilePing() {
            stopAll();
            synthTone("sine", 660, 880, 0.16, 0, prefs.volume ?? 75, 0.18);
        }

        function playCountBeats(count) {
            stopAll();
            const vol = prefs.volume ?? 75;
            if (!vol) return;
            for (let i = 0; i < count; i += 1) {
                const timer = setTimeout(() => {
                    synthTone("sine", 523 + i * 32, 523 + i * 32, 0.22, 0, vol, 0.2);
                }, i * 650);
                beatTimers.push(timer);
            }
        }

        function speakNumber(label) {
            stopAll();
            const vol = prefs.volume ?? 75;
            if (!vol || !window.speechSynthesis || !window.SpeechSynthesisUtterance) return;
            const u = new SpeechSynthesisUtterance(String(label));
            u.lang = "en-US";
            u.rate = prefs.speech_rate || 1;
            u.volume = vol / 100;
            window.speechSynthesis.resume();
            window.speechSynthesis.speak(u);
        }

        return {
            playItem,
            stopPreview,
            playTilePing,
            playCountBeats,
            speakNumber,
            stopAll,
            markExploring(btn) {
                clearExploreHighlight();
                if (btn) {
                    btn.classList.add("is-exploring");
                    lastExploredBtn = btn;
                }
            },
            isExploring(btn) {
                return lastExploredBtn === btn;
            },
            clearExploreHighlight,
        };
    }

    function initActivityPlayer(root, profile) {
        const prefs = profile?.values || {volume:75, encourage:1, indicators:"both"};
        const audioMode = root.dataset.audioMode === "1" || Boolean(prefs.audio_activity_mode);
        const sfx = audioMode ? createSoundEffectPlayer(prefs) : null;
        const matching = root.dataset.activityType === "picture_matching";
        if (matching && audioMode) {
            // Play the actual clue after the neutral label without resetting the reading cursor.
            document.addEventListener("reader-stop-preview", sfx.stopPreview);
            root.addEventListener("reader-line-end", event => {
                const item = event.target.dataset.previewItem;
                if (item && !event.target.disabled) sfx.playItem(item, true);
            });
        }
        const audio = SmartAccess.createAudio(root,prefs);
        const playSoundBtn = root.querySelector(".play-stimulus-sound");
        const repeat = root.querySelector(".repeat");
        const show = root.querySelector(".show-answers");
        const drop = root.querySelector(".drop");
        const drag = prefs.method === "drag and drop";
        let autoNext, reminder, lastButton, lastTap, hoverDelay;
        if (!profile) root.querySelector(".audio-note").textContent = "Settings unavailable. Reload to try again.";
        repeat.hidden = !(prefs.instructions || prefs.speech_enabled);
        window.addEventListener("pagehide", () => {
            clearTimeout(autoNext);
            clearTimeout(hoverDelay);
            clearInterval(reminder);
            sfx?.stopAll();
            audio.dispose();
        });
        window.addEventListener("pageshow", event => { if(event.persisted) location.reload(); });
        const dataEl = document.getElementById("activity-rounds-data");
        if (!dataEl) return;
        const rounds = JSON.parse(dataEl.textContent);
        const activityId = root.dataset.activityId;
        const activityTitle = root.dataset.activityTitle || activityId;

        const roundCounter = document.getElementById("round-counter");
        const roundSteps = document.getElementById("round-steps");
        const roundPrompt = document.getElementById("round-prompt");
        const stimulusStage = document.getElementById("stimulus-stage");
        const feedbackBanner = document.getElementById("feedback-banner");
        const feedbackIcon = document.getElementById("feedback-icon");
        const feedbackText = document.getElementById("feedback-text");
        const choicesGrid = document.getElementById("choices-grid");
        const readFeedback = root.querySelector(".read-feedback");
        readFeedback.onclick = () => PageReader.read(feedbackBanner);
        const readScore = root.querySelector(".read-score");
        readScore.hidden = !(prefs.feedback || prefs.speech_enabled);
        readScore.onclick = () => PageReader.read(document.getElementById("completion-message"));
        const nextBtn = document.getElementById("next-round-btn");
        const playPanel = document.getElementById("play-panel");
        const completionPanel = document.getElementById("completion-panel");
        const saveStatus = document.getElementById("save-status");
        const retrySaveBtn = document.getElementById("retry-save-btn");

        let index = 0;
        let roundSolved = false;
        let firstTryCorrect = 0;
        let totalAttempts = 0;
        let wrongAttempts = 0;
        let roundHadMistake = false;
        let lastPayload = null;

        function setFeedback(kind, message) {
            feedbackBanner.classList.remove("is-correct", "is-retry");
            if (kind === "correct") {
                feedbackBanner.classList.add("is-correct");
                feedbackIcon.textContent = EMOJIS.correct;
            } else if (kind === "retry") {
                feedbackBanner.classList.add("is-retry");
                feedbackIcon.textContent = EMOJIS.retry;
            } else {
                feedbackIcon.textContent = "";
            }
            const result = kind !== "neutral";
            feedbackIcon.hidden = prefs.indicators === "text";
            feedbackText.hidden = result && prefs.indicators === "icons";
            feedbackText.textContent = message;
            feedbackBanner.setAttribute("aria-label", message);
            if (result) {
                audio.chime(kind === "correct");
                readFeedback.hidden = !(prefs.feedback || prefs.speech_enabled);
            }
        }

        function updateSteps() {
            roundSteps.querySelectorAll(".round-step").forEach((step, stepIdx) => {
                step.classList.remove("is-current", "is-done");
                const num = stepIdx + 1;
                if (stepIdx < index) {
                    step.classList.add("is-done");
                    step.textContent = EMOJIS.check;
                    step.setAttribute("aria-label", `Round ${num} completed`);
                } else {
                    step.textContent = String(num);
                    step.setAttribute("aria-label", `Round ${num}`);
                    if (stepIdx === index) {
                        step.classList.add("is-current");
                    }
                }
            });
            roundCounter.textContent = `Round ${index + 1} of ${rounds.length}`;
        }

        function renderRound() {
            const round = rounds[index];
            clearTimeout(hoverDelay);
            sfx?.stopAll();
            sfx?.clearExploreHighlight();
            PageReader.stop();
            roundSolved = false;
            roundHadMistake = false;
            nextBtn.hidden = true;
            updateSteps();

            roundPrompt.textContent = round.prompt;
            readFeedback.hidden = true;
            repeat.onclick = () => PageReader.read(roundPrompt);
            feedbackBanner.hidden = !!prefs.steps;
            show.hidden = !prefs.steps;
            choicesGrid.hidden = !!prefs.steps;
            drop.hidden = !drag || !!prefs.steps;
            show.onclick = () => {
                feedbackBanner.hidden = false;
                show.hidden = true;
                choicesGrid.hidden = false;
                drop.hidden = !drag;
                choicesGrid.firstElementChild.focus();
            };
            drop.ondragover = event => event.preventDefault();
            drop.ondrop = event => {
                event.preventDefault();
                const id = event.dataTransfer.getData("text/plain");
                Array.from(choicesGrid.children).find(btn => btn.dataset.choiceId === id)?.click();
            };
            stimulusStage.innerHTML = "";
            choicesGrid.innerHTML = "";

            if (playSoundBtn) {
                playSoundBtn.hidden = !audioMode;
                if (audioMode) {
                    if (root.dataset.activityType === "picture_matching") {
                        playSoundBtn.textContent = "Play the clue";
                        playSoundBtn.onclick = () => sfx.playItem(round.target.id);
                    } else {
                        playSoundBtn.textContent = "Play counting sounds";
                        playSoundBtn.onclick = () => sfx.playCountBeats(round.target_count);
                    }
                }
            }

            if (root.dataset.activityType === "picture_matching") {
                const targetFrame = document.createElement("div");
                targetFrame.className = "target-frame";
                targetFrame.setAttribute("role", audioMode ? "button" : "img");
                targetFrame.setAttribute("aria-label", audioMode ? "Listen to the clue" : "Picture to match");
                targetFrame.innerHTML = emojiHtml(round.target.id, "is-target");
                if (audioMode) {
                    targetFrame.dataset.previewItem = round.target.id;
                    targetFrame.tabIndex = 0;
                    const playTarget = () => sfx.playItem(round.target.id);
                    targetFrame.addEventListener("pointerenter", (e) => {
                        if (e.pointerType !== "mouse" || window.PageReader?.hoverEnabled) return;
                        clearTimeout(hoverDelay);
                        hoverDelay = setTimeout(playTarget, 120);
                    });
                    targetFrame.addEventListener("pointerleave", () => clearTimeout(hoverDelay));
                    targetFrame.addEventListener("focus", () => { if (!window.PageReader?.navigating) playTarget(); });
                    targetFrame.addEventListener("click", playTarget);
                    targetFrame.addEventListener("keydown", (e) => {
                        if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            playTarget();
                        }
                    });
                }
                stimulusStage.appendChild(targetFrame);
                setFeedback(
                    "neutral",
                    audioMode
                        ? "Hover, focus, or tap once to hear a sound. Tap the same card again to pick it."
                        : "Tap the picture card that matches the big picture."
                );
            } else {
                const itemsWrap = document.createElement("div");
                itemsWrap.className = "counting-items";
                for (let i = 0; i < round.target_count; i += 1) {
                    const tile = document.createElement("div");
                    tile.className = "counting-item";
                    tile.setAttribute("role", "img");
                    tile.setAttribute("aria-label", round.item_id);
                    tile.innerHTML = emojiHtml(round.item_id, "is-count");
                    if (audioMode) {
                        tile.tabIndex = 0;
                        tile.addEventListener("pointerenter", (e) => {
                            if (e.pointerType !== "mouse" || window.PageReader?.hoverEnabled) return;
                            clearTimeout(hoverDelay);
                            hoverDelay = setTimeout(() => sfx.playTilePing(), 90);
                        });
                        tile.addEventListener("pointerleave", () => clearTimeout(hoverDelay));
                        tile.addEventListener("focus", () => sfx.playTilePing());
                        tile.addEventListener("click", () => sfx.playTilePing());
                    }
                    itemsWrap.appendChild(tile);
                }
                const eq = document.createElement("div");
                eq.className = "counting-equals";
                eq.setAttribute("aria-hidden", "true");
                eq.innerHTML = `<span>=</span><span class="counting-slot">?</span>`;
                stimulusStage.appendChild(itemsWrap);
                stimulusStage.appendChild(eq);
                setFeedback(
                    "neutral",
                    audioMode
                        ? "Use Play counting sounds or touch each item, then tap a number twice to select it."
                        : "Count each picture, then tap the matching number."
                );
            }

            round.choices.forEach((choice, position) => {
                const btn = document.createElement("button");
                btn.type = "button";
                btn.className = "choice-card";
                btn.dataset.choiceId = choice.id;
                btn.draggable = drag;
                btn.ondragstart = event => event.dataTransfer.setData("text/plain", btn.dataset.choiceId);

                if (root.dataset.activityType === "picture_matching") {
                    btn.innerHTML = `${emojiHtml(choice.id)}<span class="choice-status" aria-hidden="true"></span>`;
                    btn.setAttribute("aria-label", (audioMode ? "Sound choice " : "Picture choice ") + (position + 1));
                    if (audioMode) btn.dataset.previewItem = choice.id;
                } else {
                    btn.classList.add("is-number");
                    btn.innerHTML = `<span>${choice.label}</span><span class="choice-status" aria-hidden="true"></span>`;
                    btn.setAttribute("aria-label", `Number ${choice.label}`);
                }

                if (audioMode) {
                    const previewSound = () => {
                        if (root.dataset.activityType === "picture_matching") sfx.playItem(choice.id);
                        else sfx.speakNumber(choice.label);
                    };
                    let lastPointerType = "mouse";
                    btn.addEventListener("pointerdown", (e) => {
                        lastPointerType = e.pointerType || "mouse";
                    });
                    btn.addEventListener("pointerenter", (e) => {
                        if (e.pointerType !== "mouse" || window.PageReader?.hoverEnabled) return;
                        clearTimeout(hoverDelay);
                        hoverDelay = setTimeout(previewSound, 120);
                    });
                    btn.addEventListener("pointerleave", () => clearTimeout(hoverDelay));
                    btn.addEventListener("focus", () => { if (!window.PageReader?.navigating) previewSound(); });
                    btn.addEventListener("click", () => {
                        // On touchscreens, first tap previews the sound; second tap submits the answer.
                        if (!roundSolved && lastPointerType === "touch" && !sfx.isExploring(btn)) {
                            sfx.markExploring(btn);
                            previewSound();
                            return;
                        }
                        sfx.clearExploreHighlight();
                        handleChoice(btn, choice, round);
                    });
                } else {
                    btn.addEventListener("click", () => handleChoice(btn, choice, round));
                }
                choicesGrid.appendChild(btn);
            });
        }

        function indicator(icon, text) {
            return prefs.indicators === "icons" ? icon : prefs.indicators === "text" ? text : icon + " " + text;
        }

        function handleChoice(button, choice, round) {
            if (roundSolved) return;
            const started = performance.now();
            if (prefs.guard && button === lastButton && started - lastTap < 450) return;
            lastButton = button;
            lastTap = started;
            totalAttempts += 1;

            const statusSpan = button.querySelector(".choice-status");

            if (choice.id === round.answer_id) {
                roundSolved = true;
                if (!roundHadMistake) {
                    firstTryCorrect += 1;
                }
                button.classList.remove("is-wrong");
                button.classList.add("is-correct");
                if (statusSpan) {
                    statusSpan.textContent = indicator(EMOJIS.check, "Correct");
                }
                const slot = stimulusStage.querySelector(".counting-slot");
                if (slot) {
                    slot.textContent = choice.label;
                }
                choicesGrid.querySelectorAll(".choice-card").forEach((card) => {
                    card.disabled = true;
                });
                const isLast = index === rounds.length - 1;
                nextBtn.textContent = isLast ? "See My Score" : "Next Question";
                nextBtn.hidden = false;
                setFeedback(
                    "correct",
                    prefs.advance || !prefs.encourage ? "Correct!" : isLast ? "Correct! Tap See My Score to finish." : "Correct! Great work. Tap Next Question."
                );
                if (prefs.advance) {
                    autoNext = setTimeout(async () => {
                        await PageReader.whenIdle();
                        if (round === rounds[index] && roundSolved && !playPanel.hidden) nextBtn.click();
                    }, 2500);
                }
                window.__lastFeedbackMs = Number((performance.now() - started).toFixed(2));
                nextBtn.focus();
            } else {
                roundHadMistake = true;
                wrongAttempts += 1;
                button.classList.add("is-wrong");
                if (statusSpan) {
                    statusSpan.textContent = indicator(EMOJIS.tryIcon, "Try again");
                }
                setFeedback("retry", !prefs.encourage ? "Incorrect." : "Good try. That is not the match yet. Try another card.");
                window.__lastFeedbackMs = Number((performance.now() - started).toFixed(2));
            }
        }

        function renderCompletionStars(count) {
            const container = document.getElementById("completion-stars");
            container.innerHTML = "";
            for (let i = 1; i <= 3; i += 1) {
                const span = document.createElement("span");
                span.className = "emoji-art is-star";
                span.textContent = i <= count ? EMOJIS.starFilled : EMOJIS.starEmpty;
                container.appendChild(span);
            }
        }

        async function saveResult(payload) {
            saveStatus.className = "save-status";
            saveStatus.textContent = "Saving your progress...";
            retrySaveBtn.hidden = true;
            try {
                const data = await postCompletion(activityId, payload);
                saveStatus.classList.add("is-ok");
                saveStatus.textContent = "Progress saved to your rewards.";
                const starsEarned = data.record.stars_earned;
                renderCompletionStars(starsEarned);
                document.getElementById("final-stars").textContent = `${starsEarned} ⭐`;
                window.dispatchEvent(new CustomEvent("smartlearn:activityComplete", {
                    detail: { activityId, record: data.record, summary: data.summary },
                }));
            } catch (_err) {
                const pending = readPending();
                pending.push({ activity_id: activityId, payload });
                writePending(pending);
                saveStatus.classList.add("is-error");
                saveStatus.textContent = "Saved on this device. It will sync when you are back online.";
                retrySaveBtn.hidden = false;
            }
        }

        function computeLocalStars(score, maxScore) {
            const percent = 100 * score / maxScore;
            return percent >= 80 ? 3 : percent >= 50 ? 2 : 1;
        }

        function finishActivity() {
            clearTimeout(hoverDelay);
            sfx?.stopAll();
            PageReader.stop();
            clearInterval(reminder);
            audio.stop();
            roundSteps.querySelectorAll(".round-step").forEach((step, stepIdx) => {
                step.classList.remove("is-current");
                step.classList.add("is-done");
                step.textContent = EMOJIS.check;
                step.setAttribute("aria-label", `Round ${stepIdx + 1} completed`);
            });
            playPanel.hidden = true;
            completionPanel.hidden = false;

            const maxScore = rounds.length;
            const localStars = computeLocalStars(firstTryCorrect, maxScore);
            document.getElementById("final-score").textContent = `${firstTryCorrect} / ${maxScore}`;
            document.getElementById("final-attempts").textContent = String(totalAttempts);
            document.getElementById("final-stars").textContent = `${localStars} ⭐`;
            const starWord = localStars === 1 ? "star" : "stars";
            const completionMsg = document.getElementById("completion-message");
            completionMsg.textContent =
                `You completed ${activityTitle} and got ${firstTryCorrect} out of ${maxScore} on the first try. You earned ${localStars} ${starWord}!`;
            renderCompletionStars(localStars);
            if (prefs.speech_enabled || prefs.feedback) {
                PageReader.read(completionMsg);
            }

            lastPayload = {
                completion_id: root.dataset.play,
                child_id: Number(document.body.dataset.child),
                score: firstTryCorrect,
                max_score: maxScore,
                attempts: totalAttempts,
                correct_count: rounds.length,
                incorrect_count: wrongAttempts,
            };
            saveResult(lastPayload);
        }

        nextBtn.addEventListener("click", () => {
            clearTimeout(autoNext);
            if (!roundSolved || playPanel.hidden) return;
            if (index < rounds.length - 1) {
                index += 1;
                renderRound();
            } else {
                finishActivity();
            }
        });

        retrySaveBtn.addEventListener("click", () => {
            if (!lastPayload) return;
            const pending = readPending().filter((item) => item.payload.completion_id !== lastPayload.completion_id);
            writePending(pending);
            saveResult(lastPayload);
        });

        if (parseInt(prefs.breaks, 10)) {
            reminder = setInterval(() => {
                clearTimeout(autoNext);
                audio.stop();
                root.querySelector(".audio-note").textContent = "Time for a break. Continue when ready.";
            }, parseInt(prefs.breaks, 10) * 60000);
        }
        renderRound();
    }

    function wireSmoothRewardsLink() {
        const link = document.querySelector('a[href="#my-rewards"]');
        const target = document.getElementById("my-rewards");
        if (!link || !target) return;
        const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        let timer = null;
        link.addEventListener("click", (event) => {
            event.preventDefault();
            target.scrollIntoView({ behavior: reduced || document.body.classList.contains("still") ? "auto" : "smooth", block: "start" });
            history.replaceState(null, "", "#my-rewards");
            target.classList.remove("is-highlighted");
            // Force reflow so rapid clicks replay the gentle highlight.
            void target.offsetWidth;
            target.classList.add("is-highlighted");
            clearTimeout(timer);
            timer = setTimeout(() => target.classList.remove("is-highlighted"), 800);
        });
    }

    document.addEventListener("DOMContentLoaded", async () => {
        wireSmoothRewardsLink();

        const playerRoot = document.getElementById("activity-app");
        if (playerRoot) {
            initActivityPlayer(playerRoot, await window.accessProfile);
        } else {
            syncPendingResults();
        }
    });
}());
