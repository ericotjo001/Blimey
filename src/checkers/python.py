"""Python syntax checker: compile() errors plus SyntaxWarnings."""
import warnings

EXTENSIONS = [".py", ".pyw"]


def check(text, path):
    problems = []
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            compile(text, path or "<untitled>", "exec", dont_inherit=True)
        except SyntaxError as e:  # includes IndentationError / TabError
            problems.append({"line": e.lineno or 1, "col": e.offset or 0,
                             "msg": "%s: %s" % (type(e).__name__, e.msg),
                             "severity": "error"})
        except (ValueError, MemoryError, RecursionError) as e:
            problems.append({"line": 1, "col": 0, "msg": str(e), "severity": "error"})
    for w in caught:
        if issubclass(w.category, (SyntaxWarning, DeprecationWarning)):
            problems.append({"line": w.lineno or 1, "col": 0,
                             "msg": "%s: %s" % (w.category.__name__, w.message),
                             "severity": "warning"})
    return problems
