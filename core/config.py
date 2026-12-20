"""无人机参数化设计器 —— 参数定义与预设。

参数是"零件级"的：机架、螺旋桨、电机、电池、载荷各自有独立变量。
前端滑块只产出 PARAMS 里的键，核心只消费这些键，接口固定。
"""

# 参数注册表: key -> (中文名, 单位, 最小, 最大, 步长)
PARAMS = {
    "wheelbase": ("轴距", "mm", 150, 700, 10),
    # 支臂长 = 中心到电机距离 = 轴距/2, 与轴距联动, 范围严格对应 150~700
    "arm_len":   ("支臂长", "mm", 75, 350, 5),
    "prop_d":    ("桨径", "in", 3.0, 11.0, 0.1),
    "prop_pitch":("桨距", "in", 2.0, 7.0, 0.1),
    "kv":        ("电机 KV", "rpm/V", 700, 2600, 10),
    "voltage":   ("电池电压", "V", 7.4, 25.2, 0.1),
    "capacity":  ("电池容量", "mAh", 1000, 12000, 100),
    "n_motors":  ("电机数", "个", 4, 6, 2),  # 只有 4/6, 与三维布局一致
    "payload":   ("载荷", "g", 0, 2000, 10),
    "blades":    ("桨叶数", "片", 2, 4, 1),
}

DEFAULT_PARAMS = {
    "wheelbase": 220, "arm_len": 110, "prop_d": 5.0, "prop_pitch": 4.3,
    "kv": 2400, "voltage": 14.8, "capacity": 1300, "n_motors": 4,
    "payload": 0, "blades": 3,
}

# 预设方案: 三个真实赛道, 覆盖小/中/大尺度
PRESETS = {
    "racer": {
        "name": "竞速穿越机",
        "desc": "小轴距高 KV, 推重比大、机动灵活, 但续航短",
        "params": dict(DEFAULT_PARAMS),
    },
    "camera": {
        "name": "航拍巡航机",
        "desc": "中轴距低 KV 大电池, 续航长、飞行稳",
        "params": {
            "wheelbase": 350, "arm_len": 175, "prop_d": 8.0, "prop_pitch": 4.5,
            "kv": 1000, "voltage": 22.2, "capacity": 5000, "n_motors": 4,
            "payload": 400, "blades": 2,
        },
    },
    "cargo": {
        "name": "重载平台",
        "desc": "大轴距六电机, 大载荷, 盘载高、动作偏慢",
        "params": {
            "wheelbase": 700, "arm_len": 350, "prop_d": 10.0, "prop_pitch": 5.0,
            "kv": 800, "voltage": 22.2, "capacity": 10000, "n_motors": 6,
            "payload": 1200, "blades": 3,
        },
    },
}

# 物理常量
RHO = 1.225   # 空气密度 kg/m^3
G = 9.81      # 重力加速度 m/s^2
RPM_LOAD = 0.72   # 带载转速折扣
ETA_ELEC = 0.72   # 电机+电调综合效率
CALIB = 2.5       # 教学级功率校准系数(补偿小桨低雷诺数损失)
DISCHARGE = 0.8   # 可用放电深度
