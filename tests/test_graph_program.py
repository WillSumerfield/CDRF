"""Generic budgets, placement, topology, assets and diagnostics compose in Starlark."""
import copy
import hashlib
from dataclasses import replace

import pytest

import cdrf
from cdrf.program import GraphProgram, constraint_problems
from cdrf.starlark_runtime import StarlarkError
from cdrf_testutil import make


def sample(constraints=(), *, base=None, modules=None, measurements=None):
    space = {"name": "queries", "node_types": {
        "Part": {"root": True, "tags": ["part"], "ports": {"a": {}, "b": {}, "c": {}},
                 "features": {"cost": {"type": "real", "default": 2}, "category": {"type": "enum", "values": ["a", "b"], "default": "a"}}},
        "Motor": {"tags": ["motor", "part"], "ports": {"a": {}, "b": {}},
                  "features": {"cost": {"type": "real", "default": 5}},
                  "drives": {"main": {"control": "torque", "effort": 4}}}},
        "edge_types": {"join": {"parent": "re:.*", "child": "re:.*", "parent_port": "re:.*", "child_port": "re:.*"}},
        "constraints": [{"expr": expr} if isinstance(expr, str) else expr for expr in constraints]}
    if modules:
        space["modules"] = modules
    if measurements:
        space["measurements"] = measurements
    graph = {"root": "r", "nodes": {"r": {"type": "Part"}, "a": {"type": "Part"}, "b": {"type": "Motor"}},
             "edges": {"ra": {"type": "join", "parent": "a", "child": "r", "parent_port": "a", "child_port": "a"},
                       "ab": {"type": "join", "parent": "a", "child": "b", "parent_port": "b", "child_port": "a"}}}
    return make(space, graph, base)


def program(doc):
    return GraphProgram(cdrf.load(doc.space, doc.base), doc.graphs["g"])


@pytest.mark.parametrize("expr", [
    'len(graph.nodes("#motor")) == 1',
    'len(graph.nodes(["#motor", "#part"])) == 3',
    'sum([n.feature("cost") for n in graph.nodes()]) == 9',
    'sum([n.feature("cost") for n in graph.subtree("a")]) == 7',
    'len(graph.nodes("#motor")) / len(graph.nodes()) < 0.5',
    'len(distinct([n.type for n in graph.nodes()])) == 2',
    'all([n.feature("cost") <= 5 for n in graph.nodes()])',
    'len(graph.children("a")) == 1',
    'graph.depth() == 2 and graph.depth("a") == 1',
    '[n.id for n in graph.path_nodes("r", "b")] == ["r", "a", "b"]',
    '[e.id for e in graph.path_edges("b", "r")] == ["ab", "ra"]',
    'graph.distance("b", "r") == 2',
    '[n.id for n in graph.leaves()] == ["b"]',
    '[n.id for n in graph.ancestors("b")] == ["a", "r"]',
    '[n.id for n in graph.descendants("r", "#motor")] == ["b"]',
    'graph.parent("r") == None and graph.parent("b").id == "a"',
    'graph.is_connected() and graph.is_tree() and graph.is_acyclic() and graph.cycle_count() == 0',
    'len(graph.components()) == 1 and graph.degree("a") == 2',
    '[n.id for n in graph.neighbors("a")] == ["r", "b"]',
    'len(graph.drives("#motor")) == 1 and len(graph.joints()) == 0',
    'graph.drives()[0].owner.id == "b" and graph.drives()[0].field("effort") == 4',
    'graph.edges()[0].parent.id == "a" and graph.edges()[0].child.id == "r"',
    'graph.nodes()[0].feature("absent", default=0) == 0',
    'not graph.nodes()[0].has_feature("absent")',
    'average([], default=0) == 0 and sum([]) == 0 and all([]) and not any([])',
    'all([n.feature("cost") == 2 for n in graph.nodes("Part")])',
    'len(graph.nodes("#motor")) == 0 or graph.depth() >= 1',
    'len(graph.subtree("r", "#motor")) <= 1 and len(graph.leaves("#motor")) == 1',
])
def test_rule_families_validate_and_resolve(expr):
    doc = sample([expr])
    assert cdrf.validate(doc) == []
    assert cdrf.resolve(doc).nodes["b"].drives["main"].effort == 4


def test_graph_count_can_drive_geometry_without_resolving_all_bodies():
    doc = sample()
    space = cdrf.model.encode(doc.space)
    space["node_types"]["Part"]["ports"]["c"] = {"xyz": ['${len(graph.nodes("#motor"))}', 0, 0]}
    graph = cdrf.model.encode(doc.graphs["g"])
    graph.pop("space")
    doc = make(space, graph)
    assert cdrf.resolve(doc).nodes["r"].ports["c"].p[0] == 1


def test_boolean_and_structured_failures_remain_distinct_from_runtime_errors():
    doc = sample([
        {"expr": "False", "description": "Too expensive"},
        'result(violations=[violation("Motor cap", elements=graph.nodes("#motor"), values={"actual": 1, "maximum": 0})])',
        '1', '1 / 0',
    ])
    problems = constraint_problems(program(doc), "/graphs/g")
    assert len(problems) == 4
    assert problems[0].message == "Too expensive"
    assert problems[1].details["elements"] == [{"kind": "node", "id": "b"}]
    assert problems[1].details["values"] == {"actual": 1, "maximum": 0}
    assert problems[2].details["kind"] == "type"
    assert "division by zero" in problems[3].message


@pytest.mark.parametrize("expr", ['graph.nodes("Missing")', 'graph.nodes()[0].feature("absent")', 'average([])', 'min([])'])
def test_invalid_queries_fail_explicitly(expr):
    p = program(sample())
    with pytest.raises((StarlarkError, ValueError)):
        p.context(p.registry.root).evaluate(expr, {})


def test_empty_instance_collection_for_valid_type_is_valid():
    doc = sample()
    graph = replace(doc.graphs["g"], nodes={"r": doc.graphs["g"].nodes["r"]}, edges={})
    p = GraphProgram(cdrf.load(doc.space, doc.base), graph)
    assert p.context(p.registry.root).evaluate('len(graph.nodes("Motor")) == 0 and sum([n.feature("cost") for n in graph.nodes("Motor")]) == 0', {})


def test_cycle_and_disconnected_topology_remain_queryable_but_not_rooted():
    doc = sample()
    graph = doc.graphs["g"]
    for changed in [replace(graph, edges={}), replace(graph, edges={**graph.edges, "duplicate": graph.edges["ra"]})]:
        p = GraphProgram(cdrf.load(doc.space, None), changed)
        assert p.context(p.registry.root).evaluate('not graph.is_tree()', {}) is True
        with pytest.raises(StarlarkError, match="rooted traversal"):
            p.context(p.registry.root).evaluate('graph.depth()', {})


def test_modules_and_named_measurements_share_graph_rules(tmp_path):
    data = b'load("cdrf", "sum")\ndef cost(graph):\n    return sum([n.feature("cost") for n in graph.nodes()])\ndef scaled(graph, factor):\n    return cost(graph) * factor\n'
    (tmp_path / "rules.star").write_bytes(data)
    modules = {"rules": {"path": "rules.star", "hash": "sha256:" + hashlib.sha256(data).hexdigest()}}
    doc = sample(['measurements.cost(graph) == 9', 'rules.scaled(graph, 2) == 18'], base=tmp_path, modules=modules,
                 measurements={"cost": "rules.cost", "scaled": "rules.scaled"})
    assert cdrf.validate(doc) == []
    assert cdrf.measurements(doc, "scaled", args=(2,)) == {"g": {"scaled": 18}}
    assert cdrf.measurements(doc, "cost") == {"g": {"cost": 9}}


def test_lazy_declared_field_cycle_reports_chain():
    doc = sample()
    data = cdrf.model.encode(doc.space)
    data["node_types"]["Motor"]["drives"]["main"]["effort"] = '${graph.drives()[0].field("effort")}'
    graph = cdrf.model.encode(doc.graphs["g"])
    graph.pop("space")
    doc = make(data, graph)
    assert any("dependency cycle" in p for p in cdrf.validate(doc))


def test_v3_is_rejected():
    with pytest.raises(cdrf.ValidationError):
        cdrf.read({"cdrf": "3.0", "space": {"name": "old"}})


def test_graph_queries_keep_batch_rows_isolated():
    doc = sample()
    data = cdrf.model.encode(doc.space)
    data["node_types"]["Part"]["ports"]["c"] = {"xyz": ['${len(graph.nodes("#motor"))}', 0, 0]}
    first = cdrf.model.encode(doc.graphs["g"])
    first.pop("space")
    doc = make(data, first)
    second = replace(doc.graphs["g"], nodes={"r": doc.graphs["g"].nodes["r"]}, edges={})
    doc = replace(doc, graphs={"one": doc.graphs["g"], "zero": second})
    batch = cdrf.resolve_many(doc)
    assert [r.nodes["r"].ports["c"].p[0] for r in batch] == [1, 0]
    for name, resolved in zip(doc.graphs, batch):
        assert resolved.nodes["r"].ports["c"] == cdrf.resolve(doc, name).nodes["r"].ports["c"]


def test_joint_and_drive_counts_include_selected_anchors_and_passive_hinges():
    from cdrf_testutil import arm_graph, arm_space
    space = arm_space()
    space["node_types"]["Torso"]["features"] = {"anchor": {"type": "anchor", "value": "hinge", "values": {
        "hinge": {"joints": [{"type": "continuous", "axis": [0, 0, 1], "driver": "none"}]}}}}
    doc = make(space, arm_graph("Tip"))
    p = program(doc)
    value = p.context(p.registry.root).evaluate('[len(graph.nodes()), len(graph.drives()), len(graph.joints()), [j.driver.id if j.driver != None else None for j in graph.joints()]]', {})
    assert value == [3, 1, 2, [None, "a.main"]]


def test_welded_anchor_is_the_root_fallback_even_if_not_first():
    from cdrf_testutil import arm_graph, arm_space
    space = arm_space()
    space["node_types"]["Arm"]["features"] = {"anchor": {"type": "anchor", "value": "weld", "values": {"weld": {"joints": []}}}}
    p = program(make(space, arm_graph("Tip")))
    assert p.context(p.registry.root).evaluate('graph.root().id', {}) == "a"


def test_module_assets_save_derive_and_hash_by_content(tmp_path):
    data = b'def cost(graph):\n    return len(graph.nodes())\n'
    source = tmp_path / "source"
    source.mkdir()
    (source / "rules.star").write_bytes(data)
    module = {"rules": {"path": "rules.star", "hash": "sha256:" + hashlib.sha256(data).hexdigest()}}
    doc = sample(['rules.cost(graph) == 3'], base=source, modules=module, measurements={"cost": "rules.cost"})
    output = tmp_path / "copy"
    output.mkdir()
    cdrf.save(doc, output / "robot.cdrf")
    assert (output / "rules.star").read_bytes() == data
    assert cdrf.validate(cdrf.read(output / "robot.cdrf")) == []
    relocated = replace(doc.space, modules={"rules": replace(doc.space.modules["rules"], path="elsewhere.star")})
    assert cdrf.space_hash(relocated) == doc.hash
    derived = cdrf.derive(doc, "derived", config={"note": "unchanged module"})
    assert derived.space.modules == doc.space.modules
    derived = replace(derived, base=output)
    cdrf.save(derived, output / "derived.cdrf")
    assert (output / "rules.star").read_bytes() == data


def test_imported_formula_selectors_keep_declaring_space_ownership(tmp_path):
    data = b'def count(graph):\n    return len(graph.nodes("#motor"))\n'
    (tmp_path / "rules.star").write_bytes(data)
    module = {"rules": {"path": "rules.star", "hash": "sha256:" + hashlib.sha256(data).hexdigest()}}
    vendor = sample(['rules.count(graph) == 1'], base=tmp_path, modules=module, measurements={"motors": "rules.count"})
    vendor = replace(vendor, graphs=None)
    cdrf.save(vendor, tmp_path / "vendor.cdrf")
    local = make({"name": "importer", "imports": {"vendor": {"name": vendor.space.name, "hash": vendor.hash, "path": "vendor.cdrf"}},
                  "node_types": {"Motor": {"tags": ["motor"]}},
                  "constraints": [{"expr": 'len(graph.nodes("#motor")) == 1 and len(graph.nodes("#vendor.motor")) == 1'}]},
                 {"nodes": {"local": {"type": "Motor"}, "remote": {"type": "vendor.Motor"}}}, tmp_path)
    assert cdrf.validate(local) == []
    assert cdrf.measurements(local, "vendor.motors") == {"g": {"vendor.motors": 1}}


def test_cancellation_and_limits_are_application_owned():
    doc = sample(['graph.is_tree()'])
    with cdrf.evaluation_limits(cancelled=lambda: True):
        with pytest.raises(cdrf.ValidationError, match="cancelled"):
            cdrf.resolve(doc)
    assert cdrf.validate(doc) == []


def test_missing_graph_context_is_typed_through_module_callbacks():
    doc = sample()
    p = GraphProgram(cdrf.load(doc.space, None), None)
    with pytest.raises(StarlarkError) as error:
        p.context(p.registry.root).evaluate('len(graph.nodes())', {})
    assert error.value.kind == "context"


def test_graph_dependent_shape_defers_derived_mass_rules_at_space_defaults():
    doc = sample()
    data = cdrf.model.encode(doc.space)
    data["node_types"]["Part"]["body"] = {"collision": [{"sphere": {
        "radius": '${0.01 * len(graph.nodes())}'}, "density": 1000}]}
    assert cdrf.validate(make(data)) == []
    # A literal invalid density is independently knowable and still fails the Space check.
    data["node_types"]["Part"]["body"]["collision"][0]["density"] = '${-1}'
    assert any("must be >= 0" in p for p in cdrf.validate(make(data)))


def test_geometry_queries_can_skip_budgets_but_keep_domains():
    doc = sample(['False'])
    with pytest.raises(cdrf.ValidationError, match="is false"):
        cdrf.resolve(doc)
    assert cdrf.resolve(doc, check_constraints=False).nodes
    graph = doc.graphs["g"]
    bad = replace(graph, nodes={**graph.nodes, "a": replace(graph.nodes["a"], features={"cost": "invalid"})})
    with pytest.raises(cdrf.ValidationError, match="not a real"):
        cdrf.resolve(replace(doc, graphs={"g": bad}), check_constraints=False)


def test_graph_dependent_material_density_defers_derived_mass_validation():
    doc = sample()
    data = cdrf.model.encode(doc.space)
    data["materials"] = {"variable": {"density": '${1000 * len(graph.nodes())}'}}
    data["node_types"]["Part"]["body"] = {"collision": [{"sphere": {"radius": 0.01}, "material": "variable"}]}
    assert cdrf.validate(make(data)) == []
    data["node_types"]["Part"]["body"]["collision"][0]["density"] = '${-1}'
    assert any("must be >= 0" in p for p in cdrf.validate(make(data)))
