Syntax checker plugins
======================

Every *.py file in this folder is loaded at startup (files starting with "_"
are skipped). A plugin defines:

    EXTENSIONS = [".py", ".pyw"]          # file extensions it handles

    def check(text, path):                # path is None for unsaved files
        return [{"line": 3,               # 1-based line
                 "col": 5,                # 1-based column, 0 = whole line
                 "msg": "what is wrong",
                 "severity": "error"}]    # or "warning"

Notes
- check() runs in a background thread after you pause typing (~500 ms) and on
  save. Never touch the UI from it.
- To use an external tool, run it with subprocess and a timeout. If the tool is
  missing, return ONE warning such as
  [{"line": 1, "col": 0, "msg": "node not found", "severity": "warning"}]
  instead of raising.
- A plugin that fails to import is logged to editor.log and skipped.
- After adding/editing a plugin: Tools > Reload Checker Plugins.

Example: JavaScript via Node.js (save as javascript.py)

    import shutil, subprocess
    EXTENSIONS = [".js", ".mjs", ".cjs"]

    def check(text, path):
        node = shutil.which("node")
        if not node:
            return [{"line": 1, "col": 0, "severity": "warning",
                     "msg": "node not found - JavaScript checking disabled"}]
        # Checks the saved file on disk (unsaved edits are not seen).
        if not path:
            return []
        r = subprocess.run([node, "--check", path], capture_output=True,
                           text=True, timeout=10)
        if r.returncode == 0:
            return []
        import re
        m = re.search(r":(\d+)\s*$", r.stderr.splitlines()[0]) if r.stderr else None
        line = int(m.group(1)) if m else 1
        msg = next((l for l in r.stderr.splitlines() if "Error" in l), r.stderr.strip())
        return [{"line": line, "col": 0, "msg": msg, "severity": "error"}]
