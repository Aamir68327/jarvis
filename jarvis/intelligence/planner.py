"""
JARVIS — Planning Engine.

Uses LangGraph to break complex goals into achievable tasks,
manage execution flow, and handle failures/replanning.
"""

from __future__ import annotations

import json
from typing import Any, TypedDict

import structlog

logger = structlog.get_logger(__name__)


class PlanState(TypedDict):
    """State dictionary for LangGraph planner."""
    goal_id: str
    goal: str
    analysis: str
    tasks: list[dict[str, Any]]
    current_task_idx: int
    results: list[dict[str, Any]]
    status: str
    error: str | None


async def create_goal(goal_data: dict[str, Any]) -> dict[str, Any]:
    """Create a new goal in the database."""
    try:
        from jarvis.db.models import Goal
        from jarvis.db.session import get_session
        
        async with get_session() as session:
            goal = Goal(
                title=goal_data.get("title", "Untitled Goal"),
                description=goal_data.get("description", ""),
                priority=goal_data.get("priority", 5),
            )
            session.add(goal)
            await session.flush()
            
            logger.info("goal_created", id=str(goal.id), title=goal.title)
            
            # Here we would normally trigger the LangGraph planner
            # using the orchestrator, but for now we just return it.
            
            return {
                "id": str(goal.id),
                "title": goal.title,
                "status": goal.status
            }
            
    except Exception as e:
        logger.error("create_goal_failed", error=str(e))
        return {"error": str(e)}


async def list_goals(status: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
    """List goals from the database."""
    try:
        from jarvis.db.models import Goal
        from jarvis.db.session import get_readonly_session
        from sqlalchemy import select
        
        async with get_readonly_session() as session:
            stmt = select(Goal).order_by(Goal.created_at.desc()).limit(limit)
            if status:
                stmt = stmt.where(Goal.status == status)
                
            result = await session.execute(stmt)
            goals = result.scalars().all()
            
            return [
                {
                    "id": str(g.id),
                    "title": g.title,
                    "status": g.status,
                    "priority": g.priority,
                    "created_at": g.created_at.isoformat() if g.created_at else None
                }
                for g in goals
            ]
            
    except Exception as e:
        logger.error("list_goals_failed", error=str(e))
        return []


# LangGraph state machine node functions (stubs for phase 1)
# These will be wired up using langgraph.graph.StateGraph

async def analyze_goal(state: PlanState) -> dict[str, Any]:
    """Analyze the goal to determine complexity."""
    logger.debug("analyze_goal", goal=state["goal"])
    return {"status": "analyzing"}


async def generate_plan(state: PlanState) -> dict[str, Any]:
    """Generate a sequence of tasks."""
    from jarvis.intelligence.llm_provider import LLMProvider
    from jarvis.intelligence.prompts import PLANNER_SYSTEM_PROMPT
    
    logger.debug("generate_plan", goal=state["goal"])
    llm = LLMProvider()
    
    messages = [
        {"role": "system", "content": PLANNER_SYSTEM_PROMPT},
        {"role": "user", "content": f"Create a plan for this goal: {state['goal']}"}
    ]
    
    try:
        response = await llm.generate(messages=messages, json_mode=True)
        plan_data = json.loads(response.content)
        
        return {
            "analysis": plan_data.get("analysis", ""),
            "tasks": plan_data.get("tasks", []),
            "status": "planned"
        }
    except Exception as e:
        logger.error("generate_plan_failed", error=str(e))
        return {"status": "failed", "error": str(e)}


async def execute_task(state: PlanState) -> dict[str, Any]:
    """Execute the current task using the orchestrator."""
    idx = state["current_task_idx"]
    if idx >= len(state["tasks"]):
        return {"status": "completed"}
        
    task = state["tasks"][idx]
    logger.debug("execute_task", title=task.get("title"))
    
    # Hand off to orchestrator/agents
    
    return {"status": "executing"}


async def reflect_task(state: PlanState) -> dict[str, Any]:
    """Evaluate task success."""
    logger.debug("reflect_task")
    return {"status": "reflecting"}
