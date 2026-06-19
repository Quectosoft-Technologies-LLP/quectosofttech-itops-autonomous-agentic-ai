"""Process and service management tools."""

import asyncio
import signal
from typing import List, Optional

import psutil

from src.models.enums import RiskLevel, ToolCategory
from src.tools.base import BaseTool, ToolResult
from src.utils.logging import get_logger
from src.utils.security import sanitize_command

logger = get_logger(__name__)


class RestartService(BaseTool):
    """Restart a system service."""

    name = "restart_service"
    description = "Restart a system service using systemctl. Requires service name. Use with caution on production services."
    category = ToolCategory.PROCESS
    risk_level = RiskLevel.HIGH
    requires_approval = True
    timeout_seconds = 60

    async def run(
        self,
        service: str,
        force: bool = False,
    ) -> ToolResult:
        try:
            # Check if service exists first
            check_cmd = ["systemctl", "is-active", service]
            check_proc = await asyncio.create_subprocess_exec(
                *check_cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await check_proc.communicate()

            # Restart
            cmd = ["systemctl", "restart", service]
            if force:
                cmd = ["systemctl", "kill", "-s", "SIGKILL", service, "&&"] + cmd

            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=45)

            if proc.returncode == 0:
                # Verify it's running
                await asyncio.sleep(2)
                verify_cmd = ["systemctl", "is-active", service]
                verify_proc = await asyncio.create_subprocess_exec(
                    *verify_cmd,
                    stdout=asyncio.subprocess.PIPE,
                )
                v_stdout, _ = await verify_proc.communicate()
                status = v_stdout.decode().strip()

                return ToolResult(
                    success=status == "active",
                    data={"service": service, "status": status, "restarted": True},
                    logs=[f"Service {service} restarted, current status: {status}"],
                )
            else:
                error_msg = stderr.decode().strip() or "Unknown error"
                return ToolResult(
                    success=False,
                    error=f"Failed to restart {service}: {error_msg}",
                )

        except asyncio.TimeoutError:
            return ToolResult(success=False, error=f"Timeout restarting service {service}")
        except Exception as e:
            return ToolResult(success=False, error=str(e))


class StartService(BaseTool):
    """Start a system service."""

    name = "start_service"
    description = "Start a system service using systemctl."
    category = ToolCategory.PROCESS
    risk_level = RiskLevel.MEDIUM

    async def run(
        self,
        service: str,
    ) -> ToolResult:
        try:
            cmd = ["systemctl", "start", service]
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)

            if proc.returncode == 0:
                return ToolResult(
                    success=True,
                    data={"service": service, "action": "started"},
                )
            else:
                return ToolResult(
                    success=False,
                    error=stderr.decode().strip(),
                )

        except asyncio.TimeoutError:
            return ToolResult(success=False, error=f"Timeout starting service {service}")
        except Exception as e:
            return ToolResult(success=False, error=str(e))


class StopService(BaseTool):
    """Stop a system service."""

    name = "stop_service"
    description = "Stop a system service using systemctl. Use with caution - may disrupt running applications."
    category = ToolCategory.PROCESS
    risk_level = RiskLevel.HIGH
    requires_approval = True

    async def run(
        self,
        service: str,
        graceful: bool = True,
    ) -> ToolResult:
        try:
            cmd = ["systemctl", "stop", service]
            if not graceful:
                cmd = ["systemctl", "kill", "-s", "SIGKILL", service]

            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)

            if proc.returncode == 0:
                return ToolResult(
                    success=True,
                    data={"service": service, "action": "stopped", "graceful": graceful},
                )
            else:
                return ToolResult(success=False, error=stderr.decode().strip())

        except asyncio.TimeoutError:
            return ToolResult(success=False, error=f"Timeout stopping service {service}")
        except Exception as e:
            return ToolResult(success=False, error=str(e))


class KillProcess(BaseTool):
    """Kill a process by PID."""

    name = "kill_process"
    description = "Kill a process by PID. Supports graceful (SIGTERM) and forceful (SIGKILL) termination. Use with extreme caution."
    category = ToolCategory.PROCESS
    risk_level = RiskLevel.HIGH
    requires_approval = True

    async def run(
        self,
        pid: int,
        force: bool = False,
    ) -> ToolResult:
        try:
            process = psutil.Process(pid)
            name = process.name()
            
            if force:
                process.kill()  # SIGKILL
                signal_name = "SIGKILL"
            else:
                process.terminate()  # SIGTERM
                signal_name = "SIGTERM"
                
                # Wait for graceful termination
                try:
                    await asyncio.wait_for(
                        asyncio.to_thread(process.wait, timeout=10),
                        timeout=12,
                    )
                except asyncio.TimeoutError:
                    # Force kill if graceful termination fails
                    process.kill()
                    signal_name = "SIGTERM->SIGKILL"

            return ToolResult(
                success=True,
                data={"pid": pid, "name": name, "signal": signal_name},
                logs=[f"Process {name} (PID {pid}) killed with {signal_name}"],
            )

        except psutil.NoSuchProcess:
            return ToolResult(success=False, error=f"Process with PID {pid} does not exist")
        except psutil.AccessDenied:
            return ToolResult(success=False, error=f"Access denied to kill process {pid}")
        except Exception as e:
            return ToolResult(success=False, error=str(e))


class RunCommand(BaseTool):
    """Execute a shell command."""

    name = "run_command"
    description = "Execute a shell command on the system. Commands are sanitized for security. Returns stdout, stderr, and exit code."
    category = ToolCategory.SYSTEM
    risk_level = RiskLevel.MEDIUM
    requires_approval = True
    timeout_seconds = 120

    # Dangerous commands that should be blocked
    BLOCKED_PATTERNS = [
        "rm -rf /",
        "> /dev/sda",
        "mkfs.",
        "dd if=/dev/zero",
        ":(){ :|:& };:",  # fork bomb
        "chmod -R 777 /",
        "chown -R",
    ]

    async def run(
        self,
        command: str,
        cwd: Optional[str] = None,
        env: Optional[dict] = None,
        timeout: int = 60,
        shell: bool = True,
    ) -> ToolResult:
        # Security checks
        command_lower = command.lower().strip()
        
        for pattern in self.BLOCKED_PATTERNS:
            if pattern.lower() in command_lower:
                return ToolResult(
                    success=False,
                    error=f"Command blocked for security: contains forbidden pattern '{pattern}'",
                )

        # Sanitize
        command = sanitize_command(command)

        try:
            if shell:
                proc = await asyncio.create_subprocess_shell(
                    command,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=cwd,
                    env=env,
                )
            else:
                cmd_parts = command.split()
                proc = await asyncio.create_subprocess_exec(
                    *cmd_parts,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=cwd,
                    env=env,
                )

            stdout, stderr = await asyncio.wait_for(
                proc.communicate(),
                timeout=min(timeout, self.timeout_seconds),
            )

            stdout_str = stdout.decode("utf-8", errors="replace").strip()
            stderr_str = stderr.decode("utf-8", errors="replace").strip()

            return ToolResult(
                success=proc.returncode == 0,
                data={
                    "exit_code": proc.returncode,
                    "stdout": stdout_str,
                    "stderr": stderr_str,
                    "command": command,
                },
                logs=[stdout_str] if stdout_str else [],
                metadata={"exit_code": proc.returncode},
            )

        except asyncio.TimeoutError:
            try:
                proc.kill()
            except:
                pass
            return ToolResult(success=False, error=f"Command timed out after {timeout}s")
        except Exception as e:
            return ToolResult(success=False, error=str(e))
