"""File system operation tools."""

import asyncio
import glob
import os
from pathlib import Path
from typing import List, Optional

from src.models.enums import RiskLevel, ToolCategory
from src.tools.base import BaseTool, ToolResult
from src.utils.logging import get_logger
from src.utils.security import validate_path

logger = get_logger(__name__)


class ReadFile(BaseTool):
    """Read file contents."""

    name = "read_file"
    description = "Read the contents of a file. Supports text files with optional line limit and offset."
    category = ToolCategory.FILE
    risk_level = RiskLevel.LOW

    async def run(
        self,
        path: str,
        limit: Optional[int] = None,
        offset: int = 0,
        encoding: str = "utf-8",
    ) -> ToolResult:
        try:
            path = validate_path(path)
            
            if not os.path.exists(path):
                return ToolResult(success=False, error=f"File not found: {path}")
            
            if os.path.getsize(path) > 10 * 1024 * 1024:  # 10MB limit
                return ToolResult(success=False, error=f"File too large: {path}")

            with open(path, "r", encoding=encoding, errors="replace") as f:
                if offset > 0:
                    for _ in range(offset):
                        f.readline()
                
                if limit:
                    lines = []
                    for _ in range(limit):
                        line = f.readline()
                        if not line:
                            break
                        lines.append(line.rstrip("\n"))
                    content = "\n".join(lines)
                else:
                    content = f.read()

            return ToolResult(
                success=True,
                data={
                    "path": path,
                    "content": content,
                    "lines_read": len(content.split("\n")) if content else 0,
                    "size_bytes": os.path.getsize(path),
                },
            )

        except PermissionError:
            return ToolResult(success=False, error=f"Permission denied: {path}")
        except Exception as e:
            return ToolResult(success=False, error=str(e))


class WriteFile(BaseTool):
    """Write content to a file."""

    name = "write_file"
    description = "Write content to a file. Can append or overwrite. Creates directories if needed."
    category = ToolCategory.FILE
    risk_level = RiskLevel.MEDIUM
    requires_approval = True

    async def run(
        self,
        path: str,
        content: str,
        append: bool = False,
        encoding: str = "utf-8",
        backup: bool = True,
    ) -> ToolResult:
        try:
            path = validate_path(path)
            
            # Create backup if file exists and not appending
            if backup and os.path.exists(path) and not append:
                backup_path = f"{path}.backup.{asyncio.get_event_loop().time():.0f}"
                import shutil
                shutil.copy2(path, backup_path)

            # Create directory if needed
            os.makedirs(os.path.dirname(path), exist_ok=True)

            mode = "a" if append else "w"
            with open(path, mode, encoding=encoding) as f:
                f.write(content)

            return ToolResult(
                success=True,
                data={
                    "path": path,
                    "bytes_written": len(content.encode(encoding)),
                    "appended": append,
                },
            )

        except PermissionError:
            return ToolResult(success=False, error=f"Permission denied: {path}")
        except Exception as e:
            return ToolResult(success=False, error=str(e))


class ListDirectory(BaseTool):
    """List directory contents."""

    name = "list_directory"
    description = "List files and directories at a given path with optional filtering."
    category = ToolCategory.FILE
    risk_level = RiskLevel.LOW

    async def run(
        self,
        path: str = ".",
        pattern: Optional[str] = None,
        recursive: bool = False,
        show_hidden: bool = False,
    ) -> ToolResult:
        try:
            path = validate_path(path)
            
            if not os.path.exists(path):
                return ToolResult(success=False, error=f"Directory not found: {path}")

            entries = []
            
            if recursive:
                for root, dirs, files in os.walk(path):
                    # Skip hidden if not requested
                    if not show_hidden:
                        dirs[:] = [d for d in dirs if not d.startswith(".")]
                        files = [f for f in files if not f.startswith(".")]
                    
                    for f in files:
                        if pattern and not glob.fnmatch.fnmatch(f, pattern):
                            continue
                        full_path = os.path.join(root, f)
                        rel_path = os.path.relpath(full_path, path)
                        try:
                            stat = os.stat(full_path)
                            entries.append({
                                "name": f,
                                "path": rel_path,
                                "size": stat.st_size,
                                "modified": stat.st_mtime,
                                "type": "file",
                            })
                        except OSError:
                            continue
            else:
                for entry in os.listdir(path):
                    if not show_hidden and entry.startswith("."):
                        continue
                    if pattern and not glob.fnmatch.fnmatch(entry, pattern):
                        continue
                    
                    full_path = os.path.join(path, entry)
                    try:
                        stat = os.stat(full_path)
                        entries.append({
                            "name": entry,
                            "path": full_path,
                            "size": stat.st_size if os.path.isfile(full_path) else None,
                            "modified": stat.st_mtime,
                            "type": "directory" if os.path.isdir(full_path) else "file",
                        })
                    except OSError:
                        continue

            return ToolResult(
                success=True,
                data={
                    "path": path,
                    "entries": entries,
                    "total": len(entries),
                },
            )

        except Exception as e:
            return ToolResult(success=False, error=str(e))


class CheckFileExists(BaseTool):
    """Check if a file or directory exists."""

    name = "check_file_exists"
    description = "Check if a file or directory exists and return metadata."
    category = ToolCategory.FILE
    risk_level = RiskLevel.LOW

    async def run(self, path: str) -> ToolResult:
        try:
            path = validate_path(path)
            exists = os.path.exists(path)
            
            result = {
                "path": path,
                "exists": exists,
            }
            
            if exists:
                stat = os.stat(path)
                result.update({
                    "is_file": os.path.isfile(path),
                    "is_directory": os.path.isdir(path),
                    "is_symlink": os.path.islink(path),
                    "size_bytes": stat.st_size,
                    "modified_time": stat.st_mtime,
                    "created_time": stat.st_ctime,
                    "permissions": oct(stat.st_mode)[-3:],
                })

            return ToolResult(success=True, data=result)

        except Exception as e:
            return ToolResult(success=False, error=str(e))


class GetFileSize(BaseTool):
    """Get file size information."""

    name = "get_file_size"
    description = "Get the size of a file or directory in bytes and human-readable format."
    category = ToolCategory.FILE
    risk_level = RiskLevel.LOW

    async def run(self, path: str) -> ToolResult:
        try:
            path = validate_path(path)
            
            if not os.path.exists(path):
                return ToolResult(success=False, error=f"Path not found: {path}")

            if os.path.isfile(path):
                size = os.path.getsize(path)
            else:
                # Calculate directory size
                size = 0
                for dirpath, _, filenames in os.walk(path):
                    for f in filenames:
                        fp = os.path.join(dirpath, f)
                        try:
                            size += os.path.getsize(fp)
                        except OSError:
                            continue

            # Human readable
            units = ["B", "KB", "MB", "GB", "TB"]
            human_size = size
            unit_idx = 0
            while human_size > 1024 and unit_idx < len(units) - 1:
                human_size /= 1024
                unit_idx += 1

            return ToolResult(
                success=True,
                data={
                    "path": path,
                    "size_bytes": size,
                    "size_human": f"{human_size:.2f} {units[unit_idx]}",
                },
            )

        except Exception as e:
            return ToolResult(success=False, error=str(e))


class TailLogFile(BaseTool):
    """Tail a log file."""

    name = "tail_log_file"
    description = "Read the last N lines of a log file. Useful for checking recent application logs."
    category = ToolCategory.FILE
    risk_level = RiskLevel.LOW

    async def run(
        self,
        path: str,
        lines: int = 100,
        follow: bool = False,
    ) -> ToolResult:
        try:
            path = validate_path(path)
            
            if not os.path.exists(path):
                return ToolResult(success=False, error=f"File not found: {path}")

            # Use Python implementation for reliability
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                # Read all lines and get last N
                all_lines = f.readlines()
                last_lines = all_lines[-lines:]
                content = "".join(last_lines)

            return ToolResult(
                success=True,
                data={
                    "path": path,
                    "content": content,
                    "lines_returned": len(last_lines),
                    "total_lines": len(all_lines),
                },
            )

        except Exception as e:
            return ToolResult(success=False, error=str(e))


class FindFiles(BaseTool):
    """Find files matching criteria."""

    name = "find_files"
    description = "Find files matching name patterns, size, or modification time criteria."
    category = ToolCategory.FILE
    risk_level = RiskLevel.LOW

    async def run(
        self,
        path: str = ".",
        name_pattern: Optional[str] = None,
        min_size: Optional[int] = None,  # bytes
        max_size: Optional[int] = None,
        modified_within_hours: Optional[int] = None,
        file_type: Optional[str] = None,  # file, directory
        limit: int = 100,
    ) -> ToolResult:
        try:
            import time

            path = validate_path(path)
            results = []
            count = 0

            for root, dirs, files in os.walk(path):
                entries = files + dirs if not file_type else (
                    files if file_type == "file" else dirs
                )
                
                for entry in entries:
                    if count >= limit:
                        break

                    full_path = os.path.join(root, entry)
                    
                    # Name pattern check
                    if name_pattern and not glob.fnmatch.fnmatch(entry, name_pattern):
                        continue

                    try:
                        stat = os.stat(full_path)
                    except OSError:
                        continue

                    # Size checks
                    is_file = os.path.isfile(full_path)
                    if is_file:
                        if min_size and stat.st_size < min_size:
                            continue
                        if max_size and stat.st_size > max_size:
                            continue

                    # Modification time check
                    if modified_within_hours:
                        age_hours = (time.time() - stat.st_mtime) / 3600
                        if age_hours > modified_within_hours:
                            continue

                    results.append({
                        "path": full_path,
                        "name": entry,
                        "size": stat.st_size if is_file else None,
                        "modified": stat.st_mtime,
                        "type": "file" if is_file else "directory",
                    })
                    count += 1

                if count >= limit:
                    break

            return ToolResult(
                success=True,
                data={
                    "matches": results,
                    "total_found": len(results),
                    "search_path": path,
                },
            )

        except Exception as e:
            return ToolResult(success=False, error=str(e))


class CheckDiskSpace(BaseTool):
    """Check disk space and alert if low."""

    name = "check_disk_space"
    description = "Check disk space on all mounted filesystems. Returns alerts for filesystems below threshold."
    category = ToolCategory.SYSTEM
    risk_level = RiskLevel.LOW

    async def run(
        self,
        threshold_percent: float = 90.0,
        paths: Optional[List[str]] = None,
    ) -> ToolResult:
        try:
            import psutil

            if paths:
                partitions = [p for p in psutil.disk_partitions() if p.mountpoint in paths]
            else:
                partitions = psutil.disk_partitions()

            results = []
            alerts = []

            for partition in partitions:
                try:
                    usage = psutil.disk_usage(partition.mountpoint)
                    info = {
                        "device": partition.device,
                        "mountpoint": partition.mountpoint,
                        "fstype": partition.fstype,
                        "total_gb": round(usage.total / (1024**3), 2),
                        "used_gb": round(usage.used / (1024**3), 2),
                        "free_gb": round(usage.free / (1024**3), 2),
                        "percent_used": usage.percent,
                    }
                    results.append(info)

                    if usage.percent >= threshold_percent:
                        alerts.append(
                            f"Disk {partition.mountpoint} is {usage.percent:.1f}% full "
                            f"({info['free_gb']:.1f} GB free)"
                        )

                except PermissionError:
                    continue

            return ToolResult(
                success=True,
                data={
                    "filesystems": results,
                    "alerts": alerts,
                    "has_warnings": len(alerts) > 0,
                },
            )

        except Exception as e:
            return ToolResult(success=False, error=str(e))
