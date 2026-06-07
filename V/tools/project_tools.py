from models.tool_models import ToolDefinition

# ═══════════════════════════════════════════════════════════════════════
# SAP Enterprise Project API — Tool Definitions
# ═══════════════════════════════════════════════════════════════════════
#
# Entity sets available in API_ENTERPRISE_PROJECT_SRV:
#   A_EnterpriseProject, A_EnterpriseProjectElement,
#   A_EnterpriseProjectTeamMember, A_EnterpriseProjectRole,
#   A_EnterpriseProjBlkFunc, A_EntProjElmntBlockFunc,
#   A_EnterpriseProjectJVA, A_EntProjectElementJVA,
#   A_EntProjectElmntPublicSector, A_EntProjectPublicSector
#
# Design:
#   - Collection tools always include $top (default 50) to avoid data overload
#   - $select picks only the most useful fields to reduce payload
#   - Optional fields become $filter clauses when provided
#   - Single-entity tools use path-based UUID lookup
# ═══════════════════════════════════════════════════════════════════════

PROJECT_TOOLS = [

    # ── Single-Entity Lookup Tools ──────────────────────────────────────

    ToolDefinition(
        name="get_team_member",
        description="Fetches details of ONE specific team member by their UUID.",
        required_fields=["TeamMemberUUID"],
        endpoint_template="/A_EnterpriseProjectTeamMember(guid'{TeamMemberUUID}')",
    ),
    ToolDefinition(
        name="get_project_from_team_member",
        description="Fetches the enterprise project linked to a specific team member.",
        required_fields=["TeamMemberUUID"],
        endpoint_template="/A_EnterpriseProjectTeamMember(guid'{TeamMemberUUID}')/to_EnterpriseProject",
    ),
    ToolDefinition(
        name="get_project_from_role",
        description="Fetches the enterprise project linked to a specific project role.",
        required_fields=["ProjectRoleUUID"],
        endpoint_template="/A_EnterpriseProjectRole(guid'{ProjectRoleUUID}')/to_EnterpriseProject",
    ),
    ToolDefinition(
        name="get_project_from_element",
        description="Fetches the enterprise project linked to a specific project element (WBS).",
        required_fields=["ProjectElementUUID"],
        endpoint_template="/A_EnterpriseProjectElement(guid'{ProjectElementUUID}')/to_EnterpriseProject",
    ),
    ToolDefinition(
        name="get_project_roles",
        description="Fetches all roles for a specific project by its ProjectUUID.",
        required_fields=["ProjectUUID"],
        endpoint_template="/A_EnterpriseProject(guid'{ProjectUUID}')/to_EntProjRole",
    ),

    # ── Collection Query Tools (with $top, $select, $filter defaults) ───

    ToolDefinition(
        name="list_projects",
        description="Lists enterprise projects. Can filter by Project ID, type, status, or date range. Always returns top 50 by default to avoid data overload.",
        required_fields=[],
        optional_fields=["Project", "ProjectDescription", "EnterpriseProjectType", "ProcessingStatus", "ResponsibleCostCenter", "ProfitCenter"],
        endpoint_template="/A_EnterpriseProject?$top=50&$select=ProjectUUID,ProjectInternalID,Project,ProjectDescription,EnterpriseProjectType,ProjectStartDate,ProjectEndDate,ProcessingStatus,ResponsibleCostCenter,ProfitCenter",
        is_collection=True,
        filterable_by=["ProjectUUID", "Project", "ProjectInternalID", "EnterpriseProjectType", "ProcessingStatus", "ResponsibleCostCenter", "ProfitCenter"],
    ),
    ToolDefinition(
        name="list_project_elements",
        description="Lists project elements (WBS elements). Can filter by ProjectUUID to see elements of a specific project. Returns top 50 by default.",
        required_fields=[],
        optional_fields=["ProjectUUID", "ProjectElement", "ProcessingStatus"],
        endpoint_template="/A_EnterpriseProjectElement?$top=50&$select=ProjectElementUUID,ProjectUUID,ProjectElement,ProjectElementDescription,PlannedStartDate,PlannedEndDate,ProcessingStatus,ResponsibleCostCenter,FunctionalArea",
        is_collection=True,
        filterable_by=["ProjectElementUUID", "ProjectUUID", "ProjectElement", "ProcessingStatus", "ResponsibleCostCenter"],
    ),
    ToolDefinition(
        name="list_team_members",
        description="Lists project team members. Can filter by ProjectUUID to see members of a specific project, or by BusinessPartnerUUID. Returns top 50 by default.",
        required_fields=[],
        optional_fields=["ProjectUUID", "BusinessPartnerUUID", "TeamMemberUUID"],
        endpoint_template="/A_EnterpriseProjectTeamMember?$top=50&$select=TeamMemberUUID,BusinessPartnerUUID,ProjectUUID,CreatedByUser,CreationDateTime,LastChangedByUser,LastChangeDateTime",
        is_collection=True,
        filterable_by=["TeamMemberUUID", "BusinessPartnerUUID", "ProjectUUID", "CreatedByUser"],
    ),
    ToolDefinition(
        name="list_project_roles",
        description="Lists project roles. Can filter by ProjectUUID to see roles of a specific project, or by role name/type. Returns top 50 by default.",
        required_fields=[],
        optional_fields=["ProjectUUID", "ProjectRoleName", "ProjectRoleType", "ProjectRoleCategory"],
        endpoint_template="/A_EnterpriseProjectRole?$top=50&$select=ProjectRoleUUID,ProjectUUID,ProjectRoleType,ProjectRoleCategory,ProjectRoleName,CreatedByUser,CreationDateTime",
        is_collection=True,
        filterable_by=["ProjectRoleUUID", "ProjectUUID", "ProjectRoleType", "ProjectRoleCategory", "ProjectRoleName"],
    ),
    ToolDefinition(
        name="list_project_block_functions",
        description="Lists project block functions (what is blocked/unblocked on a project). Can filter by ProjectUUID. Returns top 50 by default.",
        required_fields=[],
        optional_fields=["ProjectUUID"],
        endpoint_template="/A_EnterpriseProjBlkFunc?$top=50",
        is_collection=True,
        filterable_by=["ProjectUUID"],
    ),
    ToolDefinition(
        name="list_element_block_functions",
        description="Lists project element block functions. Can filter by ProjectElementUUID. Returns top 50 by default.",
        required_fields=[],
        optional_fields=["ProjectElementUUID"],
        endpoint_template="/A_EntProjElmntBlockFunc?$top=50",
        is_collection=True,
        filterable_by=["ProjectElementUUID"],
    ),
]
