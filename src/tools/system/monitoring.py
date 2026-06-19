"""System monitoring tools."""

import asyncio
import shutil
import subprocess
from datetime import datetime
from typing import Any, Dict, List, Optional

import psutil

from src.models.enums import RiskLevel, ToolCategory
from src.tools.base import BaseTool, ToolResult
from src.utils.logging import get_logger

logger = get_logger(__name__)


class CheckSystemHealth(BaseTool):
    """Check overall system health status."""

    name = "check_system_health"
    description = "Check the overall health of the system including CPU, memory, disk, and load average. Returns a comprehensive health report."
    category = ToolCategory.MONITORING
    risk_level = RiskLevel.LOW

    async def run(
        self,
        detailed: bool = False,
        threshold_cpu: float = 80.0,
        threshold_memory: float = 85.0,
        threshold_disk: float = 90.0,
    ) -> ToolResult:
        try:
            # CPU
            cpu_percent = psutil.cpu_percent(interval=1)
            cpu_count = psutil.cpu_count()
            cpu_freq = psutil.cpu_freq()
            load_avg = psutil.getloadavg() if hasattr(psutil, "getloadavg") else (0, 0, 0)

            # Memory
            memory = psutil.virtual_memory()
            swap = psutil.swap_memory()

            # Disk
            disk = psutil.disk_usage("/")
            disk_io = psutil.disk_io_counters()

            # Network
            net_io = psutil.net_io_counters()

            # Boot time
            boot_time = datetime.fromtimestamp(psutil.boot_time())
            uptime = datetime.now() - boot_time

            health_status = "healthy"
            issues = []

            if cpu_percent > threshold_cpu:
                health_status = "warning" if health_status == "healthy" else health_status
                issues.append(f"CPU usage {cpu_percent:.1f}% exceeds threshold {threshold_cpu}%")
            if memory.percent > threshold_memory:
                health_status = "warning"
                issues.append(f"Memory usage {memory.percent:.1f}% exceeds threshold {threshold_memory}%")
            if disk.percent > threshold_disk:
                health_status = "critical"
                issues.append(f"Disk usage {disk.percent:.1f}% exceeds threshold {threshold_disk}%")

            result = {
                "status": health_status,
                "issues": issues,
                "cpu": {
                    "percent": cpu_percent,
                    "count": cpu_count,
                    "frequency_mhz": cpu_freq.current if cpu_freq else None,
                    "load_average": load_avg,
                },
                "memory": {
                    "total_gb": round(memory.total / (1024**3), 2),
                    "available_gb": round(memory.available / (1024**3), 2),
                    "used_gb": round(memory.used / (1024**3), 2),
                    "percent": memory.percent,
                    "swap_used_gb": round(swap.used / (1024**3), 2),
                    "swap_percent": swap.percent,
                },
                "disk": {
                    "total_gb": round(disk.total / (1024**3), 2),
                    "used_gb": round(disk.used / (1024**3), 2),
                    "free_gb": round(disk.free / (1024**3), 2),
                    "percent": disk.percent,
                    "read_bytes": disk_io.read_bytes if disk_io else 0,
                    "write_bytes": disk_io.write_bytes if disk_io else 0,
                },
                "network": {
                    "bytes_sent": net_io.bytes_sent,
                    "bytes_recv": net_io.bytes_recv,
                    "packets_sent": net_io.packets_sent,
                    "packets_recv": net_io.packets_recv,
                    "errin": net_io.errin,
                    "errout": net_io.errout,
                },
                "uptime": {
                    "boot_time": boot_time.isoformat(),
                    "uptime_seconds": int(uptime.total_seconds()),
                    "uptime_human": str(uptime).split(".")[0],
                },
            }

            if detailed:
                # Add per-disk info
                result["disk_partitions"] = [
                    {
                        "device": p.device,
                        "mountpoint": p.mountpoint,
                        "fstype": p.fstype,
                        **({
                            "total_gb": round(usage.total / (1024**3), 2),
                            "used_gb": round(usage.used / (1024**3), 2),
                            "free_gb": round(usage.free / (1024**3), 2),
                            "percent": usage.percent,
                        } if p.fstype else {}),
                    }
                    for p in psutil.disk_partitions()
                    if p.fstype  # Skip empty fstype
                ]

                # Add per-CPU percentages
                result["cpu_per_core"] = psutil.cpu_percent(interval=0.1, percpu=True)

                # Add top processes by memory
                processes = []
                for proc in sorted(
                    psutil.process_iter(["pid", "name", "memory_percent", "cpu_percent"]),
                    key=lambda p: p.info.get("memory_percent", 0),
                    reverse=True,
                )[:10]:
                    processes.append(proc.info)
                result["top_processes"] = processes

            return ToolResult(
                success=True,
                data=result,
                logs=[f"System health check: {health_status}"] + issues,
            )

        except Exception as e:
            return ToolResult(success=False, error=str(e))


class GetDiskUsage(BaseTool):
    """Get disk usage for specific paths."""

    name = "get_disk_usage"
    description = "Get disk usage information for specified paths. Shows total, used, free space and usage percentage."
    category = ToolCategory.SYSTEM
    risk_level = RiskLevel.LOW

    async def run(
        self,
        paths: Optional[List[str]] = None,
    ) -> ToolResult:
        paths = paths or ["/"]
        results = []

        for path in paths:
            try:
                usage = psutil.disk_usage(path)
                results.append({
                    "path": path,
                    "total_gb": round(usage.total / (1024**3), 2),
                    "used_gb": round(usage.used / (1024**3), 2),
                    "free_gb": round(usage.free / (1024**3), 2),
                    "percent": usage.percent,
                })
            except Exception as e:
                results.append({"path": path, "error": str(e)})

        return ToolResult(success=True, data={"disks": results})


class GetMemoryUsage(BaseTool):
    """Get detailed memory usage."""

    name = "get_memory_usage"
    description = "Get detailed memory usage including virtual memory, swap, and per-process memory breakdown."
    category = ToolCategory.SYSTEM
    risk_level = RiskLevel.LOW

    async def run(
        self,
        include_processes: bool = False,
        top_n: int = 10,
    ) -> ToolResult:
        try:
            memory = psutil.virtual_memory()
            swap = psutil.swap_memory()

            result = {
                "virtual": {
                    "total_gb": round(memory.total / (1024**3), 2),
                    "available_gb": round(memory.available / (1024**3), 2),
                    "used_gb": round(memory.used / (1024**3), 2),
                    "free_gb": round(memory.free / (1024**3), 2),
                    "percent": memory.percent,
                    "buffers_mb": round(memory.buffers / (1024**2), 2) if hasattr(memory, "buffers") else 0,
                    "cached_mb": round(memory.cached / (1024**2), 2) if hasattr(memory, "cached") else 0,
                },
                "swap": {
                    "total_gb": round(swap.total / (1024**3), 2),
                    "used_gb": round(swap.used / (1024**3), 2),
                    "free_gb": round(swap.free / (1024**3), 2),
                    "percent": swap.percent,
                },
            }

            if include_processes:
                processes = []
                for proc in psutil.process_iter(["pid", "name", "memory_info", "memory_percent"]):
                    try:
                        info = proc.info
                        mem_info = info.get("memory_info")
                        processes.append({
                            "pid": info["pid"],
                            "name": info["name"],
                            "rss_mb": round(mem_info.rss / (1024**2), 2) if mem_info else 0,
                            "vms_mb": round(mem_info.vms / (1024**2), 2) if mem_info else 0,
                            "percent": info.get("memory_percent", 0),
                        })
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue

                processes.sort(key=lambda p: p["rss_mb"], reverse=True)
                result["top_processes"] = processes[:top_n]

            return ToolResult(success=True, data=result)

        except Exception as e:
            return ToolResult(success=False, error=str(e))


class GetCPUUsage(BaseTool):
    """Get CPU usage information."""

    name = "get_cpu_usage"
    description = "Get CPU usage statistics including per-core usage, frequency, and load averages."
    category = ToolCategory.SYSTEM
    risk_level = RiskLevel.LOW

    async def run(
        self,
        per_cpu: bool = False,
        interval: float = 1.0,
    ) -> ToolResult:
        try:
            cpu_percent = psutil.cpu_percent(interval=interval)
            cpu_count_logical = psutil.cpu_count()
            cpu_count_physical = psutil.cpu_count(logical=False)
            cpu_freq = psutil.cpu_freq()
            load_avg = psutil.getloadavg() if hasattr(psutil, "getloadavg") else None

            result = {
                "overall_percent": cpu_percent,
                "logical_cores": cpu_count_logical,
                "physical_cores": cpu_count_physical,
                "frequency": {
                    "current_mhz": cpu_freq.current if cpu_freq else None,
                    "min_mhz": cpu_freq.min if cpu_freq else None,
                    "max_mhz": cpu_freq.max if cpu_freq else None,
                } if cpu_freq else None,
                "load_average": {
                    "1min": load_avg[0],
                    "5min": load_avg[1],
                    "15min": load_avg[2],
                } if load_avg else None,
            }

            if per_cpu:
                per_cpu_percent = psutil.cpu_percent(interval=0.5, percpu=True)
                per_cpu_freq = psutil.cpu_freq(percpu=True) if hasattr(psutil.cpu_freq, "percpu") else None
                result["per_cpu"] = [
                    {
                        "core": i,
                        "percent": pct,
                        "frequency_mhz": per_cpu_freq[i].current if per_cpu_freq and i < len(per_cpu_freq) else None,
                    }
                    for i, pct in enumerate(per_cpu_percent)
                ]

            return ToolResult(success=True, data=result)

        except Exception as e:
            return ToolResult(success=False, error=str(e))


class GetProcessList(BaseTool):
    """List running processes."""

    name = "get_process_list"
    description = "Get a list of running processes with filtering options. Can filter by name, user, CPU or memory usage."
    category = ToolCategory.SYSTEM
    risk_level = RiskLevel.LOW

    async def run(
        self,
        filter_name: Optional[str] = None,
        filter_user: Optional[str] = None,
        min_cpu_percent: float = 0.0,
        min_memory_percent: float = 0.0,
        limit: int = 50,
        include_cmdline: bool = False,
    ) -> ToolResult:
        try:
            processes = []
            for proc in psutil.process_iter([
                "pid", "name", "username", "cpu_percent", "memory_percent",
                "memory_info", "status", "create_time", "ppid",
            ]):
                try:
                    info = proc.info
                    
                    # Apply filters
                    if filter_name and filter_name.lower() not in info.get("name", "").lower():
                        continue
                    if filter_user and info.get("username") != filter_user:
                        continue
                    if info.get("cpu_percent", 0) < min_cpu_percent:
                        continue
                    if info.get("memory_percent", 0) < min_memory_percent:
                        continue

                    proc_data = {
                        "pid": info["pid"],
                        "name": info["name"],
                        "username": info.get("username"),
                        "cpu_percent": info.get("cpu_percent", 0),
                        "memory_percent": round(info.get("memory_percent", 0), 2),
                        "memory_rss_mb": round(info["memory_info"].rss / (1024**2), 2) if info.get("memory_info") else 0,
                        "status": info["status"],
                        "ppid": info.get("ppid"),
                    }

                    if include_cmdline:
                        try:
                            proc_data["cmdline"] = " ".join(proc.cmdline())
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            proc_data["cmdline"] = ""

                    processes.append(proc_data)

                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue

            # Sort by CPU usage descending
            processes.sort(key=lambda p: p["cpu_percent"], reverse=True)
            
            return ToolResult(
                success=True,
                data={
                    "total_count": len(processes),
                    "processes": processes[:limit],
                },
            )

        except Exception as e:
            return ToolResult(success=False, error=str(e))


class GetServiceStatus(BaseTool):
    """Check status of system services."""

    name = "get_service_status"
    description = "Check the status of system services using systemctl. Can check multiple services at once."
    category = ToolCategory.SYSTEM
    risk_level = RiskLevel.LOW
    timeout_seconds = 30

    async def run(
        self,
        services: List[str],
    ) -> ToolResult:
        results = []
        
        for service in services:
            try:
                cmd = ["systemctl", "is-active", service]
                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=15)
                
                status = stdout.decode().strip() if stdout else "unknown"
                
                # Get more details if service exists
                detail_cmd = ["systemctl", "show", service, "--property=ActiveState,SubState,MainPID,MemoryCurrent,CPUUsageNSec"]
                detail_proc = await asyncio.create_subprocess_exec(
                    *detail_cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                detail_stdout, _ = await asyncio.wait_for(detail_proc.communicate(), timeout=15)
                
                details = {}
                for line in detail_stdout.decode().strip().split("\n"):
                    if "=" in line:
                        key, value = line.split("=", 1)
                        details[key] = value

                results.append({
                    "service": service,
                    "status": status,
                    "active_state": details.get("ActiveState", "unknown"),
                    "sub_state": details.get("SubState", "unknown"),
                    "main_pid": details.get("MainPID", "0"),
                    "memory_current": details.get("MemoryCurrent", "0"),
                    "cpu_usage_nsec": details.get("CPUUsageNSec", "0"),
                })

            except asyncio.TimeoutError:
                results.append({"service": service, "status": "timeout", "error": "Command timed out"})
            except Exception as e:
                results.append({"service": service, "status": "error", "error": str(e)})

        all_running = all(r["status"] == "active" for r in results)
        
        return ToolResult(
            success=True,
            data={
                "services": results,
                "all_running": all_running,
            },
        )


class GetSystemLogs(BaseTool):
    """Retrieve system logs using journalctl."""

    name = "get_system_logs"
    description = "Get system logs using journalctl. Can filter by service, time range, and log level."
    category = ToolCategory.SYSTEM
    risk_level = RiskLevel.LOW
    timeout_seconds = 30

    async def run(
        self,
        service: Optional[str] = None,
        lines: int = 100,
        since: Optional[str] = None,  # e.g., "1 hour ago", "2024-01-01 00:00:00"
        until: Optional[str] = None,
        priority: Optional[str] = None,  # emerg, alert, crit, err, warning, notice, info, debug
        grep: Optional[str] = None,
        boot: Optional[int] = None,  # 0 for current, -1 for previous
    ) -> ToolResult:
        try:
            cmd = ["journalctl", "--no-pager", "-q"]

            if service:
                cmd.extend(["-u", service])
            if lines:
                cmd.extend(["-n", str(lines)])
            if since:
                cmd.extend(["--since", since])
            if until:
                cmd.extend(["--until", until])
            if priority:
                cmd.extend(["-p", priority])
            if boot is not None:
                cmd.extend(["-b", str(boot)])

            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=25)

            log_output = stdout.decode("utf-8", errors="replace")

            if grep:
                log_lines = [line for line in log_output.split("\n") if grep.lower() in line.lower()]
                log_output = "\n".join(log_lines)

            return ToolResult(
                success=True,
                data={
                    "logs": log_output.split("\n") if log_output else [],
                    "line_count": len(log_output.split("\n")) if log_output else 0,
                    "command": " ".join(cmd),
                },
            )

        except asyncio.TimeoutError:
            return ToolResult(success=False, error="Journalctl command timed out")
        except FileNotFoundError:
            # Fallback to /var/log
            try:
                log_file = f"/var/log/{service or 'syslog'}"
                cmd = ["tail", "-n", str(lines), log_file]
                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout, _ = await proc.communicate()
                return ToolResult(
                    success=True,
                    data={"logs": stdout.decode().split("\n"), "source": log_file},
                )
            except Exception as e:
                return ToolResult(success=False, error=f"journalctl not available and fallback failed: {e}")
        except Exception as e:
            return ToolResult(success=False, error=str(e))
