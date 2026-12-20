"""四旋翼/多旋翼气动与能量估算 —— 教学级物理模型。

刻意用真实公式而非拍脑袋动画：改任一零件参数, 飞行表现(能否起飞、
续航、机动、稳定)会跟着变。本模块同时被前端逐式镜像成 JS。

注意: 这是概念设计阶段的快速估算, 不是 CFD/电机台架数据。量级与
趋势可信, 绝对值仅供方案对比 —— 这一点在 README 与答辩里如实声明。
"""

import math
from .config import RHO, G, RPM_LOAD, ETA_ELEC, CALIB, DISCHARGE


def mass_breakdown(p):
    """各部件质量估算, 返回克。低 KV 电机更大更重, 大电池更重。"""
    frame = 0.28 * p["wheelbase"] + 0.9 * p["n_motors"] * (p["arm_len"] / 100.0)
    motor_each = 26 + (2600 - p["kv"]) / 1900.0 * 34
    motors = p["n_motors"] * motor_each
    battery = p["capacity"] / 1000.0 * (p["voltage"] / 3.7) * 28
    prop_each = p["prop_d"] ** 2 * 0.22
    props = p["n_motors"] * prop_each
    electronics = 70.0
    empty = frame + motors + battery + props + electronics
    return {
        "frame": frame, "motors": motors, "battery": battery,
        "props": props, "electronics": electronics,
        "empty": empty, "payload": p["payload"], "total": empty + p["payload"],
    }


def prop_clearance(p):
    """相邻桨盘间隙(毫米)。X 布局四旋翼相邻中心距=轴距/√2;
    六旋翼电机在半径 (轴距/2)/√2*1.05 的圆上, 相邻中心距=半径。
    返回 (中心距, 桨直径, 是否干涉)。中心距 < 桨直径即桨盘重叠。
    """
    wb = p["wheelbase"]
    if int(p["n_motors"]) == 4:
        center_gap = wb / math.sqrt(2)
    else:
        center_gap = wb / 2 / math.sqrt(2) * 1.05
    prop_d_mm = p["prop_d"] * 25.4
    return center_gap, prop_d_mm, center_gap < prop_d_mm


def solve(p):
    """给定参数, 计算全部性能指标。失败不静默: 返回 ok=False 与原因。"""
    D = p["prop_d"] * 0.0254                 # 桨径 -> 米
    n_rps = p["kv"] * p["voltage"] / 60.0 * RPM_LOAD   # 带载转速 rev/s
    tip_speed = n_rps * 2 * math.pi * (D / 2)

    # 推力系数随桨距略增; 桨叶数 2->3->4 递增但非线性
    ct = 0.075 + (p["prop_pitch"] - 2.0) * 0.008
    blade_factor = {2: 0.86, 3: 1.0, 4: 1.08}[int(p["blades"])]
    t_each = ct * blade_factor * RHO * n_rps ** 2 * D ** 4
    t_max = p["n_motors"] * t_each             # 满油门总拉力 N

    m = mass_breakdown(p)
    weight = m["total"] / 1000.0 * G           # 重量 N
    twr = t_max / weight if weight > 0 else 0
    hover_throttle = weight / t_max if t_max > 0 else 99

    # 桨盘面积与盘载
    disk = p["n_motors"] * math.pi * (D / 2) ** 2
    loading = weight / disk if disk > 0 else 0

    # 诱导功率 -> 电功率 -> 悬停电流 -> 续航
    p_ind = weight ** 1.5 / math.sqrt(2 * RHO * disk) if disk > 0 else 0
    fm = 0.45 + 0.025 * p["prop_d"]            # 大桨悬停效率更高
    p_elec = p_ind / (fm * ETA_ELEC) * CALIB
    current = p_elec / p["voltage"] if p["voltage"] > 0 else 0
    endurance = p["capacity"] / 1000.0 / current * 60 * DISCHARGE if current > 0 else 0

    # 稳定/机动指数 (0~100)
    # 轴距越大越稳; 推重比越大越机动, 但盘载过高会拖慢响应
    span_ratio = p["wheelbase"] / (p["prop_d"] * 25.4)
    stability = max(0, min(100, 30 + span_ratio * 32 + min(20, (p["wheelbase"] - 150) / 22)))
    agility = max(0, min(100, 8 + (twr - 1) * 15 + (1 - min(1.5, span_ratio / 3)) * 25 - loading / 12))

    warnings = []
    ok = True
    gap_mm, prop_mm, overlap = prop_clearance(p)
    if overlap:
        ok = False
        warnings.append(
            f"桨盘干涉: 相邻桨中心距 {gap_mm:.0f}mm 小于桨径 {prop_mm:.0f}mm, 螺旋桨会相撞"
        )
    if twr < 1.0:
        ok = False
        warnings.append("推重比不足 1.0, 满油门也无法离地")
    if tip_speed > 0.75 * 343:
        warnings.append("桨尖线速度过高, 效率骤降且噪声大")
    if hover_throttle > 0.9:
        warnings.append("悬停油门超过 90%, 无爬升余量")

    score = score_of(twr, endurance, stability, agility) if ok else 0

    return {
        "ok": ok, "warnings": warnings, "mass": m,
        "clearance": {"gap_mm": gap_mm, "prop_mm": prop_mm, "overlap": overlap},
        "t_max": t_max, "weight": weight, "twr": twr,
        "hover_throttle": hover_throttle, "disk": disk, "loading": loading,
        "current": current, "p_elec": p_elec, "endurance": endurance,
        "tip_speed": tip_speed, "n_rps": n_rps,
        "stability": stability, "agility": agility, "score": score,
    }


def score_of(twr, endurance, stability, agility):
    """综合评分: 推重比落在 2~4 为佳, 兼顾续航/稳定/机动。"""
    def band(x, lo, hi):
        if x < lo:
            return x / lo
        if x <= hi:
            return 1.0
        return max(0, 1 - (x - hi) / (hi * 2))

    twr_s = band(twr, 2.0, 4.5)
    end_s = min(1, endurance / 25)
    return round(100 * (0.35 * twr_s + 0.25 * end_s + 0.20 * stability / 100
                        + 0.20 * agility / 100), 1)
