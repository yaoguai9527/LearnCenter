"""Grade 4 word problems. See NOTICE.md."""
import random

SKILLS = ["倍数关系", "乘法分配律", "合作效率", "往返行程"]


def variant(skill, level, previous=()):
    """Pick a different context from the preceding sheet and compute a fresh answer."""
    def choose(a, b, keyword):
        return b if any(keyword in q["prompt"] for q in previous) else a

    scale = {"基础": 1, "适中": 2, "挑战": 3}[level]
    n = random.randint(3, 7) * scale
    k = random.randint(2, 6)

    if skill == "倍数关系":
        big, small, unit = choose(("蓝色积木", "黄色积木", "块"), ("故事书", "科普书", "本"), "积木")
        prompt = f"有 {n*k} {unit}{big}，数量是{small}的 {k} 倍。{small}有多少{unit}？"
        hints = ["谁的数量多？要求的是多的还是少的？", "给较少的一种画一格，另一种要画几格？", "已知几格的总量，怎样求一格？"]
        answer = n
        solution = f"{small}是 1 份，{big}是 {k} 份。{n*k} ÷ {k} = {n}（{unit}）。"
        pitfall = "把已知的多份量又乘了一次倍数。"
    elif skill == "乘法分配律":
        a, b = choose(("画笔", "颜料"), ("跳绳", "毽子"), "画笔")
        x = random.randint(3, 8) * scale
        y = 10 * scale - x
        prompt = f"学校买了 {n} 套{a}和 {n} 套{b}。每套{a} {x} 元，每套{b} {y} 元。一共花了多少钱？"
        unit = "元"
        hints = ["哪两种物品买的套数相同？", "把两种物品各拿一套组成一组，可以组成几组？", "先求一组的价格，再想总价。"]
        answer = n * (x+y)
        solution = f"把两种物品配成 {n} 组。每组 {x} + {y} = {x+y} 元。共 {x+y} × {n} = {answer} 元。"
        pitfall = "只算了一组的价钱。也可以分别计算两种物品的总价再相加。"
    elif skill == "合作效率":
        action, unit_name = choose(("装信封", "封信"), ("折纸鹤", "只纸鹤"), "信封")
        a, b = random.sample(range(3, 8), 2)
        a, b = a * scale, b * scale
        total = (a+b)*n
        prompt = f"两人一起{action}。小雨每分钟完成 {a} {unit_name}，小林每分钟完成 {b} {unit_name}。一起完成 {total} {unit_name}需要几分钟？"
        unit = "分钟"
        hints = ["两人是同时开始的吗？", "把两人同一分钟的成果画在一起。", "先求两人每分钟一共完成多少，再想总量里有几份。"]
        answer = n
        solution = f"每分钟共同完成 {a} + {b} = {a+b}（{unit_name}），需要 {total} ÷ {a+b} = {n} 分钟。"
        pitfall = "只考虑其中一人的速度。"
    else:
        destination, vehicle = choose(("灯塔", "游船"), ("山谷", "观光车"), "灯塔")
        out_time, back_time = random.sample(range(2, 6), 2)
        speed = k*scale*back_time
        distance = speed*out_time
        answer = distance//back_time
        unit = "千米/时"
        prompt = f"{vehicle}去{destination}时平均每小时行 {speed} 千米，行了 {out_time} 小时。原路返回用了 {back_time} 小时，返回时平均每小时行多少千米？"
        hints = ["原路返回说明哪个量没有变化？", "画两条一样长的线段，分别标出去和回的时间。", "先用去程的速度和时间求出单程路程。"]
        solution = f"单程 {speed} × {out_time} = {distance} 千米。返回速度为 {distance} ÷ {back_time} = {answer} 千米/时。"
        pitfall = "把往返总路程当作回程路程。"
    return dict(prompt=prompt, skill=skill, level=level, kind="number", answer=str(answer),
                unit=unit, hints=hints, solution=solution, pitfall=pitfall)
