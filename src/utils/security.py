"""Security utilities."""

import os
import re
from pathlib import Path
from typing import Optional


DANGEROUS_COMMANDS = [
    "rm -rf /",
    "mkfs",
    "> /dev/sda",
    "dd if=/dev/zero",
    ":(){ :|:& };:",  # fork bomb
    "chmod -R 777 /",
    "mv / /dev/null",
]


def sanitize_command(command: str) -> str:
    """Sanitize a shell command for security."""
    # Remove null bytes
    command = command.replace("\x00", "")
    
    # Check for dangerous patterns
    cmd_lower = command.lower().strip()
    for dangerous in DANGEROUS_COMMANDS:
        if dangerous.lower() in cmd_lower:
            raise ValueError(f"Dangerous command pattern detected: {dangerous}")
    
    return command


def validate_path(path: str, base_dir: Optional[str] = None) -> str:
    """Validate and sanitize a file path.
    
    Resolves symlinks and ensures path is within allowed base directory.
    """
    # Expand user home
    path = os.path.expanduser(path)
    
    # Resolve to absolute path
    path = os.path.abspath(path)
    
    # Resolve symlinks
    path = os.path.realpath(path)
    
    # Check for path traversal
    if ".." in path.split(os.sep):
        # Double-check it's not a legitimate path with .. that resolves properly
        original = os.path.abspath(os.path.expanduser(path))
        if ".." in original:
            raise ValueError("Path traversal detected")
    
    # If base_dir specified, ensure path is within it
    if base_dir:
        base_dir = os.path.abspath(os.path.expanduser(base_dir))
        if not path.startswith(base_dir):
            raise ValueError(f"Path must be within {base_dir}")
    
    return path


def mask_sensitive_data(data: str, patterns: Optional[list] = None) -> str:
    """Mask sensitive data like passwords, API keys."""
    default_patterns = [
        (r'(password[=:]\s*)\S+', r'\1***'),
        (r'(api[_-]?key[=:]\s*)\S+', r'\1***'),
        (r'(token[=:]\s*)\S+', r'\1***'),
        (r'(secret[=:]\s*)\S+', r'\1***'),
        (r'(authorization[=:]\s*bearer\s+)\S+', r'\1***'),
    ]
    
    patterns = patterns or default_patterns
    
    for pattern, replacement in patterns:
        data = re.sub(pattern, replacement, data, flags=re.IGNORECASE)
    
    return data


def generate_safe_filename(name: str) -> str:
    """Generate a safe filename from a string."""
    # Remove or replace dangerous characters
    safe = re.sub(r'[^a-zA-Z0-9_.-]', '_', name)
    safe = safe.strip('.')  # Don't start/end with dots
    safe = safe[:255]  # Max filename length
    return safe or "unnamed"
