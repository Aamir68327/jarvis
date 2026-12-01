"""
JARVIS — File Search and Management Tools.

Tools for locating files instantly, opening files/folders with the host OS,
and bookmarking common directory paths.
"""

from __future__ import annotations

import os
import platform
import subprocess
import structlog
from pathlib import Path
from sqlalchemy import select

from jarvis.tools.registry import register_tool
from jarvis.db.session import get_session, get_readonly_session
from jarvis.db.models import CommonFolder

logger = structlog.get_logger(__name__)


@register_tool(
    name="find_files",
    description="Locate files and folders instantly on the computer based on name and extension.",
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Part of the file or folder name to find."
            },
            "file_extension": {
                "type": "string",
                "description": "Optional file extension to filter by (e.g. '.pdf', '.ma', '.blend')."
            },
            "max_results": {
                "type": "integer",
                "description": "Maximum number of results to return (default 10)."
            }
        },
        "required": ["query"]
    }
)
async def find_files(
    query: str,
    file_extension: str | None = None,
    max_results: int = 10,
) -> str:
    """Search for files in the workspace and common user directories."""
    # Clean query input (strip quotes, extra spaces, surrounding punct)
    clean_query = query.strip().strip("'\"`").strip()
    if not clean_query:
        return "Error: Empty search query provided."

    if file_extension:
        file_extension = file_extension.strip().strip("'\"`").strip()
        if not file_extension.startswith("."):
            file_extension = f".{file_extension}"

    search_dirs: list[Path] = []
    
    # 1. Add current working workspace
    cwd = Path(os.getcwd())
    search_dirs.append(cwd)
    
    # 2. Add user profile home and main user folders
    user_home = Path(os.path.expanduser("~"))
    if user_home.exists():
        search_dirs.append(user_home)
        for sub in ["Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music", "Projects", "Source", "repos", "Workspace"]:
            d = user_home / sub
            if d.exists() and d.is_dir() and d not in search_dirs:
                search_dirs.append(d)
            
    # 3. Add registered bookmarked folders from the DB
    try:
        async with get_readonly_session() as session:
            stmt = select(CommonFolder)
            result = await session.execute(stmt)
            bookmarks = result.scalars().all()
            for b in bookmarks:
                p = Path(b.path)
                if p.exists() and p.is_dir() and p not in search_dirs:
                    search_dirs.append(p)
    except Exception as e:
        logger.error("file_search_read_bookmarks_failed", error=str(e))

    # Folders to skip during deep walk
    excluded_dirs = {
        "appdata", "local", "roaming", "node_modules", ".git", ".venv", "venv",
        "__pycache__", "temp", "tmp", "cache", "$recycle.bin", "system volume information",
        "library", "site-packages", ".idea", ".vscode"
    }

    query_lower = clean_query.lower()
    query_words = [w for w in query_lower.split() if len(w) > 1]

    matches: list[Path] = []
    seen_paths: set[Path] = set()

    def _is_match(name: str) -> bool:
        name_lower = name.lower()
        if query_lower in name_lower:
            return True
        if query_words and all(w in name_lower for w in query_words):
            return True
        return False

    for base_dir in search_dirs:
        if len(matches) >= max_results:
            break
            
        try:
            for root, dirs, files in os.walk(base_dir):
                # Filter out excluded system directories in-place
                dirs[:] = [d for d in dirs if d.lower() not in excluded_dirs and not d.startswith(".")]
                
                # Limit depth from base_dir to avoid runaway walks
                try:
                    rel_parts = Path(root).relative_to(base_dir).parts
                    if len(rel_parts) > 5:
                        dirs.clear()
                        continue
                except ValueError:
                    pass

                # Search matching folders
                for d in dirs:
                    if _is_match(d):
                        folder_path = (Path(root) / d).resolve()
                        if folder_path not in seen_paths:
                            seen_paths.add(folder_path)
                            matches.append(folder_path)
                            if len(matches) >= max_results:
                                break

                # Search matching files
                for f in files:
                    if _is_match(f):
                        if file_extension and not f.lower().endswith(file_extension.lower()):
                            continue
                        file_path = (Path(root) / f).resolve()
                        if file_path not in seen_paths:
                            seen_paths.add(file_path)
                            matches.append(file_path)
                            if len(matches) >= max_results:
                                break
                                
                if len(matches) >= max_results:
                    break
        except Exception as e:
            logger.debug("search_walk_failed", path=str(base_dir), error=str(e))
            continue

    if not matches:
        return f"Could not find any files or folders matching '{clean_query}' on your computer."
        
    formatted = [f"Located matching files/folders for '{clean_query}':"]
    for i, m in enumerate(matches):
        type_str = "DIR" if m.is_dir() else "FILE"
        formatted.append(f"{i+1}. [{type_str}] {m.name} -> Path: {m.absolute()}")
        
    return "\n".join(formatted)


@register_tool(
    name="open_path",
    description="Open a file, URL, application, or folder with the OS default viewer/handler.",
    parameters={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Absolute path to the file/directory, or a URL (e.g. 'https://youtube.com')."
            }
        },
        "required": ["path"]
    }
)
async def open_path(path: str) -> str:
    """Open a file, URL, or directory with OS Default handler."""
    clean_path = path.strip().strip("'\"`").strip()
    if not clean_path:
        return "Error: Empty path provided."

    # Handle URLs
    if clean_path.startswith(("http://", "https://")) or "www." in clean_path:
        url = clean_path if clean_path.startswith(("http://", "https://")) else "https://" + clean_path
        try:
            import webbrowser
            webbrowser.open(url)
            return f"Successfully opened URL in default browser: {url}"
        except Exception as e:
            logger.error("open_url_failed", url=url, error=str(e))
            return f"Error opening URL: {str(e)}"

    # Resolve friendly system folder names on Windows
    path_lower = clean_path.lower()
    clean_folder_query = path_lower.replace("folder", "").replace("my", "").strip()
    user_home = os.path.expanduser("~")
    folder_aliases = {
        "downloads": os.path.join(user_home, "Downloads"),
        "documents": os.path.join(user_home, "Documents"),
        "desktop": os.path.join(user_home, "Desktop"),
        "pictures": os.path.join(user_home, "Pictures"),
        "music": os.path.join(user_home, "Music"),
        "videos": os.path.join(user_home, "Videos"),
        "home": user_home,
    }

    # Check bookmarked folders from DB as alias source
    try:
        async with get_readonly_session() as session:
            stmt = select(CommonFolder)
            result = await session.execute(stmt)
            bookmarks = result.scalars().all()
            for b in bookmarks:
                folder_aliases[b.name.lower()] = b.path
    except Exception as e:
        logger.debug("read_folder_bookmarks_failed", error=str(e))

    if clean_folder_query in folder_aliases:
        target_alias_path = folder_aliases[clean_folder_query]
        if os.path.exists(target_alias_path):
            clean_path = target_alias_path

    p = Path(clean_path)

    # Auto-locate fallback if path does not exist directly
    if not p.exists():
        logger.info("path_does_not_exist_autolocating", query=clean_path)
        search_res = await find_files(query=clean_path, max_results=5)
        if "Path: " in search_res:
            match_lines = [line for line in search_res.splitlines() if "-> Path: " in line]
            if match_lines:
                # Prioritize [FILE] matches over [DIR] unless folder/dir was explicitly requested
                file_lines = [line for line in match_lines if "[FILE]" in line]
                if file_lines and not any(k in path_lower for k in ["folder", "dir", "directory"]):
                    chosen_line = file_lines[0]
                else:
                    chosen_line = match_lines[0]
                extracted_path = chosen_line.split("-> Path: ")[1].strip()
                p = Path(extracted_path)
                logger.info("autolocated_target_path", original=clean_path, resolved=str(p))

    if not p.exists():
        return f"Error: Could not locate path or file matching '{clean_path}' on your computer."

    try:
        if platform.system() == "Windows":
            try:
                os.startfile(p)
            except Exception as e_start:
                logger.warning("os_startfile_failed_trying_shell", path=str(p), error=str(e_start))
                if p.is_dir():
                    subprocess.Popen(f'explorer "{p.absolute()}"', shell=True)
                else:
                    subprocess.Popen(f'start "" "{p.absolute()}"', shell=True)
        elif platform.system() == "Darwin":  # macOS
            subprocess.Popen(["open", str(p)])
        else:  # Linux
            subprocess.Popen(["xdg-open", str(p)])

        # Update folder access count if bookmarked
        try:
            async with get_session() as session:
                stmt = select(CommonFolder).where(CommonFolder.path == str(p.absolute()))
                result = await session.execute(stmt)
                bookmark = result.scalar_one_or_none()
                if bookmark:
                    bookmark.access_count += 1
        except Exception:
            pass

        return f"Successfully opened: {p.absolute()}"
    except Exception as e:
        logger.error("open_path_failed", path=str(p), error=str(e))
        return f"Error opening path {p}: {str(e)}"



@register_tool(
    name="bookmark_folder",
    description="Register a commonly used folder path under a simple alias name.",
    parameters={
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "Alias name of the folder (e.g. 'animation', 'storyboards')."
            },
            "path": {
                "type": "string",
                "description": "Absolute path to the folder."
            }
        },
        "required": ["name", "path"]
    }
)
async def bookmark_folder(name: str, path: str) -> str:
    """Save a bookmarked folder location to common_folders."""
    p = Path(path.strip().strip("'\"`"))
    if not p.exists() or not p.is_dir():
        return f"Error: Path is not an existing directory: {path}"

    try:
        async with get_session() as session:
            stmt = select(CommonFolder).where(CommonFolder.name.ilike(name))
            result = await session.execute(stmt)
            existing = result.scalar_one_or_none()
            
            if existing:
                existing.path = str(p.absolute())
                return f"Updated bookmark '{name}' to path: {existing.path}"

            bookmark = CommonFolder(
                name=name,
                path=str(p.absolute())
            )
            session.add(bookmark)
            return f"Successfully bookmarked folder '{name}' -> {bookmark.path}"
            
    except Exception as e:
        logger.error("bookmark_folder_failed", error=str(e))
        return f"Error bookmarking folder: {str(e)}"
