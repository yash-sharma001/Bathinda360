from app.models.complaints import (  # noqa: F401
    Attachment,
    Comment,
    Complaint,
    ComplaintAssignment,
    ComplaintCategory,
    ComplaintStatus,
    ComplaintStatusHistory,
    EscalationRule,
    Feedback,
    Priority,
)
from app.models.identity import (  # noqa: F401
    CitizenProfile,
    OtpChallenge,
    Department,
    Permission,
    RefreshToken,
    Role,
    User,
    Ward,
    role_permissions,
)
from app.models.operations import (  # noqa: F401
    CollectionLog,
    InfrastructureAsset,
    InfrastructureIssue,
    MunicipalProject,
    ProjectExpenditure,
    ProjectFundRequest,
    ProjectMilestone,
    ProjectUpdate,
    Route,
    SanitationVehicle,
    SanitationWorker,
    WorkerAttendance,
)
from app.models.platform import (  # noqa: F401
    Announcement,
    AuditLog,
    ExternalRecordMapping,
    IntegrationSource,
    Notification,
    SyncJob,
    SystemSetting,
    WhatsAppMessage,
    WhatsAppSession,
)
from app.models.knowledge import AIInteraction, KnowledgeChunk, KnowledgeDocument  # noqa: F401,E402
