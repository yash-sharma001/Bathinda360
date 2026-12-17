from fastapi import APIRouter

from app.api.v1 import (
    admin_workflow,
    project_approvals,
    ai,
    analytics,
    announcements,
    auth,
    complaints,
    directory,
    integrations,
    operations,
    public,
    knowledge,
    whatsapp,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(complaints.router)
api_router.include_router(directory.router)
api_router.include_router(admin_workflow.router)
api_router.include_router(project_approvals.router)
api_router.include_router(analytics.router)
api_router.include_router(analytics.gis)
api_router.include_router(operations.router)
api_router.include_router(integrations.router)
api_router.include_router(ai.router)
api_router.include_router(public.router)
api_router.include_router(announcements.public)
api_router.include_router(announcements.router)
api_router.include_router(whatsapp.router)
api_router.include_router(knowledge.router)
