import inspect
from typing import Any, Callable, Literal, get_args, get_origin, get_type_hints

TYPE_MAP = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
}


def _resolve_schema_type(py_type: Any) -> dict[str, Any]:
    origin = get_origin(py_type)
    if origin is Literal:
        choices = list(get_args(py_type))
        base_type = type(choices[0]) if choices else str
        return {
            "type": TYPE_MAP.get(base_type, "string"),
            "enum": choices,
        }
    return {"type": TYPE_MAP.get(py_type, "string")}


def function_to_tool_schema(func: Callable[..., Any]) -> dict[str, Any]:
    sig = inspect.signature(func)
    hints = get_type_hints(func)
    doc = inspect.getdoc(func) or ""
    lines = [line.strip() for line in doc.splitlines()]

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
        prop_schema = _resolve_schema_type(py_type)
        prop_schema["description"] = param_docs.get(name, f"Parameter {name}")
        properties[name] = prop_schema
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