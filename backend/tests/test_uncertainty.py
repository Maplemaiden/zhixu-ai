from app.solvers.uncertainty import UncertaintyInput, solve

LINE_ALTS = ["a₁ 新建两条", "a₂ 新建一条", "a₃ 扩建原有"]
LINE_STATES = ["高需求", "中需求", "低需求"]
LINE_PAYOFFS = [[1000, 600, -200], [750, 450, 50], [300, 300, 80]]


def _line(**kwargs):
    return UncertaintyInput(
        alternatives=LINE_ALTS,
        states=LINE_STATES,
        payoffs=LINE_PAYOFFS,
        sense="max",
        **kwargs,
    )


def test_line_optimistic_picks_a1():
    r = solve(_line(criterion="optimistic"))
    assert r.best == "a₁ 新建两条"
    assert r.scores["a₁ 新建两条"] == 1000


def test_line_pessimistic_picks_a3():
    r = solve(_line(criterion="pessimistic"))
    assert r.best == "a₃ 扩建原有"
    assert r.scores["a₃ 扩建原有"] == 80


def test_line_hurwicz_alpha_03_picks_a2():
    r = solve(_line(criterion="hurwicz", alpha=0.3))
    assert r.scores["a₁ 新建两条"] == 160
    assert r.scores["a₂ 新建一条"] == 260
    assert r.scores["a₃ 扩建原有"] == 146
    assert r.best == "a₂ 新建一条"


def test_line_regret_picks_a2():
    r = solve(_line(criterion="regret"))
    assert r.scores["a₁ 新建两条"] == 280
    assert r.scores["a₂ 新建一条"] == 250
    assert r.scores["a₃ 扩建原有"] == 700
    assert r.best == "a₂ 新建一条"


def test_line_laplace_picks_a1():
    r = solve(_line(criterion="laplace"))
    assert round(r.scores["a₁ 新建两条"], 1) == 466.7
    assert round(r.scores["a₂ 新建一条"], 1) == 416.7
    assert round(r.scores["a₃ 扩建原有"], 1) == 226.7
    assert r.best == "a₁ 新建两条"


def test_pessimistic_picks_bing():
    r = solve(
        UncertaintyInput(
            alternatives=["甲", "乙", "丙"],
            states=["好", "差"],
            payoffs=[[20, 10], [18, 12], [15, 14]],
            sense="max",
            criterion="pessimistic",
        )
    )
    assert r.best == "丙"
    assert r.scores["丙"] == 14


def test_optimistic_picks_jia():
    r = solve(
        UncertaintyInput(
            alternatives=["甲", "乙", "丙"],
            states=["好", "差"],
            payoffs=[[20, 10], [18, 12], [15, 14]],
            sense="max",
            criterion="optimistic",
        )
    )
    assert r.best == "甲"
