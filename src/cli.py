"""Command-line interface for ITOps AI Agent."""

import asyncio
import json
import sys

import typer
from rich.console import Console
from rich.json import JSON as RichJSON
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from src.agents.it_ops import ITOpsAgent
from src.config import get_settings
from src.models.schemas import AgentRequest
from src.tools.registry import get_registry
from src.utils.logging import configure_logging, get_logger

app = typer.Typer(
    name="itops",
    help="ITOps AI Agent - Command Line Interface",
    add_completion=False,
)
console = Console()
logger = get_logger(__name__)


def print_banner():
    """Print application banner."""
    banner = Text()
    banner.append("ITOps AI Agent\n", style="bold cyan")
    banner.append("Autonomous Agentic AI for IT Operations", style="dim")
    console.print(Panel(banner, expand=False))


@app.command()
def execute(
    query: str = typer.Argument(..., help="The IT operations task to execute"),
    model: str = typer.Option("gpt-4o", "--model", "-m", help="LLM model to use"),
    provider: str = typer.Option("openai", "--provider", "-p", help="LLM provider"),
    max_steps: int = typer.Option(20, "--max-steps", "-s", help="Maximum reasoning steps"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose output"),
    auto_approve: bool = typer.Option(False, "--auto-approve", "-y", help="Auto-approve all actions"),
):
    """Execute an IT operations task."""
    configure_logging()
    print_banner()

    async def run():
        agent = ITOpsAgent()
        
        request = AgentRequest(
            query=query,
            model=model,
            provider=provider,
            max_steps=max_steps,
            auto_approve=auto_approve,
        )

        with console.status("[bold green]Executing task..."):
            response = await agent.execute(request)

        # Display results
        if response.status.value == "completed":
            console.print("\n[bold green]Task completed successfully![/bold green]")
        else:
            console.print(f"\n[bold red]Task failed: {response.error}[/bold red]")

        console.print(f"\n[bold]Result:[/bold]")
        console.print(Panel(response.result or "No result", title="Output"))

        if verbose:
            console.print(f"\n[dim]Steps: {len(response.thought_steps)}[/dim]")
            console.print(f"[dim]Tokens: {response.total_tokens_used}[/dim]")
            console.print(f"[dim]Time: {response.execution_time_seconds:.2f}s[/dim]")

            if response.thought_steps:
                table = Table(title="Execution Steps")
                table.add_column("Step", style="cyan")
                table.add_column("Thought", style="green")
                table.add_column("Tools", style="yellow")

                for step in response.thought_steps:
                    tool_names = ", ".join(t.tool_name for t in step.tool_calls) or "-"
                    table.add_row(
                        str(step.step_number),
                        step.thought[:100] + "..." if len(step.thought) > 100 else step.thought,
                        tool_names,
                    )

                console.print(table)

    asyncio.run(run())


@app.command()
def tools(
    category: str = typer.Option(None, "--category", "-c", help="Filter by category"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show detailed info"),
):
    """List available tools."""
    registry = get_registry()
    
    table = Table(title="Available Tools")
    table.add_column("Name", style="cyan", no_wrap=True)
    table.add_column("Category", style="green")
    table.add_column("Risk", style="yellow")
    table.add_column("Description")

    tools_list = registry.list_tools()
    if category:
        from src.models.enums import ToolCategory
        tools_list = [t for t in tools_list if t.category.value == category]

    for tool in tools_list:
        risk_color = {
            "critical": "red",
            "high": "orange3",
            "medium": "yellow",
            "low": "green",
            "info": "blue",
        }.get(tool.risk_level.value, "white")

        table.add_row(
            tool.name,
            tool.category.value,
            f"[{risk_color}]{tool.risk_level.value}[/{risk_color}]",
            tool.description[:80] + "..." if len(tool.description) > 80 else tool.description,
        )

    console.print(table)
    console.print(f"\n[dim]Total: {len(tools_list)} tools[/dim]")


@app.command()
def health(
    url: str = typer.Option("http://localhost:8000", "--url", "-u", help="API base URL"),
):
    """Check agent health status."""
    import httpx

    async def check():
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(f"{url}/health")
                data = response.json()

                if response.status_code == 200:
                    console.print("[bold green]Agent is healthy[/bold green]")
                    console.print(RichJSON(json.dumps(data, indent=2)))
                else:
                    console.print(f"[bold red]Health check failed: {response.status_code}[/bold red]")

        except Exception as e:
            console.print(f"[bold red]Connection error: {e}[/bold red]")

    asyncio.run(check())


@app.command()
def providers():
    """List configured LLM providers."""
    settings = get_settings()

    table = Table(title="LLM Providers")
    table.add_column("Provider", style="cyan")
    table.add_column("Model", style="green")
    table.add_column("Configured", style="yellow")

    providers_info = [
        ("openai", settings.default_llm_model if settings.default_llm_provider.value == "openai" else "-", bool(settings.llm_providers.openai_api_key)),
        ("anthropic", "claude-3-sonnet", bool(settings.llm_providers.anthropic_api_key)),
        ("google", "gemini-pro", bool(settings.llm_providers.google_api_key)),
        ("azure_openai", settings.default_llm_model if settings.default_llm_provider.value == "azure_openai" else "-", bool(settings.llm_providers.azure_openai_api_key)),
        ("local", settings.llm_providers.local_llm_model, settings.llm_providers.local_llm_enabled),
    ]

    for name, model, configured in providers_info:
        status = "[green]Yes[/green]" if configured else "[red]No[/red]"
        table.add_row(name, model, status)

    console.print(table)
    console.print(f"\n[dim]Default: {settings.default_llm_provider.value} ({settings.default_llm_model})[/dim]")


if __name__ == "__main__":
    app()
