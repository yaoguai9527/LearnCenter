"""SQLite keeps published question snapshots and an append-only attempt history."""
import json
import re
from decimal import Decimal
import sqlite3
from contextlib import closing
from datetime import datetime

from . import codex
from .questions import DEFAULT, check, local_sheet, number, settings, validate


def stamp():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def dumps(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def initialize(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS sheets (
          id INTEGER PRIMARY KEY, created TEXT, published TEXT, source TEXT,
          config TEXT, items TEXT, parent INTEGER, report TEXT
        );
        CREATE TABLE IF NOT EXISTS events (
          id INTEGER PRIMARY KEY, token TEXT UNIQUE, sheet INTEGER, pos INTEGER,
          at TEXT, payload TEXT
        );
        CREATE INDEX IF NOT EXISTS event_order ON events(sheet,pos,id);
        """)
        if not db.execute("SELECT 1 FROM sheets LIMIT 1").fetchone():
            create(db, DEFAULT, local_sheet(DEFAULT, sample=True), "示例")


def create(db, conf, items, source, parent=None):
    return db.execute("""INSERT INTO sheets(created,source,config,items,parent)
                         VALUES(?,?,?,?,?)""",
                      (stamp(), source, dumps(conf), dumps(items), parent)).lastrowid


def sheet(db, sid):
    row = db.execute("SELECT * FROM sheets WHERE id=?", (sid,)).fetchone()
    check(row, "没有找到这套练习。")
    return {**row, "config": json.loads(row["config"]), "items": json.loads(row["items"]),
            "report": json.loads(row["report"]) if row["report"] else None}


def history(db, sid, pos):
    rows = db.execute("SELECT * FROM events WHERE sheet=? AND pos=? ORDER BY id", (sid, pos))
    return [dict(json.loads(r["payload"]), at=r["at"], token=r["token"]) for r in rows]


def summarize(events):
    submissions = [e for e in events if e["type"] == "submit"]
    hints = [e["text"] for e in events if e["type"] == "hint"]
    decisions = [e for e in events if e["type"] in ("submit", "skip", "mark")]
    last = decisions[-1] if decisions else None
    correct = last.get("correct") if last else None
    if not last:
        status = "练习中" if events else "未开始"
    elif last["type"] == "skip":
        status = "已跳过"
    elif correct is None:
        status = "待复核"
    elif last["type"] == "mark":
        status = "复核通过" if correct else "复核待改"
    elif not correct:
        status = "再试试"
    elif hints:
        status = "提示后答对"
    elif len(submissions) > 1:
        status = "订正答对"
    else:
        status = "独立答对"
    return dict(status=status, correct=correct, hints=hints, answers=[e["answer"] for e in submissions],
                corrected=any(e.get("correct") is False for e in submissions) and correct is True)


def attempt(db, s, i, parent):
    q = s["items"][i]
    events = history(db, s["id"], i)
    info = summarize(events)
    if not parent:
        q = {**{k: q[k] for k in ("prompt", "unit", "kind")}, "available": len(q["hints"])}
        events = [{**e, "reason": ""} if e["type"] == "mark" else e for e in events]
    return {**q, **info, "events": events,
            **({"allHints": s["items"][i]["hints"]} if parent else {})}


def facts(db, s):
    """Minimized input for analysis and follow-up sheets, separate from live hints."""
    check(s["published"], "先发布题单。")
    result = []
    for i, q in enumerate(s["items"]):
        a = attempt(db, s, i, True)
        result.append(dict(index=i+1, skill=q["skill"], prompt=q["prompt"], status=a["status"],
                           standard=q["answer"] if q["kind"] == "number" else None,
                           answers=a["answers"] if q["kind"] == "number" else [],
                           hints=len(a["hints"]), corrected=a["corrected"]))
    return result


def checked_hint(text, q, info):
    check(isinstance(text, str) and 0 < len(text.strip()) <= 240, "请换一种问法再试。")
    text = text.strip()
    check(text not in info["hints"], "这条提示已经看过，请说说具体卡在哪里。")
    if q["kind"] == "number":
        values = re.findall(r"(?<![\d.])-?\d+(?:\.\d+)?", text)
        check(all(Decimal(n) != number(q["answer"]) for n in values), "提示可能透露答案，已拦下。请再问一次。")
    return text


def ask(db, data):
    s = sheet(db, data["id"])
    i = data["pos"]
    check(s["published"] and s["config"]["live"] and 0 <= i < len(s["items"]), "本套未启用现场提示。")
    q = s["items"][i]
    events = history(db, s["id"], i)
    info = summarize(events)
    check(not info["correct"] and info["status"] != "待复核", "这道题已经提交。")
    context = dict(grade=s["config"]["grade"], problem=q["prompt"], unit=q["unit"],
                   reference=q["solution"], submissions=info["answers"],
                   previous_hints=[(e.get("question", ""), e["text"]) for e in events if e["type"] == "hint"],
                   work=data.get("note", "")[:3000], current_answer=data.get("answer", "")[:1500],
                   question=data.get("question", "")[:250])
    text = codex.hint(context, data.get("image"))
    return {"text": checked_hint(text, q, info)}


def make_event(q, info, data, local_count):
    kind = data["type"]
    if kind == "mark":
        reason = data.get("reason", "").strip()
        check(info["answers"] and type(data.get("correct")) is bool and reason, "复核需要作答记录、结果和原因。")
        return dict(type=kind, reason=reason, correct=data["correct"])
    check(not info["correct"] and info["status"] != "待复核", "这道题已交，请刷新。")
    event = {"type": kind}
    if kind == "hint":
        check(local_count < len(q["hints"]), "备用提示都已看过。")
        event.update(text=q["hints"][local_count], source="本地")
    elif kind == "coach":
        event.update(type="hint", source="Codex", text=checked_hint(data["text"], q, info),
                     question=data.get("question", "")[:250])
    elif kind == "submit":
        answer = data["answer"].strip()
        check(answer and len(answer) <= 1500, "请填写答案。")
        event.update(answer=answer, correct=(number(answer) == number(q["answer"]) if q["kind"] == "number" else None))
    elif kind == "stroke":
        points = data["points"]
        check(data["tool"] in ("pen", "eraser") and 1 <= len(points) <= 20000, "笔画不完整。")
        check(all(len(p) == 2 and all(0 <= x <= 1 for x in p) for p in points), "笔画超出纸面。")
        event.update(tool=data["tool"], points=points)
    elif kind == "draft":
        event.update(note=data["note"][:3000], answer=data["answer"][:1500])
    else:
        check(kind in ("open", "undo", "clear", "skip"), "未知的操作。")
    return event


def append(db, data):
    db.execute("BEGIN IMMEDIATE")
    s = sheet(db, data["id"])
    i = data["pos"]
    check(s["published"] and 0 <= i < len(s["items"]), "未发布或题号有误。")
    events = history(db, s["id"], i)
    token = data["token"]
    check(isinstance(token, str) and 1 <= len(token) <= 100, "缺少操作编号。")
    prior = next((e for e in events if e["token"] == token), None)
    info = summarize(events)
    if prior:
        return {**info, "event": prior, "version": len(events)}
    check(len(events) == data["version"], "另一窗口更新了这道题，请刷新后继续。")
    if data["type"] == "coach":
        check(s["config"]["live"], "本套未启用现场提示。")
    local_count = sum(e.get("source") == "本地" for e in events)
    event = make_event(s["items"][i], info, data, local_count)
    when = stamp()
    db.execute("INSERT INTO events(token,sheet,pos,at,payload) VALUES(?,?,?,?,?)",
               (token, s["id"], i, when, dumps(event)))
    if event["type"] in ("mark", "submit", "skip", "hint"):
        db.execute("UPDATE sheets SET report=NULL WHERE id=?", (s["id"],))
    return {**summarize(events + [event]), "event": dict(event, at=when, token=token), "version": len(events)+1}


def handle(db, route, data):
    sid = data.get("id")
    if route == "ask":
        return ask(db, data)
    if route == "event":
        return append(db, data)
    if route == "generate":
        cfg = settings(data["config"])
        earlier = facts(db, sheet(db, sid)) if sid else []
        source = data["source"]
        if source == "CMATH":
            source = "应用题"
        if source == "应用题":
            cfg.update(grade="四年级", topic="四年级应用题")
        check(source in ("本地", "Codex", "应用题"), "请选择出题方式。")
        items = codex.generate(cfg, earlier) if source == "Codex" else local_sheet(cfg, earlier)
        return {"id": create(db, cfg, items, source, sid)}
    if route == "save":
        cfg = settings(data["config"])
        items = validate(data["items"])
        cfg["count"] = len(items)
        if not sid:
            sid = create(db, cfg, items, "手动")
        now = stamp() if data.get("publish") else None
        updated = db.execute("""UPDATE sheets SET config=?,items=?,published=?
                                WHERE id=? AND published IS NULL""", (dumps(cfg), dumps(items), now, sid))
        check(updated.rowcount, "已发布的练习不能再修改。")
        return {"id": sid}
    if route == "analyze":
        current = facts(db, sheet(db, sid))
        check(any(q["status"] not in ("未开始", "练习中") for q in current), "先完成或跳过一道题，再分析。")
        report = codex.analyze(current)
        db.execute("BEGIN IMMEDIATE")
        check(current == facts(db, sheet(db, sid)), "作答记录有变化，请重新分析。")
        db.execute("UPDATE sheets SET report=? WHERE id=?", (dumps(report), sid))
        return report

    if route == "admin":
        drafts = [dict(r) for r in db.execute("SELECT id,source,created FROM sheets WHERE published IS NULL ORDER BY id DESC")]
        return {"drafts": drafts, "defaults": DEFAULT,
                "sheet": sheet(db, sid) if sid else sheet(db, drafts[0]["id"]) if drafts else None}
    check(route in ("review", "study"), "找不到此页面。")
    published = [dict(r) for r in db.execute("SELECT id,published,source FROM sheets WHERE published IS NOT NULL ORDER BY published DESC,id DESC")]
    if not published and not sid:
        return {"sheet": None}
    s = sheet(db, sid or published[0]["id"])
    check(s["published"], "题单还没有发布。")
    parent = route == "review"
    items = [attempt(db, s, i, parent) for i in range(len(s["items"]))]
    if parent:
        return {"sheet": {**s, "items": items}, "published": published}
    return {"sheet": {"id": s["id"], "minutes": s["config"]["minutes"], "live": s["config"]["live"], "items": items}}


def request(path, route, data):
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        return handle(db, route, data)
