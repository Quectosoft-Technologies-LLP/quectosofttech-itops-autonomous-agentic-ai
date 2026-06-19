"""Approval workflow API routes."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status

from src.api.middleware.auth import get_current_user, require_admin
from src.human_in_loop.approval import ApprovalManager
from src.models.schemas import ApprovalPolicy, ApprovalRequest, ApprovalResponse

router = APIRouter(prefix="/approvals", tags=["approvals"])

_approval_manager: Optional[ApprovalManager] = None


def get_approval_manager() -> ApprovalManager:
    global _approval_manager
    if _approval_manager is None:
        _approval_manager = ApprovalManager()
    return _approval_manager


@router.get("/pending", response_model=List[ApprovalRequest])
async def get_pending_approvals(
    task_id: Optional[str] = None,
    manager: ApprovalManager = Depends(get_approval_manager),
    user: dict = Depends(get_current_user),
) -> List[ApprovalRequest]:
    """Get pending approval requests."""
    return await manager.get_pending_approvals(task_id)


@router.post("/{approval_id}/respond", response_model=ApprovalResponse)
async def respond_to_approval(
    approval_id: str,
    approve: bool,
    comment: Optional[str] = None,
    manager: ApprovalManager = Depends(get_approval_manager),
    user: dict = Depends(get_current_user),
) -> ApprovalResponse:
    """Respond to an approval request (approve or reject)."""
    reviewer_id = user.get("user_id", "unknown")
    
    response = await manager.respond_to_approval(
        approval_id=approval_id,
        approve=approve,
        reviewer_id=reviewer_id,
        comment=comment,
    )
    
    if response.status.value == "expired":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Approval request not found or expired",
        )
    
    return response


@router.get("/policy", response_model=ApprovalPolicy)
async def get_approval_policy(
    manager: ApprovalManager = Depends(get_approval_manager),
    user: dict = Depends(require_admin),
) -> ApprovalPolicy:
    """Get current approval policy (admin only)."""
    return manager.get_policy()


@router.put("/policy", response_model=ApprovalPolicy)
async def update_approval_policy(
    policy: ApprovalPolicy,
    manager: ApprovalManager = Depends(get_approval_manager),
    user: dict = Depends(require_admin),
) -> ApprovalPolicy:
    """Update approval policy (admin only)."""
    await manager.update_policy(policy)
    return policy
