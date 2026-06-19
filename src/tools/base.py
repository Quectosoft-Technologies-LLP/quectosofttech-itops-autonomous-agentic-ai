"""Base tool framework for the ITOps AI Agent."""

import inspect
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Type, get_type_hints

from src.models.enums import RiskLevel, ToolCategory
from src.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ToolParameter:
    """Definition of a tool parameter."""

    name: str
    type: str
    description: str
    required: bool = True
    default: Any = None
    enum: Optional[List[str]] = None


@dataclass
class ToolDefinition:
    """Complete definition of a tool for LLM function calling."""

    name: str
    description: str
    parameters: List[ToolParameter]
    category: ToolCategory
    risk_level: RiskLevel
    requires_approval: bool = False
    long_running: bool = False
    timeout_seconds: int = 60
    examples: List[str] = field(default_factory=list)

    def to_openai_schema(self) -> Dict[str, Any]:
        """Convert to OpenAI function calling schema."""
        properties = {}
        required = []

        for param in self.parameters:
            prop = {
                "type": param.type,
                "description": param.description,
            }
            if param.enum:
                prop["enum"] = param.enum
            if param.default is not None:
                prop["default"] = param.default

            properties[param.name] = prop
            if param.required:
                required.append(param.name)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        }


@dataclass
class ToolResult:
    """Result of tool execution."""

    success: bool
    data: Any = None
    error: Optional[str] = None
    execution_time_ms: float = 0.0
    logs: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "data": self.data,
            "error": self.error,
            "execution_time_ms": self.execution_time_ms,
            "logs": self.logs,
        }


class BaseTool(ABC):
    """Base class for all tools."""

    name: str = ""
    description: str = ""
    category: ToolCategory = ToolCategory.SYSTEM
    risk_level: RiskLevel = RiskLevel.LOW
    requires_approval: bool = False
    long_running: bool = False
    timeout_seconds: int = 60

    def __init__(self):
        self._definition = self._build_definition()
        self._execution_count = 0
        self._error_count = 0

    def _build_definition(self) -> ToolDefinition:
        """Build tool definition from class metadata and run method signature."""
        parameters = []
        
        # Inspect the run method signature
        sig = inspect.signature(self.run)
        type_hints = get_type_hints(self.run)
        
        for param_name, param in sig.parameters.items():
            if param_name == "self":
                continue

            param_type = "string"  # default
            if param_name in type_hints:
                hint = type_hints[param_name]
                if hint == int or hint == Optional[int]:
                    param_type = "integer"
                elif hint == float or hint == Optional[float]:
                    param_type = "number"
                elif hint == bool or hint == Optional[bool]:
                    param_type = "boolean"
                elif hint == list or hint == List or getattr(hint, "__origin__", None) == list:
                    param_type = "array"
                elif hint == dict or hint == Dict or getattr(hint, "__origin__", None) == dict:
                    param_type = "object"

            parameters.append(
                ToolParameter(
                    name=param_name,
                    type=param_type,
                    description=param.annotation if hasattr(param.annotation, "__metadata__") else f"Parameter {param_name}",
                    required=param.default == inspect.Parameter.empty,
                    default=param.default if param.default != inspect.Parameter.empty else None,
                )
            )

        return ToolDefinition(
            name=self.name,
            description=self.description,
            parameters=parameters,
            category=self.category,
            risk_level=self.risk_level,
            requires_approval=self.requires_approval,
            long_running=self.long_running,
            timeout_seconds=self.timeout_seconds,
        )

    @property
    def definition(self) -> ToolDefinition:
        return self._definition

    @abstractmethod
    async def run(self, **kwargs: Any) -> ToolResult:
        """Execute the tool with given parameters."""
        pass

    async def execute(self, **kwargs: Any) -> ToolResult:
        """Execute tool with logging, metrics, and error handling."""
        start_time = time.monotonic()
        self._execution_count += 1

        logger.info(
            "tool_execution_started",
            tool=self.name,
            category=self.category.value,
            parameters={k: v for k, v in kwargs.items() if "password" not in k.lower() and "key" not in k.lower()},
        )

        try:
            result = await self.run(**kwargs)
            result.execution_time_ms = (time.monotonic() - start_time) * 1000
            
            logger.info(
                "tool_execution_completed",
                tool=self.name,
                success=result.success,
                execution_time_ms=result.execution_time_ms,
            )
            
            return result

        except Exception as e:
            self._error_count += 1
            execution_time_ms = (time.monotonic() - start_time) * 1000
            
            logger.error(
                "tool_execution_failed",
                tool=self.name,
                error=str(e),
                execution_time_ms=execution_time_ms,
            )
            
            return ToolResult(
                success=False,
                error=str(e),
                execution_time_ms=execution_time_ms,
                logs=[f"Error: {str(e)}"],
            )

    def get_stats(self) -> Dict[str, Any]:
        """Get tool execution statistics."""
        return {
            "tool": self.name,
            "executions": self._execution_count,
            "errors": self._error_count,
            "error_rate": self._error_count / max(self._execution_count, 1),
        }

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name}, category={self.category.value})"


class ToolRegistry:
    """Registry for all available tools."""

    def __init__(self):
        self._tools: Dict[str, BaseTool] = {}
        self._by_category: Dict[ToolCategory, List[str]] = {}

    def register(self, tool: BaseTool) -> None:
        """Register a tool."""
        self._tools[tool.name] = tool
        
        if tool.category not in self._by_category:
            self._by_category[tool.category] = []
        if tool.name not in self._by_category[tool.category]:
            self._by_category[tool.category].append(tool.name)

        logger.info(f"Registered tool: {tool.name} ({tool.category.value})")

    def register_many(self, tools: List[BaseTool]) -> None:
        """Register multiple tools."""
        for tool in tools:
            self.register(tool)

    def get(self, name: str) -> Optional[BaseTool]:
        """Get a tool by name."""
        return self._tools.get(name)

    def list_tools(
        self,
        category: Optional[ToolCategory] = None,
        include_risk_levels: Optional[List[RiskLevel]] = None,
    ) -> List[BaseTool]:
        """List tools with optional filtering."""
        tools = list(self._tools.values())
        
        if category:
            tool_names = self._by_category.get(category, [])
            tools = [self._tools[name] for name in tool_names if name in self._tools]
        
        if include_risk_levels:
            tools = [t for t in tools if t.risk_level in include_risk_levels]
        
        return tools

    def get_tool_schemas(self, category: Optional[ToolCategory] = None) -> List[Dict[str, Any]]:
        """Get OpenAI-compatible schemas for all tools."""
        tools = self.list_tools(category=category)
        return [t.definition.to_openai_schema() for t in tools]

    def get_requiring_approval(self) -> List[str]:
        """Get names of tools that require approval."""
        return [name for name, tool in self._tools.items() if tool.requires_approval]

    def get_stats(self) -> Dict[str, Dict[str, Any]]:
        """Get statistics for all tools."""
        return {name: tool.get_stats() for name, tool in self._tools.items()}

    def __contains__(self, name: str) -> bool:
        return name in self._tools

    def __len__(self) -> int:
        return len(self._tools)
