"""What the tree converters share (SPEC §11): the report, number formatting and the link tree.

Every tree converter writes the same links: a node may join its tree parent's link across a rigid edge when
`merge_rigid` allows it, unless it has a body and a sensor site (a contact reading is per link, SPEC §11.5).
Every link's frame is parallel to the base node's. So a body is the same in VSim, MJCF and URDF, link by link.
"""
from __future__ import annotations

import functools

import math
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Callable, Optional

from ..files import Problem, ValidationError
from ..frames import I3, Tf
from ..resolve import Resolved, RHyperedge, RShape

STAGE_MASS, STAGE_INERTIA = 1e-5, 1e-10
"""Mass (kg) and isotropic inertia (kg m²) of a stage or bodiless link with none given (`<target>.stage_mass`,
`<target>.stage_inertia`)."""


def f(x) -> str:
    """A number as the shortest text that reads back to it, `-0.0` written `0.0`."""
    return repr(0.0 if x == 0 else float(x))


def v(xs) -> str:
    """Numbers, space-separated."""
    return " ".join(f(c) for c in xs)


class Out:
    """Report entries and refusals for one conversion."""

    def __init__(self, strict: bool):
        self.strict, self.report, self.refusals = strict, [], []

    def note(self, where: str, what: str, action: str) -> None:
        """`action`: `dropped`, `default` or `emulated` (SPEC §11.4)."""
        self.report.append({"element": where, "what": what, "action": action})
        if self.strict and action != "default":
            self.refusals.append(Problem(where, f"{what} ({action})"))

    def refuse(self, where: str, what: str) -> None:
        self.refusals.append(Problem(where, what))

    def check(self) -> None:
        """Raise `ValidationError` naming every refusal so far, if any."""
        if self.refusals:
            raise ValidationError(self.refusals)


def stage(features: dict, target: str, where: str, out: Out) -> tuple[float, float]:
    """`(mass, inertia)` of a stage or bodiless link: `<target>.stage_mass`/`_inertia` from `features`, else the
    reported default."""
    mass, inertia = features.get(f"{target}.stage_mass"), features.get(f"{target}.stage_inertia")
    if mass is None or inertia is None:
        out.note(where, f"stage mass {STAGE_MASS} kg, inertia {STAGE_INERTIA} kg m²", "default")
    return (STAGE_MASS if mass is None else mass), (STAGE_INERTIA if inertia is None else inertia)


def mesh_path(s: RShape) -> Path:
    """A mesh shape's file, absolute when the document has a base."""
    return _resolved(s.base, s.dims["path"]) if s.base is not None else Path(s.dims["path"])


@functools.lru_cache(maxsize=4096)
def _resolved(base: Path, path: str) -> Path:
    """`base / path`, resolved; cached, since every mesh shape of every body asks."""
    return (base / path).resolve()


@dataclass
class Tree:
    """A resolved graph as links (see the module docstring).

    - `base`: the base node, the root link.
    - `pose`: each node's frame in the base node's frame, every joint at 0.
    - `link_of`: node id → the link it is in.
    - `links`: link → its node ids, head first, in tree order (the base first).
    - `frames`: link → its frame in the base node's frame (parallel to it, unless laid out `rotated`).
    - `tree_link`: link (not the base) → `(edge id, parent link)`, the edge it hangs on.
    - `rotated`: links take their parent port's rotation (see `tree`).
    """
    base: str
    pose: dict[str, Tf]
    link_of: dict[str, str]
    links: dict[str, list[str]]
    frames: dict[str, Tf]
    tree_link: dict[str, tuple[str, str]]
    rotated: bool = False

    def members(self, link: str) -> list[tuple[str, Tf]]:
        """`(node id, node frame in the link frame)` for each node of `link`."""
        L = self.frames[link].inverse()
        return [(m, L * self.pose[m]) for m in self.links[link]]

    def joint_origin(self, link: str) -> tuple:
        """Where `link` hangs on its parent link, in the parent link's frame (its axes are the base's)."""
        plink = self.tree_link[link][1]
        return tuple(a - b for a, b in zip(self.frames[link].p, self.frames[plink].p))

    def weld(self, r: Resolved, link: str) -> str:
        """The topmost link that `link` is rigidly joined to (itself when it hangs on joints)."""
        while link in self.tree_link and not r.edges[self.tree_link[link][0]].joints:
            link = self.tree_link[link][1]
        return link

    def port_rotation(self, r: Resolved, link: str):
        """The parent port's rotation (base axes) of the edge `link` hangs on: joint axes are in its axes."""
        e = r.edges[self.tree_link[link][0]]
        return (self.pose[e.parent] * r.nodes[e.parent].ports[e.parent_port]).R


def tree(r: Resolved, target: str, out: Out, writes: tuple[str, ...] = ("coupling",), keep: bool = False,
         rotated: bool = False) -> Tree:
    """Lay `r` out as links, refusing what no tree converter builds: several components, a cycle, an anchored node
    besides the base, a jointed edge entered from its child. What none of them writes (compliance, joint
    start positions, drives that act on their own node) is reported dropped.

    - `writes`: the kinds of hyperedge this converter writes; the others are reported dropped.
    - `keep`: every node with a body is its own link, even across a rigid edge.
    - A node with resolved `merge_rigid=False` keeps its own link, with or without a body. Allowing merging
      never overrides `keep` or a bodied sensor node's separate link.
    - `rotated`: a link that hangs on an edge takes the parent port's whole frame, rotation included; else it is
      parallel to the base, at the parent port (jointed edge) or its node's origin (rigid edge).
    """
    lay = r.layout()
    if len(lay.bases) > 1:
        out.refuse("graph", f"{target} builds one connected body; this graph has {len(lay.bases)}")
    for e in lay.cycles:
        out.refuse(f"edges/{e}", f"edge {e} closes a cycle, which the {target} converter cannot build")
    for n in r.nodes.values():
        if n.anchor is not None and n.id != lay.base:
            out.refuse(f"nodes/{n.id}", f"only the base ({lay.base}) may be anchored in {target}")
    for h in r.hyperedges.values():
        if h.kind not in writes:
            out.note(f"hyperedges/{h.id}", f"{h.kind} is not written by the {target} converter", "dropped")
    for n in r.nodes.values():
        for d in n.drives.values():
            if d.control == "adhesion" or d.transmission != "joint":
                kind = "an adhesion" if d.control == "adhesion" else "a site-transmission"
                out.note(f"nodes/{n.id}/drives/{d.name}", f"{kind} drive", "dropped")
    for e in r.edges.values():
        if e.compliance is not None:
            out.note(f"edges/{e.id}/compliance", "compliance", "dropped")
    anchor = r.nodes[lay.base].anchor
    for j in [*(anchor.joints if anchor else ()), *(j for e in r.edges.values() for j in e.joints)]:
        if any(j.initial) if isinstance(j.initial, tuple) else j.initial:
            out.note(f"joints/{j.name}", f"initial {j.initial}; the file starts at 0", "dropped")
    out.check()

    pose = lay.pose
    link_of: dict[str, str] = {lay.base: lay.base}
    frames: dict[str, Tf] = {lay.base: Tf()}
    links: dict[str, list[str]] = {lay.base: [lay.base]}
    tree_link: dict[str, tuple[str, str]] = {}
    for n in lay.order[1:]:
        eid, inverted = lay.tree[n]
        e = r.edges[eid]
        parent = lay.parent(n)
        node = r.nodes[n]
        if e.joints and inverted:
            out.refuse(f"edges/{eid}", f"edge {eid} has joints and is entered from its child; not yet supported")
            continue
        bodied = node.body is not None and bool(node.body.collision or node.body.mass)
        sensed = any(s.sensor is not None for s in node.sites.values())
        if not e.joints and node.merge_rigid and not (bodied and (sensed or keep)):
            link_of[n] = link_of[parent]
            links[link_of[n]].append(n)
            continue
        link_of[n], links[n] = n, [n]
        tree_link[n] = (eid, link_of[parent])
        port = pose[e.parent] * r.nodes[e.parent].ports[e.parent_port]
        if rotated:
            frames[n] = port
        elif e.joints:  # the link sits at the joints, at the parent port
            frames[n] = Tf([row[:] for row in I3], port.p)
        else:
            frames[n] = Tf([row[:] for row in I3], pose[n].p)
    out.check()
    return Tree(lay.base, pose, link_of, links, frames, tree_link, rotated)


def followers(r: Resolved, out: Out) -> dict[str, tuple[str, RHyperedge]]:
    """Each coupled joint that follows another: its name → `(leader's name, coupling)`. Reports each non-zero offset
    (the file starts at 0, where the coupling doesn't hold), with a pose where the joint's whole chain of couplings
    holds."""
    joints = {j.name: j for e in r.edges.values() for j in e.joints}
    led = {}
    for h in r.hyperedges.values():
        if h.kind == "coupling":
            a, b = (f"{e}/{k}" for e, k, _ in h.joints)
            led[b] = (a, h)

    def from_top(name: str) -> tuple[str, float, float]:
        """`(top, A, B)`: joint `name` is at `A·x + B` when `top`, the joint its chain starts from, is at `x`."""
        if name not in led:
            return name, 1.0, 0.0
        leader, h = led[name]
        top, A, B = from_top(leader)
        return top, h.ratio * A, h.ratio * B + h.offset

    chains: dict[str, dict[str, tuple[float, float]]] = {}
    for name in joints:
        top, A, B = from_top(name)
        chains.setdefault(top, {})[name] = (A, B)
    for b, (_, h) in led.items():
        if not h.offset:
            continue
        chain = chains[from_top(b)[0]]
        lo, hi = -math.inf, math.inf
        for name, (A, B) in chain.items():
            j = joints[name]
            if j.type in ("revolute", "prismatic") and j.limit is not None:
                ends = sorted((q - B) / A for q in j.limit)
                lo, hi = max(lo, ends[0]), min(hi, ends[1])
        unit = "m" if joints[b].type == "prismatic" else "rad"
        what = f"starts {abs(h.offset):.6g} {unit} off; "
        if lo > hi:
            what += "no pose within the joint limits matches"
        else:
            x = min(max(0.0, lo), hi)
            what += "to match, start " + ", ".join(f"{n} at {A * x + B + 0.0:.6g}" for n, (A, B) in chain.items())
        out.note(f"hyperedges/{h.id}", what, "default")
    return led


def mimic(led: dict[str, tuple[str, RHyperedge]], name: str) -> str:
    """Joint `name`'s `<mimic>` element, the same in URDF and VSim.

    - `led`: from `followers`, where `name` is a follower.
    """
    leader, h = led[name]
    return f'<mimic joint="{leader}" multiplier="{f(h.ratio)}" offset="{f(h.offset)}"/>'


def lost_collisions(r: Resolved, t: Tree, skips: Callable[[str, str], bool], out: Out) -> None:
    """Report the node pairs that should collide (SPEC §9.1) but can't: their links are one, or a pair that never
    collides. Parts that can't move relative to each other count only across an edge with `collide: true`.

    - `skips`: whether two links (in name order) never collide in the output.
    """
    asked = {frozenset((e.parent, e.child)) for e in r.edges.values() if e.collide}

    def lost(x: str, y: str, rigid: bool) -> bool:
        pair, a, b = frozenset((x, y)), r.nodes[x].body, r.nodes[y].body
        return (a is not None and b is not None and pair not in r.collision.excluded
                and (pair in asked or not rigid)
                and any(r.collision.groups_collide(s.group, u.group) for s in a.collision for u in b.collision))

    def note(a: str, b: str, pairs: list) -> None:
        if pairs:
            out.note(f"collision/{a}-{b}", "collisions between " + ", ".join(f"{x} and {y}" for x, y in pairs),
                     "dropped")

    if asked:
        for a, nodes in t.links.items():
            note(a, a, [p for p in combinations(nodes, 2) if lost(*p, True)])
    for a, b in combinations(sorted(t.links), 2):
        if skips(a, b):
            rigid = t.weld(r, a) == t.weld(r, b)
            note(a, b, [(x, y) for x in t.links[a] for y in t.links[b] if lost(x, y, rigid)])


def contact_defaults(friction: Optional[dict], restitution: Optional[float], contact: Optional[dict], where: str,
                     sim: str, out: Out) -> None:
    """Report which of a collision shape's contact numbers are unstated, so `sim`'s defaults. One of `static` and
    `dynamic` stands in for the other."""
    fr, ct = friction or {}, contact or {}
    missing = [] if "static" in fr or "dynamic" in fr else ["sliding friction"]
    missing += [f"{k} friction" for k in ("torsional", "rolling") if k not in fr]
    missing += ["restitution"] if restitution is None else []
    missing += [f"contact {k}" for k in ("stiffness", "damping") if k not in ct]
    if missing:
        out.note(where, f"{', '.join(missing)}: {sim}'s defaults", "default")


def sidecar(r: Resolved, target: str, version: str, out: Out) -> dict:
    """The sidecar (SPEC §11.4); nothing is `applied` by the MJCF and URDF converters."""
    user = {k: x.user for group in (r.nodes, r.edges, r.hyperedges) for k, x in group.items() if x.user}
    result = {"cdrf": version, "target": target, "space": {"name": r.space[0], "hash": r.space[1]},
              "applied": {}, "user_features": user, "report": out.report}
    tags = {kind: {name: sorted(x.tags) for name, x in getattr(r, kind).items() if x.tags}
            for kind in ("nodes", "edges", "hyperedges")}
    if any(tags.values()):
        result["tags"] = tags
    return result


def axis_in_base(R, axis) -> Optional[tuple]:
    """A joint axis (port axes) in the base's axes."""
    return None if axis is None else tuple(sum(R[i][c] * axis[c] for c in range(3)) for i in range(3))
