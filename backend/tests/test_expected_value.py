from app.solvers.expected_value import ExpectedValueInput, solve


def test_example_3_1_chemical_plant():
    r = solve(
        ExpectedValueInput(
            alternatives=["大型扩建", "中型扩建", "小型扩建"],
            states=["销路好", "销路差"],
            probs=[0.7, 0.3],
            payoffs=[[200, -60], [150, 20], [100, 60]],
            sense="max",
        )
    )
    assert r.expectations["大型扩建"] == 122
    assert r.expectations["中型扩建"] == 111
    assert r.expectations["小型扩建"] == 88
    assert r.best == "大型扩建"


def test_example_3_6_net_payoff_table():
    r = solve(
        ExpectedValueInput(
            alternatives=["全部改造", "部分改造"],
            states=["销路好", "销路不好"],
            probs=[0.7, 0.3],
            payoffs=[[720, -580], [300, -50]],
            sense="max",
        )
    )
    assert r.expectations["全部改造"] == 330
    assert r.expectations["部分改造"] == 195
    assert r.best == "全部改造"


def test_new_product_stocking():
    data = ExpectedValueInput(
        alternatives=["甲", "乙"],
        states=["旺季", "平季"],
        probs=[0.4, 0.6],
        payoffs=[[12, 4], [8, 6]],
        sense="max",
    )
    r = solve(data)
    assert r.expectations["甲"] == 7.2
    assert r.expectations["乙"] == 6.8
    assert r.best == "甲"


def test_prob_sum_error():
    data = ExpectedValueInput(
        alternatives=["A"],
        states=["s1", "s2"],
        probs=[0.3, 0.3],
        payoffs=[[1, 2]],
    )
    try:
        solve(data)
        assert False, "should raise"
    except ValueError as e:
        assert "概率之和" in str(e)
