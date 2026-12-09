from app.demo import build_demo


def test_demo_compares_both_methods_on_the_real_lot() -> None:
    demo = build_demo()
    real = demo["scenarios"][0]  # type: ignore[index]
    districts = len(demo["districts"])  # type: ignore[arg-type]

    assert real["supply"] == demo["lot"]["real_units"]  # type: ignore[index]
    # Same number of units either way; the engine spreads them across every district.
    assert real["engine"]["summary"]["units"] == real["fcfs"]["summary"]["units"]
    assert real["engine"]["summary"]["districts_served"] == districts
    assert real["fcfs"]["summary"]["districts_served"] < districts


def test_demo_never_gives_a_district_more_than_it_asked_for() -> None:
    demo = build_demo()
    asked = {d["id"]: d["demand"] for d in demo["districts"]}  # type: ignore[index,union-attr]
    for scenario in demo["scenarios"]:  # type: ignore[attr-defined]
        for method in ("fcfs", "engine"):
            for district, units in scenario[method]["by_district"].items():
                assert units <= asked[district]
