"""冒烟验证: 三预设 + 失败路径 + 指标量级。"""
import sys
sys.path.insert(0, ".")
from core.config import PRESETS
from core.physics import solve

print("=== 预设方案 ===")
for name, preset in PRESETS.items():
    r = solve(preset["params"])
    print(f"{name:8s} TWR={r['twr']:.2f} 续航={r['endurance']:.1f}min "
          f"起飞重={r['mass']['total']:.0f}g 评分={r['score']}")

print("\n=== 失败路径 (竞速机 + 2000g 载荷) ===")
p = dict(PRESETS["racer"]["params"])
p["payload"] = 2000
p["capacity"] = 1000
r = solve(p)
print("ok =", r["ok"], "|", "; ".join(r["warnings"]))
assert not r["ok"], "超载必须被拦截"

print("\n全部冒烟检查通过")
