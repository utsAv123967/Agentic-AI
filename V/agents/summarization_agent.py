from services.llm_service import get_llm


class SummarizationAgent:
    """
    Agent 2 — Response Summarization with Verbosity Control.

    Converts raw SAP JSON responses into human-readable business summaries.
    Supports three verbosity modes: concise, detailed, all.
    """

    PROMPTS = {
        "concise": """You are a business summarization agent for SAP data.
Convert the following raw JSON response from SAP into a **concise executive summary** (2-3 sentences max).
- Bold key facts (project name, status, dates).
- Do NOT expose raw UUIDs.
- Keep it brief and scannable.

Raw Data:
{data}""",

        "detailed": """You are a business summarization agent for SAP data.
Convert the following raw JSON response from SAP into a **detailed structured summary**.
- Use Markdown formatting: headings, bullet points, bold for key values.
- Organize into logical sections (e.g., Overview, Team, Timeline, Status).
- Include dates, statuses, responsible parties, and any notable details.
- Do NOT expose raw UUIDs unless they are meaningful identifiers.

Raw Data:
{data}""",

        "all": """You are a business summarization agent for SAP data.
Convert the following raw JSON response from SAP into a **comprehensive technical summary**.
- Use Markdown formatting: headings, bullet points, tables where appropriate.
- Include ALL fields from the response, organized by category.
- Include UUIDs and internal identifiers (these are useful for power users).
- Include metadata fields (timestamps, change tracking, etc.).
- First provide a human-readable overview, then a full field-by-field breakdown.

Raw Data:
{data}""",
    }

    def __init__(self):
        self.llm = get_llm()

    def summarize(self, raw_json: dict, verbosity: str = "concise") -> str:
        """
        Summarize SAP API response using the specified verbosity level.

        Args:
            raw_json: The raw JSON response from SAP.
            verbosity: One of "concise", "detailed", or "all".

        Returns:
            Markdown-formatted summary string.
        """
        if verbosity not in self.PROMPTS:
            verbosity = "concise"

        prompt = self.PROMPTS[verbosity].format(data=raw_json)
        response = self.llm.invoke(prompt)
        return response.content
