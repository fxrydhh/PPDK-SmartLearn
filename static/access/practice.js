window.SmartAccess = (() => {
    const colours = {
        default:["#eae6ff","#30235a"], light:["#fff","#172440"],
        dark:["#212336","#f7f5ff"], "warm paper":["#fff3d9","#412f25"], calm:["#f1f4fa","#33324e"]
    };
    function appearance(p) {
        const theme = p.calm && p.theme === "default" ? "calm" : p.theme;
        const [paper, ink] = p.contrast ? ["#14263b", "#fff4d8"] : colours[theme] || colours.default;
        return {paper, ink, good:"#166346", bad:"#91385b", theme:p.contrast ? "contrast" : theme};
    }

    function applyColourFilter(target, name) {
        const id = "filter-" + name;
        // Only reference the embedded SVG definitions, never a URL from a profile.
        const filter = document.getElementById(id);
        target.style.filter = filter?.closest(".colour-definitions") ? 'url("#' + id + '")' : "";
    }

    function apply(root, p){
        if (root === document.body) applyColourFilter(document.documentElement, p.colour_filter);
        const {paper,ink,good,bad} = appearance(p);
        const sizes = {small:15,medium:18,large:22,"extra large":27};
        const face = p.font_style === "default" ? (root.matches(".learning-world,#preview-home") ? "Nunito" : "Trebuchet MS") : p.font_style;
        const vars = {paper,ink,good,bad,face:'"'+face+'", Arial, sans-serif',
            size:sizes[p.font_size]+"px", letters:{default:"normal",wide:".06em","extra wide":".12em"}[p.spacing],
            lines:p.lines==="default"?1.4:p.lines,hit:({default:46,large:60,"extra large":76}[p.buttons])+"px",
            gap:p.gap==="wide"?"24px":"10px"};
        for(const [key,value] of Object.entries(vars)) root.style.setProperty("--"+key,value);
        root.classList.add("custom");
        root.dataset.theme = p.theme;
        root.classList.toggle("contrast", !!p.contrast);
        root.classList.toggle("wide-gap", p.gap === "wide");
        root.classList.toggle("large-text", ["large","extra large"].includes(p.font_size));
        root.classList.toggle("themed", !!(p.contrast || p.calm || p.theme !== "default"));
        if (root === document.body && p.font_style === "default" && !root.classList.contains("learning-world"))
            root.style.setProperty("--face", "Verdana, Arial, sans-serif");
        for(const [key,on] of Object.entries({simple:p.simplified_layout,focus:p.focus,still:p.calm||p.motion,heavy:p.bold}))
            root.classList.toggle(key,!!on);
    }

    function createAudio(root,p){
        const music = new Audio();
        const song = root.querySelector(".music");
        const note = root.querySelector(".audio-note");
        if(p.music && !p.calm){
            song.hidden=false;
            music.src="/static/access/quiet.mp3";
            music.loop=true;
            music.volume=p.volume/500;
            song.onclick=async()=>{
                if(music.paused){
                    try{await music.play();song.textContent="Pause music";}
                    catch{note.textContent="Music unavailable.";}
                } else {music.pause();song.textContent="Play music";}
            };
        }
        let context;
        function chime(ok){
            if(!p.volume || !p.effects || p.calm) return;
            const AudioEngine=window.AudioContext || window.webkitAudioContext;
            if(!AudioEngine) {note.textContent="Sound unavailable.";return;}
            try {
                context ||= new AudioEngine();
                if(context.state==="suspended") context.resume().catch(()=>note.textContent="Sound unavailable.");
                const tone=context.createOscillator(), gain=context.createGain();
                tone.frequency.value=ok?620:330;
                gain.gain.value=.06*p.volume/100;
                gain.gain.exponentialRampToValueAtTime(.001,context.currentTime+.19);
                tone.connect(gain).connect(context.destination);
                tone.start();tone.stop(context.currentTime+.2);
            } catch { note.textContent="Sound unavailable."; }
        }

        function stop(){
            music.pause();
            song.textContent="Play music";
        }
        return {chime,stop,dispose(){stop();context?.close();}};
    }

    function practice(root, prefs, count){
        const p = {...prefs};
        apply(root,p);
        root.innerHTML = `
            <strong>Counting practice</strong>
            <p class="ornament">Try it at your own pace.</p>
            <p class="question" tabindex="-1"></p>
            <div class="fruit" role="img"></div>
            <div class="drop" hidden>Drop a number here or tap it</div>
            <div class="row answers"></div>
            <output class="result" aria-live="polite"></output>
            <div class="row">
                <button class="step" hidden>Next</button>
                <button class="repeat">Read instructions</button>
                <button class="read-result" hidden>Read feedback</button>
                <button class="music" hidden>Play music</button>
            </div>
            <small class="clock"></small>
            <button class="rest" hidden>Break time · Resume</button>
            <p role="status" class="audio-note"></p>`;
        const find = name => root.querySelector("."+name);
        const question=find("question"), fruit=find("fruit"), answers=find("answers"), result=find("result");
        const step=find("step"), drop=find("drop"), rest=find("rest"), clock=find("clock");
        const audio = createAudio(root,p);
        const readResult = find("read-result");
        readResult.onclick = () => PageReader.read(result);
        find("repeat").onclick = () => PageReader.read(question);
        find("repeat").hidden = !(p.instructions || p.speech_enabled);
        let round=0, lastChoice, nextTimer, countdown, last=-Infinity, done=false;
        const drag = p.method==="drag and drop";
        let promptText;
        function tick(){
            clearInterval(countdown);
            clock.textContent="";
            if(p.timer==="off") return;
            let seconds=p.timer==="extended"?60:30;
            clock.textContent=seconds+" seconds";
            countdown=setInterval(()=>{
                clock.textContent= --seconds+" seconds";
                if(!seconds){
                    clearInterval(countdown);
                    clock.textContent="Time is up. Take your time and keep trying.";
                }
            },1000);
        }
        function answer(n){
            if(done || !rest.hidden || (p.guard && n===lastChoice && performance.now()-last<450)) return;
            lastChoice=n;
            last=performance.now();
            const correct=n===1+(round+1)%count;
            const text=correct?(p.encourage?"Correct! Well done!":"Correct"):(p.encourage?"Try again. You can do it!":"Incorrect");
            result.dataset.ok=String(correct);
            result.textContent=[p.indicators==="text"?"":(correct?"✓":"✕"),p.indicators==="icons"?"":text].join(" ");
            result.setAttribute("aria-label",text);
            readResult.hidden = !(p.feedback || p.speech_enabled);
            if (correct && !p.advance) {
                step.hidden=false;
                step.textContent="Next question";
                step.onclick=()=>start(true);
            }
            audio.chime(correct);
            if(correct){
                done=true;
                clearInterval(countdown);
                if(p.advance) nextTimer=setTimeout(async()=>{
                    await PageReader.whenIdle();
                    if(done && rest.hidden && root.contains(result)) start(true);
                },2500);
            }
        }
        function showAnswers(){
            step.hidden=true;
            answers.hidden=false;
            drop.hidden=!drag;
            promptText="Choose the matching number.";
            question.textContent=promptText;
            tick();
            question.focus({preventScroll:true});
        }
        function start(move=false){
            if (move) PageReader.stop();
            if(move) round++;
            done=false;
            lastChoice=null;
            promptText=p.steps?"Count the apples.":"Count the apples and choose the matching number.";
            question.textContent=promptText;
            const amount=1+(round+1)%count;
            fruit.textContent="🍎".repeat(amount);
            fruit.setAttribute("aria-label",Array(amount).fill("apple").join(", "));
            readResult.hidden=true;
            result.textContent="";
            result.removeAttribute("aria-label");
            delete result.dataset.ok;
            answers.hidden=!!p.steps;
            drop.hidden=!drag||!!p.steps;
            step.hidden=!p.steps;
            step.textContent="Show answers";
            step.onclick=showAnswers;
            clock.textContent="";
            if(!p.steps) tick();
            if(move){
                question.focus({preventScroll:true});
            }
        }
        for(let n=1;n<=count;n++){
            const button=document.createElement("button");
            button.textContent=n;
            button.onclick=()=>answer(n);
            button.draggable=drag;
            button.ondragstart=e=>e.dataTransfer.setData("text/plain",String(n));
            answers.append(button);
        }
        drop.ondragover=e=>e.preventDefault();
        drop.ondrop=e=>{
            e.preventDefault();
            const n=Number(e.dataTransfer.getData("text/plain"));
            if(Number.isInteger(n)&&n>=1&&n<=count) answer(n);
        };
        const reminder=p.breaks==="off"?null:setInterval(()=>{
            clearInterval(countdown); clearTimeout(nextTimer);
            rest.hidden=false;answers.inert=true;step.disabled=true;
            audio.stop();
            rest.focus();
        },parseInt(p.breaks,10)*60000);
        rest.onclick=()=>{
            rest.hidden=true;answers.inert=false;step.disabled=false;
            if(done) start(true);
            else if(!answers.hidden) tick();
        };
        start();
        return ()=>{
            clearTimeout(nextTimer);clearInterval(countdown);clearInterval(reminder);
            audio.dispose();root.replaceChildren();
        };
    }
    return {apply,practice,createAudio,appearance,applyColourFilter};
})();
