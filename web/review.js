import { $, main, esc, api, busy, empty, dateLabel } from "./shared.js"
import {draw} from "./pad.js"

function describe(e) {
  switch(e.type) {
    case "open": return "打开题目"
    case "stroke": return e.tool==="pen" ? "写下一笔" : "擦除笔迹"
    case "undo": return "撤销上一步"
    case "clear": return "清空草稿"
    case "draft": return "修改思路或答案"
    case "hint": return (e.question ? "提问 · " + e.question + "　" : "") + e.source + " 提示 · " + e.text
    case "skip": return "暂时跳过"
    case "submit": return "提交 " + e.answer + " · " + (e.correct===null?"待复核":e.correct?"正确":"待订正")
    case "mark": return "家长复核 · " + (e.correct?"通过":"需再练") + " · " + e.reason
  }
}

function player(events) {
  let timer
  const slider = $("#position")
  function frame(n) {
    slider.value = n
    const before = events.slice(0,n)
    draw($("canvas"), before)
    const last = before.at(-1)
    $("#moment").textContent = last ? last.at.slice(11,19) + "　" + describe(last) : "开始"
    $("#step").textContent = n + " / " + events.length
    const draft = before.filter(e => e.type==="draft").pop()
    $("#thought").textContent = draft?.note || "没有文字草稿"
  }
  function stop() {
    clearInterval(timer)
    timer = null
    $("#play").textContent = "回放"
  }
  $("#play").onclick = () => {
    if (timer) return stop()
    if (Number(slider.value) >= events.length) frame(0)
    $("#play").textContent = "暂停"
    timer = setInterval(() => {
      frame(Number(slider.value) + 1)
      if (Number(slider.value) >= events.length) stop()
    }, 360)
  }
  slider.oninput = () => { stop(); frame(Number(slider.value)) }
  document.querySelectorAll("[data-step]").forEach(b => b.onclick = () => {
    stop()
    frame(Number(b.dataset.step))
  })
  frame(events.length)
  return stop
}

export async function review(id) {
  const {sheet:s, published} = await api("review",{id})
  if (!s) return empty()
  const items = s.items
  const graded = items.filter(q => q.correct !== null)
  const count = status => items.filter(q => q.status===status).length
  const passed = graded.filter(q => q.correct).length
  const first = count("独立答对")
  const score = graded.length ? Math.round(100*passed/graded.length) + "%" : "—"
  main.innerHTML = `<div class="heading">
      <div><div class="eyebrow">学习回顾 · 第 ${s.id} 套</div><h1>${esc(s.config.topic)}</h1></div>
      <select id="history" aria-label="选择历史题单">${published.map(p=>`<option value="${p.id}" ${p.id===s.id?"selected":""}>第 ${p.id} 套 · ${dateLabel(p.published)}</option>`).join("")}</select>
    </div>
    <section class="paper stats">
      <div><small>首次独立答对</small><strong>${first} / ${items.length}</strong></div>
      <div><small>最终答对 / 已批改</small><strong>${passed} / ${graded.length}</strong></div>
      <div><small>最终正确率</small><strong>${score}</strong></div>
      <div><small>提示后答对</small><strong>${count("提示后答对")}</strong></div>
      <div><small>跳过 / 待复核</small><strong>${count("已跳过")} / ${count("待复核")}</strong></div>
    </section>
    <div class="columns">
      <div class="stack">
        <section class="paper">
          <div class="row"><h2>逐题回看</h2><a class="plain" href="/study?id=${s.id}">继续练习 →</a></div>
          <div class="list">${items.map((q,i)=>`<button data-q="${i}"><span>${i+1}. ${esc(q.skill)}</span><small>${q.status}${q.corrected && q.hints.length?" · 有订正":""}</small></button>`).join("")}</div>
        </section>
        <section class="paper">
          <h2>下一次练什么</h2>
          <p class="muted">${items.find(q=>q.status!=="独立答对") ? "优先换情境复习用过提示、需要订正或未完成的题目。" : "这套题都独立答对了。隔天换个情境，再看看能否独立完成。"}</p>
          <div id="report"></div>
          <div class="stack"><button id="analyze">Codex 课后分析</button>
            <button id="generate" class="primary">Codex 生成下一套</button>
            <button id="offline">本地生成下一套</button>
          </div>
          <small>生成后进入家长审核。调用 Codex 会发送题目、数字答案和作答概况，手写与文字草稿留在本机。</small>
        </section>
      </div>
      <section id="detail" class="paper"></section>
    </div>`
  $("#history").onchange = e => { location.href = "/review?id=" + e.target.value }
  function report(r) {
    if (r) $("#report").innerHTML = [["observations","观察到的表现"],["hypothesis","待验证的原因"],["next","下次建议"]]
      .map(([key,title]) => `<h3>${title}</h3><p>${esc(r[key])}</p>`).join("")
  }
  report(s.report)
  $("#analyze").onclick = e => busy(e.currentTarget, async () => {
    report(await api("analyze", {id:s.id}))
  }, "正在分析…")
  for (const [key,source] of [["generate","Codex"],["offline","本地"]]) {
    $("#" + key).onclick = e => busy(e.currentTarget, async () => {
      const result = await api("generate",{id:s.id, config:s.config, source})
      location.href = "/admin?id=" + result.id
    }, "正在出题…")
  }
  let stop
  function select(i) {
    stop?.()
    const q = items[i]
    const events = q.events
    document.querySelectorAll("[data-q]").forEach(b => b.setAttribute("aria-pressed",String(Number(b.dataset.q)===i)))
    $("#detail").innerHTML = `
      <div class="eyebrow">第 ${i+1} 题 · ${q.status} · 提示 ${q.hints.length} 次</div>
      <h2 class="prompt">${esc(q.prompt)}</h2>
      <p>首答 <b>${esc(q.answers[0]??"—")}</b>　末答 <b>${esc(q.answers.at(-1)??"—")}</b>　参考 <b>${esc(q.answer)} ${esc(q.unit)}</b></p>
      <details><summary>查看解法和易错点</summary>
        <p>${esc(q.solution)}</p><p>${esc(q.pitfall)}</p></details>
      <h3>草稿回放</h3>
      <canvas width="1440" height="720" aria-label="草稿回放"></canvas>
      <div class="row player"><button id="play" ${events.length?"":"disabled"}>回放</button>
        <input id="position" type="range" aria-label="回放进度" min="0" max="${events.length}">
        <small id="step"></small></div>
      <p id="moment"></p><p class="muted" id="thought"></p>
      <details><summary>提示和作答时间线</summary><div class="timeline">
        ${events.map((e,j)=>["stroke","draft"].includes(e.type)?"":`<button data-step="${j+1}">${e.at.slice(11,19)}　${esc(describe(e))}</button>`).join("")}
      </div></details>
      ${q.answers.length ? `<details ${q.status==="待复核"?"open":""}><summary>家长复核</summary>
        <form id="mark"><label>复核原因<input id="reason" required maxlength="500"></label>
          <div class="row"><button value="no">还需练习</button><button value="yes" class="primary">通过</button></div>
        </form></details>`:""}`
    stop = player(events)
    if ($("#mark")) $("#mark").onsubmit = e => {
      e.preventDefault()
      busy(e.submitter, async () => {
        await api("event",{id:s.id, pos:i, version:events.length, token:crypto.randomUUID(),
          type:"mark", correct:e.submitter.value==="yes", reason:$("#reason").value})
        location.href = "/review?id=" + s.id + "#" + i
        location.reload()
      })
    }
  }
  document.querySelectorAll("[data-q]").forEach(b => b.onclick = () => select(Number(b.dataset.q)))
  const requested = Number(location.hash.slice(1))
  const focus = items.findIndex(q => q.status !== "独立答对")
  select(location.hash && items[requested] ? requested : Math.max(0,focus))
}
