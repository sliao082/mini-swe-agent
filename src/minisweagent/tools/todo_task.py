from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

# Import the registry helpers from your __init__.py
from . import register

TODO_FILE_NAME = ".mini_todo.json"

def _repo_root(env) -> Path:
    """Prefer the agent's working dir; fall back to cwd."""
    for attr in ("workdir", "root", "repo_root"):
        p = getattr(env, attr, None)
        if p:
            return Path(p)
    return Path.cwd()

def _load(store: Path) -> List[Dict[str, Any]]:
    if not store.exists():
        return []
    try:
        data = json.loads(store.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        # Backup corrupt file, start fresh
        try:
            store.replace(store.with_suffix(store.suffix + ".bak"))
        except Exception:
            pass
        return []

def _save(store: Path, todos: List[Dict[str, Any]]) -> None:
    store.write_text(json.dumps(todos, indent=2, ensure_ascii=False), encoding="utf-8")

def _next_id(todos: List[Dict[str, Any]]) -> int:
    return (max((t.get("id", 0) for t in todos), default=0) + 1)

def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

def _render(todos: List[Dict[str, Any]]) -> str:
    if not todos:
        return "No TODOs.\n"
    lines = ["ID  Done  Item"]
    for t in todos:
        lines.append(f"{t['id']:>2}  [{'x' if t.get('done') else ' '}]  {t.get('text','')}")
    return "\n".join(lines) + "\n"

def todo_task(args: Dict[str, Any], env=None) -> Dict[str, Any]:
    """
    Maintain a small TODO list in the repo/workdir.

    args:
      op   : "add" | "list" | "done" | "remove" | "clear"
      item : string (required for op=add)
      id   : int    (required for op=done/remove)
    """
    args = args or {}
    op = str(args.get("op", "list")).lower().strip()

    root = _repo_root(env) if env is not None else Path.cwd()
    store = root / TODO_FILE_NAME
    todos = _load(store)

    try:
        if op == "add":
            item = (args.get("item") or "").strip()
            if not item:
                return {"output": "Error: 'item' is required for op=add\n", "returncode": 2}
            entry = {"id": _next_id(todos), "text": item, "done": False, "ts": _now()}
            todos.append(entry)
            _save(store, todos)
            return {"output": f"Added: {entry['id']} - {entry['text']}\n\n{_render(todos)}", "returncode": 0}

        if op == "list":
            return {"output": _render(todos), "returncode": 0}

        if op == "done":
            tid = args.get("id")
            if not isinstance(tid, int):
                return {"output": "Error: integer 'id' is required for op=done\n", "returncode": 2}
            for t in todos:
                if t["id"] == tid:
                    t["done"] = True
                    _save(store, todos)
                    return {"output": f"Marked done: {tid}\n\n{_render(todos)}", "returncode": 0}
            return {"output": f"Error: id {tid} not found\n", "returncode": 3}

        if op == "remove":
            tid = args.get("id")
            if not isinstance(tid, int):
                return {"output": "Error: integer 'id' is required for op=remove\n", "returncode": 2}
            new_todos = [t for t in todos if t["id"] != tid]
            if len(new_todos) == len(todos):
                return {"output": f"Error: id {tid} not found\n", "returncode": 3}
            _save(store, new_todos)
            return {"output": f"Removed: {tid}\n\n{_render(new_todos)}", "returncode": 0}

        if op == "clear":
            _save(store, [])
            return {"output": "Cleared all TODOs.\n", "returncode": 0}

        return {"output": f"Error: unknown op '{op}'\n", "returncode": 2}

    except Exception as e:
        return {"output": f"Tool 'todo_task' error: {e}\n", "returncode": 1}

# Attach metadata so list_tool_specs() can surface it in prompts
todo_task.name = "todo_task"
todo_task.description = "Maintain a local TODO list (add/list/done/remove/clear) stored in .mini_todo.json."
todo_task.parameters = {
    "op": "add|list|done|remove|clear",
    "item": "string (for add)",
    "id": "int (for done/remove)",
}

# Register in the global registry
register(todo_task)  # type: ignore[arg-type]
