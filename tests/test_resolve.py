import copy
import math

import numpy as np
import pytest
import trimesh

import cdrf
from cdrf import inertia as M
from cdrf.frames import Tf, matmul, mat_vec, rpy_matrix, transpose
from cdrf_testutil import FIXTURES, make, walker, gripper  # noqa: F401 (fixtures)


def close(a, b, tol=1e-9):
    return np.allclose(np.asarray(a, float), np.asarray(b, float), atol=tol, rtol=1e-9)


ARM = {"name": "t/arm", "node_types": {
    "Arm": {"ports": {"in": {"rpy": [0.3, 0, 0]}, "out": {"xyz": [0.1, 0, 0], "rpy": [0, 0, 0.7]}},
            "body": {"collision": [{"sphere": {"radius": 0.01}, "density": 1000}]},
            "drives": {"main": {"control": "torque", "axis": [1, 0, 0], "limit": [-1, 1]}},
            "features": {"anchor": {"type": "anchor", "default": "slide", "values": {
                "slide": {"frame": {"rpy": [0, 0, 1.2]}, "joints": [{"type": "prismatic", "driver": "self",
                                                                       "limit": [-1, 1]}]}}}}}},
    "edge_types": {"by_child": {"parent_port": "out", "child_port": "in", "parent": "Arm", "child": "Arm", "mate": {"rpy": [0, 0.4, 0]},
                                "joints": [{"type": "revolute", "driver": "child"}]},
                   "by_parent": {"parent_port": "out", "child_port": "in", "parent": "Arm", "child": "Arm", "mate": {"rpy": [0, 0.4, 0]},
                                 "joints": [{"type": "revolute", "driver": "parent"}]}}}


@pytest.mark.parametrize("driver", ["child", "parent"])
def test_drive_axis_is_mapped_into_the_joint_frame(driver):
    g = {"nodes": {"a": {"type": "Arm"}, "b": {"type": "Arm", "features": {"anchor": "slide"}}},
         "edges": {"e": {"parent_port": "out", "child_port": "in", "type": f"by_{driver}", "parent": "a", "child": "b"}}}
    r = cdrf.resolve(make(ARM, g))
    e, a, b = r.edges["e"], r.nodes["a"], r.nodes["b"]
    axis = e.joints[0].axis  # in the parent port frame
    if driver == "child":  # back into the child node frame through M · P_child⁻¹
        back = mat_vec(transpose(matmul(e.mate.R, transpose(b.ports["in"].R))), axis)
    else:  # back into the parent node frame through P_parent
        back = mat_vec(a.ports["out"].R, axis)
    assert close(back, (1, 0, 0))
    assert e.joints[0].driver == (b.id if driver == "child" else a.id, "main")
    assert e.joints[0].limit == (-1.0, 1.0)


def test_anchor_axis_is_in_the_world_frame():
    r = cdrf.resolve(make(ARM, {"nodes": {"a": {"type": "Arm"}}}))
    j = r.nodes["a"].anchor.joints[0]
    assert j.name == "a.anchor/0" and close(j.axis, mat_vec(rpy_matrix(0, 0, 1.2), (1, 0, 0)))


SOLIDS = {"box": ({"size": [0.1, 0.2, 0.3]}, lambda: trimesh.creation.box(extents=[0.1, 0.2, 0.3])),
          "sphere": ({"radius": 0.05}, lambda: trimesh.creation.icosphere(6, 0.05)),
          "cylinder": ({"radius": 0.03, "length": 0.2}, lambda: trimesh.creation.cylinder(0.03, 0.2, sections=512)),
          "capsule": ({"radius": 0.03, "length": 0.2}, "monte carlo"),  # trimesh's capsule mesh isn't watertight
          "ellipsoid": ({"radii": [0.05, 0.02, 0.03]}, None)}


@pytest.mark.parametrize("kind", list(SOLIDS))
def test_primitive_mass_properties(kind):
    dims, mesh = SOLIDS[kind]
    mp = M.primitive(kind, dims, 1000)
    if mesh == "monte carlo":
        r, h = dims["radius"], dims["length"]
        p = np.random.default_rng(0).uniform([-r, -r, -h / 2 - r], [r, r, h / 2 + r], (2_000_000, 3))
        q = p[(p[:, 0] ** 2 + p[:, 1] ** 2 + (p[:, 2] - np.clip(p[:, 2], -h / 2, h / 2)) ** 2) <= r * r]
        mass = 1000 * (2 * r) ** 2 * (h + 2 * r) * len(q) / len(p)
        assert math.isclose(mp.mass, mass, rel_tol=3e-3)
        assert math.isclose(mp.inertia[0][0], mass * np.mean(q[:, 1] ** 2 + q[:, 2] ** 2), rel_tol=3e-3)
        assert math.isclose(mp.inertia[2][2], mass * np.mean(q[:, 0] ** 2 + q[:, 1] ** 2), rel_tol=3e-3)
        return
    if mesh is None:  # an ellipsoid is a scaled sphere
        m = trimesh.creation.icosphere(6, 1.0)
        m.apply_scale(dims["radii"])
    else:
        m = mesh()
    m.density = 1000
    assert math.isclose(mp.mass, m.mass, rel_tol=2e-3)
    assert close(mp.inertia, m.moment_inertia, tol=2e-3 * np.abs(m.moment_inertia).max())


def test_combined_shapes_use_the_parallel_axis_rule():
    space = {"name": "t/two", "node_types": {"Two": {"body": {"collision": [
        {"frame": {"xyz": [0.1, 0, 0]}, "sphere": {"radius": 0.01}, "density": 1000},
        {"frame": {"xyz": [-0.1, 0, 0], "rpy": [0, 1.5707963267948966, 0]},
         "cylinder": {"radius": 0.01, "length": 0.05}, "density": 2000}]}}}}
    mass = cdrf.resolve(make(space, {"nodes": {"n": {"type": "Two"}}})).nodes["n"].body.mass
    s = trimesh.creation.icosphere(6, 0.01)
    s.apply_translation([0.1, 0, 0])
    c = trimesh.creation.cylinder(0.01, 0.05, sections=512, transform=trimesh.transformations.compose_matrix(
        angles=[0, math.pi / 2, 0], translate=[-0.1, 0, 0]))
    s.density, c.density = 1000, 2000
    want = M.combine([M.MassProps(x.mass, tuple(x.center_mass), x.moment_inertia.tolist()) for x in (s, c)])
    assert math.isclose(mass.mass, want.mass, rel_tol=2e-3) and close(mass.com, want.com, 1e-4)
    assert close(mass.inertia, want.inertia, 2e-3 * np.abs(want.inertia).max())


def test_mesh_mass_follows_the_body_scale():
    data = cdrf.model.encode(cdrf.read(FIXTURES / "palm" / "robot.cdrf"))
    data["graphs"]["robot"]["nodes"]["x"] = {"type": "Block"}
    doc = cdrf.read(data)
    doc = cdrf.CDRF(doc.cdrf, doc.meta, doc.space, doc.graphs, FIXTURES / "palm")
    block = cdrf.resolve(doc).nodes["x"].body
    # the 0.04 x 0.02 x 0.01 box at x = 0.02, stretched x2 along x
    # (the STL stores float32, hence the tolerances)
    assert math.isclose(block.mass.mass, 500 * 0.08 * 0.02 * 0.01, rel_tol=1e-6)
    assert close(block.mass.com, (0.04, 0, 0), 1e-7)
    assert close(block.mass.inertia, M.primitive("box", {"size": [0.08, 0.02, 0.01]}, 500).inertia, 1e-12)
    assert block.collision[0].dims["scale"] == (2.0, 1.0, 1.0)


@pytest.mark.parametrize("rule, mass, inertia", [("none", 1, 1), ("fixed-mass", 1, 4), ("uniform-density", 8, 32)])
def test_inertia_scaling_rules(rule, mass, inertia):
    mp = M.MassProps(2.0, (0.1, 0, 0), M.tensor(1e-3, 2e-3, 3e-3))
    out = M.scale_inertial(rule, mp, (2.0, 2.0, 2.0))
    assert math.isclose(out.mass, 2.0 * mass) and close(out.inertia, np.asarray(mp.inertia) * inertia)
    assert close(out.com, (0.1 if rule == "none" else 0.2, 0, 0))


def test_shape_fields_override_their_material(walker):
    r = cdrf.resolve(cdrf.read(walker))
    flat, ball = r.nodes["f0"].body.collision[0], r.nodes["f1"].body.collision[0]
    assert flat.material == ball.material == "plastic"
    assert flat.friction == {"static": 1.5, "dynamic": 1.2} and ball.friction == {"static": 1.0, "dynamic": 1.0}
    assert flat.restitution == ball.restitution == 0.0 and flat.density == 1000.0
    assert r.materials["plastic"]["density"] == 1000.0


def test_collision_groups(gripper):
    c = cdrf.resolve(cdrf.read(gripper)).collision
    assert c.groups_collide("finger", "finger") and not c.groups_collide("palm", "finger")
    assert c.groups_collide("default", "palm")
    assert frozenset(("palm", "p0")) in c.excluded and frozenset(("p0", "p1")) not in c.excluded


def test_user_and_simulator_features(walker):
    walker["space"]["node_types"]["Knee"]["features"].update(
        part_no={"type": "string", "value": "K-12"}, **{"vsim.rest_offset": {"type": "real", "value": 0.001}})
    walker["graphs"]["walker"]["space"]["hash"] = cdrf.space_hash(cdrf.read({"cdrf": "3.0", "space": walker["space"]}).space)
    n = cdrf.resolve(cdrf.read(walker)).nodes["l0"]
    assert n.user == {"part_no": "K-12"} and n.features["vsim.rest_offset"] == 0.001
    assert "length" in n.features and "length" not in n.user


def reorder(walker, first: str, torso_anchor: str):
    w = copy.deepcopy(walker)
    nodes = w["graphs"]["walker"]["nodes"]
    w["graphs"]["walker"]["nodes"] = {first: nodes[first], **{k: v for k, v in nodes.items() if k != first}}
    nodes["torso"]["features"]["anchor"] = torso_anchor
    return cdrf.resolve(cdrf.read(w))


def test_base_is_the_first_anchored_node(walker):
    assert reorder(walker, "f0", "planar").layout().base == "torso"
    assert reorder(walker, "f0", "free").layout().base == "f0"


def test_poses_are_consistent_across_inverted_edges(walker):
    r = reorder(walker, "f0", "free")
    lay = r.layout()
    assert any(inv for _, inv in lay.tree.values())
    for e in r.edges.values():
        assert (lay.pose[e.parent] * e.zero).close(lay.pose[e.child])


def test_cycles_and_components():
    r = cdrf.resolve(cdrf.read(FIXTURES / "fourbar.cdrf"))
    lay = r.layout()
    assert lay.cycles == ["e3"] and not lay.is_tree
    data = cdrf.model.encode(cdrf.read(FIXTURES / "chain.cdrf"))
    data["graphs"]["chain"]["nodes"]["lonely"] = {"type": "Foot"}
    lay = cdrf.resolve(cdrf.read(data)).layout()
    assert lay.bases == ["t", "lonely"] and lay.order[-1] == "lonely"


def test_initial_from_the_graph_overrides_the_type(walker):
    r = cdrf.resolve(cdrf.read(walker))
    assert r.edges["e0"].joints[0].initial == 0.5 and r.edges["e3"].joints[0].initial == -0.5


def test_format_only_elements_resolve():
    r = cdrf.resolve(cdrf.read(FIXTURES / "linkage" / "linkage.cdrf"))
    t, s = r.hyperedges["t"], r.hyperedges["s"]
    assert t.joints == [("e0", 0, 1.0), ("e1", 0, -0.5)] and t.drive.effort == 3.0
    assert s.crank == ("a0", "pin") and s.slider == ("a2", "pin") and s.drive.pneumatic["area"] == 1e-4
    blob = r.nodes["blob"].body.deformable
    assert blob.kind == "volume" and blob.elastic["poisson_ratio"] == 0.45 and r.nodes["blob"].body.mass is None


def test_imports_qualify_names_and_read_their_own_parameters():
    r = cdrf.resolve(cdrf.read(FIXTURES / "import" / "hand.cdrf"))
    assert r.nodes["p"].type == "palm.Palm" and r.parameters["palm.tip"] == "flat"
    assert math.isclose(r.nodes["p"].ports["f0"].p[0], 0.04 * 1.2)  # the palm's own `s`, shared in the graph
    assert math.isclose(r.edges["e1"].mate.p[0], 0.012)
    assert frozenset(("p", "i")) in r.collision.excluded


def test_the_graph_root_is_the_base():
    from cdrf_testutil import arm_graph, arm_space
    s = arm_space(root=True)
    s["node_types"]["Arm"]["root"] = True
    g = arm_graph("Tip")
    assert cdrf.resolve(make(s, g)).layout().base == "t"
    r = cdrf.resolve(make(s, {**g, "root": "a"}))
    assert r.root == "a" and r.layout().base == "a" and r.layout().tree["t"] == ("a", True)


@pytest.mark.parametrize("root, match", [("x", "no node 'x'"), ("e", "not of a root type")])
def test_a_bad_root_is_refused(root, match):
    from cdrf_testutil import arm_graph, arm_space
    with pytest.raises(cdrf.ValidationError, match=match):
        cdrf.resolve(make(arm_space(root=True), {**arm_graph("Tip"), "root": root}))


def test_root_false_keeps_the_hash():
    from cdrf_testutil import arm_space
    plain = cdrf.read({"cdrf": "3.0", "space": arm_space()}).space
    flagged = cdrf.read({"cdrf": "3.0", "space": arm_space(root=False)}).space
    assert cdrf.space_hash(plain) == cdrf.space_hash(flagged)
