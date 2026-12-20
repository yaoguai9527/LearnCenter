export const $ = s => document.querySelector(s)
export const main = $("main")
export const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({
  "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
})[c])

export const dateLabel = iso => iso.slice(5, 16).replace("T", " ")
export const opts = (values, selected) => values.map(v =>
  `<option ${v === selected ? "selected" : ""}>${esc(v)}</option>`).join("")

export function showError(e) {
  $("#error").textContent = e.message || String(e)
  $("#error").hidden = false
}

export async function api(path, data = {}) {
  $("#error").hidden = true
  const response = await fetch("/api/" + path, {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)
  })
  const result = await response.json()
  if (!response.ok) throw Error(result.error || "请求失败")
  return result
}

export async function busy(button, fn, text = "保存中…") {
  const label = button.textContent
  button.disabled = true
  button.textContent = text
  try { await fn() } catch (error) { showError(error) }
  finally {
    button.disabled = false
    button.textContent = label
  }
}

export function empty() {
  main.innerHTML = `<section class="empty paper"><div class="eyebrow">家庭数学教练</div>
    <h1>还没有发布练习</h1><p>先去备课页看看示例题，核对答案和提示后再发布。</p>
    <a class="btn primary" href="/admin">打开备课页 →</a></section>`
}
