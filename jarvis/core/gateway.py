"""
JARVIS — API Gateway.

FastAPI application serving as the central hub for all JARVIS subsystems.
Provides REST endpoints, WebSocket connections, and middleware.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any

import orjson
import structlog
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse, FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
import os
import sys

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

from jarvis.config.constants import (
    API_PREFIX,
    APP_DESCRIPTION,
    APP_NAME,
    APP_VERSION,
    CORS_ALLOWED_ORIGINS,
    WS_PATH,
)
from jarvis.config.settings import get_settings

logger = structlog.get_logger(__name__)
_CHAT_MODEL_CHOICES = {"qwen", "ollama"}



# ─── WebSocket Connection Manager ───────────────────────────────


class ConnectionManager:
    """
    Manages active WebSocket connections.

    Supports broadcasting events to all connected clients
    and sending targeted messages to specific connections.
    """

    def __init__(self) -> None:
        self._connections: dict[str, WebSocket] = {}
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> str:
        """Accept a WebSocket connection and return its ID."""
        await websocket.accept()
        conn_id = str(uuid.uuid4())
        async with self._lock:
            self._connections[conn_id] = websocket
        logger.info("websocket_connected", conn_id=conn_id, total=len(self._connections))
        return conn_id

    async def disconnect(self, conn_id: str) -> None:
        """Remove a WebSocket connection."""
        async with self._lock:
            self._connections.pop(conn_id, None)
        logger.info("websocket_disconnected", conn_id=conn_id, total=len(self._connections))

    async def send(self, conn_id: str, data: dict[str, Any]) -> None:
        """Send a message to a specific connection."""
        ws = self._connections.get(conn_id)
        if ws:
            try:
                await ws.send_json(data)
            except Exception:
                await self.disconnect(conn_id)

    async def broadcast(self, data: dict[str, Any]) -> None:
        """Broadcast a message to all connected clients."""
        disconnected: list[str] = []
        async with self._lock:
            connections = dict(self._connections)

        for conn_id, ws in connections.items():
            try:
                await ws.send_json(data)
            except Exception:
                disconnected.append(conn_id)

        for conn_id in disconnected:
            await self.disconnect(conn_id)

    @property
    def active_count(self) -> int:
        """Number of active connections."""
        return len(self._connections)


# Singleton connection manager
ws_manager = ConnectionManager()


# ─── Application Lifecycle ──────────────────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan handler.

    Initializes all subsystems on startup and gracefully
    shuts them down on application exit.
    """
    from jarvis.core.lifecycle import startup, shutdown

    logger.info("jarvis_starting", version=APP_VERSION)
    start_time = time.monotonic()

    try:
        await startup(app)
        elapsed = time.monotonic() - start_time
        logger.info("jarvis_ready", startup_seconds=round(elapsed, 2))
        yield
    finally:
        logger.info("jarvis_shutting_down")
        await shutdown(app)
        logger.info("jarvis_stopped")


# ─── FastAPI Application ────────────────────────────────────────


def create_app() -> FastAPI:
    """
    Create and configure the FastAPI application.

    Returns:
        Configured FastAPI application instance.
    """
    settings = get_settings()

    app = FastAPI(
        title=APP_NAME,
        description=APP_DESCRIPTION,
        version=APP_VERSION,
        lifespan=lifespan,
        default_response_class=ORJSONResponse,
        docs_url="/docs" if settings.is_development else None,
        redoc_url="/redoc" if settings.is_development else None,
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ALLOWED_ORIGINS,
        allow_origin_regex=r"^(chrome-extension|opera)://.*$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Store settings and manager in app state
    app.state.settings = settings
    app.state.ws_manager = ws_manager

    # ─── Frontend UI Static Serving ──────────────────────────
    base_ui = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "ui", "notion-buddy-chat-main"))
    dist_dir = os.path.join(base_ui, "dist")
    assets_dir = os.path.join(dist_dir, "assets")

    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")
    elif os.path.exists(dist_dir):
        app.mount("/assets", StaticFiles(directory=dist_dir), name="assets")

    cont_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "cont"))
    if os.path.exists(cont_dir):
        app.mount("/cont", StaticFiles(directory=cont_dir), name="cont")

    ui_index_path = os.path.join(dist_dir, "index.html")

    @app.get("/", tags=["UI"])
    @app.get("/app", tags=["UI"])
    async def serve_ui():
        """Serve the Notion-Buddy JARVIS Chat UI."""
        if os.path.exists(ui_index_path):
            return FileResponse(ui_index_path)

        return {"status": "ok", "message": "JARVIS API backend active. Build UI to enable web view."}

    # ─── Health & System ─────────────────────────────────────

    @app.get(f"{API_PREFIX}/system/health", tags=["System"])
    async def health_check() -> dict[str, Any]:
        """System health check endpoint."""
        from jarvis.core.service_registry import registry

        return {
            "status": "healthy",
            "version": APP_VERSION,
            "uptime_seconds": time.monotonic() - app.state.start_time,
            "services": registry.health_report(),
            "websocket_connections": ws_manager.active_count,
        }

    @app.get(f"{API_PREFIX}/system/metrics", tags=["System"])
    async def system_metrics() -> dict[str, Any]:
        """System performance metrics."""
        import psutil  # type: ignore[import-untyped]

        return {
            "cpu_percent": psutil.cpu_percent(interval=0.1),
            "memory": {
                "total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
                "used_gb": round(psutil.virtual_memory().used / (1024**3), 2),
                "percent": psutil.virtual_memory().percent,
            },
            "disk": {
                "total_gb": round(psutil.disk_usage("/").total / (1024**3), 2),
                "used_gb": round(psutil.disk_usage("/").used / (1024**3), 2),
                "percent": psutil.disk_usage("/").percent,
            },
        }

    @app.post(f"{API_PREFIX}/system/shutdown", tags=["System"])
    async def system_shutdown() -> dict[str, Any]:
        """Trigger graceful system shutdown."""
        import os
        import signal

        logger.info("system_shutdown_endpoint_called")

        def _trigger():
            os.kill(os.getpid(), signal.SIGINT)

        loop = asyncio.get_running_loop()
        loop.call_later(0.5, _trigger)
        return {"status": "shutdown_initiated", "message": "JARVIS process shutting down gracefully."}

    @app.get(f"{API_PREFIX}/system/preferences", tags=["System"])
    async def get_preferences() -> dict[str, Any]:
        """Get user settings and theme preference."""
        from jarvis.config.preferences import get_user_preferences
        return get_user_preferences()

    @app.post(f"{API_PREFIX}/system/preferences", tags=["System"])
    async def set_preferences(request: dict[str, Any]) -> dict[str, Any]:
        """Update user settings and theme preference."""
        from jarvis.config.preferences import save_user_preferences
        save_user_preferences(request)
        return {"status": "success", "preferences": request}

    @app.post(f"{API_PREFIX}/system/clear-data", tags=["System"])
    async def clear_system_data() -> dict[str, Any]:
        """Wipe all user data, database tables, memories, and reset preferences to defaults."""
        from jarvis.config.preferences import clear_all_user_data
        clear_all_user_data()

        try:
            from jarvis.db.session import drop_tables, create_tables, ensure_db_initialized
            await ensure_db_initialized()
            await drop_tables()
            await create_tables()
        except Exception as e:
            logger.error("failed_clearing_db_tables", error=str(e))

        try:
            from jarvis.memory.short_term import ShortTermMemory
            ShortTermMemory().clear()
        except Exception:
            pass

        return {
            "status": "success",
            "message": "All conversations, memory, preferences, and database records have been completely cleared."
        }

    # ─── Terminal Logs & Execution ───────────────────────────

    @app.get(f"{API_PREFIX}/terminal/logs", tags=["Terminal"])
    async def get_terminal_logs_endpoint() -> dict[str, Any]:
        """Get real-time terminal execution logs of commands run by JARVIS."""
        from jarvis.core.terminal_logger import get_terminal_logs
        return {"logs": get_terminal_logs()}

    @app.post(f"{API_PREFIX}/terminal/execute", tags=["Terminal"])
    async def execute_terminal_command(request: dict[str, Any]) -> dict[str, Any]:
        """Execute a manual terminal command on the host system."""
        command = request.get("command", "").strip()
        if not command:
            return {"error": "Command is required"}

        from jarvis.tools.shell import run_command
        output = await run_command(command=command)
        return {"command": command, "output": output}

    @app.delete(f"{API_PREFIX}/terminal/logs", tags=["Terminal"])
    async def clear_terminal_logs_endpoint() -> dict[str, Any]:
        """Clear terminal execution history logs."""
        from jarvis.core.terminal_logger import clear_terminal_logs
        clear_terminal_logs()
        return {"status": "success", "message": "Terminal logs cleared"}

    # ─── Chat ────────────────────────────────────────────────



    @app.post(f"{API_PREFIX}/chat", tags=["Chat"])
    async def chat(message: dict[str, Any]) -> dict[str, Any]:
        """
        Send a chat message and get a response.

        Body: { "content": "...", "conversation_id": "optional-uuid",
                "model": "qwen" | "ollama" }

        The model selector applies only to typed chat. Voice requests call the
        reasoner directly with the configured Qwen model.
        """
        content = message.get("content", "")
        conversation_id = message.get("conversation_id")
        model_choice = message.get("model", "qwen")

        if not content:
            return {"error": "Message content is required"}
        if model_choice not in _CHAT_MODEL_CHOICES:
            return {"error": "Model must be either 'qwen' or 'ollama'"}

        settings = get_settings()
        selected_model = (
            settings.llm.qwen_model
            if model_choice == "qwen"
            else settings.llm.ollama_model
        )


        # Process through the intelligence pipeline
        from jarvis.intelligence.reasoner import process_message

        result = await process_message(
            content=content,
            conversation_id=conversation_id,
            model=selected_model,
        )

        return {
            "response": result.get("response", ""),
            "conversation_id": result.get("conversation_id"),
            "tools_used": result.get("tools_used", []),
            "model": result.get("model", selected_model),
        }

    @app.get(f"{API_PREFIX}/chat/conversations", tags=["Chat"])
    async def list_conversations(
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        """List recent conversations."""
        from jarvis.memory.long_term import LongTermMemory

        ltm = LongTermMemory()
        conversations = await ltm.list_conversations(limit=limit, offset=offset)
        return {"conversations": conversations, "total": len(conversations)}

    @app.get(f"{API_PREFIX}/chat/conversations/{{conversation_id}}", tags=["Chat"])
    async def get_conversation(conversation_id: str) -> dict[str, Any]:
        """Get a specific conversation with messages."""
        from jarvis.memory.long_term import LongTermMemory

        ltm = LongTermMemory()
        conversation = await ltm.get_conversation(conversation_id)
        return conversation or {"error": "Conversation not found"}

    @app.delete(f"{API_PREFIX}/chat/conversations/{{conversation_id}}", tags=["Chat"])
    async def delete_conversation(conversation_id: str) -> dict[str, Any]:
        """Delete a specific conversation."""
        from jarvis.memory.long_term import LongTermMemory

        ltm = LongTermMemory()
        deleted = await ltm.delete_conversation(conversation_id)
        if deleted:
            return {"status": "success", "message": "Conversation deleted", "conversation_id": conversation_id}
        return {"status": "error", "message": "Conversation not found or could not be deleted"}

    # ─── Voice ───────────────────────────────────────────────

    @app.get(f"{API_PREFIX}/voice/status", tags=["Voice"])
    async def voice_status() -> dict[str, Any]:
        """Get voice system status."""
        return {
            "wake_word_active": getattr(app.state, "wake_word_active", False),
            "listening": getattr(app.state, "listening", False),
            "speaking": getattr(app.state, "speaking", False),
        }

    @app.get(f"{API_PREFIX}/voice/models", tags=["Voice"])
    async def voice_models() -> dict[str, Any]:
        """Get list of downloaded TTS voice models."""
        from jarvis.config.settings import get_settings
        settings = get_settings()
        model_dir = settings.data_path / "models" / "tts"
        downloaded = []
        if model_dir.exists():
            downloaded = [f.stem for f in model_dir.glob("*.onnx")]
        return {"downloaded": downloaded}

    @app.post(f"{API_PREFIX}/voice/tts", tags=["Voice"])
    async def text_to_speech(request: dict[str, Any]) -> dict[str, Any]:
        """Generate speech from text."""
        text = request.get("text", "")
        voice_mode = request.get("mode", "neutral")

        if not text:
            return {"error": "Text is required"}

        from jarvis.voice.tts import speak

        await speak(text, mode=voice_mode)
        return {"status": "speaking", "text": text, "mode": voice_mode}

    # ─── Memory ──────────────────────────────────────────────

    @app.post(f"{API_PREFIX}/memory/search", tags=["Memory"])
    async def memory_search(request: dict[str, Any]) -> dict[str, Any]:
        """Search memory semantically."""
        query = request.get("query", "")
        limit = request.get("limit", 10)

        if not query:
            return {"error": "Query is required"}

        from jarvis.memory.manager import MemoryManager

        manager = MemoryManager()
        results = await manager.recall(query=query, limit=limit)
        return {"results": results, "query": query}

    @app.get(f"{API_PREFIX}/memory/facts", tags=["Memory"])
    async def list_facts(
        category: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        """List stored facts."""
        from jarvis.memory.long_term import LongTermMemory

        ltm = LongTermMemory()
        facts = await ltm.list_facts(category=category, limit=limit)
        return {"facts": facts}

    @app.get(f"{API_PREFIX}/memory/profile", tags=["Memory"])
    async def get_profile() -> dict[str, Any]:
        """Get user profile."""
        from jarvis.memory.user_profile import UserProfileMemory

        profile = UserProfileMemory()
        return await profile.get_profile()

    # ─── Agents ──────────────────────────────────────────────

    @app.get(f"{API_PREFIX}/agents", tags=["Agents"])
    async def list_agents() -> dict[str, Any]:
        """List available agents and their status."""
        from jarvis.agents.agent_registry import agent_registry

        return {"agents": agent_registry.list_agents()}

    @app.post(f"{API_PREFIX}/agents/{{agent_name}}/execute", tags=["Agents"])
    async def execute_agent(
        agent_name: str,
        task: dict[str, Any],
    ) -> dict[str, Any]:
        """Execute a task with a specific agent."""
        from jarvis.agents.agent_registry import agent_registry

        agent = agent_registry.get_agent(agent_name)
        if not agent:
            return {"error": f"Agent '{agent_name}' not found"}

        result = await agent.execute(task)
        return {"agent": agent_name, "result": result}

    # ─── Goals ───────────────────────────────────────────────

    @app.post(f"{API_PREFIX}/goals", tags=["Goals"])
    async def create_goal(goal: dict[str, Any]) -> dict[str, Any]:
        """Create a new goal."""
        from jarvis.intelligence.planner import create_goal

        result = await create_goal(goal)
        return result

    @app.get(f"{API_PREFIX}/goals", tags=["Goals"])
    async def list_goals(
        status: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        """List goals."""
        from jarvis.intelligence.planner import list_goals

        goals = await list_goals(status=status, limit=limit)
        return {"goals": goals}

    # ─── Vision ──────────────────────────────────────────────

    @app.post(f"{API_PREFIX}/vision/capture", tags=["Vision"])
    async def vision_capture(request: dict[str, Any]) -> dict[str, Any]:
        """Capture and analyze screen or camera."""
        source = request.get("source", "screen")  # 'screen' or 'camera'
        from jarvis.vision.scene_describer import describe_scene

        description = await describe_scene(source=source)
        return {"source": source, "description": description}

    # ─── Computer Control ────────────────────────────────────

    @app.post(f"{API_PREFIX}/computer/execute", tags=["Computer"])
    async def computer_execute(action: dict[str, Any]) -> dict[str, Any]:
        """Execute a computer control action."""
        action_type = action.get("type", "")

        if not action_type:
            return {"error": "Action type is required"}

        # Route to appropriate controller
        from jarvis.computer import mouse, keyboard, app_launcher

        handlers = {
            "click": mouse.click,
            "type": keyboard.type_text,
            "hotkey": keyboard.hotkey,
            "launch": app_launcher.launch,
        }

        handler = handlers.get(action_type)
        if not handler:
            return {"error": f"Unknown action type: {action_type}"}

        result = await handler(**action.get("params", {}))
        return {"action": action_type, "result": result}

    @app.get(f"{API_PREFIX}/computer/background-tabs/next", tags=["Computer"])
    async def get_background_tab_urls() -> dict[str, list[str]]:
        """Return URLs for the local Opera GX background-tab extension."""
        from jarvis.computer.background_tabs import background_tabs

        return {"urls": await background_tabs.take_pending()}

    @app.get(f"{API_PREFIX}/computer/processes", tags=["Computer"])
    async def list_processes(limit: int = 50) -> dict[str, Any]:
        """List running processes."""
        from jarvis.computer.process_manager import list_processes

        processes = await list_processes(limit=limit)
        return {"processes": processes}

    # ─── Smart Home ──────────────────────────────────────────

    @app.get(f"{API_PREFIX}/home/devices", tags=["Smart Home"])
    async def list_home_devices() -> dict[str, Any]:
        """List smart home devices."""
        settings = get_settings()
        if not settings.smart_home.enabled and not settings.google_home.enabled:
            return {"error": "Smart home integration is not enabled"}

        from jarvis.smart_home.device_manager import DeviceManager

        dm = DeviceManager()
        devices = await dm.list_devices()
        return {"devices": devices}

    @app.get(f"{API_PREFIX}/home/google/auth", tags=["Smart Home"])
    async def google_home_auth() -> dict[str, Any]:
        """Get Google Home OAuth authorization URL."""
        from jarvis.smart_home.google_home import GoogleHomeClient
        gh = GoogleHomeClient()
        try:
            url = await gh.get_authorization_url()
            return {"authorization_url": url}
        except Exception as e:
            return {"error": str(e)}

    @app.get(f"{API_PREFIX}/home/google/auth/callback", tags=["Smart Home"])
    async def google_home_auth_callback(code: str) -> dict[str, Any]:
        """OAuth callback endpoint to exchange code for token."""
        from jarvis.smart_home.google_home import GoogleHomeClient
        gh = GoogleHomeClient()
        success = await gh.save_auth_code(code)
        if success:
            from fastapi.responses import HTMLResponse
            html_content = """
            <html>
                <head>
                    <title>Google Home Authorized</title>
                    <style>
                        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; text-align: center; padding: 50px; background-color: #f7f9fa; color: #333; }
                        .card { background: white; padding: 40px; border-radius: 12px; box-shadow: 0 4px 12px rgba(0,0,0,0.05); display: inline-block; max-width: 400px; }
                        h1 { color: #1a73e8; margin-bottom: 10px; }
                        p { font-size: 16px; line-height: 1.5; color: #5f6368; }
                        .success-icon { font-size: 48px; color: #34a853; margin-bottom: 20px; }
                    </style>
                </head>
                <body>
                    <div class="card">
                        <div class="success-icon">✓</div>
                        <h1>Authorized!</h1>
                        <p>JARVIS has successfully connected to your Google Home / Assistant account.</p>
                        <p>You can close this tab and return to JARVIS.</p>
                    </div>
                </body>
            </html>
            """
            return HTMLResponse(content=html_content, status_code=200) # type: ignore
        return {"error": "Failed to exchange auth token"}

    @app.post(f"{API_PREFIX}/home/google/command", tags=["Smart Home"])
    async def google_home_command(request: dict[str, Any]) -> dict[str, Any]:
        """Execute a conversational command via Google Assistant."""
        command = request.get("command", "")
        if not command:
            return {"error": "Command is required"}

        from jarvis.smart_home.google_home import GoogleHomeClient
        gh = GoogleHomeClient()
        await gh.connect()
        response = await gh.send_command(command)
        return {"response": response}

    # ─── Notes ───────────────────────────────────────────────

    @app.get(f"{API_PREFIX}/notes", tags=["Notes"])
    async def get_notes(limit: int = 50, note_type: str | None = None) -> dict[str, Any]:
        """Get list of notes."""
        from jarvis.db.session import get_readonly_session
        from jarvis.db.models import Note
        from sqlalchemy import select

        async with get_readonly_session() as session:
            stmt = select(Note)
            if note_type:
                stmt = stmt.where(Note.note_type == note_type)
            stmt = stmt.order_by(Note.created_at.desc()).limit(limit)
            result = await session.execute(stmt)
            notes = result.scalars().all()
            return {
                "notes": [
                    {
                        "id": str(n.id),
                        "title": n.title,
                        "content": n.content,
                        "note_type": n.note_type,
                        "project_id": str(n.project_id) if n.project_id else None,
                        "created_at": n.created_at.isoformat() if n.created_at else None,
                        "updated_at": n.updated_at.isoformat() if n.updated_at else None,
                    }
                    for n in notes
                ]
            }

    @app.post(f"{API_PREFIX}/notes", tags=["Notes"])
    async def create_note_endpoint(note_data: dict[str, Any]) -> dict[str, Any]:
        """Create a new note."""
        from jarvis.db.session import get_session
        from jarvis.db.models import Note
        import uuid

        title = note_data.get("title", "Untitled Note")
        content = note_data.get("content", "")
        note_type = note_data.get("note_type", "quick")
        project_id = note_data.get("project_id")

        async with get_session() as session:
            note = Note(
                title=title,
                content=content,
                note_type=note_type,
                project_id=uuid.UUID(project_id) if project_id else None
            )
            session.add(note)
            await session.flush()
            return {
                "id": str(note.id),
                "title": note.title,
                "note_type": note.note_type,
            }

    # ─── Projects ────────────────────────────────────────────

    @app.get(f"{API_PREFIX}/projects", tags=["Projects"])
    async def get_projects(limit: int = 50) -> dict[str, Any]:
        """Get list of projects."""
        from jarvis.db.session import get_readonly_session
        from jarvis.db.models import Project
        from sqlalchemy import select

        async with get_readonly_session() as session:
            stmt = select(Project).order_by(Project.created_at.desc()).limit(limit)
            result = await session.execute(stmt)
            projects = result.scalars().all()
            return {
                "projects": [
                    {
                        "id": str(p.id),
                        "name": p.name,
                        "description": p.description,
                        "deadline": p.deadline.isoformat() if p.deadline else None,
                        "progress": p.progress,
                        "status": p.status,
                        "files": p.files,
                        "milestones": p.milestones,
                        "created_at": p.created_at.isoformat() if p.created_at else None,
                    }
                    for p in projects
                ]
            }

    @app.post(f"{API_PREFIX}/projects", tags=["Projects"])
    async def create_project_endpoint(project_data: dict[str, Any]) -> dict[str, Any]:
        """Create a new project."""
        from jarvis.db.session import get_session
        from jarvis.db.models import Project
        from datetime import datetime

        name = project_data.get("name", "")
        description = project_data.get("description")
        deadline = project_data.get("deadline")
        
        parsed_deadline = None
        if deadline:
            try:
                parsed_deadline = datetime.fromisoformat(deadline)
            except ValueError:
                pass

        async with get_session() as session:
            project = Project(
                name=name,
                description=description,
                deadline=parsed_deadline,
                status="active"
            )
            session.add(project)
            await session.flush()
            return {
                "id": str(project.id),
                "name": project.name,
                "status": project.status,
            }

    @app.put(f"{API_PREFIX}/projects/{{project_id}}", tags=["Projects"])
    async def update_project_endpoint(project_id: str, project_data: dict[str, Any]) -> dict[str, Any]:
        """Update a specific project by ID."""
        from jarvis.db.session import get_session
        from jarvis.db.models import Project
        from sqlalchemy import select
        from datetime import datetime
        import uuid

        try:
            async with get_session() as session:
                stmt = select(Project).where(Project.id == uuid.UUID(project_id))
                result = await session.execute(stmt)
                project = result.scalar_one_or_none()
                if not project:
                    return {"error": f"Project '{project_id}' not found"}

                if "name" in project_data and project_data["name"]:
                    project.name = project_data["name"]
                if "description" in project_data:
                    project.description = project_data["description"]
                if "status" in project_data:
                    project.status = project_data["status"]
                if "progress" in project_data:
                    project.progress = float(project_data["progress"])
                if "deadline" in project_data:
                    dl = project_data["deadline"]
                    if dl:
                        try:
                            project.deadline = datetime.fromisoformat(dl)
                        except ValueError:
                            pass
                    else:
                        project.deadline = None
                if "milestones" in project_data:
                    project.milestones = project_data["milestones"]

                await session.flush()
                return {
                    "id": str(project.id),
                    "name": project.name,
                    "description": project.description,
                    "status": project.status,
                    "progress": project.progress,
                    "deadline": project.deadline.isoformat() if project.deadline else None,
                    "milestones": project.milestones,
                }
        except Exception as e:
            return {"error": str(e)}

    @app.delete(f"{API_PREFIX}/projects/{{project_id}}", tags=["Projects"])
    async def delete_project_endpoint(project_id: str) -> dict[str, Any]:
        """Delete a specific project by ID."""
        from jarvis.db.session import get_session
        from jarvis.db.models import Project
        from sqlalchemy import select
        import uuid

        try:
            async with get_session() as session:
                stmt = select(Project).where(Project.id == uuid.UUID(project_id))
                result = await session.execute(stmt)
                project = result.scalar_one_or_none()
                if not project:
                    return {"error": f"Project '{project_id}' not found"}

                name = project.name
                await session.delete(project)
                return {"status": "success", "message": f"Successfully deleted project '{name}'"}
        except Exception as e:
            return {"error": str(e)}

    @app.delete(f"{API_PREFIX}/projects", tags=["Projects"])
    async def clear_all_projects_endpoint() -> dict[str, Any]:
        """Clear all projects."""
        from jarvis.tools.project_ops import clear_project
        res = await clear_project("all")
        return {"status": "success", "message": res}

    # ─── Calendar ────────────────────────────────────────────

    @app.get(f"{API_PREFIX}/calendar", tags=["Calendar"])
    async def get_calendar_events(limit: int = 50) -> dict[str, Any]:
        """Get list of calendar events."""
        from jarvis.db.session import get_readonly_session
        from jarvis.db.models import CalendarEvent
        from sqlalchemy import select

        async with get_readonly_session() as session:
            stmt = select(CalendarEvent).order_by(CalendarEvent.start_time.asc()).limit(limit)
            result = await session.execute(stmt)
            events = result.scalars().all()
            return {
                "events": [
                    {
                        "id": str(e.id),
                        "title": e.title,
                        "description": e.description,
                        "start_time": e.start_time.isoformat() if e.start_time else None,
                        "end_time": e.end_time.isoformat() if e.end_time else None,
                        "category": e.category,
                        "is_all_day": e.is_all_day,
                    }
                    for e in events
                ]
            }

    @app.post(f"{API_PREFIX}/calendar", tags=["Calendar"])
    async def create_calendar_endpoint(event_data: dict[str, Any]) -> dict[str, Any]:
        """Create a new calendar event."""
        from jarvis.db.session import get_session
        from jarvis.db.models import CalendarEvent
        from datetime import datetime

        title = event_data.get("title", "")
        description = event_data.get("description")
        start_time = event_data.get("start_time")
        end_time = event_data.get("end_time")
        category = event_data.get("category", "Personal")
        is_all_day = event_data.get("is_all_day", False)

        async with get_session() as session:
            event = CalendarEvent(
                title=title,
                description=description,
                start_time=datetime.fromisoformat(start_time) if start_time else datetime.now(),
                end_time=datetime.fromisoformat(end_time) if end_time else datetime.now(),
                category=category,
                is_all_day=is_all_day
            )
            session.add(event)
            await session.flush()
            return {
                "id": str(event.id),
                "title": event.title,
                "category": event.category,
            }

    # ─── Notifications ───────────────────────────────────────

    @app.get(f"{API_PREFIX}/notifications", tags=["Notifications"])
    async def get_notifications(limit: int = 50, unread_only: bool = False) -> dict[str, Any]:
        """Get system notifications."""
        from jarvis.db.session import get_readonly_session
        from jarvis.db.models import Notification
        from sqlalchemy import select

        async with get_readonly_session() as session:
            stmt = select(Notification)
            if unread_only:
                stmt = stmt.where(Notification.is_read == False)
            stmt = stmt.order_by(Notification.trigger_time.desc()).limit(limit)
            result = await session.execute(stmt)
            notifications = result.scalars().all()
            return {
                "notifications": [
                    {
                        "id": str(n.id),
                        "title": n.title,
                        "message": n.message,
                        "trigger_time": n.trigger_time.isoformat() if n.trigger_time else None,
                        "type": n.type,
                        "is_read": n.is_read,
                    }
                    for n in notifications
                ]
            }

    @app.patch(f"{API_PREFIX}/notifications/{{notification_id}}", tags=["Notifications"])
    async def mark_notification_read(notification_id: str) -> dict[str, Any]:
        """Mark a notification as read."""
        from jarvis.db.session import get_session
        from jarvis.db.models import Notification
        from sqlalchemy import select
        import uuid

        async with get_session() as session:
            stmt = select(Notification).where(Notification.id == uuid.UUID(notification_id))
            result = await session.execute(stmt)
            notif = result.scalar_one_or_none()
            if notif:
                notif.is_read = True
                return {"status": "success", "message": "Notification marked as read"}
            return {"error": "Notification not found"}

    # ─── Universal Search ────────────────────────────────────

    @app.get(f"{API_PREFIX}/search", tags=["Search"])
    async def universal_search(q: str) -> dict[str, Any]:
        """Perform search across notes, tasks, projects, calendar, and semantic memory."""
        from jarvis.db.session import get_readonly_session
        from jarvis.db.models import Note, Task, Project, CalendarEvent
        from sqlalchemy import select

        results: list[dict[str, Any]] = []

        async with get_readonly_session() as session:
            # 1. Search Notes
            stmt_notes = select(Note).where(Note.title.ilike(f"%{q}%") | Note.content.ilike(f"%{q}%")).limit(5)
            # 2. Search Tasks
            stmt_tasks = select(Task).where(Task.title.ilike(f"%{q}%") | Task.description.ilike(f"%{q}%")).limit(5)
            # 3. Search Projects
            stmt_projects = select(Project).where(Project.name.ilike(f"%{q}%") | Project.description.ilike(f"%{q}%")).limit(5)
            # 4. Search Calendar Events
            stmt_events = select(CalendarEvent).where(CalendarEvent.title.ilike(f"%{q}%") | CalendarEvent.description.ilike(f"%{q}%")).limit(5)

            notes_res = await session.execute(stmt_notes)
            tasks_res = await session.execute(stmt_tasks)
            projects_res = await session.execute(stmt_projects)
            events_res = await session.execute(stmt_events)

            for n in notes_res.scalars().all():
                results.append({"type": "note", "title": n.title, "description": n.content[:100], "id": str(n.id)})
            for t in tasks_res.scalars().all():
                results.append({"type": "task", "title": t.title, "description": f"Status: {t.status}", "id": str(t.id)})
            for p in projects_res.scalars().all():
                results.append({"type": "project", "title": p.name, "description": f"Progress: {p.progress}%", "id": str(p.id)})
            for e in events_res.scalars().all():
                results.append({"type": "calendar", "title": e.title, "description": f"Category: {e.category}", "id": str(e.id)})

        # 5. Search Semantic Memory
        try:
            from jarvis.memory.manager import MemoryManager
            mem = MemoryManager()
            semantic_res = await mem.recall(query=q, limit=5)
            for s in semantic_res:
                results.append({
                    "type": "semantic_memory",
                    "title": s.get("metadata", {}).get("title") or "Semantic Recall",
                    "description": s.get("content", "")[:100],
                    "score": s.get("score", 0),
                })
        except Exception:
            pass

        return {"query": q, "results": results}

    # ─── Dashboard Summary ───────────────────────────────────

    @app.get(f"{API_PREFIX}/dashboard/summary", tags=["Dashboard"])
    async def get_dashboard_summary() -> dict[str, Any]:
        """Aggregate today's schedule, priority tasks, active projects, notes, and metrics."""
        from jarvis.db.session import get_readonly_session
        from jarvis.db.models import CalendarEvent, Task, Project, Note
        from sqlalchemy import select, and_
        from datetime import datetime, date, time

        today = date.today()
        start_of_today = datetime.combine(today, time.min)
        end_of_today = datetime.combine(today, time.max)

        async with get_readonly_session() as session:
            # 1. Today's Calendar events
            stmt_cal = select(CalendarEvent).where(
                and_(CalendarEvent.start_time >= start_of_today, CalendarEvent.start_time <= end_of_today)
            ).order_by(CalendarEvent.start_time.asc())
            cal_res = await session.execute(stmt_cal)
            events = cal_res.scalars().all()

            # 2. Priority/Unfinished tasks
            stmt_tasks = select(Task).where(Task.status.in_(["pending", "running"])).order_by(Task.created_at.desc()).limit(10)
            tasks_res = await session.execute(stmt_tasks)
            tasks = tasks_res.scalars().all()

            # 3. Projects list
            stmt_projects = select(Project).where(Project.status == "active").order_by(Project.created_at.desc()).limit(5)
            proj_res = await session.execute(stmt_projects)
            projects = proj_res.scalars().all()

            # 4. Recent Notes
            stmt_notes = select(Note).order_by(Note.created_at.desc()).limit(5)
            notes_res = await session.execute(stmt_notes)
            notes = notes_res.scalars().all()

            # Mock Weather logic
            weather = {"temp": 24.0, "condition": "Sunny", "location": "Local"}

            return {
                "date": today.isoformat(),
                "day_of_week": today.strftime("%A"),
                "calendar_events": [
                    {
                        "id": str(e.id),
                        "title": e.title,
                        "start_time": e.start_time.isoformat() if e.start_time else None,
                        "category": e.category,
                    }
                    for e in events
                ],
                "priority_tasks": [
                    {
                        "id": str(t.id),
                        "title": t.title,
                        "status": t.status,
                        "deadline": t.deadline.isoformat() if t.deadline else None,
                    }
                    for t in tasks
                ],
                "active_projects": [
                    {
                        "id": str(p.id),
                        "name": p.name,
                        "progress": p.progress,
                        "deadline": p.deadline.isoformat() if p.deadline else None,
                    }
                    for p in projects
                ],
                "recent_notes": [
                    {
                        "id": str(n.id),
                        "title": n.title,
                        "note_type": n.note_type,
                    }
                    for n in notes
                ],
                "weather": weather,
            }

    # ─── WebSocket ───────────────────────────────────────────

    @app.websocket(WS_PATH)
    async def websocket_endpoint(websocket: WebSocket) -> None:
        """
        Main WebSocket endpoint for real-time communication.

        Handles bidirectional messaging between the UI and JARVIS.
        """
        conn_id = await ws_manager.connect(websocket)

        try:
            # Send welcome message
            await ws_manager.send(conn_id, {
                "type": "system.connected",
                "message": "Connected to JARVIS",
                "conn_id": conn_id,
            })

            while True:
                # Receive message from client
                raw = await websocket.receive_text()
                data = orjson.loads(raw)

                msg_type = data.get("type", "")
                logger.debug("ws_message_received", conn_id=conn_id, type=msg_type)

                # Route WebSocket messages
                if msg_type == "chat.message":
                    # Process chat message and stream response
                    asyncio.create_task(
                        _handle_ws_chat(conn_id, data.get("content", ""), data.get("conversation_id"))
                    )

                elif msg_type == "voice.start":
                    await ws_manager.send(conn_id, {
                        "type": "voice.status",
                        "listening": True,
                    })

                elif msg_type == "voice.stop":
                    await ws_manager.send(conn_id, {
                        "type": "voice.status",
                        "listening": False,
                    })

                elif msg_type == "ping":
                    await ws_manager.send(conn_id, {"type": "pong"})

                elif msg_type in ("background_tab.heartbeat", "background_tab.ping"):
                    from jarvis.computer.background_tabs import background_tabs
                    await background_tabs.record_heartbeat()
                    await ws_manager.send(conn_id, {"type": "background_tab.pong"})

                else:
                    logger.warning("ws_unknown_message_type", type=msg_type)

        except WebSocketDisconnect:
            await ws_manager.disconnect(conn_id)
        except Exception as e:
            logger.error("ws_error", conn_id=conn_id, error=str(e))
            await ws_manager.disconnect(conn_id)

    return app


async def _handle_ws_chat(
    conn_id: str,
    content: str,
    conversation_id: str | None = None,
) -> None:
    """Handle a chat message received via WebSocket with streaming response."""
    try:
        from jarvis.intelligence.reasoner import process_message

        result = await process_message(
            content=content,
            conversation_id=conversation_id,
        )

        await ws_manager.send(conn_id, {
            "type": "chat.response.done",
            "content": result.get("response", ""),
            "conversation_id": result.get("conversation_id"),
            "tools_used": result.get("tools_used", []),
        })

    except Exception as e:
        logger.error("ws_chat_error", error=str(e))
        await ws_manager.send(conn_id, {
            "type": "chat.error",
            "error": str(e),
        })
