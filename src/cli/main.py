"""Main CLI application for the OS Agent.

This module provides a Typer-based CLI with commands for:
- chat: Interactive and single-shot chat with the agent
- execute: Execute a single command
- server: Server management
- config: Configuration management
"""

import asyncio
import logging
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import print as rprint

from src.graph.agent import run_agent_async
from src.cli.interactive import InteractiveSession

logger = logging.getLogger(__name__)

# Create Typer app
cli = typer.Typer(
    name="os-agent",
    help="Operating System Intelligent Agent for Linux server management",
    add_completion=False,
)

# Create console for rich output
console = Console()


@cli.command()
def chat(
    message: Optional[str] = typer.Argument(
        None,
        help="Message to send to the agent. If not provided, enters interactive mode.",
    ),
    session_id: Optional[str] = typer.Option(
        None,
        "--session", "-s",
        help="Session ID for conversation continuity",
    ),
    server_hostname: Optional[str] = typer.Option(
        None,
        "--host", "-h",
        help="SSH hostname for remote execution",
    ),
    server_port: int = typer.Option(
        22,
        "--port", "-p",
        help="SSH port",
    ),
    server_username: Optional[str] = typer.Option(
        None,
        "--user", "-u",
        help="SSH username",
    ),
    server_ssh_key_path: Optional[str] = typer.Option(
        None,
        "--key", "-k",
        help="Path to SSH private key",
    ),
    auto_confirm: bool = typer.Option(
        False,
        "--yes", "-y",
        help="Auto-confirm risky operations",
    ),
) -> None:
    """Chat with the OS Agent.

    If MESSAGE is provided, sends a single request and displays the result.
    Otherwise, enters interactive mode for continuous conversation.
    """
    if message:
        # Single-shot mode
        asyncio.run(_single_shot(
            message=message,
            session_id=session_id,
            server_hostname=server_hostname,
            server_port=server_port,
            server_username=server_username,
            server_ssh_key_path=server_ssh_key_path,
            auto_confirm=auto_confirm,
        ))
    else:
        # Interactive mode
        session = InteractiveSession(
            server_hostname=server_hostname,
            server_port=server_port,
            server_username=server_username,
            server_ssh_key_path=server_ssh_key_path,
            auto_confirm=auto_confirm,
        )
        asyncio.run(session.run())


async def _single_shot(
    message: str,
    session_id: Optional[str],
    server_hostname: Optional[str],
    server_port: int,
    server_username: Optional[str],
    server_ssh_key_path: Optional[str],
    auto_confirm: bool,
) -> None:
    """Execute a single-shot command.

    Args:
        message: The user message to process
        session_id: Optional session ID
        server_hostname: Optional SSH hostname
        server_port: SSH port
        server_username: Optional SSH username
        server_ssh_key_path: Optional path to SSH key
        auto_confirm: Whether to auto-confirm
    """
    from datetime import datetime
    from uuid import uuid4

    # Generate session ID if not provided
    if session_id is None:
        session_id = str(uuid4())

    # Show request info
    console.print(Panel(f"[bold]{message}[/bold]", title="User Request", border_style="blue"))

    try:
        # Run agent
        result = await run_agent_async(
            message=message,
            session_id=session_id,
            server_hostname=server_hostname,
            server_port=server_port,
            server_username=server_username,
            server_ssh_key_path=server_ssh_key_path,
            auto_confirm=auto_confirm,
        )

        # Display result
        _display_result(result)

        # Exit with appropriate code
        if result.get("error"):
            raise typer.Exit(1)

    except Exception as e:
        console.print(Panel(f"[red]Error: {str(e)}[/red]", title="Error", border_style="red"))
        raise typer.Exit(1)


def _display_result(result: dict) -> None:
    """Display agent result using rich formatting.

    Args:
        result: The agent result dictionary
    """
    # Intent and risk level
    intent = result.get("intent", "unknown")
    risk_level = result.get("risk_level", "UNKNOWN")

    # Risk level styling
    risk_colors = {
        "SAFE": "green",
        "LOW": "blue",
        "MEDIUM": "yellow",
        "HIGH": "orange",
        "CRITICAL": "red",
        "UNKNOWN": "gray",
    }
    risk_color = risk_colors.get(risk_level, "gray")

    # Metadata table
    meta_table = Table(show_header=False, box=None, padding=(0, 1))
    meta_table.add_column("Key", style="dim")
    meta_table.add_column("Value")

    meta_table.add_row("Intent", f"[cyan]{intent}[/cyan]")
    meta_table.add_row("Risk Level", f"[{risk_color}]{risk_level}[/{risk_color}]")

    if result.get("confirmation_required"):
        meta_table.add_row("Confirmation", "[yellow]Required[/yellow]")

    console.print(Panel(meta_table, title="Analysis", border_style="blue"))

    # Response
    response = result.get("final_response", "")
    if response:
        console.print(Panel(response, title="Response", border_style="green"))

    # Tool results
    tool_results = result.get("tool_results", [])
    if tool_results:
        _display_tool_results(tool_results)

    # Error
    if result.get("error"):
        console.print(Panel(f"[red]{result['error']}[/red]", title="Error", border_style="red"))


def _display_tool_results(tool_results: list) -> None:
    """Display tool execution results.

    Args:
        tool_results: List of tool execution dictionaries
    """
    for i, tr in enumerate(tool_results, 1):
        success = tr.get("success", False)
        border_color = "green" if success else "red"

        content = f"""Command: {tr.get('command', 'N/A')}
Exit Code: {tr.get('exit_code', -1)}
Duration: {tr.get('duration_ms', 0)}ms
"""

        if tr.get("stdout"):
            content += f"\n[bold]Stdout:[/bold]\n{tr['stdout']}"

        if tr.get("stderr"):
            content += f"\n[bold]Stderr:[/bold]\n[red]{tr['stderr']}[/red]"

        console.print(Panel(content, title=f"Tool {i}: {tr.get('tool_name', 'unknown')}", border_style=border_color))


@cli.command()
def execute(
    command: str = typer.Argument(..., help="Command to execute"),
    host: Optional[str] = typer.Option(None, "--host", "-h", help="Target hostname"),
    port: int = typer.Option(22, "--port", "-p", help="SSH port"),
    user: Optional[str] = typer.Option(None, "--user", "-u", help="SSH username"),
) -> None:
    """Execute a command directly on a server (bypasses agent).

    This is a convenience command for quick command execution.
    For safety, prefer using the 'chat' command which validates
    operations through the agent.
    """
    if not host:
        console.print("[red]Error: --host is required for execute command[/red]")
        raise typer.Exit(1)

    console.print(f"[yellow]Executing: {command}[/yellow]")
    console.print("[yellow]Note: Direct execution bypasses safety checks. Use 'chat' command for safer operations.[/yellow]")

    # Import here to avoid circular import
    from src.services.ssh import SSHClient

    async def _execute():
        client = SSHClient(
            hostname=host,
            port=port,
            username=user,
        )

        try:
            result = await client.execute_command(command)

            if result["success"]:
                console.print(f"[green]{result['stdout']}[/green]")
            else:
                console.print(f"[red]{result['stderr']}[/red]")
                raise typer.Exit(1)
        finally:
            await client.close()

    asyncio.run(_execute())


# Server sub-command
server_cli = typer.Typer(help="Server management commands")
cli.add_typer(server_cli, name="server")


@server_cli.command("list")
def server_list() -> None:
    """List configured servers."""
    # Placeholder - would load from config/storage
    console.print("[yellow]No servers configured yet[/yellow]")
    console.print("Use 'os-agent server add' to add a server")


@server_cli.command("add")
def server_add(
    hostname: str = typer.Option(..., "--host", "-h", help="Server hostname"),
    username: str = typer.Option(..., "--user", "-u", help="SSH username"),
    port: int = typer.Option(22, "--port", "-p", help="SSH port"),
    key_path: Optional[str] = typer.Option(None, "--key", "-k", help="SSH key path"),
    name: Optional[str] = typer.Option(None, "--name", "-n", help="Friendly name"),
) -> None:
    """Add a new server configuration."""
    # Placeholder - would save to config/storage
    display_name = name or hostname
    console.print(f"[green]Added server: {display_name} ({username}@{hostname}:{port})[/green]")


@server_cli.command("remove")
def server_remove(
    hostname: str = typer.Argument(..., help="Server hostname to remove"),
) -> None:
    """Remove a server configuration."""
    console.print(f"[yellow]Removing server: {hostname}[/yellow]")
    # Placeholder - would remove from config/storage


# Config sub-command
config_cli = typer.Typer(help="Configuration management commands")
cli.add_typer(config_cli, name="config")


@config_cli.command("show")
def config_show() -> None:
    """Show current configuration."""
    # Placeholder - would load from config
    console.print("[yellow]Configuration not yet implemented[/yellow]")


@config_cli.command("set")
def config_set(
    key: str = typer.Argument(..., help="Configuration key"),
    value: str = typer.Argument(..., help="Configuration value"),
) -> None:
    """Set a configuration value."""
    # Placeholder - would save to config
    console.print(f"[green]Set {key} = {value}[/green]")


@config_cli.command("init")
def config_init(
    force: bool = typer.Option(False, "--force", "-f", help="Overwrite existing config"),
) -> None:
    """Initialize configuration file."""
    config_path = Path.home() / ".os-agent" / "config.yaml"

    if config_path.exists() and not force:
        console.print(f"[yellow]Config already exists at {config_path}[/yellow]")
        console.print("Use --force to overwrite")
        raise typer.Exit(1)

    # Create config directory
    config_path.parent.mkdir(parents=True, exist_ok=True)

    # Create default config
    default_config = """# OS Agent Configuration
agent:
  model: gpt-4
  temperature: 0.0
  max_tokens: 2000

safety:
  auto_confirm: false
  risk_threshold: MEDIUM

ssh:
  default_port: 22
  connection_timeout: 30

logging:
  level: INFO
  file: ~/.os-agent/agent.log
"""

    config_path.write_text(default_config)
    console.print(f"[green]Created config at {config_path}[/green]")


@cli.callback()
def main_callback(
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable verbose output"),
    config_file: Optional[str] = typer.Option(
        None,
        "--config",
        "-c",
        help="Path to configuration file",
    ),
) -> None:
    """Global CLI options."""
    if verbose:
        logging.basicConfig(level=logging.DEBUG)
        logger.setLevel(logging.DEBUG)
    else:
        logging.basicConfig(level=logging.INFO)
        logger.setLevel(logging.INFO)

    # Load config if provided
    if config_file:
        # Placeholder - would load config
        pass


__all__ = ["cli"]
