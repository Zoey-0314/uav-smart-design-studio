"""自主调控设计器 —— 自然语言需求 -> 参数方案 + 中文说明。

与前端 web/index.html 的 parseNeeds / designFromText / explainDesign 逐式镜像。
设计目标(DESIGN_GOALS)是"意图 -> 目标参数 + 说明模板"的映射；多条需求
按关键词命中权重融合，再经 repair() 修复到真实可飞（失败必须显式）。

这是教学级启发式规则引擎，不是深度学习/优化器：目标是让同学看清
"需求如何影响参数、参数如何影响表现"，绝对值仅供方案对比。
"""

import math
import re

from .config import PARAMS, DEFAULT_PARAMS
from .physics import solve

# 均衡基线：没有明确需求时的折中构型
BALANCED = {
    "wheelbase": 320, "arm_len": 160, "prop_d": 7.0, "prop_pitch": 4.2,
    "kv": 1300, "voltage": 18.5, "capacity": 4000, "n_motors": 4,
    "payload": 100, "blades": 3,
}

# 设计目标库: 每个目标 = 关键词 + 目标参数 + 说明模板
# target 覆盖全部 10 个参数, 以支持任意组合的加权融合
DESIGN_GOALS = {
    "balanced": {
        "name": "均衡通用",
        "keywords": [],
        "target": dict(BALANCED),
        "tactics": ["未识别到明确目标，采用均衡基线参数"],
        "pros": ["各项指标折中，没有明显短板"],
        "cons": ["没有针对特定任务优化，专业场景表现一般"],
    },
    "light": {
        "name": "轻量化",
        "keywords": ["轻量化", "轻量", "轻便", "便携", "超轻", "极轻", "迷你", "小巧", "light", "mini"],
        "target": dict(wheelbase=200, arm_len=100, prop_d=4.5, prop_pitch=3.8, kv=1800,
                       voltage=14.8, capacity=1300, n_motors=4, payload=0, blades=2),
        "tactics": ["缩小轴距与桨径，机架和桨的重量同步下降",
                    "改用小容量 4S 电池，去掉多余载荷",
                    "双叶桨减少一片叶的重量"],
        "pros": ["起飞重量最低，携带和收纳方便", "小桨惯性小，启停响应快"],
        "cons": ["电池小，悬停续航明显偏短", "轴距小、抗风性与稳定性较弱"],
    },
    "camera": {
        "name": "航拍/拍摄",
        "keywords": ["航拍", "拍摄", "摄像", "相机", "云台", "影像", "录像", "拍照", "摄影", "航摄", "视频", "录视频", "拍视频", "camera", "photo", "film"],
        "target": dict(wheelbase=350, arm_len=175, prop_d=8.0, prop_pitch=4.5, kv=1000,
                       voltage=22.2, capacity=5000, n_motors=4, payload=400, blades=2),
        "tactics": ["中轴距四电机 + 大桨低 KV，飞行平稳、画面抖动小",
                    "预留 400g 载荷给云台相机",
                    "大容量 6S 电池保证拍摄时间"],
        "pros": ["飞行平稳、悬停余量足，适合稳定取景", "载荷与续航兼顾，可挂载云台"],
        "cons": ["机体较大较重，不如小机便携", "低 KV 大桨机动性一般，不适合激烈穿越"],
    },
    "endurance": {
        "name": "长续航",
        "keywords": ["长续航", "续航", "航时", "滞空", "长时间", "耐久", "endurance"],
        "target": dict(wheelbase=420, arm_len=210, prop_d=10.0, prop_pitch=4.5, kv=800,
                       voltage=22.2, capacity=8000, n_motors=4, payload=100, blades=2),
        "tactics": ["大桨低转速，诱导功率降低、悬停效率提高",
                    "大容量 6S 电池提供能量",
                    "控制载荷，把重量预算让给电池"],
        "pros": ["悬停续航最长，单位电量航程高", "大桨低转速噪声与振动也更低"],
        "cons": ["电池很重，起飞重量大", "盘载虽低但动作偏慢，不适合快速机动"],
    },
    "payload": {
        "name": "重载/运输",
        "keywords": ["载重", "重载", "载荷", "运输", "货运", "物流", "拉货", "带货", "负重", "payload", "cargo"],
        "target": dict(wheelbase=700, arm_len=350, prop_d=10.0, prop_pitch=5.0, kv=800,
                       voltage=22.2, capacity=10000, n_motors=6, payload=1200, blades=3),
        "tactics": ["大轴距六电机，把拉力分配到更多桨盘",
                    "大桨大电池支撑大载荷与足够推重比",
                    "提高桨距换取更大拉力"],
        "pros": ["最大拉力与可携带重量最高", "六电机冗余，单电机失效时仍有机会维持"],
        "cons": ["体积与重量都最大，机动性差", "盘载高、响应慢，耗电也快"],
    },
    "racer": {
        "name": "竞速/机动",
        "keywords": ["竞速", "穿越", "速度", "极速", "快速", "机动", "灵敏", "敏捷", "fpv", "racing", "racer"],
        "target": dict(wheelbase=220, arm_len=110, prop_d=5.0, prop_pitch=4.3, kv=2400,
                       voltage=14.8, capacity=1300, n_motors=4, payload=0, blades=3),
        "tactics": ["小轴距高 KV，推重比高、姿态响应快",
                    "轻载荷小电池，降低转动惯量",
                    "三叶桨兼顾拉力与跟随性"],
        "pros": ["推重比高、机动性最好，加速与转向凌厉", "结构紧凑"],
        "cons": ["续航最短，需要频繁更换电池", "小桨高转速噪声大，稳定性弱于大轴距机"],
    },
    "stability": {
        "name": "稳定/抗风",
        "keywords": ["稳定", "平稳", "抗风", "稳", "平稳性", "stability", "stable"],
        "target": dict(wheelbase=450, arm_len=225, prop_d=9.0, prop_pitch=4.2, kv=900,
                       voltage=22.2, capacity=5000, n_motors=4, payload=200, blades=4),
        "tactics": ["加大轴距，增大稳定力臂",
                    "四叶大桨提高盘面刚度与阻尼，抗风更好",
                    "低 KV 大桨让油门变化更平缓"],
        "pros": ["稳定性指标最高，悬停更稳、抗风更好", "四叶桨提供更好的姿态阻尼"],
        "cons": ["多一片桨与更大机架增加重量和阻力", "机动响应不如小机灵活"],
    },
    "lowcost": {
        "name": "低成本",
        "keywords": ["低成本", "便宜", "经济", "入门", "省钱", "性价比", "cheap", "budget"],
        "target": dict(wheelbase=220, arm_len=110, prop_d=5.0, prop_pitch=4.0, kv=2000,
                       voltage=14.8, capacity=1300, n_motors=4, payload=0, blades=2),
        "tactics": ["沿用 4S 电池与标准电机，零件最通用便宜",
                    "小轴距小桨，材料用量少",
                    "双叶桨、空载，减少不必要的成本"],
        "pros": ["零件通用、整机最便宜，维修门槛低", "结构简单，适合教学入门"],
        "cons": ["载荷、续航与稳定性都只是够用", "不适合专业拍摄或重载任务"],
    },
    "quiet": {
        "name": "低噪",
        "keywords": ["静音", "低噪", "噪声", "噪音", "安静", "降噪", "quiet", "silent"],
        "target": dict(wheelbase=450, arm_len=225, prop_d=10.0, prop_pitch=3.8, kv=700,
                       voltage=14.8, capacity=5000, n_motors=4, payload=200, blades=2),
        "tactics": ["大桨低 KV 低转速，桨尖线速度降下来",
                    "双叶桨减少桨叶Through噪声源",
                    "适度加大轴距避免干涉"],
        "pros": ["桨尖速度低，噪声与振动最小", "大桨低速悬停效率好"],
        "cons": ["低转速拉力有限，推重比与机动性偏保守", "大桨大轴距不便携"],
    },
}

# 目标之间的典型冲突：用于诚实地提示折中
CONFLICTS = [
    ("light", "payload", "轻量化与重载目标冲突"),
    ("light", "endurance", "轻量化与长续航目标冲突"),
    ("light", "stability", "轻量化与稳定/抗风目标冲突"),
    ("racer", "endurance", "竞速与长续航目标冲突"),
    ("racer", "quiet", "竞速与低噪目标冲突"),
    ("lowcost", "camera", "低成本与专业航拍目标冲突"),
]

EMPHASIS = ["为主", "主要", "优先", "重点", "核心", "首要", "最关键"]
NEGATION = ["不", "无", "别", "非", "无需", "不需要"]


def clamp_snap(key, value):
    """按 PARAMS 的范围与步长约束参数；整数型与电机数另行规整。"""
    _, _, lo, hi, step = PARAMS[key]
    value = max(lo, min(hi, value))
    if key in ("n_motors", "blades"):
        value = round(value)
    if key == "n_motors":
        value = 6 if value >= 5 else 4
    if key == "blades":
        value = max(2, min(4, value))
    snapped = round(round(value / step) * step, 3)
    return snapped


def normalize(p):
    """强制联动不变量: 支臂长 = 轴距/2；电机数只能 4/6。"""
    p = dict(p)
    p["wheelbase"] = clamp_snap("wheelbase", p["wheelbase"])
    p["arm_len"] = clamp_snap("arm_len", p["wheelbase"] / 2)
    p["n_motors"] = clamp_snap("n_motors", p["n_motors"])
    p["blades"] = clamp_snap("blades", p["blades"])
    for k in ("prop_d", "prop_pitch", "kv", "voltage", "capacity", "payload"):
        p[k] = clamp_snap(k, p[k])
    return p


def parse_needs(text):
    """从中文/英文需求里识别设计目标, 返回 [(goal_key, weight, [命中词])]。

    "以航拍为主" 这类强调会加权；"不需要载重" 这类否定会被跳过。
    没有任何命中时返回 []（交给 design() 使用均衡基线）。
    """
    text = (text or "").strip().lower()
    found = {}
    for key, g in DESIGN_GOALS.items():
        weight = 0.0
        hits = []
        for kw in g["keywords"]:
            start = 0
            while True:
                idx = text.find(kw.lower(), start)
                if idx < 0:
                    break
                before = text[max(0, idx - 3):idx]
                if any(neg in before for neg in NEGATION):
                    start = idx + len(kw)
                    continue
                after = text[idx + len(kw): idx + len(kw) + 4]
                boost = 1.8 if any(e in after for e in EMPHASIS) else 1.0
                weight += boost
                hits.append(kw)
                start = idx + len(kw)
        if weight > 0:
            found[key] = (weight, hits)
    return [(k, v[0], v[1]) for k, v in sorted(found.items(), key=lambda kv: -kv[1][0])]


def numeric_overrides(text, p):
    """从需求里抽取明确数字: 载重 1kg / 续航 30分钟。返回被覆盖的字段字典。"""
    text = (text or "").lower()
    out = {}
    m = re.search(r"(?:载重|载荷|能带|带货)[^0-9]{0,4}([0-9.]+)\s*(kg|公斤|g|克)?", text)
    if m:
        val = float(m.group(1))
        if (m.group(2) or "").startswith("k") or m.group(2) == "公斤":
            val *= 1000
        out["payload"] = clamp_snap("payload", val)
    m = re.search(r"(?:续航|航时)[^0-9]{0,4}([0-9.]+)\s*(分钟|min|分)", text)
    if m:
        minutes = float(m.group(1))
        out["capacity"] = clamp_snap("capacity", 1000 + minutes * 300)
    return out


def _max_prop_in(wb, n_motors):
    """不干涉前提下允许的最大桨径(in)。"""
    gap = wb / math.sqrt(2) if n_motors == 4 else wb / 2 / math.sqrt(2) * 1.05
    return gap / 25.4


def repair(p):
    """把融合后的参数修复到真实可飞：消除桨盘干涉/推重比不足/桨尖超速。

    修复顺序刻意保留设计意图：先压桨径避免撞桨，再按桨径余量→电压→KV→
    载荷→电池的顺序补拉力，最后压低桨尖速度。迭代上限保证不会死循环。
    """
    p = normalize(p)
    for _ in range(80):
        m = solve(p)
        max_prop = _max_prop_in(p["wheelbase"], p["n_motors"])
        tip = m["tip_speed"]
        if m["ok"] and m["twr"] >= 1.15 and tip <= 0.75 * 343:
            break
        if m["clearance"]["overlap"]:
            p["prop_d"] = clamp_snap("prop_d", min(p["prop_d"], max_prop * 0.93))
        elif tip > 0.75 * 343:
            p["kv"] = clamp_snap("kv", p["kv"] - 100)
            p["voltage"] = clamp_snap("voltage", p["voltage"] - 0.4)
        elif m["twr"] < 1.15 or m["hover_throttle"] > 0.87:
            if p["prop_d"] < min(11.0, max_prop * 0.92):
                p["prop_d"] = clamp_snap("prop_d", p["prop_d"] + 0.3)
            elif p["voltage"] < 25.2:
                p["voltage"] = clamp_snap("voltage", p["voltage"] + 0.7)
            elif p["kv"] < 2600:
                p["kv"] = clamp_snap("kv", p["kv"] + 100)
            elif p["payload"] > 0:
                p["payload"] = clamp_snap("payload", p["payload"] - 50)
            elif p["capacity"] > 1000:
                p["capacity"] = clamp_snap("capacity", p["capacity"] - 100)
            else:
                break
        else:
            break
    return normalize(p)


def design(text):
    """主入口：需求文本 -> 结果字典。

    返回 {params, goals, title, summary, tactics, pros, cons, changes,
          metrics, flyable, fallback}。
    """
    needs = parse_needs(text)
    baseline = dict(BALANCED)
    if not needs:
        active = [("balanced", 1.0)]
        fallback = True
    else:
        active = [(k, w) for k, w, _ in needs]
        fallback = False

    total = sum(w for _, w in active)
    merged = {}
    for key in baseline:
        merged[key] = sum(DESIGN_GOALS[k]["target"][key] * w for k, w in active) / total
    merged.update(numeric_overrides(text, merged))
    params = repair(merged)
    m = solve(params)

    names = [DESIGN_GOALS[k]["name"] for k, _ in active]
    title = "+".join(n.replace("/", "") for n in names[:2]) + "方案"
    tactics, pros, cons = [], [], []
    for k, _ in active:
        g = DESIGN_GOALS[k]
        tactics.extend(g["tactics"])
        pros.extend(g["pros"])
        cons.extend(g["cons"])
    keys = {k for k, _ in active}
    for a, b, note in CONFLICTS:
        if a in keys and b in keys:
            cons.append(note + "，本方案按需求权重折中")

    # 用真实指标补充优点/缺点，避免只讲意图不讲结果
    pros.append(f"实测推重比 {m['twr']:.2f}、悬停续航 {m['endurance']:.1f} 分钟")
    if m["twr"] < 1.5:
        cons.append(f"推重比仅 {m['twr']:.2f}，爬升余量有限")
    if m["endurance"] < 8:
        cons.append(f"悬停续航仅 {m['endurance']:.1f} 分钟，需备电池")
    if m["tip_speed"] > 0.75 * 343:
        cons.append("桨尖线速度偏高，噪声与效率受影响")
    for w in m["warnings"]:
        if w not in cons:
            cons.append(w)

    units = {"wheelbase": "mm", "arm_len": "mm", "prop_d": "in", "prop_pitch": "in",
             "kv": "rpm/V", "voltage": "V", "capacity": "mAh", "n_motors": "个",
             "payload": "g", "blades": "片"}
    changes = []
    for key in PARAMS:
        a, b = baseline[key], params[key]
        if abs(a - b) > 1e-9:
            changes.append({"key": key, "name": PARAMS[key][0], "from": a, "to": b,
                            "unit": units[key]})

    summary = ("已识别需求：" + "、".join(names) + "。据此把参数调整到 "
               f"{params['wheelbase']:.0f}mm 轴距 / {params['prop_d']:.1f}in 桨 / "
               f"{params['capacity']:.0f}mAh 电池，"
               + ("方案可飞。" if m["ok"] else "当前参数仍无法起飞，请调整需求。"))

    return {
        "params": params,
        "goals": [{"key": k, "name": DESIGN_GOALS[k]["name"] if k in DESIGN_GOALS else "均衡",
                   "weight": round(w, 2)} for k, w in active],
        "title": title, "summary": summary, "tactics": tactics,
        "pros": list(dict.fromkeys(pros)), "cons": list(dict.fromkeys(cons)),
        "changes": changes,
        "metrics": {"ok": m["ok"], "warnings": m["warnings"],
                    "twr": round(m["twr"], 2), "endurance": round(m["endurance"], 1),
                    "stability": round(m["stability"], 0), "agility": round(m["agility"], 0),
                    "totalMass": round(m["mass"]["total"], 0), "score": m["score"]},
        "flyable": m["ok"], "fallback": fallback,
    }
