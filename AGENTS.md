# AGENTS.md · 给接手本项目的 AI（和人）的协作约定

任何 AI 工具（Cursor / Claude Code / Codex / WorkBuddy 等）或组员接手本项目，**先读完这份文件再动手**。
本项目由三人分工协作，接口是冻结的。下面每一条都是为了防止"AI 凭直觉改、结果改坏别人模块"而写的。

---

## 一、这是什么项目

无人机智能设计工作台：改零件参数 → 实时重建 Three.js 3D 机体 → 物理驱动的飞行表现。
核心不是动画，是**参数—性能因果关系**：推重比决定能否起飞与爬升，电池决定续航，机动性决定响应。

物理模型是**教学级估算**，量级与趋势可信，不是 CFD / 台架数据。任何"提升精度"的改动都要守住这条边界声明，不要宣称工程可用。

---

## 二、开工前必读（按此顺序）

1. `README.md` —— 项目定位、功能表、三条预设、边界声明
2. `docs/分工与接口.md` —— **最重要**：三人分工与接口契约
3. `core/config.py` —— 参数注册表、预设、物理常量
4. `core/physics.py` —— 物理与评分公式（前端逐式镜像的源头）
5. `core/parts.py` —— 零件目录（前端同构）
6. `core/designer.py` —— 自主调控（需求→参数→可飞修复→中文说明，前端同构）
7. `tests/test_core.py` —— 24 项单元测试，是最客观的验收标尺

---

## 三、三条铁律（违反必出 bug）

### 铁律 1：参数与指标的接口是冻结的

- 参数对象固定 10 个键：`wheelbase / arm_len / prop_d / prop_pitch / kv / voltage / capacity / n_motors / payload / blades`
  定义在 `core/config.py::PARAMS`，前端 `web/index.html` 里的 `PARAMS` 必须逐键一致。
- 指标对象由 `core/physics.py::solve()` 产出（`ok / warnings / twr / endurance / stability / agility / score / mass / ...`），前端只读不写。
- 想加参数？**先喊一声全组同步**，不能单方面加。

### 铁律 2：物理公式写两份，必须逐式同步（最容易踩的坑）

同一套公式在两处各写了一遍：

| 公式 | Python 源头 | 前端镜像 |
|---|---|---|
| 质量分解 | `core/physics.py::mass_breakdown` | `web/index.html::massBreakdown` |
| 拉力/推重比/续航/稳定/机动 | `core/physics.py::solve` | `web/index.html::solve` |
| 评分 | `core/physics.py::score_of` / `band` | `web/index.html::scoreOf` / `band` |
| 物理常量 | `core/config.py` 底部 | `web/index.html` 的 `RHO/G/RPM_LOAD/ETA_ELEC/CALIB/DISCHARGE` |
| 零件目录 | `core/parts.py::PART_GROUPS` | `web/index.html::PART_GROUPS` |

**改任何一条公式，两边必须同时改。** 只改一边会导致"面板评分和真实飞行对不上"这类难查的 bug。
改完用第四节的对照命令验证两边结果一致。

### 铁律 3：失败必须显式，不许静默出假结果

`ok=False` 时必须带 `warnings` 原因，前端标红拒飞。推重比 < 1 一律拒飞，不许为了让界面好看而伪造可飞结果。
这是作业"可溯源"要求的实证，不要在优化时把它改掉。

---

## 四、改完必须验证

```bash
python -m unittest discover -s tests -v   # 12 项单元测试，必须全绿
python examples/verify.py                  # 冒烟：三预设 + 超载失败路径
```

改动涉及物理公式时，额外做一次前后端对照：把同一组参数分别喂给 `solve()`（Python）和浏览器面板，
确认 `twr / endurance / score` 量级一致。改动涉及 3D 几何（`buildDrone`）时，重新渲染截图目视确认装配关系。

---

## 五、按文件边界分工（别跨模块改）

| 角色 | 主改文件 | 负责范围 |
|---|---|---|
| 成员 1（气动核心） | `core/config.py`、`core/physics.py`、`tests/` | 公式、预设标定、合法性检查、单元测试 |
| 成员 2（交互可视化） | `web/index.html` | 3D 机体、飞行操控、HUD、指标面板、爆炸视图、航线 |
| 成员 3（评测文档） | `examples/verify.py`、`docs/`、`README.md` | 评分与对比实验、冒烟脚本、报告与答辩材料 |

`web/index.html` 是单文件，只由成员 2 主改；其他成员想调前端，走 PR 让成员 2 合并，**不要各自拉分支硬改同一文件**。

---

## 六、Git 协作约定

- 不要直接在 `master` 上改。每人从最新 `master` 建独立分支：`git checkout -b memberN/简短主题`
- 分支命名：`member1/xxx`、`member2/xxx`、`member3/xxx`
- 改动走 Pull Request，**必须另一人 review / approve 才能合并**
- PR 描述里写清：改了什么、是否动过公式（动过则提醒对应成员同步另一份）、测试是否全绿、截图是否更新
- 同步最新进度：`git checkout master && git pull && git checkout 你的分支 && git merge master`

---

## 七、已知陷阱（别把已修好的东西改回去）

- **螺旋桨装配链是完整的**：电机输出轴 → 桨毂 → 压盖/锁紧螺帽 → 桨叶根部。`buildDrone()` 里这些高度是对齐的（桨平面在世界 y≈5.6，轴顶接桨毂）。早期版本桨叶悬空，已修复，**非必要不要动这几个高度**。
- **中文注释是 UTF-8**：用记事本"另存为"可能改坏编码，中文全变问号。优先用网页编辑器或支持 UTF-8 的编辑器。
- **CDN 依赖**：Three.js 走 CDN，`web/index.html` 需联网打开；不要擅自改 importmap 里的 CDN 地址。
- **配色是主题化的**：`THEMES.light/dark` 统一控制背景/材质/标签，加新材质要同时进 `THEMES` 的 `mats` 和 `MAT_MAP`，否则切主题时颜色不跟随。
- 不要引入新依赖或改成需要构建的工程（如 npm/vite）。当前交付优势就是**单文件、零部署、浏览器直接打开**。

---

## 八、一句话自检

改之前问自己三件事：**我改的是自己模块的文件吗？公式是不是两份都要动？测试跑过了吗？**
三个都是"是"，再提 PR。
