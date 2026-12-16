load("cdrf", "sum", "result", "violation")

def total_cost(graph):
    return sum([node.feature("cost") for node in graph.nodes()])

def branch_cost(graph, node):
    return sum([part.feature("cost") for part in graph.subtree(node)])

def check_budgets(graph, total_limit, branch_limit):
    failures = []
    total = total_cost(graph)
    if total > total_limit:
        failures.append(violation("Total cost budget exceeded", values={"actual": total, "maximum": total_limit}))
    for finger in graph.nodes("#finger"):
        actual = branch_cost(graph, finger)
        if actual > branch_limit:
            failures.append(violation("Finger cost budget exceeded", elements=[finger],
                                      values={"actual": actual, "maximum": branch_limit}))
    return result(violations=failures)
