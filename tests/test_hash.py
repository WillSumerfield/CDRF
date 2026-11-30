import copy

import cdrf
from cdrf_testutil import walker  # noqa: F401 (fixtures)


def h(space: dict) -> str:
    return cdrf.space_hash(cdrf.read({"cdrf": "1.0", "space": space}).space)


def test_descriptions_and_key_order_do_not_count(walker):
    s = walker["space"]
    t = copy.deepcopy(s)
    t["node_types"]["Knee"]["description"] = "a knee"
    t["node_types"]["Knee"]["features"]["length"]["description"] = "its length"
    t["constraints"][0].pop("description")
    t = dict(reversed(list(t.items())))
    assert h(s) == h(t)


def test_defaults_written_out_do_not_count(walker):
    s = walker["space"]
    t = copy.deepcopy(s)
    et = t["edge_types"]["torso_knee"]
    et.update(child_port="in", collide=False, mate={"xyz": [0, 0, 0]})
    et["joints"][0]["driver"] = "child.main"
    d = t["node_types"]["Knee"]["drives"]["main"]
    d.update(time_constant=0, transmission="joint")
    d["dynamics"].update(stiffness=0, friction=0, spring_ref=0)
    t["node_types"]["Knee"]["body"]["collision"][0]["group"] = "default"
    t["node_types"]["Knee"]["sites"]["tip"]["sensor"]["noise"] = 0
    t["node_types"]["Foot/Flat"]["ports"]["in"] = {"xyz": [0, 0, 0], "quat": [0, 0, 0, 1]}
    assert h(s) == h(t)


def test_meaningful_changes_count(walker):
    s = walker["space"]
    for mutate in (lambda t: t["node_types"]["Knee"]["features"]["length"].update(max=0.09),
                   lambda t: t["edge_types"]["torso_knee"]["joints"][0].update(driver="parent"),
                   lambda t: t["node_types"]["Torso"]["ports"]["slot0"].update(rpy=[0, 0, 0])):
        t = copy.deepcopy(s)
        mutate(t)
        assert h(s) != h(t)


def test_rpy_is_not_converted_to_quat(walker):
    s = walker["space"]
    t = copy.deepcopy(s)
    t["node_types"]["Foot/Flat"]["ports"]["in"] = {"rpy": [0, 0, 0]}
    assert h(s) != h(t)  # identity either way, but the spec hashes the form given


def test_meta_is_outside_the_hash(walker):
    d1, d2 = cdrf.read(walker), cdrf.read({**walker, "meta": {"license": "MIT"}})
    assert cdrf.space_hash(d1.space) == cdrf.space_hash(d2.space)
