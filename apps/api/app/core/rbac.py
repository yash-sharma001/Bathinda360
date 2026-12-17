"""Role & permission catalogue. The database is seeded from this file; enforcement reads the DB.

Least privilege: the Mayor role is read-only oversight; operational changes belong to the
Commissioner, Department Heads and Field Officers.
"""


class R:
    SUPER_ADMIN = "SUPER_ADMIN"
    MAYOR = "MAYOR"
    COMMISSIONER = "COMMISSIONER"
    DEPARTMENT_HEAD = "DEPARTMENT_HEAD"
    FIELD_OFFICER = "FIELD_OFFICER"
    CITIZEN = "CITIZEN"
    AUDITOR = "AUDITOR"
    COUNCILLOR = "COUNCILLOR"  # elected ward councillor ("MC")


class P:
    COMPLAINT_CREATE = "complaint:create"
    COMPLAINT_READ_OWN = "complaint:read_own"
    COMPLAINT_READ_ASSIGNED = "complaint:read_assigned"
    COMPLAINT_READ_DEPARTMENT = "complaint:read_department"
    COMPLAINT_READ_ALL = "complaint:read_all"
    COMPLAINT_READ_WARD = "complaint:read_ward"
    COMPLAINT_TRIAGE = "complaint:triage"
    COMPLAINT_ASSIGN = "complaint:assign"
    COMPLAINT_PROGRESS = "complaint:update_progress"
    COMPLAINT_APPROVE = "complaint:approve_resolution"
    COMPLAINT_COMMENT_INTERNAL = "complaint:comment_internal"
    COMPLAINT_FEEDBACK = "complaint:feedback"
    CITIZEN_PII_READ = "citizen_pii:read"
    ANALYTICS_READ = "analytics:read"
    AI_ASSISTANT = "ai:assistant"
    GIS_READ = "gis:read"
    SANITATION_READ = "sanitation:read"
    SANITATION_MANAGE = "sanitation:manage"
    INFRA_READ = "infrastructure:read"
    INFRA_MANAGE = "infrastructure:manage"
    PROJECTS_READ = "projects:read"
    PROJECTS_MANAGE = "projects:manage"
    PROJECTS_PROPOSE = "projects:propose"
    PROJECTS_APPROVE = "projects:approve"
    WHATSAPP_MANAGE = "whatsapp:manage"
    KNOWLEDGE_MANAGE = "knowledge:manage"
    INTEGRATIONS_READ = "integrations:read"
    INTEGRATIONS_MANAGE = "integrations:manage"
    USERS_READ = "users:read"
    USERS_MANAGE = "users:manage"
    SETTINGS_MANAGE = "settings:manage"
    SLA_MANAGE = "sla:manage"
    AUDIT_READ = "audit:read"
    REPORTS_EXPORT = "reports:export"
    ANNOUNCEMENTS_PUBLISH = "announcements:publish"
    COMPLAINT_CONFIRM = "complaint:confirm_completion"
    DEPARTMENTS_MANAGE = "departments:manage"


PERMISSION_DESCRIPTIONS: dict[str, str] = {
    P.COMPLAINT_CREATE: "Submit a complaint",
    P.COMPLAINT_READ_OWN: "View own complaints",
    P.COMPLAINT_READ_ASSIGNED: "View complaints assigned to self",
    P.COMPLAINT_READ_DEPARTMENT: "View complaints of own department",
    P.COMPLAINT_READ_ALL: "View all complaints",
    P.COMPLAINT_READ_WARD: "View complaints in own ward (ward councillor)",
    P.COMPLAINT_TRIAGE: "Review AI suggestion; set category, department, priority; reject",
    P.COMPLAINT_ASSIGN: "Assign complaints to field officers",
    P.COMPLAINT_PROGRESS: "Update progress and submit resolution for assigned complaints",
    P.COMPLAINT_APPROVE: "Check completion proof and send work back for rework (cannot mark it done)",
    P.COMPLAINT_CONFIRM: "Confirm that work is done (complainant, or the ward councillor for their ward)",
    P.DEPARTMENTS_MANAGE: "Create and edit departments, complaint categories and routing",
    P.COMPLAINT_COMMENT_INTERNAL: "Add internal remarks",
    P.COMPLAINT_FEEDBACK: "Give feedback on own resolved complaints",
    P.CITIZEN_PII_READ: "View complainant contact details",
    P.ANALYTICS_READ: "View dashboards and analytics",
    P.AI_ASSISTANT: "Use the AI analytics assistant",
    P.GIS_READ: "View city map layers",
    P.SANITATION_READ: "View sanitation operations",
    P.SANITATION_MANAGE: "Manage sanitation logs, attendance and fleet",
    P.INFRA_READ: "View infrastructure records",
    P.INFRA_MANAGE: "Manage infrastructure issues and inspections",
    P.PROJECTS_READ: "View municipal projects",
    P.PROJECTS_MANAGE: "Manage municipal projects",
    P.PROJECTS_PROPOSE: "Propose projects for own ward, and report their progress and spending once approved",
    P.PROJECTS_APPROVE: "Approve, return or reject project proposals and sanction funds",
    P.WHATSAPP_MANAGE: "Use the WhatsApp simulator (demo mode) and send ward reports to councillors",
    P.KNOWLEDGE_MANAGE: "Upload, approve and archive knowledge-base documents used by the AI assistants; view the AI log",
    P.INTEGRATIONS_READ: "View integration hub",
    P.INTEGRATIONS_MANAGE: "Configure integrations and run sync jobs",
    P.USERS_READ: "View staff directory",
    P.USERS_MANAGE: "Create and manage users",
    P.SETTINGS_MANAGE: "Manage system settings",
    P.SLA_MANAGE: "Manage SLA and escalation rules",
    P.AUDIT_READ: "View audit logs",
    P.REPORTS_EXPORT: "Download reports",
    P.ANNOUNCEMENTS_PUBLISH: "Publish city or ward updates to citizens (Info Center)",
}

_READ_OVERSIGHT = [
    P.COMPLAINT_READ_ALL,
    P.ANALYTICS_READ,
    P.GIS_READ,
    P.SANITATION_READ,
    P.INFRA_READ,
    P.PROJECTS_READ,
    P.REPORTS_EXPORT,
]

ROLE_DEFINITIONS: dict[str, dict] = {
    R.SUPER_ADMIN: {
        "name": "Super Admin",
        "description": "Platform administration. Full access.",
        # Everything except governance decisions that belong to elected office-holders.
        "permissions": [p for p in PERMISSION_DESCRIPTIONS if p not in (P.PROJECTS_APPROVE, P.PROJECTS_PROPOSE)],
    },
    R.MAYOR: {
        "name": "Mayor",
        "description": "City-wide read-only oversight of operations, analytics and AI assistant; may publish city updates and approve ward project proposals and their funds.",
        "permissions": _READ_OVERSIGHT + [P.AI_ASSISTANT, P.INTEGRATIONS_READ, P.ANNOUNCEMENTS_PUBLISH, P.PROJECTS_APPROVE],
    },
    R.COMMISSIONER: {
        "name": "Municipal Commissioner",
        "description": "Executive head of operations across departments.",
        "permissions": _READ_OVERSIGHT
        + [
            P.AI_ASSISTANT,
            P.COMPLAINT_TRIAGE,
            P.COMPLAINT_ASSIGN,
            P.COMPLAINT_APPROVE,
            P.COMPLAINT_COMMENT_INTERNAL,
            P.CITIZEN_PII_READ,
            P.SANITATION_MANAGE,
            P.INFRA_MANAGE,
            P.PROJECTS_MANAGE,
            P.INTEGRATIONS_READ,
            P.USERS_READ,
            P.SLA_MANAGE,
            P.AUDIT_READ,
            P.ANNOUNCEMENTS_PUBLISH,
            P.WHATSAPP_MANAGE,
            P.KNOWLEDGE_MANAGE,
            P.DEPARTMENTS_MANAGE,
            P.COMPLAINT_CONFIRM,
        ],
    },
    R.DEPARTMENT_HEAD: {
        "name": "Department Head",
        "description": "Manages the queue and staff of one department.",
        "permissions": [
            P.COMPLAINT_READ_DEPARTMENT,
            P.COMPLAINT_TRIAGE,
            P.COMPLAINT_ASSIGN,
            P.COMPLAINT_APPROVE,
            P.COMPLAINT_COMMENT_INTERNAL,
            P.CITIZEN_PII_READ,
            P.ANALYTICS_READ,
            P.AI_ASSISTANT,
            P.GIS_READ,
            P.SANITATION_READ,
            P.SANITATION_MANAGE,
            P.INFRA_READ,
            P.INFRA_MANAGE,
            P.PROJECTS_READ,
            P.PROJECTS_MANAGE,
            P.USERS_READ,
            P.REPORTS_EXPORT,
            P.ANNOUNCEMENTS_PUBLISH,
        ],
    },
    R.FIELD_OFFICER: {
        "name": "Field Officer",
        "description": "Works assigned complaints and inspections in the field.",
        "permissions": [
            P.COMPLAINT_READ_ASSIGNED,
            P.COMPLAINT_PROGRESS,
            P.COMPLAINT_COMMENT_INTERNAL,
            P.CITIZEN_PII_READ,
            P.GIS_READ,
            P.SANITATION_READ,
            P.INFRA_READ,
            P.INFRA_MANAGE,
        ],
    },
    R.CITIZEN: {
        "name": "Citizen",
        "description": "Submits and tracks own complaints.",
        "permissions": [P.COMPLAINT_CREATE, P.COMPLAINT_READ_OWN, P.COMPLAINT_FEEDBACK, P.COMPLAINT_CONFIRM],
    },
    R.AUDITOR: {
        "name": "Auditor",
        "description": "Read-only access to records and audit trails; no personal contact data.",
        "permissions": _READ_OVERSIGHT + [P.AUDIT_READ, P.INTEGRATIONS_READ, P.USERS_READ],
    },
    R.COUNCILLOR: {
        "name": "Ward Councillor (MC)",
        "description": "Elected ward councillor: ward dashboard, view of own ward's complaints, remarks to officers, and confirming "
                       "whether work in the ward is done. No citizen contact details; cannot assign complaints.",
        "permissions": [P.COMPLAINT_READ_WARD, P.COMPLAINT_COMMENT_INTERNAL, P.COMPLAINT_CONFIRM, P.ANALYTICS_READ, P.GIS_READ, P.PROJECTS_READ, P.PROJECTS_PROPOSE,
                        P.ANNOUNCEMENTS_PUBLISH],
    },
}

STAFF_ROLES = {R.SUPER_ADMIN, R.MAYOR, R.COMMISSIONER, R.DEPARTMENT_HEAD, R.FIELD_OFFICER, R.AUDITOR, R.COUNCILLOR}
