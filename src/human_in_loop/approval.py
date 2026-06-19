"""Human approval workflow with escalation and auto-approval logic."""

import asyncio
import time
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from src.config import get_settings
from src.models.enums import ApprovalStatus, RiskLevel
from src.models.schemas import ApprovalPolicy, ApprovalRequest, ApprovalResponse, ToolCall
from src.utils.logging import get_logger

logger = get_logger(__name__)

# In-memory storage for approvals (replace with Redis/DB in production)
_approvals: Dict[str, ApprovalRequest] = {}
_callbacks: List[Callable[[ApprovalRequest], None]] = []


class ApprovalManager:
    """Manages human-in-the-loop approval workflow."""

    def __init__(self):
        self.settings = get_settings()
        self.policy = ApprovalPolicy(
            threshold=self.settings.approval.threshold,
            auto_approve_high_confidence=self.settings.approval.auto_approve_above_threshold,
            require_approval_for=[RiskLevel(r) for r in self.settings.approval.require_approval_for_risk],
            always_require_approval_tools=self.settings.approval.always_require_tools,
            max_escalation_levels=self.settings.approval.max_escalation_levels,
            escalation_timeout_minutes=self.settings.approval.escalation_timeout_minutes,
        )
        self._pending_approvals: Dict[str, ApprovalRequest] = {}
        self._approval_events: Dict[str, asyncio.Event] = {}

    async def request_approval(
        self,
        task_id: str,
        tool_call: ToolCall,
        agent_reasoning: str,
        timeout_seconds: Optional[int] = None,
    ) -> ApprovalResponse:
        """Request approval for a tool execution.
        
        Returns immediately if auto-approved, otherwise waits for human decision.
        """
        # Check auto-approval conditions
        auto_status = self._check_auto_approval(tool_call)
        if auto_status:
            logger.info(
                "auto_approved",
                tool=tool_call.tool_name,
                reason=auto_status.value,
            )
            return ApprovalResponse(
                approval_id="auto",
                task_id=task_id,
                status=auto_status,
                reviewed_at=datetime.utcnow(),
            )

        # Create approval request
        approval = ApprovalRequest(
            task_id=task_id,
            tool_call=tool_call,
            agent_reasoning=agent_reasoning,
            confidence=tool_call.confidence,
            risk_level=tool_call.risk_level,
            escalation_contacts=self.settings.approval.escalation_contacts.copy(),
            expires_at=datetime.utcnow() + timedelta(
                minutes=self.policy.escalation_timeout_minutes
            ),
        )

        self._pending_approvals[approval.id] = approval
        self._approval_events[approval.id] = asyncio.Event()

        # Notify human reviewers
        await self._notify_reviewers(approval)

        logger.info(
            "approval_requested",
            approval_id=approval.id,
            task_id=task_id,
            tool=tool_call.tool_name,
            confidence=tool_call.confidence,
        )

        # Wait for decision with timeout
        timeout = timeout_seconds or (self.policy.escalation_timeout_minutes * 60)
        
        try:
            await asyncio.wait_for(
                self._approval_events[approval.id].wait(),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            # Escalate or auto-reject on timeout
            approval.status = ApprovalStatus.EXPIRED
            
            if self.settings.approval.escalation_enabled:
                await self._escalate(approval)
            
            self._cleanup_approval(approval.id)
            
            return ApprovalResponse(
                approval_id=approval.id,
                task_id=task_id,
                status=ApprovalStatus.EXPIRED,
            )

        # Return final status
        final_status = approval.status
        self._cleanup_approval(approval.id)

        return ApprovalResponse(
            approval_id=approval.id,
            task_id=task_id,
            status=final_status,
            reviewer_id=getattr(approval, "reviewer_id", None),
            reviewer_comment=getattr(approval, "reviewer_comment", None),
            reviewed_at=datetime.utcnow(),
        )

    async def respond_to_approval(
        self,
        approval_id: str,
        approve: bool,
        reviewer_id: Optional[str] = None,
        comment: Optional[str] = None,
    ) -> ApprovalResponse:
        """Human reviewer responds to an approval request."""
        approval = self._pending_approvals.get(approval_id)
        
        if not approval:
            return ApprovalResponse(
                approval_id=approval_id,
                task_id="unknown",
                status=ApprovalStatus.EXPIRED,
            )

        if approval.status != ApprovalStatus.PENDING:
            return ApprovalResponse(
                approval_id=approval_id,
                task_id=approval.task_id,
                status=approval.status,
            )

        # Update approval
        approval.status = ApprovalStatus.APPROVED if approve else ApprovalStatus.REJECTED
        approval.reviewer_id = reviewer_id
        approval.reviewer_comment = comment

        logger.info(
            "approval_responded",
            approval_id=approval_id,
            status=approval.status.value,
            reviewer=reviewer_id,
        )

        # Signal waiting task
        if approval_id in self._approval_events:
            self._approval_events[approval_id].set()

        return ApprovalResponse(
            approval_id=approval_id,
            task_id=approval.task_id,
            status=approval.status,
            reviewer_id=reviewer_id,
            reviewer_comment=comment,
            reviewed_at=datetime.utcnow(),
        )

    async def get_pending_approvals(
        self,
        task_id: Optional[str] = None,
    ) -> List[ApprovalRequest]:
        """Get list of pending approval requests."""
        approvals = self._pending_approvals.values()
        
        if task_id:
            approvals = [a for a in approvals if a.task_id == task_id]
        
        return [a for a in approvals if a.status == ApprovalStatus.PENDING]

    def _check_auto_approval(self, tool_call: ToolCall) -> Optional[ApprovalStatus]:
        """Check if this tool call should be auto-approved."""
        # Check confidence threshold
        if self.policy.auto_approve_high_confidence:
            if tool_call.confidence >= self.policy.threshold:
                # But still check if tool requires approval
                tool_name = tool_call.tool_name.lower()
                for pattern in self.policy.always_require_approval_tools:
                    if pattern.lower() in tool_name:
                        return None  # Needs manual approval
                return ApprovalStatus.AUTO_APPROVED

        # Check risk level
        if tool_call.risk_level not in self.policy.require_approval_for:
            return ApprovalStatus.AUTO_APPROVED

        return None

    async def _notify_reviewers(self, approval: ApprovalRequest) -> None:
        """Send notifications to human reviewers."""
        message = self._format_approval_notification(approval)
        
        # Send via configured channels
        channels = self.settings.approval.notification_channels
        
        if "slack" in channels and self.settings.notification.slack_webhook_url:
            await self._send_slack_notification(message, approval)
        
        if "email" in channels and self.settings.notification.smtp_host:
            await self._send_email_notification(message, approval)

    async def _send_slack_notification(
        self,
        message: str,
        approval: ApprovalRequest,
    ) -> None:
        """Send Slack notification."""
        try:
            import httpx
            
            payload = {
                "text": message,
                "blocks": [
                    {
                        "type": "header",
                        "text": {
                            "type": "plain_text",
                            "text": "🔔 Approval Required",
                        },
                    },
                    {
                        "type": "section",
                        "fields": [
                            {"type": "mrkdwn", "text": f"*Task:*\n{approval.task_id}"},
                            {"type": "mrkdwn", "text": f"*Tool:*\n{approval.tool_call.tool_name}"},
                            {"type": "mrkdwn", "text": f"*Risk:*\n{approval.risk_level.value}"},
                            {"type": "mrkdwn", "text": f"*Confidence:*\n{approval.confidence:.0%}"},
                        ],
                    },
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": f"*Reasoning:*\n{approval.agent_reasoning[:500]}",
                        },
                    },
                ],
            }

            async with httpx.AsyncClient() as client:
                await client.post(
                    self.settings.notification.slack_webhook_url,
                    json=payload,
                )

        except Exception as e:
            logger.error("slack_notification_failed", error=str(e))

    async def _send_email_notification(
        self,
        message: str,
        approval: ApprovalRequest,
    ) -> None:
        """Send email notification."""
        try:
            import aiosmtplib
            from email.mime.text import MIMEText

            msg = MIMEText(message)
            msg["Subject"] = f"[ITOps AI] Approval Required: {approval.tool_call.tool_name}"
            msg["From"] = self.settings.notification.smtp_from
            msg["To"] = ", ".join(self.settings.approval.escalation_contacts)

            await aiosmtplib.send(
                msg,
                hostname=self.settings.notification.smtp_host,
                port=self.settings.notification.smtp_port,
                username=self.settings.notification.smtp_user,
                password=self.settings.notification.smtp_password,
                start_tls=self.settings.notification.smtp_tls,
            )

        except Exception as e:
            logger.error("email_notification_failed", error=str(e))

    async def _escalate(self, approval: ApprovalRequest) -> None:
        """Escalate an expired approval."""
        approval.escalation_level += 1
        
        if approval.escalation_level > self.policy.max_escalation_levels:
            logger.warning(
                "max_escalation_reached",
                approval_id=approval.id,
                task_id=approval.task_id,
            )
            approval.status = ApprovalStatus.REJECTED
            return

        approval.status = ApprovalStatus.ESCALATED
        
        logger.info(
            "approval_escalated",
            approval_id=approval.id,
            level=approval.escalation_level,
        )

        # Notify higher-level contacts
        await self._notify_reviewers(approval)

    def _format_approval_notification(self, approval: ApprovalRequest) -> str:
        return f"""
Approval Required for ITOps AI Agent
=====================================
Task ID: {approval.task_id}
Approval ID: {approval.id}

Tool: {approval.tool_call.tool_name}
Risk Level: {approval.risk_level.value.upper()}
Confidence: {approval.confidence:.0%}

Agent Reasoning:
{approval.agent_reasoning}

Tool Parameters:
{approval.tool_call.parameters}

To approve: POST /api/approvals/{approval.id}/respond {{"approve": true}}
To reject:  POST /api/approvals/{approval.id}/respond {{"approve": false, "comment": "reason"}}

This request expires at {approval.expires_at.isoformat()}
"""

    def _cleanup_approval(self, approval_id: str) -> None:
        """Clean up approval resources."""
        self._approval_events.pop(approval_id, None)
        # Keep approval record for audit but could be moved to DB

    def get_policy(self) -> ApprovalPolicy:
        """Get current approval policy."""
        return self.policy

    async def update_policy(self, policy: ApprovalPolicy) -> None:
        """Update approval policy."""
        self.policy = policy
        logger.info("approval_policy_updated", threshold=policy.threshold)
