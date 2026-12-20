"""Question contract shared by the local generator, Codex and the editor."""
import random
import re
from decimal import Decimal

from . import arithmetic, word_problems

DEFAULT = dict(grade="四年级", topic="乘除法与归一问题", level="适中",
               count=4, minutes=15, request="", live=True)
LEVELS = ["基础", "适中", "挑战"]
FIELDS = ["prompt", "skill", "level", "kind", "unit", "answer", "solution", "pitfall"]


def check(condition, message):
    if not condition:
        raise ValueError(message)


def number(value):
    check(isinstance(value, str) and re.fullmatch(r"[+-]?(?:\d{1,18}(?:\.\d{1,12})?|\.\d{1,12})", value.strip()),
          "请只填整数或小数，单位不用填。")
    return Decimal(value.strip())


def settings(data):
    result = {key: data.get(key, value) for key, value in DEFAULT.items()}
    check(type(result["live"]) is bool, "请确认是否启用现场提示。")
    for key in ("grade", "topic", "level", "request"):
        check(isinstance(result[key], str) and len(result[key]) <= 500, "请检查练习要求。")
        result[key] = result[key].strip()
    check(result["grade"] and result["topic"] and result["level"] in LEVELS, "请填写年级、内容与难度。")
    for key, limit in (("count", 10), ("minutes", 90)):
        check(type(result[key]) is int and 1 <= result[key] <= limit, "题量应为 1–10，时间应为 1–90 分钟。")
    return result


def validate(items):
    check(isinstance(items, list) and 1 <= len(items) <= 10, "每套练习请保留 1–10 题。")
    clean = []
    for i, item in enumerate(items, 1):
        label = f"第 {i} 题 · "
        check(isinstance(item, dict) and all(isinstance(item.get(k), str) for k in FIELDS),
              label + "请补全题目字段。")
        q = {k: item[k].strip() for k in FIELDS}
        check(q["kind"] in ("number", "open") and q["level"] in LEVELS, label + "题型或难度无效。")
        check(q["prompt"] and q["skill"] and q["solution"], label + "请填写题目、知识点与解法。")
        hints = item.get("hints")
        check(isinstance(hints, list) and len(hints) <= 3 and all(isinstance(h, str) for h in hints),
              label + "备用提示格式有误。")
        q["hints"] = [h.strip() for h in hints if h.strip()]
        if q["kind"] == "number":
            try:
                answer = number(q["answer"])
            except ValueError:
                raise ValueError(label + "标准答案需要整数或小数。")
            for hint in q["hints"]:
                for n in re.findall(r"(?<![\d.])-?\d+(?:\.\d+)?", hint):
                    check(Decimal(n) != answer, label + "提示含有与答案相同的数字，请换个问法。")
        check(all(q["prompt"] != old["prompt"] for old in clean), label + "题目重复。")
        clean.append(q)
    return clean


STORIES = [
    ("盒", "贴纸", "枚", 4, 24, 7), ("本", "笔记本", "元", 6, 15, 4),
    ("袋", "弹珠", "颗", 5, 16, 3), ("束", "鲜花", "朵", 3, 18, 5),
    ("包", "卡片", "张", 8, 12, 6), ("筐", "苹果", "个", 7, 14, 5),
]


def story(i, level, sample=False):
    pack, name, unit, a, each, b = STORIES[i % len(STORIES)]
    if not sample:
        each = random.randint(*[(3, 9), (11, 24), (25, 65)][LEVELS.index(level)])
        a, b = random.sample(range(3, 10), 2)
    total = a * each
    cost = unit == "元"
    prompt = (f"{a} 本同价的笔记本共 {total} 元，买 {b} 本要多少钱？" if cost else
              f"{a} {pack}{name}一共有 {total} {unit}，每{pack}一样多。照这样装，{b} {pack}一共有多少{unit}？")
    return dict(prompt=prompt, kind="number", unit=unit, skill="归一问题", level=level,
                answer=str(each * b), solution=f"先算每{pack}有多少，{total} ÷ {a} = {each}（{unit}）。再算 {b} {pack}，{each} × {b} = {each*b}（{unit}）。",
                pitfall="只求出一份的量，忘记还要求几份的总量。",
                hints=[f"题目中的总数是几{pack}合起来的？", f"画几个一样大的格子，每格代表一{pack}。把已知总数标在上面。", f"先求一{pack}的量，该用哪个数除以哪个数？"])


OPS = {
    "加法": ("+", arithmetic.addition, ["找出要合并的两部分。", "把相同数位对齐。", "先加个位，满十要向哪一位进一？"], "忘了进位。"),
    "减法": ("−", arithmetic.subtraction, ["从哪个数里去掉一部分？", "把相同数位对齐。", "个位不够减，可以从哪里借一？"], "退位后没调整十位。"),
    "乘法": ("×", arithmetic.multiplication, ["一个因数代表每份的量，另一个代表份数。", "可以把较大的数拆成两部分。", "分别相乘后，两个部分怎样合起来？"], "拆数后漏乘一部分。"),
    "除法": ("÷", arithmetic.division, ["看看要把总数分成几份。", "可以想一想相应的乘法。", "除数乘几会得到被除数？"], "混淆了总量与份数。"),
}


def arithmetic_item(skill, level):
    sign, fn, hints, pitfall = OPS[skill]
    n = LEVELS.index(level)
    upper = (20, 100, 1000)[n]
    a, b, answer = fn(upper, upper) if skill in ("加法", "减法") else fn((9, 24, 99)[n])
    expr = f"{a} {sign} {b}"
    inverse = {"加法": f"{answer} − {b} = {a}", "减法": f"{answer} + {b} = {a}",
               "乘法": f"{answer} ÷ {b} = {a}", "除法": f"{answer} × {b} = {a}"}
    return dict(prompt=expr + " = ?", skill=skill, kind="number", unit="", level=level,
                answer=str(answer), solution=f"{expr} = {answer}。验算可用 {inverse[skill]}。", hints=hints, pitfall=pitfall)


def local_sheet(cfg, previous=(), sample=False):
    topic = cfg["topic"]
    skills = [s for s in OPS if s[0] in topic]
    if "归一" in topic or "应用" in topic:
        skills.append("归一问题")
    if topic.partition(" · ")[0] == "四年级应用题":
        skills = word_problems.SKILLS
    if not skills:
        skills = list(OPS)
    if topic == DEFAULT["topic"]:
        skills = ["除法", "归一问题", "乘法", "归一问题"]
    focus = [q["skill"] for q in previous
             if q["status"] in ("提示后答对", "订正答对", "再试试", "复核待改", "已跳过")
             and q["skill"] in [*OPS, "归一问题", *word_problems.SKILLS]]
    old = {q["prompt"] for q in previous}
    items = []
    index = 0
    for i in range(cfg["count"]):
        skill = focus[i] if i < len(focus) else skills[i % len(skills)]
        for _ in range(80):
            if skill in word_problems.SKILLS:
                item = word_problems.variant(skill, cfg["level"], previous)
            elif skill == "归一问题":
                while previous and any(STORIES[index % len(STORIES)][1] in p for p in old) and index < len(STORIES):
                    index += 1
                item = story(index if not sample or index == 0 else index+1, cfg["level"], sample)
                index += 1
            else:
                item = arithmetic_item(skill, cfg["level"])
            if item["prompt"] not in old:
                break
        old.add(item["prompt"])
        items.append(item)
    return validate(items)
