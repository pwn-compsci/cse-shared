(() => {
  if (document.getElementById('practice-tutor-launcher')) return;
  const base = new URL('./', document.currentScript.src);
  const attempt = new URL(location.href).searchParams.get('attempt');
  const endpoint = name => { const url = new URL(name, base); if (attempt) url.searchParams.set('attempt', attempt); return url; };
  let contextKey;
  const contextLabel = document.createElement('span');
  contextLabel.className = 'tutor-context-label';
  contextLabel.title = 'Uses saved files from this attempt';
  contextLabel.setAttribute('aria-live', 'polite');
  if (location.pathname.includes('/practice-editor/')) return;
  const standalone = document.body.dataset.tutorStandalone === 'true';
  const requestedTrace=new URL(location.href||base.href).searchParams.get('trace');
  const style = document.createElement('style');
  style.textContent = `
#practice-tutor-launcher,#practice-tutor-window{font:14px system-ui,sans-serif;box-sizing:border-box;color:#edf2f7;z-index:2147483000}
#practice-tutor-launcher{position:fixed;right:20px;bottom:22px;width:58px;height:58px;border:1px solid #90b9e4;border-radius:50%;background:#214e7b;box-shadow:0 4px 20px #0007;cursor:pointer;font-size:25px}
#practice-tutor-launcher:hover{background:#2b659e}
#practice-tutor-launcher[data-open=true]{width:36px;height:36px;font-size:18px;opacity:.9}
#practice-tutor-launcher{touch-action:none;cursor:grab}
#practice-tutor-launcher:active{cursor:grabbing}
#practice-tutor-window{position:fixed;right:20px;bottom:72px;width:min(420px,calc(100vw - 32px));max-height:calc(100dvh - 115px);background:#172535;border:1px solid #54728e;border-radius:14px;box-shadow:0 8px 36px #0008;overflow:auto;padding:10px 12px}
#practice-tutor-window[data-expanded=true]{width:min(900px,calc(100vw - 32px));height:calc(100dvh - 90px);display:flex;flex-direction:column}
#practice-tutor-window[data-expanded=true] [role=log]{flex:1;min-height:80px;height:auto}
#practice-tutor-window[data-expanded=true] header,#practice-tutor-window[data-expanded=true] form,#practice-tutor-window[data-expanded=true] .tutor-history-tools,#practice-tutor-window[data-expanded=true] [role=status]{flex-shrink:0}
#practice-tutor-window .tutor-trace{margin-top:12px;border-top:1px solid #54728e;padding-top:10px}
#practice-tutor-window .tutor-trace-link{display:inline-block;color:#b9dcff;text-decoration:underline;text-underline-offset:3px;margin:4px 0;cursor:pointer}
#practice-tutor-window .tutor-trace-link:focus-visible{outline:3px solid #c6e8ff;outline-offset:3px}
#practice-tutor-window .tutor-trace-source{max-height:200px;overflow:auto;white-space:pre;font-size:12px;background:#0c1824;padding:8px}
#practice-tutor-window .tutor-trace-current{background:#234d70;outline:1px solid #86bde6}
#practice-tutor-window .tutor-trace-controls{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}
#practice-tutor-window .tutor-trace-values{width:100%;border-collapse:collapse;margin:8px 0}
#practice-tutor-window .tutor-trace-values th,#practice-tutor-window .tutor-trace-values td{border:1px solid #54728e;padding:5px;text-align:left;overflow-wrap:anywhere}
#practice-tutor-window .tutor-trace-stale{color:#ffcf8b}
#practice-tutor-window [hidden],#practice-tutor-window[hidden],#practice-tutor-launcher[hidden]{display:none!important}
#practice-tutor-window header{display:flex;align-items:center;gap:4px;height:28px;margin-bottom:6px;cursor:grab;touch-action:none;user-select:none}
#practice-tutor-window header:active{cursor:grabbing}
#practice-tutor-window .tutor-grip{flex:1;color:#7f9bb4;font-size:17px;letter-spacing:3px;padding-left:3px}
#practice-tutor-window .tutor-sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap;border:0}
#practice-tutor-window button,#practice-tutor-window textarea{font:inherit;box-sizing:border-box;border:1px solid #7391ab;border-radius:6px}
#practice-tutor-window button{background:#214e7b;color:#fff;padding:7px 12px;cursor:pointer}
#practice-tutor-window button:disabled{opacity:.6;cursor:not-allowed}
#practice-tutor-window .tutor-trace-next:disabled{background:#45515d;border-color:#677380;color:#c5cbd1}
#practice-tutor-window button:focus-visible,#practice-tutor-launcher:focus-visible,#practice-tutor-window textarea:focus-visible{outline:3px solid #c6e8ff;outline-offset:3px}
#practice-tutor-window textarea{display:block;width:100%;min-height:76px;resize:vertical;background:#0f1c2a;color:#fff;padding:10px;margin:8px 0}
#practice-tutor-window [role=log]{height:34dvh;min-height:130px;overflow:auto;overscroll-behavior:contain;overflow-wrap:anywhere;padding:4px 2px}
#practice-tutor-window .tutor-bubble{border-radius:10px;padding:10px 12px;margin:10px 0;max-width:90%;box-sizing:border-box;line-height:1.5;border:1px solid transparent}
#practice-tutor-window .tutor-you{background:#234e73;color:#f1f7ff;border-color:#547fa4;margin-left:auto}
#practice-tutor-window .tutor-aita{background:#193e3d;color:#e4f7f2;border-color:#4c8d87;margin-right:auto}
#practice-tutor-window .tutor-bubble > strong{display:block;font-size:11px;margin-bottom:4px;letter-spacing:.02em}
#practice-tutor-window .tutor-bubble p{white-space:pre-wrap;margin:0}
#practice-tutor-window .tutor-markup > *,#practice-tutor-window .tutor-markup > p{margin:0 0 .65em}
#practice-tutor-window .tutor-markup > :last-child{margin-bottom:0}
#practice-tutor-window .tutor-markup strong{font-size:inherit;letter-spacing:normal}
#practice-tutor-window .tutor-markup pre{overflow:auto;white-space:pre;background:#0f1c2a;padding:10px;border-radius:6px}
#practice-tutor-window .tutor-markup code{font-family:ui-monospace,monospace;background:#0f1c2a;border-radius:3px;padding:1px 3px}
#practice-tutor-window .tutor-markup pre code{padding:0}
#practice-tutor-window .tutor-markup a{color:#b9dcff;text-decoration:underline}
#practice-tutor-window .tutor-markup blockquote{border-left:3px solid #79a9af;padding-left:10px;margin-left:0}
#practice-tutor-window .tutor-markup ul,#practice-tutor-window .tutor-markup ol{padding-left:24px}
#practice-tutor-window .tutor-markup h1,#practice-tutor-window .tutor-markup h2,#practice-tutor-window .tutor-markup h3,#practice-tutor-window .tutor-markup h4,#practice-tutor-window .tutor-markup h5,#practice-tutor-window .tutor-markup h6{font-size:1.1em;line-height:1.4}
#practice-tutor-window .tutor-session{text-align:center;color:#b9cbdc;font-size:11px;margin:18px 0 8px}
#practice-tutor-window [role=status]{font-size:12px;color:#c3d3e2;line-height:1.5;margin:10px 0}
#practice-tutor-window .tutor-history-tools{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px}
#practice-tutor-window .tutor-context-label{flex:1;font-size:12px;color:#c3d3e2}
#practice-tutor-window .tutor-history-tools button{font-size:12px;padding:5px 8px}
#practice-tutor-window .tutor-icon{display:inline-flex;align-items:center;justify-content:center;box-sizing:border-box;width:28px;height:28px;padding:0;border:0;border-radius:7px;background:transparent;color:#b9dcff;text-decoration:none;font-size:20px;line-height:1;cursor:pointer}
#practice-tutor-window .tutor-icon:hover{background:#2a4258;color:#fff}
#practice-tutor-window .tutor-icon[aria-pressed=true]{background:#356b87;color:#fff;box-shadow:inset 0 0 0 1px #90cbea}
#practice-tutor-window .tutor-close{font-size:25px}
#practice-tutor-window,#practice-tutor-window [role=log],#practice-tutor-window textarea{scrollbar-width:thin;scrollbar-color:#547f88 #122331;scrollbar-gutter:stable}
#practice-tutor-window ::-webkit-scrollbar,#practice-tutor-window::-webkit-scrollbar{width:8px;height:8px}
#practice-tutor-window ::-webkit-scrollbar-track,#practice-tutor-window::-webkit-scrollbar-track{background:#122331;border-radius:8px}
#practice-tutor-window ::-webkit-scrollbar-thumb,#practice-tutor-window::-webkit-scrollbar-thumb{background:#547f88;border:2px solid #122331;border-radius:8px}
#practice-tutor-window ::-webkit-scrollbar-thumb:hover,#practice-tutor-window::-webkit-scrollbar-thumb:hover{background:#79a9af}
@media(pointer:coarse){#practice-tutor-window .tutor-icon{width:34px;height:34px}}
#practice-tutor-window.tutor-standalone{position:static;width:100%;max-height:none;box-shadow:none}
#practice-tutor-window.tutor-standalone [role=log]{height:calc(100dvh - 240px);min-height:320px}
#practice-tutor-window .tutor-trace h3{margin:8px 0;font-size:16px}
#practice-tutor-window .tutor-trace textarea{min-height:44px;height:44px}
`;
  document.head.append(style);
  const launcher = document.createElement('button');
  launcher.id = 'practice-tutor-launcher'; launcher.type = 'button'; launcher.textContent = '💬';
  launcher.title = 'Aita'; launcher.setAttribute('aria-label', 'Open Aita');
  launcher.setAttribute('aria-expanded', String(standalone)); launcher.setAttribute('aria-controls', 'practice-tutor-window');
  launcher.hidden = standalone;
  const panel = document.createElement('section');
  panel.id = 'practice-tutor-window'; panel.setAttribute('role', 'region'); panel.setAttribute('aria-labelledby', 'practice-tutor-title');
  panel.hidden = !standalone;
  if (standalone) panel.classList.add('tutor-standalone');
  const header = document.createElement('header');
  const title = document.createElement('span'); title.id = 'practice-tutor-title'; title.className = 'tutor-sr-only'; title.textContent = 'Aita';
  const grip = document.createElement('span'); grip.className = 'tutor-grip'; grip.textContent = '⠿'; grip.setAttribute('aria-hidden','true');
  header.title = 'Drag to move Aita';
  let pinned = false;
  const pin = document.createElement('button'); pin.type = 'button'; pin.textContent = '📌'; pin.className = 'tutor-icon tutor-pin';
  pin.title = 'Pin chat open'; pin.setAttribute('aria-label', pin.title); pin.setAttribute('aria-pressed', 'false'); pin.hidden = standalone;
  pin.onclick = () => {
    pinned = !pinned;
    pin.setAttribute('aria-pressed', String(pinned));
    pin.title = pinned ? 'Unpin chat' : 'Pin chat open'; pin.setAttribute('aria-label', pin.title);
  };
  const close = document.createElement('button'); close.type = 'button'; close.textContent = '×'; close.setAttribute('aria-label', 'Close Aita'); close.title = 'Close Aita (Esc)'; close.className = 'tutor-icon tutor-close';
  const historyTools = document.createElement('div'); historyTools.className = 'tutor-history-tools';
  const earlier = document.createElement('button'); earlier.type = 'button'; earlier.textContent = 'Load earlier messages'; earlier.hidden = true;
  const reload = document.createElement('button'); reload.type = 'button'; reload.textContent = 'Reload history';
  historyTools.append(contextLabel, reload, earlier);
  const log = document.createElement('div'); log.setAttribute('role', 'log'); log.setAttribute('aria-live', 'polite'); log.setAttribute('aria-label', 'Saved conversation with Aita');
  const status = document.createElement('p'); status.setAttribute('role', 'status');
  const form = document.createElement('form');
  const input = document.createElement('textarea'); input.setAttribute('aria-label', 'Your question');
  input.placeholder = 'Ask Aita… Enter to send, Shift+Enter for a new line'; input.maxLength = 2000; input.required = true;
  const send = document.createElement('button'); send.type = 'submit'; send.textContent = 'Ask Aita';
  form.append(input, send);
  const pageLink = document.createElement('a'); pageLink.href = standalone ? new URL('../../', base).href : base.href;
  if (attempt && !standalone) pageLink.href = endpoint('./').href;
  pageLink.className = 'tutor-icon'; pageLink.textContent = standalone ? '←' : '↗';
  pageLink.title = standalone ? 'Back to the editor' : 'Launch in a separate tab';
  pageLink.setAttribute('aria-label',pageLink.title);
  if (!standalone) { pageLink.target = '_blank'; pageLink.rel = 'noopener'; }
  const expand = document.createElement('button'); expand.type = 'button'; expand.className = 'tutor-icon';
  expand.textContent = '⛶'; expand.title = 'Enlarge chat'; expand.setAttribute('aria-label', expand.title);
  expand.setAttribute('aria-pressed', 'false'); expand.hidden = standalone;
  let expanded = false, compactPosition;
  expand.onclick = () => {
    expanded = !expanded;
    if (expanded) compactPosition = {left:panel.style.left, top:panel.style.top, right:panel.style.right, bottom:panel.style.bottom, maxHeight:panel.style.maxHeight};
    panel.setAttribute('data-expanded', String(expanded));
    expand.setAttribute('aria-pressed', String(expanded));
    expand.title = expanded ? 'Restore chat size' : 'Enlarge chat'; expand.setAttribute('aria-label', expand.title);
    if (expanded) {
      panel.style.maxHeight = Math.max(160, window.innerHeight - 32) + 'px';
      place(panel, box(panel), 0, 0);
    } else {
      Object.assign(panel.style, compactPosition);
    }
    bottom();
  };
  header.append(grip, title, pin, expand, pageLink, close);
  panel.append(header, historyTools, log, status, form);
  (document.getElementById('tutor-mount') || document.body).append(launcher, panel);
  let conversation, token, before, turns = [], historyReady = false, loading = false, sending = false, waitUntil = 0;
  function updateSend() {
    const remaining = Math.max(0, Math.ceil((waitUntil - Date.now()) / 1000));
    send.disabled = sending || loading || !historyReady || remaining > 0;
    send.textContent = sending ? 'Thinking…' : remaining ? `Wait ${remaining}s` : 'Ask Aita';
    reload.disabled = earlier.disabled = loading || sending;
  }
  function cooldown(seconds) { if (seconds > 0) waitUntil = Math.max(waitUntil, Date.now() + seconds * 1000); updateSend(); }
  function bottom() { log.scrollTop = log.scrollHeight; }
  // Build a small Markdown subset using DOM nodes only. Model HTML is always text.
  function inlineMarkup(parent, text, depth = 0) {
    if (depth > 8) { parent.append(document.createTextNode(text)); return; }
    const tokens = /(`+)([^`]*?)\1|\[([^\]\n]+)\]\(([^\s)]+)\)|(\*\*|__)(.+?)\5|(\*|_)([^\n]+?)\7|~~(.+?)~~/g;
    let offset = 0, match;
    while ((match = tokens.exec(text))) {
      parent.append(document.createTextNode(text.slice(offset, match.index)));
      let node;
      if (match[1]) { node = document.createElement('code'); node.textContent = match[2]; }
      else if (match[3]) {
        // Only explicit web/mail links; no relative, script or data URLs.
        if (/^(https?:\/\/|mailto:)/i.test(match[4])) {
          node = document.createElement('a'); node.href = match[4];
          node.target = '_blank'; node.rel = 'noopener noreferrer';
          inlineMarkup(node, match[3], depth + 1);
        } else { node = document.createTextNode(match[0]); }
      } else {
        node = document.createElement(match[5] ? 'strong' : match[7] ? 'em' : 'del');
        inlineMarkup(node, match[6] || match[8] || match[9], depth + 1);
      }
      parent.append(node); offset = tokens.lastIndex;
    }
    parent.append(document.createTextNode(text.slice(offset)));
  }
  function renderMarkup(container, text) {
    const lines = String(text ?? '').replace(/\r\n?/g, '\n').split('\n');
    let paragraph = [], list;
    const flush = () => {
      if (paragraph.length) {
        const p = document.createElement('p'); inlineMarkup(p, paragraph.join('\n'));
        container.append(p); paragraph = [];
      }
    };
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      const fence = line.match(/^ {0,3}(`{3,}|~{3,})(.*)$/);
      if (fence) {
        flush(); list = null;
        const codeLines = [];
        const close = new RegExp('^ {0,3}' + fence[1][0] + '{' + fence[1].length + ',}\\s*$');
        while (++i < lines.length && !close.test(lines[i])) codeLines.push(lines[i]);
        const pre = document.createElement('pre'), code = document.createElement('code');
        code.textContent = codeLines.join('\n'); pre.append(code); container.append(pre); continue;
      }
      if (!line.trim()) { flush(); list = null; continue; }
      const heading = line.match(/^ {0,3}(#{1,6})\s+(.+?)(?:\s+#+)?$/);
      const item = line.match(/^\s*(?:([-+*])|\d+[.)])\s+(.+)$/);
      const quote = line.match(/^ {0,3}> ?(.*)$/);
      if (heading || item || quote) {
        flush();
        if (item) {
          const tag = item[1] ? 'ul' : 'ol';
          if (!list || list.tagName.toLowerCase() !== tag) {
            list = document.createElement(tag);
            if (tag === 'ol') list.setAttribute('start', String(parseInt(line.trim(), 10)));
            container.append(list);
          }
          const li = document.createElement('li'); inlineMarkup(li, item[2]); list.append(li);
        } else {
          list = null;
          const node = document.createElement(heading ? 'h' + heading[1].length : 'blockquote');
          inlineMarkup(node, heading ? heading[2] : quote[1]); container.append(node);
        }
      } else { list = null; paragraph.push(line); }
    }
    flush();
  }
  const traceStates = new Map();
  async function learningPost(endpoint, body) {
    await sessionToken();
    const response=await fetch(new URL(endpoint,base),{method:'POST',cache:'no-store',keepalive:endpoint==='events',
      headers:{'Content-Type':'application/json','X-Tutor-Token':token},
      body:JSON.stringify({...body,...(contextKey ? {attempt,context_key:contextKey} : {})})});
    const result=await response.json();
    if (!response.ok) throw Error(result.error || 'Aita’s learning tools are temporarily unavailable.');
    return result;
  }
  function traceEvent(turn,event,details={}) {
    const trace=turn.learning?.trace;
    void learningPost('events',{request_id:turn.request_id||turn.id,event,
      details:{...details,...(trace ? {trace_id:trace.id} : {})}}).catch(()=>{});
  }
  function addTrace(bubble,turn) {
    const learning=turn?.learning, trace=learning?.trace;
    if (learning?.notifications?.length) {
      const notice=document.createElement('p');
      const sent=learning.notifications.some(n=>n.status==='sent');
      const preview=learning.notifications.every(n=>n.status==='preview_suppressed');
      const limited=learning.notifications.every(n=>n.status==='rate_limited');
      notice.textContent=preview ? 'Instructor preview: notification email suppressed.' : limited ? 'This assignment has already reached its daily clarification-email limit. The conflict remains unresolved.' : sent ? 'The requirement conflict was emailed to your instructor.' : 'The requirement conflict is queued for your instructor; email delivery will be retried if needed.';
      bubble.append(notice);
    }
    if (!trace || trace.kind!=='illustrative' || !Array.isArray(trace.steps) || !trace.steps.length) return;
    let state=traceStates.get(trace.id);
    if (!state) {state={step:0,open:Boolean(learning.auto_open || trace.id===requestedTrace),stale:false};traceStates.set(trace.id,state);}
    const section=document.createElement('section');section.className='tutor-trace';section.id='aita-trace-'+trace.id;
    const offer=document.createElement('a');offer.href='#aita-trace-card-'+trace.id;offer.className='tutor-trace-link';offer.textContent='Walk through this code';
    const card=document.createElement('div');card.id='aita-trace-card-'+trace.id;card.hidden=!state.open;
    offer.setAttribute('aria-controls',card.id);
    offer.title=trace.title+' · '+trace.file+':'+trace.start_line+'–'+trace.end_line;
    const heading=document.createElement('h3');heading.textContent=trace.title;
    const caption=document.createElement('p');caption.textContent='Illustrative walkthrough · '+trace.file+' · not a recorded execution';
    const assumptions=document.createElement('p');assumptions.textContent='Assumed input/state: '+trace.input;
    const stale=document.createElement('p');stale.className='tutor-trace-stale';stale.hidden=!state.stale;
    stale.textContent='Your code changed. This walkthrough shows the earlier snapshot; refresh before using editor highlights.';
    const code=document.createElement('pre');code.className='tutor-trace-source';
    const sourceLines=String(trace.source).split('\n').map((text,index)=>{
      const line=document.createElement('div');line.textContent=String(trace.start_line+index).padStart(3)+'  '+text;
      code.append(line);return line;
    });
    const position=document.createElement('p');position.className='tutor-trace-position';
    const explanation=document.createElement('p');explanation.setAttribute('aria-live','polite');
    const table=document.createElement('table');table.className='tutor-trace-values';
    const arrows=document.createElement('p');
    const controls=document.createElement('div');controls.className='tutor-trace-controls';
    function button(text,action) {const b=document.createElement('button');b.type='button';b.textContent=text;b.onclick=action;controls.append(b);return b;}
    const previous=button('Previous',()=>move(-1));
    const next=button('Next step',()=>move(1));next.className='tutor-trace-next';
    button('Restart',()=>{state.step=0;update();traceEvent(turn,'trace_step',{step:0});});
    const editor=button('Show in editor',async()=>{
      try {
        await learningPost('editor-location',{file:trace.file,line:trace.steps[state.step].line,source_hash:trace.source_hash});
        traceEvent(turn,'trace_editor',{step:state.step});
        editorStatus.textContent='Highlight requested in the editor. Switch back to the editor tab to see it.';
      } catch (error) {editorStatus.textContent=error.message;await checkSource();}
    });
    const editorStatus=document.createElement('p');editorStatus.setAttribute('role','status');
    button('Refresh trace',()=>{
      traceEvent(turn,'trace_refresh');
      input.value='Please refresh the walkthrough of '+trace.file+' using my current saved code. Explain its existing behavior step by step.';
      if (!send.disabled) form.requestSubmit();
    });
    button('Close walkthrough',()=>{state.open=false;card.hidden=true;offer.setAttribute('aria-expanded','false');traceEvent(turn,'trace_close',{step:state.step});});
    const prediction=document.createElement('textarea');prediction.setAttribute('aria-label','Optional prediction for the next step');prediction.placeholder='Optional: predict the next state before revealing it.';prediction.maxLength=500;
    const feedback=document.createElement('div');feedback.className='tutor-trace-controls';
    for (const [label,helpful] of [['This helped',true],['Still confusing',false]]) {
      const b=document.createElement('button');b.type='button';b.textContent=label;
      b.onclick=()=>{traceEvent(turn,'trace_feedback',{step:state.step,helpful});
        if (!helpful) {input.value='The walkthrough of '+trace.file+' is still confusing at step '+(state.step+1)+'. Please use a smaller example to explain that step.';input.focus();}
        feedbackStatus.textContent=helpful ? 'Thanks. This records feedback, not a mastery score.' : 'Thanks. Your follow-up is ready below; add what is confusing and send it.';
      };feedback.append(b);
    }
    const feedbackStatus=document.createElement('p');feedbackStatus.setAttribute('role','status');
    async function checkSource() {
      try {
        const result=await learningPost('source-status',{file:trace.file,line:trace.start_line});
        const changed=result.sha256!==trace.source_hash;
        if (changed && !state.stale) traceEvent(turn,'trace_stale',{stale:true});
        state.stale=changed;stale.hidden=!changed;editor.disabled=changed;
      } catch (_) {editor.disabled=true;editorStatus.textContent='Could not verify the current source. Try opening the walkthrough again.';}
    }
    function update() {
      const step=trace.steps[state.step];position.textContent='Step '+(state.step+1)+' of '+trace.steps.length+' · line '+step.line;
      explanation.textContent=step.explanation;
      sourceLines.forEach((line,index)=>line.setAttribute('class',trace.start_line+index===step.line ? 'tutor-trace-current' : ''));
      table.replaceChildren();
      const header=document.createElement('tr');
      for (const value of ['Variable / reference','Illustrated value']) {const th=document.createElement('th');th.textContent=value;header.append(th);}table.append(header);
      for (const value of step.values||[]) {const row=document.createElement('tr');for(const text of [value.name,value.value]){const cell=document.createElement('td');cell.textContent=text;row.append(cell);}table.append(row);}
      arrows.textContent=(step.links||[]).map(link=>link.from+' → '+link.to).join('   |   ');
      previous.disabled=state.step===0;next.disabled=state.step===trace.steps.length-1;
      next.textContent=next.disabled ? 'DONE' : 'Next step';
    }
    function move(delta) {
      if (prediction.value.trim()) {traceEvent(turn,'trace_prediction',{step:state.step,prediction_provided:true});prediction.value='';}
      state.step=Math.max(0,Math.min(trace.steps.length-1,state.step+delta));update();traceEvent(turn,'trace_step',{step:state.step});
    }
    offer.setAttribute('aria-expanded',String(state.open));
    offer.onclick=event=>{event.preventDefault();state.open=!state.open;card.hidden=!state.open;offer.setAttribute('aria-expanded',String(state.open));
      traceEvent(turn,state.open?'trace_open':'trace_close',{step:state.step});if(state.open)void checkSource();};
    card.append(heading,caption,assumptions,stale,code,position,explanation,table,arrows,prediction,controls,editorStatus,feedback,feedbackStatus);
    section.append(offer,card);bubble.append(section);update();
    if (state.open && !state.logged) {state.logged=true;traceEvent(turn,'trace_open',{step:state.step});void checkSource();}
  }

  function line(who, text, turn) {
    const bubble = document.createElement('article'); bubble.className = 'tutor-bubble ' + (who === 'You' ? 'tutor-you' : 'tutor-aita');
    const label = document.createElement('strong'); label.textContent = who;
    const paragraph = document.createElement(who === 'You' ? 'p' : 'div');
    if (who === 'You') paragraph.textContent = text;
    else { paragraph.className = 'tutor-markup'; renderMarkup(paragraph, text); }
    bubble.append(label, paragraph); if (who!=='You') addTrace(bubble,turn); log.append(bubble);
  }
  function render() {
    log.replaceChildren();
    let previous;
    for (const turn of turns) {
      const time = new Date(turn.created_at);
      if (!previous || time - previous > 30 * 60 * 1000 || time.toDateString() !== previous.toDateString()) {
        const separator = document.createElement('p'); separator.className = 'tutor-session';
        separator.textContent = time.toLocaleString([], {month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
        log.append(separator);
      }
      line('You', turn.message);
      if (turn.reply) line('Aita', turn.reply, turn);
      else line('Aita', turn.status === 'failed' ? 'This question could not be answered. You can try it again.' : 'No saved reply yet. Reload history to check again.');
      previous = time;
    }
    if (!turns.length) status.textContent = 'What part of the requirements would you like to understand?';
  }
  async function sessionToken() {
    if (token) return;
    const response = await fetch(endpoint('session'), {cache:'no-store'});
    if (!response.ok) throw Error('Aita is unavailable. Reload the editor and try again.');
    const result = await response.json();
    token = result.token; contextKey = result.selection?.key;
    contextLabel.textContent = result.selection?.label || '';
    contextLabel.hidden = !result.selection;
  }
  async function loadHistory(older = false) {
    if (loading) return;
    loading = true; updateSend(); status.textContent = 'Loading saved chat…';
    const oldHeight = log.scrollHeight, oldScroll = log.scrollTop;
    try {
      token = null;
      await sessionToken();
      const url = endpoint('history');
      if (older && before) url.searchParams.set('before', before);
      const response = await fetch(url, {cache:'no-store'});
      const result = await response.json();
      if (!response.ok) throw Error(result.error || 'Could not load Aita’s saved chat.');
      conversation = result.conversation_id; before = result.before;
      turns = older ? [...result.turns, ...turns] : result.turns;
      turns = [...new Map(turns.map(turn => [turn.id, turn])).values()];
      historyReady = true; earlier.hidden = !before; status.textContent = '';
      cooldown(result.retry_after || 0); render();
      const pending=turns.findLast?.(turn=>turn.status==='pending');
      if (pending && !sending && !older) void resumePending(pending.id);
      if (older) log.scrollTop = oldScroll + log.scrollHeight - oldHeight; else bottom();
      if(requestedTrace) document.getElementById('aita-trace-'+requestedTrace)?.scrollIntoView?.({block:'center'});
    } catch (error) { status.textContent = error.message; }
    finally { loading = false; updateSend(); }
  }
  const open = (value, restoreFocus = true) => {
    panel.hidden = !value; launcher.setAttribute('aria-expanded', String(value)); launcher.setAttribute('data-open',String(value));
    if (value) { if (panel.style.left) place(panel,box(panel),0,0); input.focus(); if (!sending) void loadHistory(); else bottom(); } else if (restoreFocus) launcher.focus();
  };
  let drag = null, suppressLauncherClick = false;
  function closeChat() {
    if (!standalone) { open(false); return; }
    window.close();
    // Browsers may refuse to close a manually opened tab; return to its editor.
    if (!window.closed) location.assign(new URL('../../',base).href);
  }
  launcher.onclick = event => {
    if (suppressLauncherClick) { suppressLauncherClick = false; event?.preventDefault(); return; }
    open(panel.hidden);
  };
  close.onclick = closeChat;
  reload.onclick = () => loadHistory(); earlier.onclick = () => loadHistory(true);
  panel.addEventListener('keydown', event => event.stopPropagation());
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !event.isComposing && !panel.hidden) {
      event.preventDefault(); event.stopPropagation(); closeChat();
    }
  }, true);
  document.addEventListener('pointerdown', event => {
    if (!standalone && !pinned && !panel.hidden && !drag && !panel.contains(event.target) && !launcher.contains(event.target)) open(false,false);
  }, true);
  window.addEventListener('blur', () => {
    if (!standalone && !pinned && !panel.hidden && !drag && document.activeElement?.tagName === 'IFRAME') open(false,false);
  });
  function box(element) {
    const rect = element.getBoundingClientRect();
    if (rect.width && rect.height) return rect;
    const width = Math.min(420, window.innerWidth - 32), height = Math.min(500, window.innerHeight - 115);
    const left = parseFloat(element.style.left), top = parseFloat(element.style.top);
    return {left:Number.isFinite(left) ? left : window.innerWidth-width-20,top:Number.isFinite(top) ? top : window.innerHeight-height-72,width,height};
  }
  function place(element, rect, dx, dy) {
    element.style.left = Math.max(8,Math.min(rect.left+dx,window.innerWidth-rect.width-8)) + 'px';
    const top = Math.max(8,Math.min(rect.top+dy,window.innerHeight-rect.height-8));
    element.style.top = top + 'px';
    if (element === panel) element.style.maxHeight = Math.max(28,window.innerHeight-top-8) + 'px';
    element.style.right = element.style.bottom = 'auto';
  }
  for (const handle of [header, launcher]) {
    handle.addEventListener('pointerdown', event => {
      if (standalone || event.button !== 0 || event.isPrimary === false) return;
      if (handle === header && event.target.closest?.('button,a,textarea')) return;
      drag = {id:event.pointerId,x:event.clientX,y:event.clientY,handle,moved:false,panel:box(panel),launcher:box(launcher)};
      handle.setPointerCapture(event.pointerId);
    });
    handle.addEventListener('pointermove', event => {
      if (!drag || drag.id !== event.pointerId) return;
      const dx = event.clientX-drag.x, dy = event.clientY-drag.y;
      if (!drag.moved && Math.hypot(dx,dy) < 5) return;
      drag.moved = true; event.preventDefault();
      place(panel,drag.panel,dx,dy); place(launcher,drag.launcher,dx,dy);
    });
    const finish = event => {
      if (!drag || drag.id !== event.pointerId) return;
      if (drag.handle === launcher) suppressLauncherClick = drag.moved;
      drag = null;
    };
    handle.addEventListener('pointerup',finish);
    handle.addEventListener('pointercancel',finish);
    handle.addEventListener('lostpointercapture',finish);
  }
  window.addEventListener('resize', () => {
    if (!standalone) { place(panel,box(panel),0,0); place(launcher,box(launcher),0,0); }
  });
  input.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
      event.preventDefault(); if (!send.disabled) form.requestSubmit();
    }
  });
  async function resumePending(rid) {
    sending=true;updateSend();
    try {
      status.textContent='Reconnecting to your saved question…';
      const result=await awaitReviewedReply({status:202},{request_id:rid,status:'pending',progress:status.textContent});
      try {window.sessionStorage?.removeItem('aita-pending:'+base.href);}catch(_){}
      conversation=result.conversation_id;
      await loadHistory();
    } catch(error) {status.textContent=error.message;}
    finally {sending=false;updateSend();}
  }
  async function awaitReviewedReply(response, result) {
    if (result.status==='failed') throw Error(result.error || 'Aita could not finish this saved question. You can retry it.');
    if (response.status !== 202) return result;
    const deadline = Date.now() + 210000;
    let failures = 0;
    while (Date.now() < deadline) {
      status.textContent = result.progress || 'Preparing your answer…';
      await new Promise(resolve => setTimeout(resolve, 1500));
      const polled = await fetch(endpoint('progress'), {
        method:'POST', cache:'no-store',
        headers:{'Content-Type':'application/json', 'X-Tutor-Token':token},
        body:JSON.stringify({request_id:result.request_id,...(contextKey ? {attempt,context_key:contextKey} : {})})
      }).catch(() => null);
      if (!polled || polled.status >= 500) {
        status.textContent='The connection to Aita was interrupted. Reconnecting to your saved question…';
        if (++failures < 8) continue;
        throw Error('Aita is taking longer than expected. Reload the chat to check for a saved answer.');
      }
      const update = await polled.json();
      if (!polled.ok) throw Error(update.error || 'Unable to check Aita’s response.');
      failures = 0;
      result = update;
      if (result.status === 'completed') return result;
      if (result.status === 'failed') throw Error(result.error || 'Aita could not finish a reviewed answer.');
    }
    throw Error('Aita is taking longer than expected. Reload the chat to check for a saved answer.');
  }

  form.onsubmit = async event => {
    event.preventDefault();
    if (send.disabled || !input.value.trim()) return;
    sending = true; updateSend(); status.textContent = 'Aita is thinking…';
    const message = input.value;
    try {
      await sessionToken(); line('You', message); bottom(); input.value = '';
      const rid=window.crypto?.randomUUID?.();
      if (rid) {try {window.sessionStorage?.setItem('aita-pending:'+base.href,rid);}catch(_){}}
      let response;
      for(let retryIndex=0;retryIndex<3;retryIndex++) {
        try {response=await fetch(new URL('messages', base), {
        method:'POST', headers:{'Content-Type':'application/json', 'X-Tutor-Token':token},
        body:JSON.stringify({message, conversation_id:conversation,...(contextKey ? {attempt, context_key:contextKey} : {}),...(rid ? {request_id:rid} : {})})
        });break;} catch(error) {if(!rid || retryIndex===2)throw error;status.textContent='Reconnecting to your saved question…';await new Promise(resolve=>setTimeout(resolve,1000));}
      }
      let result = await response.json();
      if (!response.ok) { cooldown(result.retry_after || 0); if (response.status === 403) token = null; throw Error(result.error || 'Aita is unavailable. Please try again shortly.'); }
      result = await awaitReviewedReply(response, result);
      try {window.sessionStorage?.removeItem('aita-pending:'+base.href);}catch(_){}
      cooldown(result.retry_after || 0);
      conversation = result.conversation_id;
      status.textContent = '';
      line('Aita', result.reply, result); bottom();
      await loadHistory();
    } catch (error) {
      await loadHistory(); status.textContent = error.message;
      if (!input.value) input.value = message;
    } finally { sending = false; updateSend(); }
  };
  launcher.setAttribute('data-open',String(standalone));
  updateSend();
  setInterval(updateSend, 250);
  if (standalone) void loadHistory();
})();
