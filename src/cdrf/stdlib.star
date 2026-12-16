# CDRF standard library; Python numerical callbacks are explicit runtime capabilities.
def checked(value):
    kind = type(value)
    if kind == "float" and (value != value or value > 1.7976931348623157e308 or value < -1.7976931348623157e308):
        fail("result is not a finite number")
    if kind == "list" or kind == "tuple":
        return [checked(v) for v in value]
    if kind == "dict":
        return {checked(k): checked(v) for k, v in value.items()}
    return value

def distinct(values):
    return list({v: True for v in values})

def average(values, **options):
    if not values:
        if "default" in options:
            return options["default"]
        fail("average requires a nonempty collection or default")
    return sum(values) / len(values)

def violation(message, elements=[], values={}):
    return {"message": message, "elements": [e.ref for e in elements], "values": values}

def result(violations=[]):
    return {"cdrf_result": True, "violations": violations}
