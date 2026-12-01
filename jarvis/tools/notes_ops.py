"""
JARVIS — Notes Operations Tools.

Tools for creating, searching, and managing quick notes, voice notes,
meeting notes, and daily journals in the system.
"""

from __future__ import annotations

import structlog
from typing import Any
from sqlalchemy import select

from jarvis.tools.registry import register_tool
from jarvis.db.session import get_session, get_readonly_session
from jarvis.db.models import Note, Project
from jarvis.memory.manager import MemoryManager

logger = structlog.get_logger(__name__)


@register_tool(
    name="create_note",
    description="Create a new note, daily journal entry, voice note, or meeting note.",
    parameters={
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "Title of the note."
            },
            "content": {
                "type": "string",
                "description": "Text content of the note."
            },
            "note_type": {
                "type": "string",
                "enum": ["quick", "voice", "journal", "meeting"],
                "description": "The category/type of the note (default is 'quick')."
            },
            "project_name": {
                "type": "string",
                "description": "Optional name of a project to associate this note with."
            }
        },
        "required": ["title", "content"]
    }
)
async def create_note(
    title: str,
    content: str,
    note_type: str = "quick",
    project_name: str | None = None,
) -> str:
    """Create a new note in the database and index it in semantic memory."""
    try:
        project_id = None
        
        async with get_session() as session:
            # Associate project if name is specified
            if project_name:
                stmt = select(Project).where(Project.name.ilike(f"%{project_name}%"))
                result = await session.execute(stmt)
                project = result.scalar_one_or_none()
                if project:
                    project_id = project.id

            note = Note(
                title=title,
                content=content,
                note_type=note_type,
                project_id=project_id
            )
            session.add(note)
            await session.flush()
            
            # Store in semantic memory for universal search
            try:
                mem_manager = MemoryManager()
                await mem_manager.store(
                    content=f"Note [{note_type}]: {title}\n{content}",
                    content_type="note",
                    metadata={
                        "note_id": str(note.id),
                        "title": title,
                        "note_type": note_type,
                        "project_id": str(project_id) if project_id else None
                    }
                )
            except Exception as e:
                logger.error("notes_semantic_store_failed", error=str(e))
                
            return f"Successfully created {note_type} note: '{title}' (ID: {note.id})"
            
    except Exception as e:
        logger.error("create_note_failed", error=str(e))
        return f"Error creating note: {str(e)}"


@register_tool(
    name="list_notes",
    description="List stored notes, optionally filtered by type.",
    parameters={
        "type": "object",
        "properties": {
            "note_type": {
                "type": "string",
                "enum": ["quick", "voice", "journal", "meeting"],
                "description": "Optional filter by note type."
            },
            "limit": {
                "type": "integer",
                "description": "Maximum number of notes to return (default 20)."
            }
        }
    }
)
async def list_notes(note_type: str | None = None, limit: int = 20) -> str:
    """Retrieve and list notes from the database."""
    try:
        async with get_readonly_session() as session:
            stmt = select(Note)
            if note_type:
                stmt = stmt.where(Note.note_type == note_type)
            stmt = stmt.order_by(Note.created_at.desc()).limit(limit)
            
            result = await session.execute(stmt)
            notes = result.scalars().all()
            
            if not notes:
                return "No notes found."
                
            formatted = []
            for n in notes:
                date_str = n.created_at.strftime("%Y-%m-%d %H:%M")
                formatted.append(f"[{n.note_type.upper()}] {n.title} (Created: {date_str})\nContent: {n.content[:150]}...")
                
            return "\n\n".join(formatted)
            
    except Exception as e:
        logger.error("list_notes_failed", error=str(e))
        return f"Error listing notes: {str(e)}"


@register_tool(
    name="search_notes",
    description="Search note titles and contents.",
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search keyword or text."
            }
        },
        "required": ["query"]
    }
)
async def search_notes(query: str) -> str:
    """Search notes using database text matching."""
    try:
        async with get_readonly_session() as session:
            stmt = select(Note).where(
                Note.title.ilike(f"%{query}%") | Note.content.ilike(f"%{query}%")
            ).order_by(Note.created_at.desc())
            
            result = await session.execute(stmt)
            notes = result.scalars().all()
            
            if not notes:
                return f"No notes found matching: '{query}'"
                
            formatted = []
            for n in notes:
                formatted.append(f"[{n.note_type.upper()}] {n.title} (ID: {n.id})\nContent: {n.content}")
                
            return "\n\n".join(formatted)
            
    except Exception as e:
        logger.error("search_notes_failed", error=str(e))
        return f"Error searching notes: {str(e)}"
