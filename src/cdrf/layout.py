"""Tree layout for converters that need one (SPEC §11.2): base, breadth-first spanning tree, cycle edges."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from .frames import Tf


@dataclass
class Layout:
    """A resolved graph laid out as trees.

    - `bases`: one base per connected component, the first the graph's base (its torso, else the first anchored
      node, else the first node).
    - `order`: node ids in visit order, component by component, each base first.
    - `tree`: `{node id: (edge id, inverted)}` for every non-base node, the edge it was reached by; `inverted`
      when it was entered from its child (the child is the tree parent).
    - `cycles`: edge ids the trees leave over, each closing a cycle.
    - `pose`: each node's frame in its component base's frame, every joint at 0.
    """
    bases: list[str]
    order: list[str]
    tree: dict[str, tuple[str, bool]]
    cycles: list[str]
    pose: dict[str, Tf]

    @property
    def base(self) -> str:
        return self.bases[0]

    @property
    def is_tree(self) -> bool:
        """One component and no cycles."""
        return len(self.bases) == 1 and not self.cycles

    def parent(self, node: str) -> str:
        """The tree parent of a non-base node."""
        from_edge, inverted = self.tree[node]
        return self._edges[from_edge].child if inverted else self._edges[from_edge].parent


def layout(r) -> Layout:
    """Lay `r` (a `Resolved`) out per SPEC §11.2."""
    adj: dict[str, list[tuple[str, str, bool]]] = {n: [] for n in r.nodes}
    for eid, e in r.edges.items():
        adj[e.parent].append((eid, e.child, False))
        adj[e.child].append((eid, e.parent, True))
    seen, order, tree, used, bases, pose = set(), [], {}, set(), [], {}
    pending = list(r.nodes)
    anchored = [n for n, rn in r.nodes.items() if rn.anchor is not None]
    if r.torso is not None:
        anchored = [r.torso, *(n for n in anchored if n != r.torso)]
    while len(seen) < len(r.nodes):
        rest = [n for n in pending if n not in seen]
        base = next((n for n in anchored if n not in seen), rest[0])
        bases.append(base)
        seen.add(base)
        pose[base] = Tf()
        queue = deque([base])
        while queue:
            n = queue.popleft()
            order.append(n)
            for eid, other, inverted in adj[n]:
                if other in seen:
                    continue
                seen.add(other)
                tree[other] = (eid, inverted)
                used.add(eid)
                z = r.edges[eid].zero
                pose[other] = pose[n] * (z.inverse() if inverted else z)
                queue.append(other)
    out = Layout(bases, order, tree, [e for e in r.edges if e not in used], pose)
    out._edges = r.edges
    return out
