from tools.project_tools import PROJECT_TOOLS


class ToolRegistry:
    def __init__(self):
        self.tools = {tool.name: tool for tool in PROJECT_TOOLS}

    def get_tool(self, name: str):
        return self.tools.get(name)

    def get_all_tool_descriptions(self) -> str:
        descriptions = []
        for name, tool in self.tools.items():
            parts = [f"- {name}: {tool.description}"]

            if tool.required_fields:
                reqs = ", ".join(tool.required_fields)
                parts.append(f"  Requires: {reqs}")

            if tool.is_collection:
                parts.append(f"  Type: Collection query (no required fields, returns a list)")
                if tool.filterable_by:
                    filters = ", ".join(tool.filterable_by)
                    parts.append(f"  Can filter by: {filters}")

            if tool.optional_fields:
                opts = ", ".join(tool.optional_fields)
                parts.append(f"  Optional fields: {opts}")

            descriptions.append("\n".join(parts))
        return "\n".join(descriptions)
