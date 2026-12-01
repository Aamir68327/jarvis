"""
JARVIS — Project Management Tools.

Tools for creating projects, tracking progress, adding milestones,
and listing projects.
"""

from __future__ import annotations

import re
import structlog
from typing import Any
from datetime import datetime
from sqlalchemy import select

from jarvis.tools.registry import register_tool
from jarvis.db.session import get_session, get_readonly_session
from jarvis.db.models import Project
from jarvis.memory.manager import MemoryManager

logger = structlog.get_logger(__name__)


def _normalize_name(name: str) -> str:
    cleaned = re.sub(r"[_\-\W]+", " ", name).lower().strip()
    return " ".join(cleaned.split())


def _tokenize(name: str) -> set[str]:
    return set(_normalize_name(name).split())


async def _find_project_by_name(session, query: str) -> Project | None:
    if not query or not query.strip():
        return None

    stmt = select(Project)
    result = await session.execute(stmt)
    projects = result.scalars().all()
    if not projects:
        return None

    query_clean = query.strip().lower()
    norm_query = _normalize_name(query)
    tokens_query = _tokenize(query)

    # 1. Exact match (case insensitive)
    for p in projects:
        if p.name.lower() == query_clean:
            return p

    # 2. Normalized match (e.g. "e waste sorter" == "e waste sorter")
    for p in projects:
        if _normalize_name(p.name) == norm_query:
            return p

    # 3. Substring match
    for p in projects:
        norm_p = _normalize_name(p.name)
        if norm_query in norm_p or norm_p in norm_query:
            return p

    # 4. Token overlap match (e.g. query "e-Waste Sorter Hardware" contains "e-waste_sorter")
    best_project = None
    best_score = 0.0

    for p in projects:
        p_tokens = _tokenize(p.name)
        if not p_tokens:
            continue
        matched_tokens = p_tokens.intersection(tokens_query)
        score = len(matched_tokens) / len(p_tokens)
        if score > best_score and len(matched_tokens) >= 1:
            best_score = score
            best_project = p

    if best_score >= 0.5:
        return best_project

    return None


@register_tool(
    name="create_project",
    description="Create a new project with a deadline and description.",
    parameters={
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "Name of the project."
            },
            "description": {
                "type": "string",
                "description": "Short description of the project."
            },
            "deadline": {
                "type": "string",
                "description": "Optional project deadline date (YYYY-MM-DD)."
            }
        },
        "required": ["name"]
    }
)
async def create_project(
    name: str,
    description: str | None = None,
    deadline: str | None = None,
) -> str:
    """Create a new project in the database."""
    try:
        parsed_deadline = None
        if deadline:
            try:
                parsed_deadline = datetime.strptime(deadline, "%Y-%m-%d")
            except ValueError:
                return f"Error: Invalid date format for deadline '{deadline}'. Use YYYY-MM-DD."

        async with get_session() as session:
            existing = await _find_project_by_name(session, name)
            if existing:
                return f"Error: Project '{name}' already exists as '{existing.name}' (ID: {existing.id})."

            project = Project(
                name=name,
                description=description,
                deadline=parsed_deadline,
                status="active"
            )
            session.add(project)
            await session.flush()

            # Store in semantic memory for universal search
            try:
                mem_manager = MemoryManager()
                await mem_manager.store(
                    content=f"Project: {name}\nDescription: {description or 'None'}\nDeadline: {deadline or 'None'}",
                    content_type="project",
                    metadata={
                        "project_id": str(project.id),
                        "name": name,
                        "status": "active"
                    }
                )
            except Exception as e:
                logger.error("project_semantic_store_failed", error=str(e))

            return f"Successfully created project '{name}' (ID: {project.id})"

    except Exception as e:
        logger.error("create_project_failed", error=str(e))
        return f"Error creating project: {str(e)}"


@register_tool(
    name="add_project_milestone",
    description="Add a milestone to an existing project.",
    parameters={
        "type": "object",
        "properties": {
            "project_name": {
                "type": "string",
                "description": "Name of the project."
            },
            "milestone_title": {
                "type": "string",
                "description": "Title of the milestone."
            }
        },
        "required": ["project_name", "milestone_title"]
    }
)
async def add_project_milestone(
    project_name: str,
    milestone_title: str,
) -> str:
    """Add a milestone to the project's milestone dict."""
    try:
        async with get_session() as session:
            project = await _find_project_by_name(session, project_name)

            if not project:
                stmt_all = select(Project.name)
                all_res = await session.execute(stmt_all)
                avail = [row[0] for row in all_res.all()]
                avail_str = f" Available projects: {', '.join(avail)}" if avail else ""
                return f"Error: Project '{project_name}' not found.{avail_str}"

            milestones = dict(project.milestones)
            if milestone_title in milestones:
                return f"Milestone '{milestone_title}' already exists for project '{project.name}'."

            milestones[milestone_title] = {
                "status": "pending",
                "created_at": datetime.now().isoformat()
            }
            project.milestones = milestones

            return f"Successfully added milestone '{milestone_title}' to project '{project.name}'."

    except Exception as e:
        logger.error("add_milestone_failed", error=str(e))
        return f"Error adding milestone: {str(e)}"


@register_tool(
    name="update_project_progress",
    description="Update the progress percentage of an existing project.",
    parameters={
        "type": "object",
        "properties": {
            "project_name": {
                "type": "string",
                "description": "Name of the project."
            },
            "progress": {
                "type": "number",
                "description": "Optional progress percentage (0.0 to 100.0). If omitted, returns current progress."
            }
        },
        "required": ["project_name"]
    }
)
async def update_project_progress(
    project_name: str,
    progress: float | None = None,
) -> str:
    """Update progress percentage of a project."""
    if progress is not None and not (0.0 <= progress <= 100.0):
        return "Error: Progress must be between 0.0 and 100.0."

    try:
        async with get_session() as session:
            project = await _find_project_by_name(session, project_name)

            if not project:
                stmt_all = select(Project.name)
                all_res = await session.execute(stmt_all)
                avail = [row[0] for row in all_res.all()]
                avail_str = f" Available projects: {', '.join(avail)}" if avail else ""
                return f"Error: Project '{project_name}' not found.{avail_str}"

            if progress is None:
                return f"Project '{project.name}' currently has {project.progress}% completion progress."

            project.progress = progress
            if progress >= 100.0:
                project.status = "completed"

            # Sync semantic vector memory so Qdrant returns the updated progress percentage
            try:
                mem_manager = MemoryManager()
                await mem_manager.store(
                    content=f"Project: {project.name}\nProgress: {progress}%\nStatus: {project.status.upper()}\nDescription: {project.description or 'None'}",
                    content_type="project",
                    metadata={
                        "project_id": str(project.id),
                        "name": project.name,
                        "progress": progress,
                        "status": project.status,
                    }
                )
            except Exception as e:
                logger.error("update_project_progress_semantic_store_failed", error=str(e))

            return f"Successfully updated progress for project '{project.name}' to {progress}%."

    except Exception as e:
        logger.error("update_progress_failed", error=str(e))
        return f"Error updating project progress: {str(e)}"


@register_tool(
    name="list_projects",
    description="List active projects and their tracking info, status, deadlines, and progress percentages. Call this tool when asked about project status or progress.",
    parameters={
        "type": "object",
        "properties": {
            "project_name": {
                "type": "string",
                "description": "Optional name or query of a specific project to view."
            }
        }
    }
)
async def list_projects(project_name: str | None = None) -> str:
    """Retrieve and list active projects or details for a specific project."""
    try:
        async with get_readonly_session() as session:
            if project_name:
                project = await _find_project_by_name(session, project_name)
                if project:
                    dl_str = project.deadline.strftime("%Y-%m-%d") if project.deadline else "No deadline"
                    return (
                        f"- Project: '{project.name}'\n"
                        f"  Status: {project.status.upper()} | Progress: {project.progress}%\n"
                        f"  Deadline: {dl_str}\n"
                        f"  Description: {project.description or 'None'}\n"
                        f"  Milestones: {', '.join(project.milestones.keys()) or 'None'}"
                    )

            stmt = select(Project).order_by(Project.created_at.desc())
            result = await session.execute(stmt)
            projects = result.scalars().all()

            if not projects:
                return "No projects found."

            formatted = []
            for p in projects:
                dl_str = p.deadline.strftime("%Y-%m-%d") if p.deadline else "No deadline"
                formatted.append(
                    f"- Project: '{p.name}'\n"
                    f"  Status: {p.status.upper()} | Progress: {p.progress}%\n"
                    f"  Deadline: {dl_str}\n"
                    f"  Description: {p.description or 'None'}\n"
                    f"  Milestones: {', '.join(p.milestones.keys()) or 'None'}"
                )

            return "\n\n".join(formatted)

    except Exception as e:
        logger.error("list_projects_failed", error=str(e))
        return f"Error listing projects: {str(e)}"


@register_tool(
    name="get_project_report",
    description="Generate a detailed progress and status report for a specific project or all active projects.",
    parameters={
        "type": "object",
        "properties": {
            "project_name": {
                "type": "string",
                "description": "Optional name of the project to generate a report for. If omitted, generates a full summary report for all projects."
            }
        }
    }
)
async def get_project_report(project_name: str | None = None) -> str:
    """Generate a comprehensive report for one or all projects."""
    try:
        async with get_readonly_session() as session:
            if project_name:
                project = await _find_project_by_name(session, project_name)
                if not project:
                    stmt_all = select(Project.name)
                    all_res = await session.execute(stmt_all)
                    avail = [row[0] for row in all_res.all()]
                    avail_str = f" Available projects: {', '.join(avail)}" if avail else ""
                    return f"Error: Project '{project_name}' not found.{avail_str}"

                projects = [project]
            else:
                stmt = select(Project).order_by(Project.created_at.desc())
                result = await session.execute(stmt)
                projects = result.scalars().all()

            if not projects:
                return "No active project records found to generate a report."

            reports = []
            for p in projects:
                bar_len = 20
                filled = int(round(p.progress / 100 * bar_len))
                bar = "█" * filled + "░" * (bar_len - filled)
                dl_str = p.deadline.strftime("%Y-%m-%d") if p.deadline else "No deadline specified"
                ms_list = [f"  - [{v.get('status', 'pending').upper()}] {k}" for k, v in (p.milestones or {}).items()]
                ms_str = "\n".join(ms_list) if ms_list else "  - No active milestones logged."

                reports.append(
                    f"📊 PROJECT REPORT: '{p.name}'\n"
                    f"Status: {p.status.upper()}\n"
                    f"Progress: [{bar}] {p.progress}%\n"
                    f"Deadline: {dl_str}\n"
                    f"Description: {p.description or 'No description provided.'}\n"
                    f"Milestones:\n{ms_str}"
                )

            return "\n\n" + ("=" * 40) + "\n\n".join(reports)

    except Exception as e:
        logger.error("get_project_report_failed", error=str(e))
        return f"Error generating project report: {str(e)}"


@register_tool(
    name="clear_project",
    description="Clear (delete) a specific project or all projects from the system.",
    parameters={
        "type": "object",
        "properties": {
            "project_name": {
                "type": "string",
                "description": "Name of the project to clear/delete. Use 'all' to delete all projects."
            }
        },
        "required": ["project_name"]
    }
)
async def clear_project(project_name: str) -> str:
    """Delete a specific project or all projects from the database."""
    try:
        async with get_session() as session:
            target_clean = project_name.strip().lower()
            if target_clean in ["all", "everything", "*"]:
                stmt = select(Project)
                res = await session.execute(stmt)
                projects = res.scalars().all()
                if not projects:
                    return "No projects found to clear."

                count = len(projects)
                for p in projects:
                    await session.delete(p)

                return f"Successfully cleared all {count} project(s)."

            project = await _find_project_by_name(session, project_name)
            if not project:
                stmt_all = select(Project.name)
                all_res = await session.execute(stmt_all)
                avail = [row[0] for row in all_res.all()]
                avail_str = f" Available projects: {', '.join(avail)}" if avail else ""
                return f"Error: Project '{project_name}' not found.{avail_str}"

            name = project.name
            await session.delete(project)
            return f"Successfully cleared project '{name}'."

    except Exception as e:
        logger.error("clear_project_failed", error=str(e))
        return f"Error clearing project: {str(e)}"



