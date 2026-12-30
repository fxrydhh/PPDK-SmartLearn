window.SmartAccess = (() => {
    const colours = {
        default:["#eae6ff","#30235a"], light:["#fff","#172440"],
        dark:["#212336","#f7f5ff"], "soft pastel":["#e1f3ee","#193e43"]
    };
    const palettes = {
        default:["#166346","#993454"], protanopia:["#144ca0","#904600"],
        deuteranopia:["#00578b","#783f8f"], tritanopia:["#00605b","#952750"],
        deuteranomaly:["#124c79","#7c4600"], protanomaly:["#2451a1","#803f14"]
    };
    function apply(root, p){
        const [paper, ink] = p.contrast ? ["black","yellow"] : colours[p.calm ? "soft pastel" : p.theme];
        const [good,bad] = palettes[p.palette];
        const sizes = {small:15,medium:18,large:22,"extra large":27};
        const face = p.font_style === "default" ? "Trebuchet MS" : p.font_style;
        const vars = {paper,ink,good,bad,face:'"'+face+'", Arial, sans-serif',
            size:sizes[p.font_size]+"px", letters:{default:"normal",wide:".06em","extra wide":".12em"}[p.spacing],
            lines:p.lines==="default"?1.4:p.lines,hit:({default:46,large:60,"extra large":76}[p.buttons])+"px",
            gap:p.gap==="wide"?"24px":"10px"};
        for(const [key,value] of Object.entries(vars)) root.style.setProperty("--"+key,value);
        root.classList.add("custom");
        root.classList.toggle("themed", !!(p.contrast || p.calm || p.theme !== "default"));
        if (root === document.body && p.font_style === "default")
            root.style.setProperty("--face", "Verdana, Arial, sans-serif");
        for(const [key,on] of Object.entries({simple:p.simplified_layout,focus:p.focus,still:p.calm||p.motion,heavy:p.bold}))
            root.classList.toggle(key,!!on);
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
                <button class="repeat">Repeat instructions</button>
                <button class="music" hidden>Play music</button>
            </div>
            <small class="clock"></small>
            <button class="rest" hidden>Break time · Resume</button>
            <p role="status" class="audio-note"></p>`;
        const find = name => root.querySelector("."+name);
        const question=find("question"), fruit=find("fruit"), answers=find("answers"), result=find("result");
        const step=find("step"), drop=find("drop"), rest=find("rest"), clock=find("clock");
        const music = new Audio();
        const song = find("music");
        if(p.music && !p.calm){
            song.hidden=false;
            music.src="/static/access/quiet.mp3";
            music.loop=true;
            music.volume=.15;
            song.onclick=async()=>{
                if(music.paused){
                    try{await music.play();song.textContent="Pause music";}
                    catch{find("audio-note").textContent="Music unavailable.";}
                } else {music.pause();song.textContent="Play music";}
            };
        }
        let voice, context, round=0, nextTimer, countdown, last=-Infinity, done=false;
        const drag = p.method==="drag and drop";
        let promptText;
        function speak(text, highlight=false){
            if(!window.speechSynthesis || !window.SpeechSynthesisUtterance){
                find("audio-note").textContent="Speech is unavailable on this device.";
                return;
            }
            speechSynthesis.cancel();
            question.textContent=promptText;
            const u=voice=new SpeechSynthesisUtterance(text);
            u.rate=p.speech_rate;
            u.volume=p.volume/100;
            if(highlight && p.word_highlighting){
                u.onboundary=e=>{
                    if(voice!==u || e.name!=="word") return;
                    const mark=document.createElement("mark");
                    mark.textContent=text.slice(e.charIndex).split(" ")[0];
                    question.replaceChildren(text.slice(0,e.charIndex),mark,text.slice(e.charIndex+mark.textContent.length));
                };
                u.onend=()=>{if(voice===u) question.textContent=promptText;};
            }
            speechSynthesis.speak(u);
        }
        function chime(ok){
            if(!p.effects || p.calm || !window.AudioContext) return;
            context ||= new AudioContext();
            const tone=context.createOscillator(), gain=context.createGain();
            tone.frequency.value=ok?620:330;
            gain.gain.value=.06;
            gain.gain.exponentialRampToValueAtTime(.001,context.currentTime+.19);
            tone.connect(gain).connect(context.destination);
            tone.start();tone.stop(context.currentTime+.2);
        }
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
            if(done || rest.hidden===false || (p.guard && performance.now()-last<450)) return;
            last=performance.now();
            const correct=n===1+(round+1)%count;
            const text=correct?(p.encourage?"Correct! Well done!":"Correct"):(p.encourage?"Try again. You can do it!":"Incorrect");
            result.dataset.ok=String(correct);
            result.textContent=[p.indicators==="text"?"":(correct?"✓":"✕"),p.indicators==="icons"?"":text].join(" ");
            result.setAttribute("aria-label",text);
            if(p.feedback) speak(text);
            chime(correct);
            if(correct){
                done=true;
                clearInterval(countdown);
                if(p.advance) nextTimer=setTimeout(()=>start(true),2500);
                else {step.hidden=false;step.textContent="Next question";step.onclick=()=>start(true);}
            }
        }
        function showAnswers(){
            step.hidden=true;
            answers.hidden=false;
            drop.hidden=!drag;
            promptText="Choose the matching number.";
            question.textContent=promptText;
            if(p.instructions) speak(promptText,true);
            tick();
            question.focus({preventScroll:true});
        }
        function start(move=false){
            if(move) round++;
            done=false;
            promptText=p.steps?"Count the apples.":"Count the apples and choose the matching number.";
            question.textContent=promptText;
            const amount=1+(round+1)%count;
            fruit.textContent="🍎".repeat(amount);
            fruit.setAttribute("aria-label",Array(amount).fill("apple").join(", "));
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
                if(p.instructions) speak(promptText,true);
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
        find("repeat").onclick=()=>speak(promptText,true);
        const reminder=p.breaks==="off"?null:setInterval(()=>{
            clearInterval(countdown); clearTimeout(nextTimer);
            rest.hidden=false;answers.inert=true;step.disabled=true;
            music.pause();song.textContent="Play music";
            rest.focus();
        },parseInt(p.breaks,10)*60000);
        rest.onclick=()=>{
            rest.hidden=true;answers.inert=false;step.disabled=false;
            if(done) start(true);
            else if(!answers.hidden) tick();
        };
        start();
        if(p.instructions && root.id!=="sample") speak(promptText,true);
        return ()=>{
            clearTimeout(nextTimer);clearInterval(countdown);clearInterval(reminder);
            if(voice) window.speechSynthesis?.cancel();
            music.pause();context?.close();root.replaceChildren();
        };
    }
    return {apply,practice};
})();
