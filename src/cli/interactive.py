"""Interactive session for the OS Agent CLI.

This module provides an interactive REPL-style session for continuous
conversation with the agent.
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional
from uuid import uuid4

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import print as rprint
from rich.markdown import Markdown

from src.graph.agent import run_agent_async

logger = logging.getLogger(__name__)


class InteractiveSession:
    """Interactive session for agent conversation.

    Provides a REPL-style interface for continuous conversation
    with the OS Agent, including:
    - Session persistence
    - Command history (if readline available)
    - Rich formatting of responses
    - Exit handling
    """

    def __init__(
        self,
        server_hostname: Optional[str] = None,
        server_port: int = 22,
        server_username: Optional[str] = None,
        server_ssh_key_path: Optional[str] = None,
        auto_confirm: bool = False,
    ) -> None:
        """Initialize the interactive session.

        Args:
            server_hostname: Optional SSH hostname for remote execution
            server_port: SSH port
            server_username: Optional SSH username
            server_ssh_key_path: Optional path to SSH private key
            auto_confirm: Whether to auto-confirm risky operations
        """
        self.console = Console()
        self.session_id = str(uuid4())
        self.server_hostname = server_hostname
        self.server_port = server_port
        self.server_username = server_username
        self.server_ssh_key_path = server_ssh_key_path
        self.auto_confirm = auto_confirm

        # Session state
        self.message_count = 0
        self.start_time = datetime.now()

    async def run(self) -> None:
        """Run the interactive session.

        Displays a welcome message and enters a loop of
        reading user input and displaying agent responses.
        """
        self._show_welcome()

        while True:
            try:
                # Get user input
                user_input = await self._get_input()

                if not user_input:
                    continue

                # Handle exit commands
                if user_input.lower() in ("exit", "quit", "q"):
                    self._show_goodbye()
                    break

                # Handle clear command
                if user_input.lower() == "clear":
                    self.console.clear()
                    continue

                # Handle session info command
                if user_input.lower() in ("info", "session"):
                    self._show_session_info()
                    continue

                # Process the message
                await self._process_message(user_input)

            except KeyboardInterrupt:
                self.console.print("\n[yellow]Use 'exit' or 'quit' to end the session[/yellow]")
            except EOFError:
                self._show_goodbye()
                break

    async def _get_input(self) -> str:
        """Get input from the user.

        Returns:
            The user's input string
        """
        self.message_count += 1
        prompt = f"[bold blue][{self.message_count}][/bold blue] [dim]You:[/dim] "

        # In a real implementation, use prompt_toolkit for better input handling
        self.console.print(prompt, end="")
        return input().strip()

    async def _process_message(self, message: str) -> None:
        """Process a user message through the agent.

        Args:
            message: The user's message
        """
        # Show that we're processing
        with self.console.status("[bold yellow]Processing...[/bold yellow]"):
            try:
                result = await run_agent_async(
                    message=message,
                    session_id=self.session_id,
                    server_hostname=self.server_hostname,
                    server_port=self.server_port,
                    server_username=self.server_username,
                    server_ssh_key_path=self.server_ssh_key_path,
                    auto_confirm=self.auto_confirm,
                )
            except Exception as e:
                self.console.print(Panel(f"[red]Error: {str(e)}[/red]", title="Error", border_style="red"))
                return

        # Display the result
        self._display_result(result)

    def _display_result(self, result: dict) -> None:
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
        meta_table.add_row("Risk", f"[{risk_color}]{risk_level}[/{risk_color}]")

        if result.get("confirmation_required"):
            meta_table.add_row("Confirmation", "[yellow]Required[/yellow]")

        self.console.print(Panel(meta_table, title="Analysis", border_style="blue"))

        # Response
        response = result.get("final_response", "")
        if response:
            self.console.print(Panel(response, title="Agent", border_style="green"))

        # Tool results
        tool_results = result.get("tool_results", [])
        if tool_results:
            self._display_tool_results(tool_results)

        # Error
        if result.get("error"):
            self.console.print(Panel(f"[red]{result['error']}[/red]", title="Error", border_style="red"))

    def _display_tool_results(self, tool_results: list) -> None:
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

            self.console.print(Panel(content, title=f"Tool {i}: {tr.get('tool_name', 'unknown')}", border_style=border_color))

    def _show_welcome(self) -> None:
        """Display welcome message."""
        welcome_text = """Welcome to the [bold green]OS Agent[/bold green] interactive session!

Type your requests in natural language. The agent will:
- Understand your intent
- Assess the risk level
- Execute the operation safely
- Explain the results

[dim]Commands:[/dim]
  [cyan]exit[/cyan], [cyan]quit[/cyan], [cyan]q[/cyan]  - End the session
  [cyan]clear[/cyan]                     - Clear the screen
  [cyan]info[/cyan], [cyan]session[/cyan]         - Show session information
"""

        self.console.print(Panel(welcome_text, title="[bold green]OS Agent[/bold green]", border_style="green"))

        if self.server_hostname:
            self.console.print(f"[dim]Connected to: {self.server_hostname}:{self.server_port}[/dim]")

        self.console.print(f"[dim]Session ID: {self.session_id}[/dim]\n")

    def _show_goodbye(self) -> None:
        """Display goodbye message."""
        duration = datetime.now() - self.start_time

        goodbye_text = f"""Session ended.
Duration: {duration.seconds}s
Messages: {self.message_count}
Session ID: {self.session_id}
"""

        self.console.print(Panel(goodbye_text, title="Goodbye!", border_style="blue"))

    def _show_session_info(self) -> None:
        """Display session information."""
        duration = datetime.now() - self.start_time

        info_table = Table(title="Session Information", show_header=True)
        info_table.add_column("Property", style="cyan")
        info_table.add_column("Value")

        info_table.add_row("Session ID", self.session_id)
        info_table.add_row("Started", self.start_time.strftime("%Y-%m-%d %H:%M:%S"))
        info_table.add_row("Duration", f"{duration.seconds}s")
        info_table.add_row("Messages", str(self.message_count))

        if self.server_hostname:
            info_table.add_row("Server Host", f"{self.server_hostname}:{self.server_port}")
            info_table.add_row("Server User", self.server_username or "N/A")

        info_table.add_row("Auto Confirm", "Yes" if self.auto_confirm else "No")

        self.console.print(info_table)


__all__ = ["InteractiveSession"]
