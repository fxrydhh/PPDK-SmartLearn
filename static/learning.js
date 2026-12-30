/* Person 2: Learning Activity emoji visuals, instant feedback player, and progress handoff. */
(function () {
    "use strict";

    const PENDING_KEY = "smartlearn_pending_results";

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

    function wireAccessibilityButton() {
        const openBtn = document.getElementById("open-accessibility-btn");
        if (!openBtn) return;
        openBtn.addEventListener("click", () => {
            const toggle = document.getElementById("accessibility-toggle");
            if (toggle) {
                toggle.click();
                toggle.focus();
            }
        });
        document.addEventListener("keydown", (event) => {
            if (event.key !== "Escape") return;
            const panel = document.getElementById("accessibility-panel");
            const toggle = document.getElementById("accessibility-toggle");
            if (panel && !panel.hidden && toggle) {
                panel.hidden = true;
                toggle.setAttribute("aria-expanded", "false");
                toggle.focus();
            }
        });
    }

    function playTone(kind) {
        try {
            const AudioCtx = window.AudioContext || window.webkitAudioContext;
            if (!AudioCtx) return;
            const ctx = new AudioCtx();
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.type = "sine";
            osc.frequency.value = kind === "correct" ? 587.33 : 293.66;
            gain.gain.value = 0.06;
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.start();
            osc.stop(ctx.currentTime + 0.14);
        } catch (_err) {
            // Audio feedback is optional if browser blocks autoplay.
        }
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
        const response = await fetch(`/api/activities/${encodeURIComponent(activityId)}/complete`, {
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
            refreshDashboardSummary();
        }
    }

    async function refreshDashboardSummary() {
        const completedEl = document.getElementById("completed-count");
        const starsEl = document.getElementById("total-stars");
        if (!completedEl || !starsEl) return;
        try {
            const response = await fetch("/api/child/progress");
            if (!response.ok) return;
            const data = await response.json();
            completedEl.textContent = String(data.completed_count);
            starsEl.textContent = `${data.total_stars} ⭐`;
        } catch (_err) {
            // Leave server-rendered counts in place if offline.
        }
    }

    function initActivityPlayer(root) {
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
            feedbackText.textContent = message;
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
            roundSolved = false;
            roundHadMistake = false;
            nextBtn.hidden = true;
            updateSteps();

            roundPrompt.textContent = round.prompt;
            stimulusStage.innerHTML = "";
            choicesGrid.innerHTML = "";

            if (activityId === "picture_matching") {
                const targetFrame = document.createElement("div");
                targetFrame.className = "target-frame";
                targetFrame.setAttribute("role", "img");
                targetFrame.setAttribute("aria-label", round.target.label);
                targetFrame.innerHTML = emojiHtml(round.target.id, "is-target");
                stimulusStage.appendChild(targetFrame);
                setFeedback("neutral", "Tap the picture card that matches the big picture.");
            } else {
                const itemsWrap = document.createElement("div");
                itemsWrap.className = "counting-items";
                for (let i = 0; i < round.target_count; i += 1) {
                    const tile = document.createElement("div");
                    tile.className = "counting-item";
                    tile.innerHTML = emojiHtml(round.item_id, "is-count");
                    itemsWrap.appendChild(tile);
                }
                const eq = document.createElement("div");
                eq.className = "counting-equals";
                eq.setAttribute("aria-hidden", "true");
                eq.innerHTML = `<span>=</span><span class="counting-slot">?</span>`;
                stimulusStage.appendChild(itemsWrap);
                stimulusStage.appendChild(eq);
                setFeedback("neutral", "Count each picture, then tap the matching number.");
            }

            round.choices.forEach((choice) => {
                const btn = document.createElement("button");
                btn.type = "button";
                btn.className = "choice-card";
                btn.dataset.choiceId = choice.id;

                if (activityId === "picture_matching") {
                    btn.innerHTML = `${emojiHtml(choice.id)}<span class="choice-status" aria-hidden="true"></span>`;
                    btn.setAttribute("aria-label", choice.label);
                } else {
                    btn.classList.add("is-number");
                    btn.innerHTML = `<span>${choice.label}</span><span class="choice-status" aria-hidden="true"></span>`;
                    btn.setAttribute("aria-label", `Number ${choice.label}`);
                }

                btn.addEventListener("click", () => handleChoice(btn, choice, round));
                choicesGrid.appendChild(btn);
            });
        }

        function handleChoice(button, choice, round) {
            if (roundSolved) return;
            const started = performance.now();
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
                    statusSpan.textContent = `${EMOJIS.check} Correct`;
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
                    isLast ? "Correct! Tap See My Score to finish." : "Correct! Great work. Tap Next Question."
                );
                playTone("correct");
                window.__lastFeedbackMs = Number((performance.now() - started).toFixed(2));
                nextBtn.focus();
            } else {
                roundHadMistake = true;
                wrongAttempts += 1;
                button.classList.add("is-wrong");
                if (statusSpan) {
                    statusSpan.textContent = `${EMOJIS.tryIcon} Try again`;
                }
                setFeedback("retry", "Good try. That is not the match yet. Try another card.");
                playTone("retry");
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

        function computeLocalStars(score, maxScore, attempts) {
            if (score === maxScore && attempts <= maxScore + 1) return 3;
            if ((score === maxScore && attempts <= maxScore + 3) || (score / maxScore) >= 0.7) return 2;
            return 1;
        }

        function finishActivity() {
            roundSteps.querySelectorAll(".round-step").forEach((step, stepIdx) => {
                step.classList.remove("is-current");
                step.classList.add("is-done");
                step.textContent = EMOJIS.check;
                step.setAttribute("aria-label", `Round ${stepIdx + 1} completed`);
            });
            playPanel.hidden = true;
            completionPanel.hidden = false;

            const maxScore = rounds.length;
            const localStars = computeLocalStars(firstTryCorrect, maxScore, totalAttempts);
            document.getElementById("final-score").textContent = `${firstTryCorrect} / ${maxScore}`;
            document.getElementById("final-attempts").textContent = String(totalAttempts);
            document.getElementById("final-stars").textContent = `${localStars} ⭐`;
            document.getElementById("completion-message").textContent =
                `You completed ${activityTitle} and got ${firstTryCorrect} out of ${maxScore} on the first try.`;
            renderCompletionStars(localStars);

            lastPayload = {
                score: firstTryCorrect,
                max_score: maxScore,
                attempts: totalAttempts,
                correct_count: rounds.length,
                incorrect_count: wrongAttempts,
            };
            saveResult(lastPayload);
        }

        nextBtn.addEventListener("click", () => {
            if (index < rounds.length - 1) {
                index += 1;
                renderRound();
            } else {
                finishActivity();
            }
        });

        retrySaveBtn.addEventListener("click", () => {
            if (!lastPayload) return;
            const pending = readPending().filter((item) => item.payload !== lastPayload);
            writePending(pending);
            saveResult(lastPayload);
        });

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
            target.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
            history.replaceState(null, "", "#my-rewards");
            target.classList.remove("is-highlighted");
            // Force reflow so rapid clicks replay the gentle highlight.
            void target.offsetWidth;
            target.classList.add("is-highlighted");
            clearTimeout(timer);
            timer = setTimeout(() => target.classList.remove("is-highlighted"), 800);
        });
    }

    document.addEventListener("DOMContentLoaded", () => {
        wireAccessibilityButton();
        wireSmoothRewardsLink();

        const playerRoot = document.getElementById("activity-app");
        if (playerRoot) {
            initActivityPlayer(playerRoot);
        } else {
            syncPendingResults();
        }
    });
}());
