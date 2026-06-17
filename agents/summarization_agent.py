import json
from typing import Optional, Any, List, Dict

from services.llm_service import get_llm
from models.tool_models import UserConstraints


class SummarizationAgent:
    """
    Agent 2 — Constraint-Aware Response Summarization.

    Converts raw SAP data responses into clean, readable summaries.
    Key improvement: data is pre-processed into a structured preview
    before being sent to the LLM, so the model focuses on PRESENTATION
    rather than trying to understand raw JSON blobs.
    """

    # Fields to hide from user-facing output (internal technical identifiers)
    _HIDDEN_FIELDS = {
        "__metadata", "to_EnterpriseProject", "to_EntProjRole",
        "to_EntProjElement", "to_EntProjTeamMember",
    }

    # Human-friendly field name mappings
    _FIELD_LABELS = {
        "ProjectUUID":            "Project ID",
        "ProjectInternalID":      "Internal ID",
        "Project":                "Project Code",
        "ProjectDescription":     "Project Name",
        "EnterpriseProjectType":  "Type",
        "ProjectStartDate":       "Start Date",
        "ProjectEndDate":         "End Date",
        "ProcessingStatus":       "Status",
        "ResponsibleCostCenter":  "Cost Center",
        "ProfitCenter":           "Profit Center",
        "TeamMemberUUID":         "Member ID",
        "BusinessPartnerUUID":    "Partner ID",
        "CreatedByUser":          "Created By",
        "CreationDateTime":       "Created At",
        "LastChangedByUser":      "Last Changed By",
        "LastChangeDateTime":     "Last Changed At",
        "ProjectRoleUUID":        "Role ID",
        "ProjectRoleType":        "Role Type",
        "ProjectRoleCategory":    "Category",
        "ProjectRoleName":        "Role Name",
        "ProjectElementUUID":     "Element ID",
        "ProjectElement":         "WBS Code",
        "ProjectElementDescription": "Element Name",
        "PlannedStartDate":       "Planned Start",
        "PlannedEndDate":         "Planned End",
        "FunctionalArea":         "Functional Area",
    }

    def __init__(self):
        self.llm = get_llm()

    def summarize(
        self,
        raw_json: Any,
        verbosity: str = "concise",
        constraints: Optional[UserConstraints] = None,
        reasoning_result: Optional[str] = None,
        user_query: str = "",
    ) -> str:
        """
        Summarize SAP data with full constraint awareness.

        Strategy:
          1. Pre-extract records from the SAP response envelope
          2. Apply count constraint (show only what user asked for)
          3. Build a clean preview table/list from the records
          4. Send the pre-formatted data + tight prompt to the LLM
        """
        # ── 1. Extract records from SAP envelope ─────────────────────
        records = self._extract_records(raw_json)

        if not records:
            if reasoning_result:
                return reasoning_result
            return "No records were found matching your request."

        # ── 2. Apply count constraint ─────────────────────────────────
        limit = constraints.result_count if (constraints and constraints.result_count) else None
        if limit:
            records = records[:limit]
        elif len(records) > 10:
            # Default cap: don't flood a small LLM with 50+ records
            # User can ask for more explicitly ("show all team members")
            records = records[:10]

        total_available = len(self._extract_records(raw_json))

        # ── 3. Determine output format ────────────────────────────────
        if constraints and constraints.output_format:
            effective_format = constraints.output_format
        else:
            effective_format = verbosity

        # ── 4. Build pre-formatted data preview ───────────────────────
        formatted_preview = self._format_records(records, style=effective_format)

        # ── 5. Build prompt ───────────────────────────────────────────
        prompt = self._build_prompt(
            formatted_preview=formatted_preview,
            record_count=len(records),
            total_available=total_available,
            verbosity=effective_format,
            constraints=constraints,
            reasoning_result=reasoning_result,
            user_query=user_query,
        )

        response = self.llm.invoke(prompt)
        return response.content

    # ── Record Extraction ─────────────────────────────────────────────

    def _extract_records(self, raw_json: Any) -> List[Dict]:
        """Extract the list of records from an SAP OData response."""
        if not isinstance(raw_json, dict):
            return []
        d = raw_json.get("d", raw_json)
        if isinstance(d, dict):
            results = d.get("results", [])
            if isinstance(results, list) and results:
                return results
            # Single entity response
            return [d] if d else []
        if isinstance(d, list):
            return d
        return []

    # ── Pre-formatting ────────────────────────────────────────────────

    def _format_records(self, records: List[Dict], style: str) -> str:
        """
        Convert raw records into a clean, human-readable preview.
        This is sent to the LLM instead of raw JSON — much easier to present.
        """
        if not records:
            return "No records."

        cleaned = [self._clean_record(r) for r in records]

        if style == "table":
            return self._as_markdown_table(cleaned)
        elif style in ("json", "all"):
            return json.dumps(cleaned, indent=2, default=str)
        else:
            return self._as_bullet_list(cleaned)

    def _clean_record(self, record: Dict) -> Dict:
        """Strip metadata, rename fields to human-friendly labels."""
        cleaned = {}
        for k, v in record.items():
            if k in self._HIDDEN_FIELDS:
                continue
            if isinstance(v, dict):
                continue  # Skip nested navigation properties
            label = self._FIELD_LABELS.get(k, k)
            # Clean up OData datetime format: /Date(1234567890000)/
            if isinstance(v, str) and v.startswith("/Date("):
                import re
                ms = re.search(r'\d+', v)
                if ms:
                    from datetime import datetime, timezone
                    dt = datetime.fromtimestamp(int(ms.group()) / 1000, tz=timezone.utc)
                    v = dt.strftime("%Y-%m-%d")
            cleaned[label] = v if v else "—"
        return cleaned

    def _as_markdown_table(self, records: List[Dict]) -> str:
        """Build a clean Markdown table from cleaned records."""
        if not records:
            return ""
        headers = list(records[0].keys())
        rows = [[str(r.get(h, "—")) for h in headers] for r in records]

        header_row = "| " + " | ".join(headers) + " |"
        sep_row = "| " + " | ".join(["---"] * len(headers)) + " |"
        data_rows = "\n".join("| " + " | ".join(row) + " |" for row in rows)
        return f"{header_row}\n{sep_row}\n{data_rows}"

    def _as_bullet_list(self, records: List[Dict]) -> str:
        """Build a readable bullet list from cleaned records."""
        lines = []
        for i, rec in enumerate(records, 1):
            # Use the most descriptive field as the header
            title = (
                rec.get("Project Name") or rec.get("Project Code") or
                rec.get("Role Name") or rec.get("Element Name") or
                rec.get("WBS Code") or rec.get("Member ID") or
                f"Record {i}"
            )
            lines.append(f"**{i}. {title}**")
            for k, v in rec.items():
                if v and v != "—" and k not in ("Project Name", "Project Code"):
                    lines.append(f"   - {k}: {v}")
            lines.append("")
        return "\n".join(lines)

    # ── Prompt Builder ────────────────────────────────────────────────

    def _build_prompt(
        self,
        formatted_preview: str,
        record_count: int,
        total_available: int,
        verbosity: str,
        constraints: Optional[UserConstraints],
        reasoning_result: Optional[str],
        user_query: str,
    ) -> str:
        """Build a tight, few-shot example-driven prompt for llama3.2."""

        # ── Constraint notes ──────────────────────────────────────
        constraint_parts = []
        if constraints:
            if constraints.result_count:
                constraint_parts.append(f"Showing {record_count} of {total_available} total records.")
            if constraints.sort_by:
                direction = "descending" if constraints.sort_order == "desc" else "ascending"
                constraint_parts.append(f"Sorted by {constraints.sort_by} ({direction}).")
            if constraints.filters:
                constraint_parts.append(f"Filters: {constraints.filters}")

        constraint_line = " ".join(constraint_parts) if constraint_parts else ""

        reasoning_block = ""
        if reasoning_result:
            reasoning_block = f"\nInsight to include: {reasoning_result}\n"

        # ── Select format mode ────────────────────────────────────
        if verbosity == "table":
            return self._prompt_table(formatted_preview, record_count, constraint_line, user_query, reasoning_block)
        elif verbosity in ("json", "all"):
            return self._prompt_json(formatted_preview, record_count, constraint_line, user_query, reasoning_block)
        else:
            return self._prompt_concise(formatted_preview, record_count, constraint_line, user_query, reasoning_block)

    def _prompt_concise(self, data: str, count: int, constraints: str, query: str, reasoning: str) -> str:
        reasoning_instruction = ""
        if reasoning.strip():
            reasoning_instruction = f"""
IMPORTANT — ANALYTICAL INSIGHT PROVIDED:
The following insight was generated by analysis. WEAVE this information into your presentation of each item.
For example, if the insight defines what a role does, include that definition with each role.
{reasoning}
"""

        return f"""ROLE: You present business data to users. You NEVER describe or analyze data structure.

TASK: The user asked: "{query}"
Below is the answer — {count} record(s). {constraints}
{reasoning_instruction}
RULES:
- Copy the data below into your response. Clean it up and make it readable.
- Do NOT say "the data shows" or "here is the data" or "the provided information".
- Do NOT explain what fields mean or describe the format.
- If analytical insights are provided above, weave them INTO each item's description.
- Start directly with the information.

EXAMPLE of CORRECT output for "show me 2 project roles and define what they do":
Here are two project roles:

1. **Project Manager** — Responsible for overall project planning, execution, and delivery. Coordinates teams, manages budgets, and ensures milestones are met.
   - Role ID: ABC-123, Category: PM, Created: 2025-01-15

2. **Project Coordinator** — Supports the Project Manager by tracking tasks, scheduling meetings, and maintaining project documentation.
   - Role ID: DEF-456, Category: PM, Created: 2025-02-20

EXAMPLE of WRONG output (NEVER do this):
"The data contains project IDs with corresponding member IDs and partner IDs in CSV format..."

DATA TO PRESENT:
{data}

YOUR RESPONSE (start with the information directly):"""

    def _prompt_table(self, data: str, count: int, constraints: str, query: str, reasoning: str) -> str:
        return f"""ROLE: You present business data as clean tables.

TASK: The user asked: "{query}"
Below is a table with {count} record(s). {constraints}
{reasoning}
RULES:
- Output the table below exactly as-is. You may fix alignment.
- Add ONE short sentence before the table saying what it shows.
- Do NOT describe the table structure or explain columns.

DATA:
{data}

YOUR RESPONSE:"""

    def _prompt_json(self, data: str, count: int, constraints: str, query: str, reasoning: str) -> str:
        return f"""ROLE: You present business data.

TASK: The user asked: "{query}"
Below is the data as JSON ({count} records). {constraints}
{reasoning}
RULES:
- Output the JSON below as-is.
- Add ONE short sentence before it.

DATA:
{data}

YOUR RESPONSE:"""

    def _build_constraint_instructions(self, constraints: Optional[UserConstraints]) -> str:
        """Legacy helper kept for compatibility."""
        return ""
