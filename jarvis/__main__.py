"""
JARVIS — Main Entry Point.

Starts the JARVIS AI assistant. Can be run via:
    python -m jarvis
    jarvis (if installed via pip)
"""

from __future__ import annotations

import asyncio
import sys
import io
import uvicorn
from rich.console import Console
from rich.panel import Panel

# Force UTF-8 encoding for Windows terminal
if hasattr(sys.stdout, "encoding") and sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    try:
        if isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

# Suppress Windows asyncio ProactorEventLoop WinError 10054 connection reset noise
if sys.platform == "win32":
    try:
        from asyncio.proactor_events import _ProactorBasePipeTransport
        _orig_call_connection_lost = _ProactorBasePipeTransport._call_connection_lost

        def _patched_call_connection_lost(self, exc=None):
            try:
                _orig_call_connection_lost(self, exc)
            except (ConnectionResetError, OSError):
                pass

        _ProactorBasePipeTransport._call_connection_lost = _patched_call_connection_lost
    except Exception:
        pass

from rich.text import Text

from jarvis.config.constants import APP_NAME, APP_VERSION, APP_DESCRIPTION
from jarvis.config.settings import get_settings
from jarvis.config.logging_config import setup_logging


console = Console()


def print_banner() -> None:
    """Print the JARVIS startup banner."""
    banner = Text()
    banner.append("╔══════════════════════════════════════════════╗\n", style="bold cyan")
    banner.append("║                                              ║\n", style="bold cyan")
    banner.append("║       ", style="bold cyan")
    banner.append("J.A.R.V.I.S.", style="bold white")
    banner.append("                           ║\n", style="bold cyan")
    banner.append("║       ", style="bold cyan")
    banner.append("Just A Rather Very Intelligent System", style="dim white")
    banner.append("  ║\n", style="bold cyan")
    banner.append("║                                              ║\n", style="bold cyan")
    banner.append(f"║       Version {APP_VERSION}", style="bold cyan")
    banner.append(" " * (31 - len(APP_VERSION)), style="bold cyan")
    banner.append("║\n", style="bold cyan")
    banner.append("║                                              ║\n", style="bold cyan")
    banner.append("╚══════════════════════════════════════════════╝", style="bold cyan")

    console.print()
    console.print(banner)
    console.print()


def main() -> None:
    """Main entry point for JARVIS."""
    import os
    import sys
    import threading
    import time

    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("JARVIS.Desktop.Assistant.1.0")
        except Exception:
            pass

    try:
        from jarvis.core.terminal_logger import start_stream_interceptor
        start_stream_interceptor()
    except Exception:
        pass

    from jarvis.config.settings import get_settings
    settings = get_settings()

    # Setup logging
    setup_logging(settings)

    # Print banner
    print_banner()

    # Show configuration summary
    console.print(Panel.fit(
        f"[bold]Environment:[/bold] {settings.jarvis_env.value}\n"
        f"[bold]LLM Provider:[/bold] {settings.llm.primary_provider.value}\n"
        f"[bold]Debug Mode:[/bold] {'[green]ON[/green]' if settings.jarvis_debug else '[red]OFF[/red]'}\n"
        f"[bold]Host:[/bold] http://{settings.jarvis_host}:{settings.jarvis_port}\n"
        f"[bold]Smart Home:[/bold] {'[green]Enabled[/green]' if settings.smart_home.enabled else '[dim]Disabled[/dim]'}\n"
        f"[bold]Voice:[/bold] Wake word = '{settings.voice.wake_word}'",
        title="[bold cyan]Configuration[/bold cyan]",
        border_style="cyan",
    ))

    console.print()
    console.print("[bold green]Starting JARVIS Core & Background Voice Engine...[/bold green]")
    console.print(f"[dim]API docs available at http://{settings.jarvis_host}:{settings.jarvis_port}/docs[/dim]")
    console.print()

    # Check for CLI headless flag
    headless = "--no-gui" in sys.argv or os.environ.get("JARVIS_HEADLESS", "").lower() == "true"

    def run_uvicorn():
        uvicorn.run(
            "jarvis.core.gateway:create_app",
            factory=True,
            host=settings.jarvis_host,
            port=settings.jarvis_port,
            reload=False,
            log_level=settings.jarvis_log_level.lower(),
            ws_ping_interval=20,
            ws_ping_timeout=20,
            access_log=False,
        )

    if headless:
        run_uvicorn()
    else:
        # Start server in background thread
        server_thread = threading.Thread(target=run_uvicorn, daemon=True)
        server_thread.start()

        # Launch native desktop application window & system tray (with splash screen)
        from jarvis.desktop import start_desktop_gui
        start_desktop_gui(url=f"http://{settings.jarvis_host}:{settings.jarvis_port}/")


if __name__ == "__main__":
    main()
