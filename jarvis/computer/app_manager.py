"""
JARVIS — App Manager.

Handles launching applications, bringing windows to the foreground,
and enumerating running processes (Windows focused).
"""

from __future__ import annotations

import os
import subprocess
import structlog

logger = structlog.get_logger(__name__)


class AppManager:
    """Manages OS applications and windows."""

    def __init__(self) -> None:
        self._start_apps_cache = None

    def _load_start_apps(self) -> list[dict[str, str]]:
        """Run Get-StartApps in PowerShell to retrieve all UWP and registered app shortcuts on Windows."""
        import json
        try:
            # Run Get-StartApps hidden in the background
            res = subprocess.run(
                ["powershell", "-Command", "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json"],
                capture_output=True,
                text=True,
                check=True,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            )
            if res.stdout.strip():
                return json.loads(res.stdout)
        except Exception as e:
            logger.warning("failed_to_load_start_apps", error=str(e))
        return []

    def _resolve_app(self, query: str) -> str:
        """Resolve a friendly app name to its executable path, shortcut, UWP AppID, or folder path."""
        if os.name != 'nt':
            return query
            
        import winreg
        import shutil
        
        query_lower = query.lower().strip()
        clean_query = query_lower.replace(".exe", "").strip()

        # Special case 1: Steam Client main interface
        if clean_query in ["steam", "steam client"]:
            return "steam://open/main"

        # Special case 2: Developer Tools & IDE Shortcuts (VSCode, PyCharm, etc.)
        if clean_query in ["vscode", "vs code", "visual studio code", "code"]:
            code_cmd = shutil.which("code.cmd") or shutil.which("code")
            if code_cmd:
                return code_cmd
            local_vscode = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe")
            sys_vscode = r"C:\Program Files\Microsoft VS Code\Code.exe"
            if os.path.exists(local_vscode):
                return local_vscode
            if os.path.exists(sys_vscode):
                return sys_vscode
            
        # Special case 3: WhatsApp
        if clean_query in ["whatsapp", "whatsapp desktop", "whats app"]:
            if self._start_apps_cache is None:
                self._start_apps_cache = self._load_start_apps()
            for app in self._start_apps_cache:
                name = app.get("Name", "").lower()
                appid = app.get("AppID", "")
                if "whatsapp" in name:
                    if "!" in appid or "WhatsApp" in appid:
                        return f"shell:AppsFolder\\{appid}"
            return "whatsapp:"

        # 1. Check if it's already an absolute or relative path that exists
        if os.path.exists(query):
            return query
            
        # 2. Check friendly system folders
        folder_aliases = {
            "downloads": os.path.expandvars(r"%USERPROFILE%\Downloads"),
            "documents": os.path.expandvars(r"%USERPROFILE%\Documents"),
            "desktop": os.path.expandvars(r"%USERPROFILE%\Desktop"),
            "pictures": os.path.expandvars(r"%USERPROFILE%\Pictures"),
            "music": os.path.expandvars(r"%USERPROFILE%\Music"),
            "videos": os.path.expandvars(r"%USERPROFILE%\Videos")
        }
        clean_folder_query = query_lower.replace("folder", "").strip()
        if clean_folder_query in folder_aliases:
            resolved_folder = folder_aliases[clean_folder_query]
            if os.path.exists(resolved_folder):
                return resolved_folder
                
        # 3. Check Start Menu Shortcuts (.lnk files) / Desktop Shortcuts
        start_menu_paths = [
            r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs",
            os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs"),
            r"C:\Users\Public\Desktop",
            os.path.expandvars(r"%USERPROFILE%\Desktop")
        ]
        
        for mode in ["exact", "partial"]:
            for p in start_menu_paths:
                if os.path.exists(p):
                    for root, _, files in os.walk(p):
                        for f in files:
                            if f.endswith(".lnk"):
                                name_no_ext = os.path.splitext(f)[0].lower()
                                if mode == "exact" and name_no_ext == clean_query:
                                    return os.path.join(root, f)
                                elif mode == "partial" and clean_query in name_no_ext:
                                    return os.path.join(root, f)

        # 4. Check Registry Uninstall entries (includes Steam games and desktop apps)
        uninstall_hives = [
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Wow6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")
        ]
        for hive, path in uninstall_hives:
            try:
                with winreg.OpenKey(hive, path) as key:
                    num_subkeys = winreg.QueryInfoKey(key)[0]
                    for i in range(num_subkeys):
                        try:
                            subkey_name = winreg.EnumKey(key, i)
                            with winreg.OpenKey(key, subkey_name) as subkey:
                                try:
                                    display_name, _ = winreg.QueryValueEx(subkey, "DisplayName")
                                except FileNotFoundError:
                                    continue
                                    
                                if clean_query in display_name.lower():
                                    # Check if it's a Steam Game
                                    if subkey_name.startswith("Steam App "):
                                        appid = subkey_name.split("Steam App ")[1].strip()
                                        return f"steam://rungameid/{appid}"
                                        
                                    # Check DisplayIcon
                                    try:
                                        icon, _ = winreg.QueryValueEx(subkey, "DisplayIcon")
                                        if "," in icon:
                                            icon = icon.split(",")[0].strip()
                                        icon = icon.strip('"')
                                        if icon and icon.endswith(".exe") and os.path.exists(icon):
                                            return icon
                                    except FileNotFoundError:
                                        pass
                                        
                                    # Check InstallLocation
                                    try:
                                        loc, _ = winreg.QueryValueEx(subkey, "InstallLocation")
                                        loc = loc.strip('"')
                                        if loc and os.path.exists(loc):
                                            exes = []
                                            for file in os.listdir(loc):
                                                if file.endswith(".exe"):
                                                    exes.append(os.path.join(loc, file))
                                            if exes:
                                                for exe in exes:
                                                    if clean_query in os.path.basename(exe).lower():
                                                        return exe
                                                return exes[0]
                                    except FileNotFoundError:
                                        pass
                        except Exception:
                            pass
            except Exception:
                pass

        # 5. Check Windows Start Apps (UWP / Packaged AppUserModelIDs)
        if self._start_apps_cache is None:
            self._start_apps_cache = self._load_start_apps()
            
        for mode in ["exact", "partial"]:
            for app in self._start_apps_cache:
                name = app.get("Name", "").lower()
                appid = app.get("AppID", "")
                if mode == "exact" and name == clean_query:
                    if appid.startswith("steam://") or "!" in appid:
                        return appid if appid.startswith("steam://") else f"shell:AppsFolder\\{appid}"
                    elif os.path.exists(appid):
                        return appid
                elif mode == "partial" and clean_query in name:
                    if appid.startswith("steam://") or "!" in appid:
                        return appid if appid.startswith("steam://") else f"shell:AppsFolder\\{appid}"
                    elif os.path.exists(appid):
                        return appid

        # 6. Check App Paths in Registry
        reg_paths = [
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths")
        ]
        for hive, path in reg_paths:
            try:
                with winreg.OpenKey(hive, path) as key:
                    for suffix in ["", ".exe"]:
                        try:
                            with winreg.OpenKey(key, clean_query + suffix) as subkey:
                                val, _ = winreg.QueryValueEx(subkey, "")
                                if val and os.path.exists(val):
                                    return val
                        except FileNotFoundError:
                            pass
            except Exception:
                pass

        # 7. Check system PATH
        resolved = shutil.which(query)
        if resolved:
            return resolved
        if not query_lower.endswith(".exe"):
            resolved = shutil.which(query + ".exe")
            if resolved:
                return resolved

        return query

    def launch_app(self, app_path_or_name: str, args: list[str] | None = None) -> bool:
        """
        Launch an application.
        
        Args:
            app_path_or_name: Path to executable or system command name.
            args: Optional command line arguments.
            
        Returns:
            True if launched successfully.
        """
        try:
            resolved_path = self._resolve_app(app_path_or_name)
            logger.info("app_launch_resolved", original=app_path_or_name, resolved=resolved_path)
            
            # Handle Steam Protocol URIs directly
            if resolved_path.startswith("steam://"):
                try:
                    os.startfile(resolved_path)
                except Exception:
                    subprocess.Popen(f'start "" "{resolved_path}"', shell=True)
                logger.info("steam_game_launched", uri=resolved_path)
                return True

            # Handle Windows Shell UWP apps (shell:AppsFolder\...) and custom protocol URIs (whatsapp:, etc.)
            if os.name == 'nt' and (resolved_path.startswith("shell:") or resolved_path.endswith(":") or "!" in resolved_path):
                try:
                    os.startfile(resolved_path)
                    logger.info("app_launched_via_startfile_shell", app=resolved_path)
                    return True
                except Exception as e:
                    logger.warning("startfile_shell_failed", app=resolved_path, error=str(e))
                    if "whatsapp" in app_path_or_name.lower():
                        import webbrowser
                        webbrowser.open("https://web.whatsapp.com")
                        logger.info("whatsapp_web_fallback_opened")
                        return True

            # If resolved path is a .lnk shortcut and args are supplied, resolve shortcut target
            if resolved_path.lower().endswith(".lnk") and args:
                try:
                    res_ps = subprocess.run(
                        ["powershell", "-Command", f"(New-Object -ComObject WScript.Shell).CreateShortcut('{resolved_path}').TargetPath"],
                        capture_output=True, text=True, check=True
                    )
                    target_exe = res_ps.stdout.strip()
                    if target_exe and os.path.exists(target_exe):
                        resolved_path = target_exe
                except Exception as e:
                    logger.debug("shortcut_target_resolution_failed", error=str(e))

            # For shortcuts without args or directory paths, use os.startfile
            if os.name == 'nt' and not args and (resolved_path.lower().endswith(".lnk") or os.path.isdir(resolved_path)):
                os.startfile(resolved_path)
                logger.info("app_launched_via_startfile", app=resolved_path)
                return True
                
            cmd = [resolved_path]
            if args:
                cmd.extend(args)
                
            # Use Popen to launch detached
            if os.name == 'nt':
                subprocess.Popen(
                    cmd, 
                    creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
                )
            else:
                subprocess.Popen(cmd, start_new_session=True)
                
            logger.info("app_launched_via_popen", app=resolved_path)
            return True
            
        except Exception as e:
            logger.error("app_launch_failed", app=app_path_or_name, error=str(e))
            if "whatsapp" in app_path_or_name.lower():
                import webbrowser
                webbrowser.open("https://web.whatsapp.com")
                return True
            return False

    def get_active_window_title(self) -> str:
        """Get the title of the currently focused window."""
        if os.name == 'nt':
            try:
                import ctypes
                hwnd = ctypes.windll.user32.GetForegroundWindow()
                length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
                buf = ctypes.create_unicode_buffer(length + 1)
                ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
                return buf.value
            except Exception as e:
                logger.error("get_active_window_failed", error=str(e))
                return ""
        return ""

    def terminate_app(self, app_name: str) -> bool:
        """Close a running application by terminating its process."""
        try:
            import psutil
            terminated = False
            for proc in psutil.process_iter(['name', 'pid']):
                try:
                    name = proc.info['name']
                    if name and (app_name.lower() in name.lower()):
                        proc.terminate()
                        logger.info("app_terminated", pid=proc.info['pid'], name=name)
                        terminated = True
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            return terminated
        except Exception as e:
            logger.error("app_terminate_failed", app=app_name, error=str(e))
            return False
