import inspect
from typing import Any, Callable, get_type_hints

TYPE_MAP = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
}

def function_to_tool_schema(func: Callable[..., Any]) -> dict[str, Any]:
    sig = inspect.signature(func)
    hints = get_type_hints(func)
    doc = inspect.getdoc(func) or ""
    lines = [line.strip() for line in doc.splitlines()]

    # First paragraph is function description; "Args:" lines map parameter descriptions
    summary_lines = []
    param_docs: dict[str, str] = {}
    in_args = False
    for line in lines:
        if line.startswith("Args:"):
            in_args = True
            continue
        if not in_args and line:
            summary_lines.append(line)
        elif in_args and ":" in line:
            param_name, desc = line.split(":", 1)
            param_docs[param_name.strip()] = desc.strip()

    properties: dict[str, Any] = {}
    required: list[str] = []

    for name, param in sig.parameters.items():
        py_type = hints.get(name, str)
        properties[name] = {
            "type": TYPE_MAP.get(py_type, "string"),
            "description": param_docs.get(name, f"Parameter {name}"),
        }
        if param.default is inspect.Parameter.empty:
            required.append(name)

    return {
        "type": "function",
        "function": {
            "name": func.__name__,
            "description": " ".join(summary_lines),
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }