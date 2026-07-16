from fastapi import APIRouter

from app.api.routes import (
    admin,
    approvals,
    auth,
    catalog,
    governance,
    health,
    issues,
    policies,
    provisioning,
    requests,
)

api_router = APIRouter(prefix="/api")
api_router.include_router(admin.router)
api_router.include_router(policies.router)
api_router.include_router(auth.router)
api_router.include_router(catalog.router)
api_router.include_router(requests.router)
api_router.include_router(approvals.router)
api_router.include_router(governance.router)
api_router.include_router(provisioning.router)
api_router.include_router(provisioning.receipt_router)
api_router.include_router(issues.router)
api_router.include_router(health.router)
