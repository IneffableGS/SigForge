from sigforge.layer7_evolution.bandit.arms import ARM_IDS, arm_index, N_ARMS


def test_arms_match_school_agents():
    assert ARM_IDS == (
        "school_livermore",
        "school_turtle",
        "school_mean_reversion",
        "school_macro",
    )
    assert N_ARMS == 4


def test_arm_index_roundtrip():
    for i, arm in enumerate(ARM_IDS):
        assert arm_index(arm) == i