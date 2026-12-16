"""Hinge zero offsets change physical poses while retaining reported joint coordinates."""
import copy
import xml.etree.ElementTree as ET

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

import cdrf
from cdrf.convert import mjcf, urdf, vsim
from cdrf_testutil import arm_graph, arm_space, make, messages


def tf(xyz=(0, 0, 0), rpy=(0, 0, 0)):
    out = np.eye(4)
    out[:3, :3] = Rotation.from_euler("xyz", rpy).as_matrix()
    out[:3, 3] = xyz
    return out


def hinge(axis, angle):
    out = np.eye(4)
    out[:3, :3] = Rotation.from_rotvec(np.asarray(axis) * angle).as_matrix()
    return out


@pytest.mark.parametrize("kind", ["revolute", "continuous"])
@pytest.mark.parametrize("driver", ["child", "parent", "child.other", "none"])
def test_feature_offset_inheritance_and_joint_override(kind, driver):
    space = arm_space()
    edge = space["edge_types"]["torso_arm"]
    node = space["node_types"]["Torso" if driver == "parent" else "Arm"]
    node.setdefault("features", {})["zero_offset"] = {"type": "real", "default": 0.3}
    name = "other" if driver.endswith(".other") else "main"
    node.setdefault("drives", {})[name] = {
        "control": "torque", "axis": [0, 0, 1], "limit": [-1, 1], "zero_offset": "${zero_offset}"}
    joint = {"type": kind, "driver": driver, "initial": 0.2, "dynamics": {"spring_ref": 0.1}}
    if driver == "none":
        joint.update(axis=[0, 0, 1], zero_offset="${child.zero_offset}")
        if kind == "revolute":
            joint["limit"] = [-1, 1]
    edge["joints"] = [joint]
    resolved = cdrf.resolve(make(space, arm_graph("Tip")))
    actual = resolved.edges["a"].joints[0]
    assert actual.zero_offset == 0.3
    assert actual.initial == 0.2 and actual.dynamics["spring_ref"] == 0.1
    assert actual.limit == ((-1, 1) if kind == "revolute" else None)
    assert resolved.layout().pose["a"].rpy[2] == pytest.approx(0.3)
    joint["zero_offset"] = 0
    restored = cdrf.resolve(make(space, arm_graph("Tip")))
    assert restored.edges["a"].joints[0].zero_offset == 0
    assert restored.layout().pose["a"].rpy[2] == pytest.approx(0)


@pytest.mark.parametrize("kind", ["prismatic", "spherical", "universal"])
def test_offset_rejected_on_unsupported_joint_types(kind):
    space = arm_space()
    joint = {"type": kind, "driver": "child", "zero_offset": 0.3}
    if kind == "universal":
        joint["axes"] = [[1, 0, 0], [0, 1, 0]]
    space["edge_types"]["torso_arm"]["joints"] = [joint]
    with pytest.raises(cdrf.ValidationError):
        make(space)
    joint.pop("zero_offset")
    if kind == "spherical":
        joint["limit"] = 1
    space["node_types"]["Arm"]["drives"]["main"]["zero_offset"] = 0.3
    assert "only valid on revolute and continuous" in messages(cdrf.validate(make(space)))


def articulated(offsets=(0.3, -0.2)):
    space = arm_space(features={"anchor": {"type": "anchor", "value": "fixed", "values": {
        "fixed": {"joints": []}}}})
    pp = {"xyz": [0.1, -0.2, 0.3], "rpy": [0.2, -0.3, 0.4]}
    pc = {"xyz": [0.03, 0.02, -0.01], "rpy": [-0.1, 0.3, -0.2]}
    mate = {"xyz": [0.07, -0.03, 0.05], "rpy": [0.3, 0.2, -0.4]}
    shape = {"xyz": [0.08, 0.02, 0.01], "rpy": [0.1, -0.2, 0.3]}
    axes = [[0, 0.6, 0.8], [1, 0, 0]]
    space["node_types"]["Torso"]["ports"]["s0"] = pp
    space["node_types"]["Arm"]["ports"]["in"] = pc
    space["node_types"]["Arm"]["body"]["collision"] = [
        {"frame": shape, "box": {"size": [0.02, 0.03, 0.04]}, "density": 1000}]
    edge = space["edge_types"]["torso_arm"]
    edge["mate"] = mate
    edge["joints"] = [{"type": "revolute", "driver": "none", "axis": axis, "limit": [-1, 1],
                       "zero_offset": offset} for axis, offset in zip(axes, offsets)]
    return make(space, arm_graph("Tip")), (pp, pc, mate, shape, axes)


def expected_pose(declarations, offsets, positions):
    pp, pc, mate, shape, axes = declarations
    pose = tf(**pp)
    for axis, offset, q in zip(axes, offsets, positions):
        pose = pose @ hinge(axis, q + offset)
    return pose @ tf(**mate) @ np.linalg.inv(tf(**pc)) @ tf(**shape)


def xml_pose(body, positions, vsim_format=False):
    root = ET.fromstring(body.xml)

    def origin(element):
        if element is None:
            return np.eye(4)
        out = tf(xyz=list(map(float, element.get("xyz", "0 0 0").split())),
                 rpy=list(map(float, element.get("rpy", "0 0 0").split())))
        if vsim_format:
            out[:3, :3] = Rotation.from_quat(list(map(float, element.get("rot").split()))).as_matrix()
        return out

    joints = root.findall("joint")
    child_names = {j.find("child").get("link") for j in joints}
    at = {link.get("name"): np.eye(4) for link in root.findall("link") if link.get("name") not in child_names}
    while any(j.find("child").get("link") not in at for j in joints):
        progressed = False
        for j in joints:
            parent, child = j.find("parent").get("link"), j.find("child").get("link")
            if parent not in at or child in at:
                continue
            motion = np.eye(4)
            if j.get("name") in positions:
                motion = hinge(list(map(float, j.find("axis").get("xyz").split())), positions[j.get("name")])
            at[child] = at[parent] @ origin(j.find("origin")) @ motion
            progressed = True
        assert progressed
    return at["a"] @ origin(root.find("link[@name='a']/collision/origin"))


@pytest.mark.parametrize("positions", [(0, 0), (0.2, -0.4), (-0.6, 0.7)])
@pytest.mark.parametrize("fmt", ["mjcf", "urdf", "vsim", "vsim_joint"])
def test_serial_offsets_preserve_kinematics_across_converters(positions, fmt, tmp_path):
    offsets = (0.3, -0.2)
    doc, declarations = articulated(offsets)
    expected = expected_pose(declarations, offsets, positions)
    q = {f"a/{i}": value for i, value in enumerate(positions)}
    if fmt.startswith("vsim"):
        body = vsim.convert(doc, frames="joint" if fmt == "vsim_joint" else "base")
        assert np.allclose(xml_pose(body, q, vsim_format=True), expected, atol=1e-12)
    else:
        import mujoco
        converter = mjcf if fmt == "mjcf" else urdf
        body = converter.convert(doc)
        if fmt == "urdf":
            assert np.allclose(xml_pose(body, q), expected, atol=1e-12)
        path = converter.save(body, tmp_path / ("robot.xml" if fmt == "mjcf" else "robot.urdf"))
        model = mujoco.MjModel.from_xml_path(str(path))
        data = mujoco.MjData(model)
        for name, value in q.items():
            joint = model.joint(name)
            assert model.qpos0[joint.qposadr[0]] == 0
            assert joint.range == pytest.approx([-1, 1])
            data.qpos[joint.qposadr[0]] = value
        mujoco.mj_forward(model, data)
        geom = model.geom("a.collision0").id
        assert data.geom_xpos[geom] == pytest.approx(expected[:3, 3])
        assert data.geom_xmat[geom].reshape(3, 3) == pytest.approx(expected[:3, :3])


def test_batch_offsets_match_individual_resolution():
    doc, _ = articulated()
    data = cdrf.model.encode(doc)
    feature = {"type": "real", "values": [-0.4, 0, 0.3], "default": 0}
    data["space"]["node_types"]["Arm"]["features"] = {"offset": feature}
    data["space"]["edge_types"]["torso_arm"]["joints"][0]["zero_offset"] = "${child.offset}"
    graph = data.pop("graphs")["g"]
    graphs = {}
    for index, value in enumerate(feature["values"]):
        g = copy.deepcopy(graph)
        g["nodes"]["a"]["features"] = {"offset": value}
        graphs[str(index)] = g
    data["graphs"] = graphs
    space = cdrf.read({"cdrf": cdrf.VERSION, "space": data["space"]}).space
    for g in graphs.values():
        g["space"]["hash"] = cdrf.space_hash(space)
    doc = cdrf.read(data)
    batch = cdrf.resolve_many(doc)
    for index, name in enumerate(graphs):
        individual = cdrf.resolve(doc, name)
        assert batch[index].edges["a"].zero.close(individual.edges["a"].zero)
        assert np.allclose(batch[index].edges["a"].joints[1].axis, individual.edges["a"].joints[1].axis)


def test_offset_hashes_round_trip_and_explicit_zero_overrides_drive():
    doc, _ = articulated()
    assert cdrf.read(cdrf.write(doc)).hash == doc.hash
    source = arm_space()
    original = make(source)
    source["node_types"]["Arm"]["drives"]["main"]["zero_offset"] = 0
    assert make(source).hash == original.hash
    joint = source["edge_types"]["torso_arm"]["joints"][0]
    source["node_types"]["Arm"]["drives"]["main"]["zero_offset"] = 0.3
    inherited = make(source)
    joint["zero_offset"] = 0
    assert make(source).hash != inherited.hash


@pytest.mark.parametrize("fmt", ["mjcf", "urdf", "vsim", "vsim_joint"])
def test_anchor_offsets_preserve_existing_pivots_in_series(fmt, tmp_path):
    frame = {"xyz": [0.2, -0.1, 0.3], "rpy": [0.3, 0.1, -0.2]}
    shape = {"xyz": [0.03, 0.01, -0.02], "rpy": [0.2, -0.4, 0.1]}
    axes, offsets, positions = [[0, 0, 1], [1, 0, 0]], [0.3, -0.2], [0.2, 0.4]
    joints = [{"type": "revolute", "driver": "none", "axis": axis, "limit": [-1, 1], "zero_offset": offset}
              for axis, offset in zip(axes, offsets)]
    space = {"name": "anchored", "node_types": {"Base": {
        "features": {"anchor": {"type": "anchor", "value": "hinged", "values": {
            "hinged": {"frame": frame, "joints": joints}}}},
        "body": {"collision": [{"box": {"size": [0.02, 0.03, 0.04]}, "density": 1000, "frame": shape}]}}}}
    doc = make(space, {"nodes": {"a": {"type": "Base"}}})
    expected = hinge(axes[0], positions[0] + offsets[0]) @ tf(xyz=frame["xyz"])
    expected = expected @ hinge(axes[1], positions[1] + offsets[1]) @ tf(rpy=frame["rpy"]) @ tf(**shape)
    q = {f"a.anchor/{i}": value for i, value in enumerate(positions)}
    if fmt.startswith("vsim"):
        body = vsim.convert(doc, frames="joint" if fmt == "vsim_joint" else "base")
        assert np.allclose(xml_pose(body, q, vsim_format=True), expected, atol=1e-12)
    else:
        import mujoco
        converter = mjcf if fmt == "mjcf" else urdf
        body = converter.convert(doc)
        if fmt == "urdf":
            assert np.allclose(xml_pose(body, q), expected, atol=1e-12)
        path = converter.save(body, tmp_path / ("anchor.xml" if fmt == "mjcf" else "anchor.urdf"))
        model = mujoco.MjModel.from_xml_path(str(path))
        data = mujoco.MjData(model)
        for name, value in q.items():
            data.qpos[model.joint(name).qposadr[0]] = value
        mujoco.mj_forward(model, data)
        geom = model.geom("a.collision0").id
        assert data.geom_xpos[geom] == pytest.approx(expected[:3, 3])
        assert data.geom_xmat[geom].reshape(3, 3) == pytest.approx(expected[:3, :3])


def test_offset_does_not_shift_position_targets_or_spring_rest():
    import mujoco
    space = arm_space(features={"anchor": {"type": "anchor", "value": "fixed", "values": {
        "fixed": {"joints": []}}}})
    drive = space["node_types"]["Arm"]["drives"]["main"]
    drive.update(control="position", gear=1, gains={"kp": 5, "kd": 1}, zero_offset=0.3,
                 dynamics={"stiffness": 2, "spring_ref": 0.1})
    model = mujoco.MjModel.from_xml_string(mjcf.convert(make(space, arm_graph("Tip"))).xml)
    data = mujoco.MjData(model)
    qpos, dof = model.joint("a/0").qposadr[0], model.joint("a/0").dofadr[0]
    data.qpos[qpos] = 0.2
    data.ctrl[model.actuator("a/0").id] = 0.2
    mujoco.mj_forward(model, data)
    assert model.qpos_spring[qpos] == pytest.approx(0.1)
    assert data.qfrc_actuator[dof] == pytest.approx(0)
    assert data.qfrc_spring[dof] == pytest.approx(-0.2)


@pytest.mark.parametrize("fmt", [mjcf, urdf, vsim])
def test_omitted_and_zero_offsets_have_identical_output(fmt):
    space = arm_space()
    original = fmt.convert(make(space, arm_graph("Tip"))).xml
    space["node_types"]["Arm"]["drives"]["main"]["zero_offset"] = 0
    space["edge_types"]["torso_arm"]["joints"][0]["zero_offset"] = 0
    assert fmt.convert(make(space, arm_graph("Tip"))).xml == original
