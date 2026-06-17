# SAP Project Intelligence — AI Assistant

An enterprise-grade AI-powered SAP Project Management Assistant built with Flask, LangChain, Pydantic, and a modern HTML/CSS/JavaScript frontend.

## Architecture Overview

```
User Prompt
   ↓
Intent Agent (LLM)       ← understands intent, selects tool, extracts fields
   ↓
Tool Registry            ← deterministic tool lookup + field validation
   ↓
Field Validator          ← UUID format + presence checks (NO LLM)
   ↓
Orchestration Engine     ← builds SAP URL, handles chaining
   ↓
SAP API Service          ← HTTP call with retries + auth
   ↓
Response Normaliser      ← converts OData JSON → typed Pydantic models
   ↓
Summarisation Agent (LLM)← converts structured data → business prose
   ↓
Frontend Response
```

## Registered SAP Tools

| Tool | Required Fields | SAP Endpoint |
|------|----------------|--------------|
| `get_team_member` | TeamMemberUUID | `/A_EnterpriseProjectTeamMember(guid'{...}')` |
| `get_project_from_team_member` | TeamMemberUUID | `/A_EnterpriseProjectTeamMember(guid'{...}')/to_EnterpriseProject` |
| `get_project_from_role` | ProjectRoleUUID | `/A_EnterpriseProjectRole(guid'{...}')/to_EnterpriseProject` |
| `get_project_from_element` | ProjectElementUUID | `/A_EnterpriseProjectElement(guid'{...}')/to_EnterpriseProject` |
| `get_project_roles` | ProjectUUID | `/A_EnterpriseProject(guid'{...}')/to_EntProjRole` |
| `get_roles_via_team_member` | TeamMemberUUID | *Chained: fetches project, then roles* |

## Setup

### 1. Install dependencies

```bash
cd sap_assistant
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env .env.local
# Edit .env with your values
```

Required variables:
```
LLM_PROVIDER=openai          # or gemini
OPENAI_API_KEY=sk-...
LLM_MODEL=gpt-4o

SAP_BASE_URL=https://your-sap.example.com/sap/opu/odata/sap/API_ENTERPRISE_PROJECT_SRV
SAP_USERNAME=your-username
SAP_PASSWORD=your-password
```

### 3. Run the application

```bash
python app.py
# Open http://localhost:5000
```

## Project Structure

```
sap_assistant/
├── app.py                        ← Flask app + routes
├── agents/
│   ├── intent_agent.py           ← LLM intent understanding + tool selection
│   └── summarization_agent.py    ← LLM response → business summary
├── tools/
│   └── tool_registry.py          ← Centralised tool registry (add tools here)
├── models/
│   └── tool_models.py            ← All Pydantic models
├── services/
│   ├── sap_service.py            ← SAP OData HTTP client + normaliser
│   └── llm_service.py            ← LangChain LLM factory
├── validators/
│   └── field_validator.py        ← UUID + required field validation
├── memory/
│   └── session_memory.py         ← In-process session store
├── workflows/
│   └── orchestration_engine.py   ← Tool execution + chaining
├── templates/
│   └── index.html                ← Single-page frontend
├── static/
│   ├── css/style.css
│   └── js/app.js
├── config/
│   └── settings.py               ← All config from .env
├── .env
└── requirements.txt
```

## API Endpoints

### `POST /chat`
Intent understanding — accepts a natural-language message.

**Request:**
```json
{ "message": "Show me the project linked to this team member" }
```

**Response (missing fields):**
```json
{
  "tool_selected": "get_project_from_team_member",
  "missing_fields": ["TeamMemberUUID"],
  "response": "To proceed, please provide the TeamMemberUUID.",
  "ready_to_execute": false
}
```

**Response (ready):**
```json
{
  "tool_selected": "get_project_from_team_member",
  "missing_fields": [],
  "response": "Great! I have all the information needed.",
  "ready_to_execute": true,
  "fields": { "TeamMemberUUID": "abc12345-..." }
}
```

### `POST /execute_tool`
Executes a tool directly with known fields.

**Request:**
```json
{
  "tool_name": "get_project_from_team_member",
  "fields": { "TeamMemberUUID": "abc12345-1234-1234-1234-abcdef123456" }
}
```

**Response:**
```json
{
  "tool_selected": "get_project_from_team_member",
  "endpoint_called": "https://sap.example.com/.../to_EnterpriseProject",
  "raw_response": { "d": { "ProjectName": "ERP Migration", ... } },
  "summary": "The **ERP Migration** project is currently **Active**, running from Jan 2024 to Dec 2024.",
  "success": true
}
```

### `GET /tools`
Returns all registered tools.

### `POST /reset`
Clears session memory.

### `GET /health`
Returns server status.

## Example Conversations

**Example 1 — Multi-turn field collection:**
```
User:    Show me the project linked to a team member
System:  [Selects: get_project_from_team_member]
         Please provide the TeamMemberUUID.
User:    abc12345-1234-1234-1234-abcdef123456
System:  [Calls SAP API]
         The ERP Migration project is currently Active, managed by the
         Finance department, running from Jan 2024 to Dec 2024.
```

**Example 2 — All fields in one message:**
```
User:    Get all roles for project UUID 11111111-2222-3333-4444-555555555555
System:  [Selects: get_project_roles, extracts ProjectUUID]
         [Calls SAP API immediately]
         The project has 4 roles: Project Manager, Business Analyst,
         SAP Consultant, and QA Lead.
```

**Example 3 — Chained workflow:**
```
User:    Show all roles for the project of team member xyz-...
System:  [Selects: get_roles_via_team_member]
         [Step 1: fetches project from team member]
         [Step 2: fetches all roles for that project]
         Found 3 roles on the Supply Chain Upgrade project:
         - Program Manager
         - SAP Basis Consultant
         - Data Migration Lead
```

## Adding New Tools

Edit `tools/tool_registry.py` and add a `ToolSchema` entry:

```python
ToolSchema(
    name="my_new_tool",
    description="What this tool does.",
    required_fields=["SomeUUID"],
    endpoint_template="/A_SomeEntity(guid'{SomeUUID}')/to_Something",
),
```

That's it. The intent agent, validator, and orchestrator all pick it up automatically.

## Design Principles

1. **LLM does only**: intent, tool selection, field extraction, summarisation
2. **Backend does deterministically**: URL building, validation, HTTP calls, retries
3. **LLM never generates SAP URLs** — all endpoints come from tool definitions
4. **Modular**: each concern is isolated in its own module
5. **Extensible**: add tools by adding one object to the registry
