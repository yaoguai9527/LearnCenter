import { $, main, esc, api, empty, showError, busy } from "./shared.js"
import {connectPad, draw} from "./pad.js"

const locked = q => q.correct === true || q.status === "待复核"
const token = () => crypto.randomUUID()

export async function study(id) {
  const {sheet} = await api("study", {id})
  if (!sheet) return empty()
  const items = sheet.items
  let pos = Math.max(0, items.findIndex(q => !locked(q) && q.status !== "已跳过"))
  let timer, dirty = false, sending = false, waiting = false
  const pending = []
  const current = () => items[pos]
  const visible = () => [...current().events, ...pending]
  window.addEventListener("beforeunload", e => {
    if (pending.length || dirty) {
      e.preventDefault()
      e.returnValue = true
    }
  })

  function status() {
    $("#sync").textContent = pending.length || dirty ? "保存中…" : "已保存到本机"
  }
  function enqueue(event) {
    pending.push({...event, token:token()})
    status()
    draw($("canvas"),visible())
    drain()
  }
  async function drain() {
    if (sending) return
    sending = true
    try {
      while (pending.length) {
        const q = current()
        const r = await api("event",{...pending[0], id:sheet.id, pos, version:q.events.length})
        if (r.version !== q.events.length+1) throw Error("这道题已在另一窗口更新，请刷新。")
        q.events.push(r.event)
        pending.shift()
        for (const k of ["status","hints","answers","correct","corrected"]) q[k] = r[k]
      }
      $("#retry").hidden = true
      status()
      if (waiting) {
        const done = waiting
        waiting = false
        done()
      }
    } catch (e) {
      showError(e)
      $("#sync").textContent = "尚未保存"
      $("#retry").hidden = false
    } finally {
      sending = false
      if (pending.length && $("#retry").hidden) drain()
    }
  }
  function saveDraft() {
    clearTimeout(timer)
    if (!dirty) return
    dirty = false
    enqueue({type:"draft", note:$("#note").value, answer:$("#answer").value})
  }
  function action(event, done) {
    if (waiting) return
    saveDraft()
    waiting = done
    $("#work").inert = true
    if (event) enqueue(event)
    else drain()
  }
  function go(i) {
    pos = i
    render()
    if (!locked(current())) enqueue({type:"open"})
  }
  function advance() {
    const next = items.findIndex((q,i) => i > pos && !locked(q))
    if (next >= 0) return go(next)
    const todo = items.findIndex(q => !locked(q) && q.status !== "已跳过")
    const skipped = items.findIndex(q => q.status === "已跳过")
    if (todo >= 0 && todo !== pos) return go(todo)
    main.innerHTML = `<section class="paper empty"><div class="eyebrow">本次练习</div>
      <h1>${skipped >= 0 ? "先休息一下吧" : "练习完成！"}</h1>
      <p>已完成 ${items.filter(locked).length} / ${items.length} 题。草稿和答案都保存好了。</p>
      ${skipped >= 0 ? '<button class="primary" id="back">回来做跳过的题</button>':""}
      <a class="btn" href="/review?id=${sheet.id}">和家长一起回顾</a></section>`
    if ($("#back")) $("#back").onclick = () => go(skipped)
  }
  function ask(button) {
    const canvas = $("canvas")
    const question = $("#question").value.trim()
    const snapshot = {id:sheet.id, pos, question, note:$("#note").value, answer:$("#answer").value}
    if (visible().some(e => e.type === "stroke")) {
      const paper = document.createElement("canvas")
      paper.width = canvas.width
      paper.height = canvas.height
      const ctx = paper.getContext("2d")
      ctx.fillStyle = "white"
      ctx.fillRect(0,0,paper.width,paper.height)
      ctx.drawImage(canvas,0,0)
      snapshot.image = paper.toDataURL("image/png")
    }
    busy(button, async () => {
      let response
      try {
        response = await api("ask", snapshot)
      } catch (error) {
        if (button.isConnected) $("#aiStatus").textContent = error.message + " 可以先看备用提示。"
        return
      }
      // A child can keep drawing or change questions while the model thinks.
      if (!button.isConnected || waiting) return
      action({type:"coach", text:response.text, question}, render)
    }, "正在想，可以继续写…")
  }
  function render() {
    const q = current()
    const draft = q.events.filter(e => e.type === "draft").pop() || {}
    const closed = locked(q)
    const help = q.events.filter(e=>e.type==="hint")
    const local = help.filter(e=>e.source==="本地").length
    const last = q.answers.at(-1)
    const feedback = q.correct ? "做对了！" : closed ? "已交给家长看。" :
      q.correct === false ? "再想一想，检查一下你求的是哪个量。" :
      q.status === "已跳过" ? "可以继续刚才的思路。" : ""
    main.innerHTML = `<div class="heading">
        <div><div class="eyebrow">今日练习 · 预计 ${sheet.minutes} 分钟</div>
        <h1>第 ${pos+1} 题 <span class="muted">/ ${items.length}</span></h1></div>
        <div><small id="sync" role="status">已保存到本机</small>
          <button hidden id="retry">重试保存</button></div>
      </div>
      <div id="work">
        <div class="tabs">${items.map((a,i)=>`<button class="tab ${i===pos?"active":a.correct?"ok":""}" title="${a.status}" data-i="${i}">${i+1}${a.correct?" ✓":a.status==="已跳过"?" ·":""}</button>`).join("")}</div>
        <div class="practice">
          <section class="paper problem">
            <div class="eyebrow">读一读</div><h2 class="prompt">${esc(q.prompt)}</h2>
            <div class="hints">${help.map(e=>`<p>${e.question?`<small>我问 · ${esc(e.question)}</small>`:""}<b>${e.source==="Codex"?"老师提示":"备用提示"}</b>　${esc(e.text)}</p>`).join("")}</div>
            ${!closed && sheet.live ? `<div class="ask">
              <label>卡在哪里了？<input id="question" maxlength="250" placeholder="可以留空，老师会看草稿"></label>
              <button type="button" class="hint" id="ask">${help.length?"接着问老师":"问问老师"}</button>
              <small id="aiStatus" role="status">会把这道题和草稿发给 Codex 看。</small>
            </div>`:""}
            ${!closed && local<q.available ? `<button class="${sheet.live?"subtle":"hint"}" id="hint">${sheet.live?"看备用提示":local?"再提示一步":"给我一点提示"}</button>`:""}
            <form id="answerForm">
              <label>我的答案<div class="answerline"><input id="answer" autocomplete="off"
                maxlength="1500" ${q.kind==="number"?'inputmode="decimal"':""} required
                value="${esc(closed?last:draft.answer??last)}" ${closed?"disabled":""}>${esc(q.unit)}</div></label>
              <p class="feedback" role="status">${feedback}</p>
              <div class="row">${closed ? '<button type="button" class="primary" id="next">下一步 →</button>' :
                '<button type="button" class="subtle" id="skip">先跳过</button><button type="submit" class="primary">提交答案 →</button>'}</div>
            </form>
          </section>
          <section class="paper sketch">
            <div class="row"><h2>草稿纸</h2>
              <div class="tools" ${closed?"hidden":""}>
                <button id="pen" aria-pressed="true">画笔</button><button id="eraser" aria-pressed="false">橡皮</button>
                <button id="undo">撤销</button><button id="clear">清空</button>
              </div>
            </div>
            <canvas width="1440" height="720" aria-label="手写草稿"></canvas>
            <label>我的思路<textarea id="note" maxlength="3000" placeholder="也可以在这里写算式或想法…" ${closed?"disabled":""}>${esc(draft.note)}</textarea></label>
          </section>
        </div>
      </div>`
    $("#retry").onclick = drain
    document.querySelectorAll(".tab").forEach(b => b.onclick = () => action(null, () => go(Number(b.dataset.i))))
    const canvas = $("canvas")
    if (closed) {
      draw(canvas,q.events)
      $("#next").onclick = advance
      return
    }
    connectPad(canvas,q.events, mark => { saveDraft(); enqueue(mark) })
    for (const name of ["pen","eraser"]) $("#" + name).onclick = () => {
      canvas.dataset.tool = name
      for (const t of ["pen","eraser"]) $("#" + t).setAttribute("aria-pressed", String(name===t))
    }
    for (const type of ["clear","undo"]) $("#" + type).onclick = () => enqueue({type})
    $("#answer").oninput = $("#note").oninput = () => {
      dirty = true
      status()
      clearTimeout(timer)
      timer = setTimeout(saveDraft, 450)
    }
    if ($("#ask")) $("#ask").onclick = e => ask(e.currentTarget)
    if ($("#hint")) $("#hint").onclick = () => action({type:"hint"},render)
    $("#skip").onclick = () => action({type:"skip"},advance)
    $("#answerForm").onsubmit = e => {
      e.preventDefault()
      const answer = $("#answer").value.trim()
      if (!answer || (q.kind==="number" && !/^[+-]?(?:[0-9]{1,18}(?:\.[0-9]{1,12})?|\.[0-9]{1,12})$/.test(answer))) {
        return showError(Error(q.kind==="number" ? "请只填整数或小数，单位不用填。" : "请填入你的答案。"))
      }
      action({type:"submit",answer},render)
    }
  }
  go(pos)
}
