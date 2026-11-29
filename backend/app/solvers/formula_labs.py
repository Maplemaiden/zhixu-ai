"""各讲薄实验：效用并合、AHP、马尔可夫、单比率 DEA、目标偏差。数字只由本模块计算。"""
from __future__ import annotations

from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, Field

RI_TABLE = {1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32, 8: 1.41, 9: 1.45}


class FormulaLabInput(BaseModel):
    kind: Literal["utility", "ahp", "markov", "dea_ratio", "goal_dev"]
    method: str | None = None
    labels: list[str] = Field(default_factory=list)
    u: list[float] = Field(default_factory=list)
    weights: list[float] = Field(default_factory=list)
    gamma: float = 1.0
    matrix: list[list[float]] = Field(default_factory=list)
    transition: list[list[float]] = Field(default_factory=list)
    start: list[float] = Field(default_factory=list)
    steps: int = 1
    dmu: list[str] = Field(default_factory=list)
    inputs: list[float] = Field(default_factory=list)
    outputs: list[float] = Field(default_factory=list)
    goals: list[str] = Field(default_factory=list)
    achieved: list[float] = Field(default_factory=list)
    targets: list[float] = Field(default_factory=list)
    w_minus: list[float] = Field(default_factory=list)
    w_plus: list[float] = Field(default_factory=list)
    decimals: int = 4


class FormulaLabResult(BaseModel):
    best: str = ""
    best_value: float = 0.0
    all_equal: bool = False
    scores: dict[str, float] = Field(default_factory=dict)
    ranking: list[str] = Field(default_factory=list)
    panel_markdown: str = ""
    speak_lines: list[str] = Field(default_factory=list)
    extras: dict[str, Any] = Field(default_factory=dict)


def _finite(xs: list[float], name: str) -> np.ndarray:
    arr = np.asarray(xs, dtype=float)
    if arr.size == 0 or not np.all(np.isfinite(arr)):
        raise ValueError(f"{name}含有空值或非法数值")
    return arr


def _round(x: float, d: int) -> float:
    return round(float(x), d)


def solve(data: FormulaLabInput) -> FormulaLabResult:
    if data.kind == "utility":
        return _utility(data)
    if data.kind == "ahp":
        return _ahp(data)
    if data.kind == "markov":
        return _markov(data)
    if data.kind == "dea_ratio":
        return _dea_ratio(data)
    if data.kind == "goal_dev":
        return _goal_dev(data)
    raise ValueError("未知实验类型")


def _utility(data: FormulaLabInput) -> FormulaLabResult:
    u = _finite(data.u, "效用")
    if np.any(u < 0) or np.any(u > 1):
        raise ValueError("效用须在 0 到 1 之间")
    n = u.size
    method = data.method or "distance"
    w = np.asarray(data.weights, dtype=float) if data.weights else np.ones(n) / n
    if w.size != n:
        raise ValueError("权重个数须与效用个数一致")
    if not np.all(np.isfinite(w)) or np.any(w < 0):
        raise ValueError("权重须为非负有限数")
    wsum = float(w.sum())
    if method in {"additive", "multiply"} and abs(wsum - 1) > 1e-6:
        raise ValueError(f"加法/乘法规则的权重和应为 1，当前为 {wsum:.4f}")

    if method == "distance":
        h = 1 - np.sqrt(np.mean((1 - u) ** 2))
        tex = r"$H=1-\sqrt{\frac{1}{n}\sum_i(1-u_i)^2}$"
    elif method == "substitution":
        h = 1 - float(np.prod(1 - u))
        tex = r"$H=1-\prod_i(1-u_i)$"
    elif method == "additive":
        h = float(w @ u)
        tex = r"$H=\sum_i \rho_i u_i$"
    elif method == "multiply":
        h = float(np.prod(np.power(u, w)))
        tex = r"$H=\prod_i u_i^{\rho_i}$"
    elif method == "mix":
        g = float(data.gamma)
        if n != 2:
            raise ValueError("混合规则决策现场目前只做二维")
        c1, c2 = float(w[0]), float(w[1])
        h = c1 * u[0] + c2 * u[1] + g * c1 * c2 * u[0] * u[1]
        tex = r"$H=c_1 u_1+c_2 u_2+\gamma c_1 c_2 u_1 u_2$"
    else:
        raise ValueError("未知并合规则")

    h = _round(h, data.decimals)
    labels = data.labels or [f"u{i+1}" for i in range(n)]
    scores = {labels[i]: _round(float(u[i]), data.decimals) for i in range(n)}
    panel = (
        f"### 并合公式\n\n{tex}\n\n"
        f"各效用：{', '.join(f'{k}={v}' for k, v in scores.items())}\n\n"
        f"**总体效用 / 满意度 $H={h}$**"
    )
    return FormulaLabResult(
        best="总体效用 H",
        best_value=h,
        scores=scores,
        ranking=labels,
        panel_markdown=panel,
        speak_lines=[f"当前规则下总体效用 H 等于 {h}。"],
        extras={"method": method},
    )


def _ahp(data: FormulaLabInput) -> FormulaLabResult:
    a = np.asarray(data.matrix, dtype=float)
    if a.ndim != 2 or a.shape[0] != a.shape[1] or a.shape[0] < 2:
        raise ValueError("判断矩阵须为正方形且阶数至少为 2")
    if not np.all(np.isfinite(a)) or np.any(a <= 0):
        raise ValueError("判断矩阵须全为正数")
    n = a.shape[0]
    labels = data.labels or [f"因素{i+1}" for i in range(n)]
    if len(labels) != n:
        raise ValueError("因素名称个数与矩阵阶数不一致")
    gm = np.prod(a, axis=1) ** (1 / n)
    w = gm / gm.sum()
    aw = a @ w
    lam = float(np.mean(aw / w))
    ci = (lam - n) / (n - 1) if n > 2 else 0.0
    ri = RI_TABLE.get(n, 1.49)
    cr = ci / ri if ri else 0.0
    scores = {labels[i]: _round(float(w[i]), data.decimals) for i in range(n)}
    order = sorted(scores, key=scores.get, reverse=True)
    all_equal = float(w.max() - w.min()) <= 1e-12
    best = "" if all_equal else order[0]
    panel = (
        "### 特征向量近似（方根法）\n\n"
        r"$w_i=\dfrac{(\prod_j a_{ij})^{1/n}}{\sum_k(\prod_j a_{kj})^{1/n}}$"
        "\n\n"
        rf"$\lambda_{{\max}}\approx{ _round(lam, data.decimals) }$，"
        rf"$CI=\dfrac{{\lambda_{{\max}}-n}}{{n-1}}={_round(ci, data.decimals)}$，"
        rf"$CR=CI/RI={_round(cr, data.decimals)}$（$n={n}$ 时 $RI={ri}$）。\n\n"
        + ("**通过一致性检验**（$CR\\le 0.1$）。" if cr <= 0.1 else "**未通过一致性检验**，应修改判断矩阵。")
        + "\n\n权重："
        + "，".join(f"{k}={v}" for k, v in scores.items())
    )
    speak = [
        f"最大特征根约 {_round(lam, 4)}，一致性比率 CR 为 {_round(cr, 4)}。",
        "通过一致性检验。" if cr <= 0.1 else "没有通过一致性检验，需要改判断矩阵。",
        f"权重最大的是「{best}」。" if best else "各因素权重无差异。",
    ]
    return FormulaLabResult(
        best=best,
        best_value=scores[best] if best else _round(float(w[0]), data.decimals),
        all_equal=all_equal,
        scores=scores,
        ranking=order,
        panel_markdown=panel,
        speak_lines=speak,
        extras={"lambda_max": _round(lam, data.decimals), "CI": _round(ci, data.decimals), "CR": _round(cr, data.decimals)},
    )


def _markov(data: FormulaLabInput) -> FormulaLabResult:
    p = np.asarray(data.transition, dtype=float)
    s = _finite(data.start, "初始分布")
    if p.ndim != 2 or p.shape[0] != p.shape[1]:
        raise ValueError("转移矩阵须为方阵")
    n = p.shape[0]
    if s.size != n:
        raise ValueError("初始分布维数须与状态数一致")
    if not np.all(np.isfinite(p)) or np.any(p < 0):
        raise ValueError("转移概率须为非负有限数")
    if np.any(np.abs(p.sum(axis=1) - 1) > 1e-6):
        raise ValueError("转移矩阵每一行的和须为 1")
    if abs(float(s.sum()) - 1) > 1e-6:
        raise ValueError("初始分布之和须为 1")
    k = int(data.steps)
    if k < 1 or k > 20:
        raise ValueError("步数须在 1 到 20 之间")
    sk = s.copy()
    for _ in range(k):
        sk = sk @ p
    labels = data.labels or [f"E{i+1}" for i in range(n)]
    scores = {labels[i]: _round(float(sk[i]), data.decimals) for i in range(n)}
    order = sorted(scores, key=scores.get, reverse=True)
    all_equal = float(sk.max() - sk.min()) <= 1e-12
    best = "" if all_equal else order[0]
    panel = (
        "### 状态分布\n\n"
        rf"$S^{{(k)}}=S^{{(0)}}P^{{k}}$，当前 $k={k}$。\n\n"
        + "，".join(f"{name}={val}" for name, val in scores.items())
    )
    return FormulaLabResult(
        best=best,
        best_value=scores[best] if best else _round(float(sk[0]), data.decimals),
        all_equal=all_equal,
        scores=scores,
        ranking=order,
        panel_markdown=panel,
        speak_lines=[f"经过 {k} 步后，概率最大的状态是「{best}」。" if best else f"经过 {k} 步后各状态概率无差异。"],
        extras={"steps": k},
    )


def _dea_ratio(data: FormulaLabInput) -> FormulaLabResult:
    x = _finite(data.inputs, "投入")
    y = _finite(data.outputs, "产出")
    if x.size != y.size or x.size < 2:
        raise ValueError("投入与产出个数须一致且至少两个决策单元")
    if np.any(x <= 0) or np.any(y < 0):
        raise ValueError("投入须为正，产出须为非负")
    labels = data.dmu or [f"单元{i+1}" for i in range(x.size)]
    if len(labels) != x.size:
        raise ValueError("单元名称个数不一致")
    raw = y / x
    e = raw / raw.max()
    scores = {labels[i]: _round(float(e[i]), data.decimals) for i in range(x.size)}
    order = sorted(scores, key=scores.get, reverse=True)
    bests = [name for name, v in scores.items() if abs(v - 1) <= 1e-9]
    all_equal = float(e.max() - e.min()) <= 1e-12
    best = "" if all_equal else bests[0]
    panel = (
        "### 单投入单产出相对效率\n\n"
        r"$e_i=\dfrac{y_i/x_i}{\max_j(y_j/x_j)}$"
        "\n\n"
        "这是教案引例里「产出/投入」比较的规范化形式；多投入不同量纲时不能这样加总，要改用 DEA 线性规划（本决策现场不做）。\n\n"
        + "，".join(f"{k}={v}" for k, v in scores.items())
    )
    return FormulaLabResult(
        best=best,
        best_value=1.0 if best else _round(float(e[0]), data.decimals),
        all_equal=all_equal,
        scores=scores,
        ranking=order,
        panel_markdown=panel,
        speak_lines=[
            f"相对效率为 1 的单元是「{best}」。" if best else "各单元相对效率无差异。",
        ],
    )


def _goal_dev(data: FormulaLabInput) -> FormulaLabResult:
    f = _finite(data.achieved, "完成水平")
    e = _finite(data.targets, "期望值")
    if f.size != e.size or f.size < 1:
        raise ValueError("完成水平与期望值个数须一致")
    wm = _finite(data.w_minus, "负偏差权重") if data.w_minus else np.ones(f.size)
    wp = _finite(data.w_plus, "正偏差权重") if data.w_plus else np.ones(f.size)
    if wm.size != f.size or wp.size != f.size:
        raise ValueError("偏差权重个数须与目标个数一致")
    if np.any(wm < 0) or np.any(wp < 0):
        raise ValueError("偏差权重须为非负")
    labels = data.goals or [f"目标{i+1}" for i in range(f.size)]
    d_minus = np.maximum(0, e - f)
    d_plus = np.maximum(0, f - e)
    z = float(wm @ d_minus + wp @ d_plus)
    scores = {labels[i]: _round(float(wm[i] * d_minus[i] + wp[i] * d_plus[i]), data.decimals) for i in range(f.size)}
    z_r = _round(z, data.decimals)
    rows = "\n".join(
        f"| {labels[i]} | {_round(float(f[i]), data.decimals)} | {_round(float(e[i]), data.decimals)} | "
        f"{_round(float(d_minus[i]), data.decimals)} | {_round(float(d_plus[i]), data.decimals)} |"
        for i in range(f.size)
    )
    panel = (
        "### 偏差与准则函数\n\n"
        r"$f_k(x)+d_k^--d_k^+=e_k$，且 $d_k^- d_k^+=0$"
        "\n\n"
        r"$Z=\sum_k(w_k^- d_k^- + w_k^+ d_k^+)$"
        "\n\n"
        "| 目标 | 完成 | 期望 | $d^-$ | $d^+$ |\n| --- | --- | --- | --- | --- |\n"
        + rows
        + f"\n\n**准则函数 $Z={z_r}$（越小越好）**"
    )
    return FormulaLabResult(
        best="准则函数 Z",
        best_value=z_r,
        scores=scores,
        ranking=labels,
        panel_markdown=panel,
        speak_lines=[f"当前加权偏差之和 Z 等于 {z_r}，越小越接近各项目标。"],
        extras={"d_minus": [_round(float(x), data.decimals) for x in d_minus], "d_plus": [_round(float(x), data.decimals) for x in d_plus]},
    )
