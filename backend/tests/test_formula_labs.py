from app.solvers.formula_labs import FormulaLabInput, solve


def test_utility_distance():
    r = solve(FormulaLabInput(kind="utility", method="distance", u=[1, 1]))
    assert r.best_value == 1.0


def test_utility_additive():
    r = solve(FormulaLabInput(kind="utility", method="additive", u=[0.8, 0.4], weights=[0.5, 0.5]))
    assert r.best_value == 0.6


def test_ahp_consistent_two():
    r = solve(FormulaLabInput(kind="ahp", matrix=[[1, 2], [0.5, 1]], labels=["甲", "乙"]))
    assert r.best == "甲"
    assert r.extras["CR"] == 0.0


def test_markov_stay():
    r = solve(
        FormulaLabInput(
            kind="markov",
            transition=[[1, 0], [0, 1]],
            start=[1, 0],
            steps=3,
            labels=["A", "B"],
        )
    )
    assert r.scores["A"] == 1.0
    assert r.best == "A"


def test_dea_ratio_best_is_one():
    r = solve(
        FormulaLabInput(
            kind="dea_ratio",
            dmu=["A", "B"],
            inputs=[100, 95],
            outputs=[200, 205],
        )
    )
    assert r.best == "B"
    assert r.scores["B"] == 1.0


def test_goal_dev_exact():
    r = solve(
        FormulaLabInput(
            kind="goal_dev",
            goals=["利润"],
            achieved=[125],
            targets=[125],
            w_minus=[5],
            w_plus=[0],
        )
    )
    assert r.best_value == 0.0
