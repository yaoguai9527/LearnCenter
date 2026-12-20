// The same fixed 2:1 coordinate space is used for drawing and replay.
export function draw(canvas, events) {
  const ctx = canvas.getContext("2d")
  const w = canvas.width, h = canvas.height
  ctx.clearRect(0, 0, w, h)
  const marks = []
  for (const e of events) {
    if (e.type === "stroke" || e.type === "clear") marks.push(e)
    if (e.type === "undo") marks.pop()
  }
  ctx.lineCap = ctx.lineJoin = "round"
  ctx.strokeStyle = "#163f59"
  for (const mark of marks) {
    if (mark.type === "clear") {
      ctx.clearRect(0, 0, w, h)
      continue
    }
    const erase = mark.tool === "eraser"
    ctx.globalCompositeOperation = erase ? "destination-out" : "source-over"
    ctx.lineWidth = erase ? 38 : 5
    const [[x, y]] = mark.points
    ctx.beginPath()
    ctx.moveTo(x*w, y*h)
    for (const [u,v] of mark.points) ctx.lineTo(u*w, v*h)
    if (mark.points.length === 1) ctx.lineTo(x*w + 0.1, y*h)
    ctx.stroke()
  }
}

export function connectPad(canvas, events, commit) {
  let active, pointer, raf
  const clip = n => Math.max(0, Math.min(1, Math.round(n*10000)/10000))
  function add(e) {
    const rect = canvas.getBoundingClientRect()
    active.points.push([clip((e.clientX-rect.left)/rect.width),clip((e.clientY-rect.top)/rect.height)])
    if (!raf) raf = requestAnimationFrame(() => {
      raf = null
      if (active) draw(canvas, [...events,active])
    })
  }
  draw(canvas, events)
  canvas.onpointerdown = e => {
    if (active || e.button !== 0) return
    pointer = e.pointerId
    canvas.setPointerCapture(pointer)
    active = {type:"stroke", tool:canvas.dataset.tool || "pen", points:[]}
    add(e)
  }
  canvas.onpointermove = e => {
    if (active && e.pointerId === pointer) add(e)
  }
  canvas.onpointerup = canvas.onlostpointercapture = e => {
    if (!active || e.pointerId !== pointer) return
    const mark = active
    active = null
    commit(mark)
  }
}
