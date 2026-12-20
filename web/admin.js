import { $, main, esc, opts, api, busy, dateLabel } from "./shared.js"

const levels = ["基础", "适中", "挑战"]
const defaults = ["先说说题目告诉了你什么。", "试着用图表示已知量和要求的量。", "只写出你能确定的第一步算式。"]

function editor(q, i) {
  const input = (key, label, attr = "") => `<label>${label}<input name="${key}" value="${esc(q[key])}" ${attr}></label>`
  return `<details class="item" ${q.prompt ? "" : "open"}>
    <summary><span class="index">${String(i+1).padStart(2,"0")}</span>
      <span><b class="question">${esc(q.prompt || "录入一道题")}</b>
      <small>${esc(q.skill)} · ${esc(q.level)}　参考答案　${esc(q.answer)} ${esc(q.unit)}</small></span>
      <span class="fold">编辑</span></summary>
    <div class="fields">
      <label class="wide">题目<textarea name="prompt" required>${esc(q.prompt)}</textarea></label>
      ${input("skill", "知识点", "required")}
      <label>难度<select name="level">${opts(levels, q.level)}</select></label>
      <label>判题方式<select name="kind"><option value="number">数字判题</option>
        <option value="open" ${q.kind === "open" ? "selected" : ""}>家长复核</option></select></label>
      ${input("answer", "标准答案或参考要点")}${input("unit", "单位（可空）")}${input("pitfall", "易错点")}
      <label class="wide">参考解法<textarea name="solution" required>${esc(q.solution)}</textarea></label>
      ${Array.from({length:3},(_,j)=>q.hints[j]??"").map((h,j) => `<label class="wide">备用提示 ${j+1} · ${["读条件","画关系","想下一步"][j]}
        <input name="hint" value="${esc(h)}"></label>`).join("")}
      <div><button class="remove subtle" type="button">移除此题</button></div>
    </div></details>`
}

export async function admin(id) {
  const {sheet, defaults: base, drafts} = await api("admin", {id})
  const cfg = sheet?.config || base
  let items = sheet?.items || []
  let draft = sheet?.published ? null : sheet?.id
  main.innerHTML = `
    <div class="heading"><div><div class="eyebrow">家长备课</div><h1>今天练点什么？</h1></div>
    <a class="plain" href="/review">查看上次练习 →</a></div>
    <div class="columns">
      <section class="paper">
        <h2>出题设置</h2>
        <form id="config">
          <div class="fields two">
            <label>年级<select name="grade">${opts(["一年级","二年级","三年级","四年级","五年级","六年级"],cfg.grade)}</select></label>
            <label>难度<select name="level">${opts(levels,cfg.level)}</select></label>
            <label class="wide">练习内容<input name="topic" value="${esc(cfg.topic)}" required></label>
            <label>题量<input name="count" type="number" min="1" max="10" value="${cfg.count}" required></label>
            <label>预计分钟<input name="minutes" type="number" min="1" max="90" value="${cfg.minutes}" required></label>
            <label class="wide">给 Codex 的要求<textarea name="request" placeholder="例如，用买文具的情境，先易后难">${esc(cfg.request)}</textarea></label>
          </div>
          <label class="toggle"><input id="live" type="checkbox" ${cfg.live?"checked":""}>允许孩子现场向 Codex 提问</label>
          <small>点击提问时会发送本题、当前手写图、文字思路和作答记录。关闭后只用本地备用提示。</small>
          <div class="stack"><button class="primary" type="submit">用 Codex 出题</button>
          <button type="button" id="local">本地出题</button>
          <button type="button" id="wordProblems">四年级应用题</button></div>
          <small>本地出题和四年级应用题均可离线使用。先选难度和题量，再点对应按钮。</small>
        </form>
      </section>
      <section class="paper">
        <div class="row"><h2>审核题单 <span id="count"></span></h2>
          <select id="drafts" aria-label="选择草稿">
            ${drafts.map(d=>`<option value="${d.id}" ${draft===d.id?"selected":""}>#${d.id} ${esc(d.source)} · ${dateLabel(d.created)}</option>`).join("")}
            <option value="" ${draft ? "" : "selected"}>新建空白题单</option>
          </select></div>
        <p class="muted" id="guide">${sheet?.parent ? "依据第 " + sheet.parent + " 套练习生成。":""}点开题目，核对答案、解法和备用提示后发布。</p>
        <form id="sheet" novalidate>
          <div id="items"></div>
          <button id="add" class="subtle" type="button">＋ 手动加题</button>
          <div class="row footer"><button type="button" id="save">保存草稿</button>
          <button class="primary" type="submit">发布并开始练习 →</button></div>
        </form>
      </section>
    </div>`

  function config() {
    const cfg = Object.fromEntries(new FormData($("#config")))
    return {...cfg, live:$("#live").checked, count: Number(cfg.count), minutes: Number(cfg.minutes)}
  }
  function collect() {
    items = Array.from(document.querySelectorAll(".item"), el => {
      const row = {hints:[]}
      for (const input of el.querySelectorAll("[name]")) {
        if (input.name === "hint") row.hints.push(input.value)
        else row[input.name] = input.value
      }
      return row
    })
  }
  function render() {
    $("#count").textContent = "· " + items.length
    $("#items").innerHTML = items.map(editor).join("") || '<p class="empty-note">生成一套候选题，或从学校作业中录入一道。</p>'
    $("#add").disabled = items.length >= 10
    document.querySelectorAll(".item").forEach((el,i) => {
      el.querySelector(".remove").onclick = () => {
        collect()
        items.splice(i,1)
        render()
      }
      el.onchange = () => {
        collect()
        const q = items[i]
        el.querySelector("b").textContent = q.prompt || "录入一道题"
        el.querySelector("small").textContent = q.skill + " · " + q.level + "　参考答案　" + q.answer + " " + q.unit
      }
    })
  }
  render()
  $("#drafts").onchange = e => {
    if (e.target.value) location.href = "/admin?id=" + e.target.value
    else {
      items = []
      draft = null
      $("#guide").textContent = "可手动录入作业，也可在左侧设置出题。"
      render()
    }
  }
  $("#add").onclick = () => {
    collect()
    items.push({level:config().level, hints:defaults, skill:config().topic})
    render()
    $(".item:last-child textarea").focus()
  }
  function generate(button, source) {
    if (!$("#config").reportValidity()) return
    busy(button, async () => {
      const result = await api("generate", {config:config(), source})
      location.href = "/admin?id=" + result.id
    }, "正在出题…")
  }
  $("#config").onsubmit = e => { e.preventDefault(); generate(e.submitter, "Codex") }
  $("#local").onclick = e => generate(e.currentTarget, "本地")
  $("#wordProblems").onclick = e => generate(e.currentTarget, "应用题")
  function save(button, publish) {
    collect()
    busy(button, async () => {
      const {id} = await api("save", {id:draft, items, config:config(), publish})
      location.href = (publish ? "/study?id=" : "/admin?id=") + id
    })
  }
  $("#save").onclick = e => save(e.currentTarget, false)
  $("#sheet").onsubmit = e => { e.preventDefault(); save(e.submitter, true) }
}
