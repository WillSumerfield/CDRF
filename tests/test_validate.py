"""The rules of SPEC §10.1 the schema can't check, one mutation of a valid file per rule."""
import copy
import re
import shutil

import pytest

import cdrf
from cdrf.model import encode
from cdrf_testutil import FIXTURES, coupled, make, messages, walker, gripper  # noqa: F401 (fixtures)


def space_of(doc: dict) -> dict:
    return doc["space"]


def graph_of(doc: dict) -> dict:
    g = copy.deepcopy(next(iter(doc["graphs"].values())))
    g.pop("space")
    return g


def problems(doc: dict) -> str:
    return messages(cdrf.validate(make(space_of(doc), graph_of(doc))))


SPACE_RULES = {
    "pattern matches nothing": (lambda d: d["space"]["edge_types"]["knee_foot"].update(child="re:Hand/.*"),
                                "matches no node type"),
    "unknown group": (lambda d: d["space"]["edge_types"]["knee_foot"].update(child="@hands"), "unknown group"),
    "group cycle": (lambda d: d["space"]["parameters"].update(
        a={"type": "group", "value": ["@b"]}, b={"type": "group", "value": ["@a"]}), "group cycle"),
    "unknown material": (lambda d: d["space"]["node_types"]["Knee"]["body"]["collision"][0].update(material="steel"),
                         "unknown material"),
    "feature shadows parameter": (lambda d: d["space"]["node_types"]["Knee"]["features"].update(
        scale={"type": "real", "default": 1}), "shadows"),
    "pattern edge reads a feature one type lacks": (
        lambda d: d["space"]["edge_types"]["knee_foot"]["joints"][0].update(initial="${child.pattern == 'plain' ? 0 : 1}"),
        "unknown name 'child.pattern'"),
    "expression of the wrong type": (lambda d: d["space"]["node_types"]["Knee"]["ports"]["out"].update(
        xyz=["${length > 0}", 0, 0]), "needs a number"),
    "default outside its domain": (lambda d: d["space"]["node_types"]["Knee"]["features"]["length"].update(
        default=0.5), "outside"),
    "anchor feature of the wrong name": (lambda d: d["space"]["node_types"]["Knee"]["features"].update(
        mount={"type": "anchor", "default": "x", "values": {"x": None}}), "type anchor"),
    "unknown collision group": (lambda d: d["space"]["node_types"]["Knee"]["body"]["collision"][0].update(
        group="legs"), "unknown collision group"),
    "no mass": (lambda d: d["space"]["materials"]["plastic"].pop("density"), "no mass"),
    "port pattern matches no port": (lambda d: d["space"]["edge_types"]["torso_knee"].update(parent_port="re:arm.*"),
                                     "no parent type has a port"),
    "restitution above 1": (lambda d: d["space"]["materials"]["plastic"].update(restitution="${1 + 1}"),
                            "must lie in [0, 1]"),
    "constraint not a bool": (lambda d: d["space"]["constraints"][0].update(expr="length * 2"), "needs to be a bool"),
}


@pytest.mark.parametrize("rule", list(SPACE_RULES))
def test_space_rule(walker, rule):
    mutate, want = SPACE_RULES[rule]
    mutate(walker)
    assert want in messages(cdrf.validate(make(walker["space"])))


GRAPH_RULES = {
    "unknown node type": (lambda g: g["nodes"]["f0"].update(type="Foot/Claw"), "no node type"),
    "missing node": (lambda g: g["edges"]["e1"].update(child="l9"), "no node 'l9'"),
    "missing port": (lambda g: g["edges"]["e0"].update(parent_port="slot7"), "has no port 'slot7'"),
    "port used twice": (lambda g: g["edges"]["e3"].update(parent_port="slot0"), "already carries"),
    "type doesn't take the child": (lambda g: g["edges"]["e1"].update(type="torso_knee"), "doesn't take parent"),
    "fixed feature set": (lambda g: g["nodes"]["torso"].update(features={"anchor": "planar", "x": 1}), "no feature 'x'"),
    "shared feature set per node": (lambda g: g["nodes"]["l0"]["features"].update(radius=0.007), "is shared"),
    "value out of domain": (lambda g: g["nodes"]["l0"]["features"].update(length=0.2), "outside"),
    "bad enum": (lambda g: g["nodes"]["f1"]["features"].update(pattern="striped"), "not one of"),
    "bad anchor option": (lambda g: g["nodes"]["torso"]["features"].update(anchor="rails"), "anchor option"),
    "constraint broken": (lambda g: g["shared"]["Knee"].update(radius=0.01) or g["nodes"]["l1"]["features"].update(
        length=0.015), "is false"),
    "unknown parameter": (lambda g: g["parameters"].update(size=2), "no parameter"),
    "group as a value": (lambda g: g["parameters"].update(feet=1), "is a group"),
    "initial of the wrong length": (lambda g: g["edges"]["e3"].update(initial=[0.1, 0.2]), "2 entries"),
}


@pytest.mark.parametrize("rule", list(GRAPH_RULES))
def test_graph_rule(walker, rule):
    mutate, want = GRAPH_RULES[rule]
    g = graph_of(walker)
    mutate(g)
    assert want in messages(cdrf.validate(make(walker["space"], g)))


def test_every_failure_is_reported(walker):
    g = graph_of(walker)
    g["nodes"]["l0"]["features"]["length"] = 0.2
    g["nodes"]["f1"]["features"]["pattern"] = "striped"
    g["edges"]["e3"]["parent_port"] = "slot0"
    assert len(cdrf.validate(make(walker["space"], g))) == 3


def test_where_filter(walker):
    walker["space"]["edge_types"]["knee_foot"]["where"] = "child.pattern == 'plain'"
    walker["space"]["edge_types"]["knee_foot"]["child"] = "Foot/Ball"
    g = graph_of(walker)
    g["nodes"]["f0"]["type"] = "Foot/Ball"
    msg = messages(cdrf.validate(make(walker["space"], g)))
    assert "`where`" in msg and "/graphs/g/edges/e4" in msg and "/graphs/g/edges/e2" not in msg


def test_a_tree_names_only_node_types(walker):
    walker["space"]["parameters"]["limb"] = {"type": "tree", "value": ["Knee", ["Knee", None, ["Hand"]], None]}
    assert "tree 'limb': no node type 'Hand'" in messages(cdrf.validate(make(walker["space"])))


def test_a_graph_sets_no_tree(walker):
    walker["space"]["parameters"]["limb"] = {"type": "tree", "value": ["Knee"]}
    g = graph_of(walker)
    g.setdefault("parameters", {})["limb"] = 1
    assert "'limb' is a tree, not a value" in messages(cdrf.validate(make(walker["space"], g)))


def test_a_tree_round_trips(walker):
    tree = ["Knee", ["Knee", None, ["Knee"]], None]
    walker["space"]["parameters"]["limb"] = {"type": "tree", "value": tree}
    doc = make(walker["space"], graph_of(walker))
    assert cdrf.validate(doc) == []
    assert encode(doc.space)["parameters"]["limb"]["value"] == tree


HYPER_RULES = {
    "wrong roles": (lambda g: g["hyperedges"]["c0"]["members"].pop("b"), "roles"),
    "member of the wrong type": (lambda g: g["hyperedges"]["c0"]["members"].update(a="e2"), "doesn't take edge type"),
    "node role given an edge": (lambda g: g["hyperedges"]["t0"]["members"].update(mid="e0"), "no node 'e0'"),
}


@pytest.mark.parametrize("rule", list(HYPER_RULES))
def test_hyperedge_rule(gripper, rule):
    mutate, want = HYPER_RULES[rule]
    g = graph_of(gripper)
    mutate(g)
    assert want in messages(cdrf.validate(make(gripper["space"], g)))


def test_hyperedge_joint_index_and_site_must_exist(gripper):
    gripper["space"]["hyperedge_types"]["curl"]["joints"][1]["index"] = 3
    gripper["space"]["hyperedge_types"]["flexor"]["route"][2]["site"] = "tip.nail"
    msg = messages(cdrf.validate(make(gripper["space"])))
    assert "no index 3" in msg and "no site 'nail'" in msg


COUPLING_RULES = {
    "two leaders": ([(0, 2, 1, 0), (1, 2, 0.5, 0)], ["couplings 'h0' and 'h1' both lead joint e2/0"]),
    "the same coupling twice": ([(0, 1, 1, 0), (0, 1, 1, 0)], ["couplings 'h0' and 'h1' both lead joint e1/0"]),
    "three leaders": ([(0, 3, 1, 0), (1, 3, 1, 0), (2, 3, 1, 0)],
                      ["couplings 'h0' and 'h1' both lead joint e3/0",
                       "couplings 'h0' and 'h2' both lead joint e3/0"]),
    "a joint coupled to itself": ([(1, 1, 1, 0)], ["coupling 'h0' couples joint e1/0 to itself"]),
    "a loop of two that agree": ([(0, 1, 2, 0), (1, 0, 0.5, 0)], ["couplings 'h0', 'h1' form a loop"]),
    "a loop of three, and a joint it leads": ([(2, 3, 1, 0), (0, 1, 1, 0), (1, 2, 1, 0), (2, 0, 1, 0)],
                                              ["couplings 'h1', 'h2', 'h3' form a loop"]),
    "two loops": ([(0, 1, 1, 0), (1, 0, 1, 0), (2, 3, 1, 0), (3, 2, 1, 0)],
                  ["couplings 'h0', 'h1' form a loop", "couplings 'h2', 'h3' form a loop"]),
    "a loop through a second leader": ([(0, 1, 1, 0), (2, 1, 1, 0), (1, 2, 1, 0)],
                                       ["couplings 'h0' and 'h1' both lead joint e1/0",
                                        "couplings 'h1', 'h2' form a loop"]),
    "ratio 0": ([(0, 1, 0, 0)], ["hyperedge 'h0': must not be 0"]),
}


@pytest.mark.parametrize("serial", [False, True], ids=["edges", "series"])
@pytest.mark.parametrize("rule", list(COUPLING_RULES))
def test_coupling_rule(rule, serial):
    couplings, want = COUPLING_RULES[rule]
    found = cdrf.validate(coupled(couplings, joints=[{}] * 4, serial=serial))
    if serial:  # the same joints, all on one edge
        want = [re.sub(r"e(\d)/0", r"e0/\1", w) for w in want]
    assert len(found) == len(want)
    for w in want:
        assert w in messages(found)


def test_couplings_may_chain_and_branch():
    couplings = [(2, 3, -1, 0.1), (0, 1, 0.5, 0), (1, 2, 2, 0), (0, 4, 1, 0)]
    assert cdrf.validate(coupled(couplings, joints=[{}] * 5)) == []


def test_a_ratio_that_is_0_at_its_defaults_is_refused_only_in_a_graph(gripper):
    curl = gripper["space"]["hyperedge_types"]["curl"]
    curl["features"] = {"k": {"type": "real", "min": 0, "max": 1, "default": 0}}
    curl["ratio"] = "${k}"
    assert cdrf.validate(make(gripper["space"])) == []
    g = graph_of(gripper)
    g["hyperedges"]["c1"]["features"] = {"k": 0.5}
    [problem] = cdrf.validate(make(gripper["space"], g))
    assert "/hyperedge_types/curl/ratio" in problem and "'c0'" in problem


def test_missing_drive(gripper):
    gripper["space"]["node_types"]["Palm"]["features"]["anchor"]["values"]["rails"]["joints"][0]["driver"] = "self.lift"
    assert "no drive 'lift'" in messages(cdrf.validate(make(gripper["space"])))


def test_graph_hash_must_match(walker):
    walker["graphs"]["walker"]["space"]["hash"] = "sha256:" + "1" * 64
    assert "hashes to" in messages(cdrf.validate(cdrf.read(walker)))


def test_asset_hash_is_checked(tmp_path):
    shutil.copytree(FIXTURES / "palm", tmp_path / "palm")
    (tmp_path / "palm" / "meshes" / "palm.stl").write_bytes(b"solid x\nendsolid x\n")
    assert "different sha256" in messages(cdrf.validate(cdrf.read(tmp_path / "palm" / "palm.cdrf")))


def test_import_must_hash_to_its_pin(tmp_path):
    shutil.copytree(FIXTURES, tmp_path / "f")
    hand = (tmp_path / "f" / "import" / "hand.cdrf")
    palm = tmp_path / "f" / "palm" / "palm.cdrf"
    palm.write_text(palm.read_text().replace('"default": "round"', '"default": "flat"'))
    assert "hashes to" in messages(cdrf.validate(cdrf.read(hand)))


def test_import_and_graph_space_found_by_search(tmp_path):
    hand = cdrf.read(FIXTURES / "import" / "hand.cdrf")
    data = cdrf.model.encode(hand)
    del data["space"]["imports"]["palm"]["path"]
    moved = cdrf.read(data)
    assert "not found" in messages(cdrf.validate(moved))
    assert cdrf.validate(moved, search=[FIXTURES / "palm"]) == []
    robot = cdrf.model.encode(cdrf.read(FIXTURES / "palm" / "robot.cdrf"))
    del robot["graphs"]["robot"]["space"]["path"]
    assert cdrf.validate(cdrf.read(robot), search=[FIXTURES]) == []
