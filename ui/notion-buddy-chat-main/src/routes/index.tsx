import { Conversation, ConversationContent, ConversationScrollButton } from "@/components/ai-elements/conversation";
import { Message, MessageContent, MessageResponse } from "@/components/ai-elements/message";
import { PromptInput, PromptInputButton, PromptInputFooter, PromptInputSubmit, PromptInputTextarea, PromptInputTools } from "@/components/ai-elements/prompt-input";
import { PromptInputSelect, PromptInputSelectContent, PromptInputSelectItem, PromptInputSelectTrigger, PromptInputSelectValue } from "@/components/ai-elements/prompt-input";
import { Shimmer } from "@/components/ai-elements/shimmer";
import { Button } from "@/components/ui/button";
import { TooltipProvider } from "@/components/ui/tooltip";
import assistantMark from "@/assets/jarvis_logo.png";
import catGif from "@/assets/betterttv-cat.gif";
import fahhhAudio from "@/assets/fahhh_KcgAXfs.mp3";
import secretVideo from "@/assets/Video-40535.mp4";
import thinkingVideo from "@/assets/thinking.webm";
import { createFileRoute } from "@tanstack/react-router";
import {
  ArrowDown,
  ArrowLeft,
  Brain,
  Calendar,
  ChevronDown,
  Cpu,
  Edit3,
  Eye,
  EyeOff,
  Flag,
  FolderKanban,
  Key,
  Loader2,
  Mail,
  MessageSquare,
  Menu,
  Mic,
  Moon,
  PanelLeftClose,
  Paperclip,
  Plus,
  Save,
  Search,
  Settings2,
  ShieldCheck,
  Sliders,
  Sparkles,
  Sun,
  Terminal,
  Trash2,
  Upload,
  User,
  Volume2,
  X,
} from "lucide-react";
import { useEffect, useState, useRef } from "react";
import {
  sendChatMessage,
  fetchVoiceStatus,
  fetchVoiceModels,
  fetchConversations,
  fetchConversationMessages,
  deleteConversation,
  fetchUserPreferences,
  saveUserPreferences,
  triggerTTS,
  searchMemory,
  jarvisWs,
  fetchProjects,
  createProject,
  updateProject,
  clearAllSystemData,
  fetchTerminalLogs,
  executeTerminalCommand,
  clearTerminalLogsApi,
  TerminalLogEntry,
  VoiceStatus,
  ConversationSummary,
  MemorySearchResult,
  ProjectItem,
} from "@/lib/jarvis-api";
import type { ChatModel } from "@/lib/jarvis-api";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "JARVIS — AI Desktop Assistant" },
      { name: "description", content: "Native Windows desktop AI assistant with voice and chat." },
      { property: "og:title", content: "JARVIS — AI Desktop Assistant" },
      { property: "og:description", content: "Native Windows desktop AI assistant with voice and chat." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: Index,
});

type ChatMessage = { id: number; role: "user" | "assistant"; text: string; tools_used?: string[] };

function parseMilestones(raw?: Record<string, any> | any[] | null): string[] {
  if (!raw) return [];
  if (Array.isArray(raw)) {
    return raw.map((item) => (typeof item === "string" ? item : item.title || item.name || String(item)));
  }
  if (typeof raw === "object") {
    return Object.keys(raw);
  }
  return [];
}

function serializeMilestones(list: string[]): Record<string, any> {
  const dict: Record<string, any> = {};
  list.forEach((title) => {
    dict[title] = {
      status: "completed",
    };
  });
  return dict;
}

function getInitials(name: string): string {
  if (!name.trim()) return "AA";
  const parts = name.trim().split(/\s+/);
  if (parts.length >= 2) {
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }
  return parts[0].substring(0, 2).toUpperCase();
}

function SpecialLoader() {
  return (
    <div className="flex min-h-44 flex-col items-center justify-center gap-3" aria-label="Creating a thoughtful response">
      <svg className="heart-draw h-28 w-32" viewBox="0 0 220 190" fill="none" aria-hidden="true">
        <path d="M110 168C90 145 34 112 27 68C22 38 43 18 70 19C92 20 104 37 110 51C116 37 128 20 150 19C177 18 198 38 193 68C186 112 130 145 110 168Z" stroke="var(--loader-pink)" strokeWidth="10" strokeLinecap="round" />
      </svg>
      <p className="font-serif text-lg text-foreground">Thinking with care…</p>
    </div>
  );
}

function NormalLoader() {
  return (
    <div className="flex items-center gap-3 py-3">
      <div className="flex gap-1.5" aria-hidden="true">
        <span className="quiet-dot size-1.5 rounded-full bg-primary" />
        <span className="quiet-dot size-1.5 rounded-full bg-primary" />
        <span className="quiet-dot size-1.5 rounded-full bg-primary" />
      </div>
      <Shimmer className="text-sm">JARVIS is thinking…</Shimmer>
    </div>
  );
}

const SECRET_LOADING_MESSAGES = [
  "INITIALIZING CORE SERVICES...",
  "CONNECTING NEURAL NETWORKS...",
  "STARTING REASONING ENGINE...",
  "SYNCHRONIZING MEMORY CORE...",
  "SYSTEM READY — LAUNCHING...",
];

function SecretLoadingDetailsHeader({ statusText }: { statusText: string }) {
  return (
    <div className="flex flex-col items-center justify-center text-center gap-1 mb-1">
      <h1 className="text-2xl font-bold tracking-[0.35em] text-foreground">J.A.R.V.I.S.</h1>
      <div className="text-[11px] font-semibold tracking-[0.25em] text-[#88bb00] uppercase">
        Just A Rather Very Intelligent System
      </div>
      <div className="w-60 h-[3px] bg-slate-700/40 rounded-full overflow-hidden relative my-1.5">
        <div className="absolute inset-0 bg-gradient-to-r from-transparent via-[#88bb00] to-[#ddf700] animate-pulse" />
      </div>
      <div className="text-xs font-mono tracking-widest text-muted-foreground h-5 flex items-center justify-center">
        {statusText}
      </div>
    </div>
  );
}

function HeartCanvasLoader({ onToggleAlt }: { onToggleAlt: () => void }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let animId: number;
    let scale = 11;
    let i = 0;
    let frameCount = 0;

    ctx.fillStyle = "black";
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    function step() {
      frameCount++;
      // Slow down animation: draw 1 point every 2 frames for smooth, deliberate drawing
      if (frameCount % 2 === 0) {
        if (scale > 16) {
          scale = 11;
          i = 0;
          ctx.fillStyle = "black";
          ctx.fillRect(0, 0, canvas.width, canvas.height);
        }

        const angle = (i * Math.PI * 2) / 120;
        const x = 16 * Math.pow(Math.sin(angle), 3) * scale;
        const y =
          (13 * Math.cos(angle) -
            5 * Math.cos(2 * angle) -
            2 * Math.cos(3 * angle) -
            Math.cos(4 * angle)) *
          scale;

        const cx = canvas.width / 2;
        const cy = canvas.height / 2 - 10;

        ctx.font = "bold 9px Arial";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillStyle = "#ffb6c1";
        ctx.fillText("I love you", cx + x, cy - y);

        i++;
        if (i >= 120) {
          i = 0;
          scale++;
        }
      }
      animId = requestAnimationFrame(step);
    }

    animId = requestAnimationFrame(step);
    return () => cancelAnimationFrame(animId);
  }, []);

  return (
    <div
      onClick={onToggleAlt}
      className="relative group overflow-hidden rounded-2xl border-2 border-pink-500/40 shadow-xl shadow-pink-500/20 max-w-sm w-full bg-black cursor-pointer transition-transform hover:scale-[1.01] active:scale-[0.99] flex flex-col items-center justify-center p-2"
      title="Click or press 'A' to switch mode"
    >
      <canvas ref={canvasRef} width={360} height={200} className="w-full h-48 rounded-xl bg-black" />
      <div className="absolute bottom-2.5 right-2.5 rounded-lg bg-black/80 px-2.5 py-1 text-[11px] font-mono text-pink-300 border border-pink-500/30 backdrop-blur-sm flex items-center gap-1.5 shadow-md">
        <span>Press <kbd className="px-1.5 py-0.5 rounded bg-pink-500 text-white font-bold text-xs shadow-xs">A</kbd> to switch</span>
      </div>
    </div>
  );
}

function SecretVideoLoader({ isAlt, onToggleAlt }: { isAlt: boolean; onToggleAlt: () => void }) {
  const [msgIdx, setMsgIdx] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => {
      setMsgIdx((prev) => (prev + 1) % SECRET_LOADING_MESSAGES.length);
    }, 900);
    return () => clearInterval(timer);
  }, []);

  return (
    <div className="flex flex-col items-center justify-center gap-3 py-6 animate-in fade-in duration-300">
      {isAlt ? (
        <div 
          onClick={onToggleAlt}
          className="relative group overflow-hidden rounded-2xl border-2 border-primary/40 shadow-xl shadow-primary/20 max-w-sm w-full bg-black/60 cursor-pointer transition-transform hover:scale-[1.01] active:scale-[0.99]"
          title="Click or press 'A' to switch mode"
        >
          <video
            src={thinkingVideo}
            autoPlay
            loop
            muted
            playsInline
            className="w-full h-48 object-cover rounded-xl transition-all duration-300"
          />
          <div className="absolute bottom-2.5 right-2.5 rounded-lg bg-black/80 px-2.5 py-1 text-[11px] font-mono text-primary border border-primary/30 backdrop-blur-sm flex items-center gap-1.5 shadow-md">
            <span>Press <kbd className="px-1.5 py-0.5 rounded bg-primary text-primary-foreground font-bold text-xs shadow-xs">A</kbd> to switch</span>
          </div>
        </div>
      ) : (
        <HeartCanvasLoader onToggleAlt={onToggleAlt} />
      )}
      <SecretLoadingDetailsHeader statusText={SECRET_LOADING_MESSAGES[msgIdx]} />
    </div>
  );
}

const SETTINGS_TABS = [
  { id: "profile", label: "Profile & Identity", icon: <User className="size-4" /> },
  { id: "email", label: "Email Accounts", icon: <Mail className="size-4" /> },
  { id: "voice", label: "Voice & Speech", icon: <Volume2 className="size-4" /> },
  { id: "mcp", label: "MCP Connections", icon: <Cpu className="size-4" /> },
  { id: "system", label: "System & Theme", icon: <Sliders className="size-4" /> },
  { id: "secret", label: "Secret Mode", icon: <Sparkles className="size-4 text-amber-400" /> },
];

function Index() {
  const [activeView, setActiveView] = useState<"chat" | "projects" | "settings">("chat");
  const [settingsTab, setSettingsTab] = useState<"profile" | "email" | "voice" | "mcp" | "system" | "secret">("profile");

  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [conversationId, setConversationId] = useState<string | undefined>(undefined);
  const [loading, setLoading] = useState<"special" | "normal" | null>(null);

  const [theme, setTheme] = useState<"light" | "dark">(() => {
    if (typeof window !== "undefined") {
      const saved = window.localStorage.getItem("jarvis-theme");
      const initial = saved === "light" ? "light" : "dark";
      if (initial === "dark") {
        document.documentElement.classList.add("dark");
        document.body.classList.add("dark");
      } else {
        document.documentElement.classList.remove("dark");
        document.body.classList.remove("dark");
      }
      return initial;
    }
    return "dark";
  });
  const [chatModel, setChatModel] = useState<ChatModel>("qwen");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [recents, setRecents] = useState<ConversationSummary[]>([]);
  const [deleteTarget, setDeleteTarget] = useState<ConversationSummary | null>(null);
  const [voiceStatus, setVoiceStatus] = useState<VoiceStatus>({
    wake_word_active: true,
    listening: false,
    speaking: false,
  });

  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<MemorySearchResult[]>([]);
  const [activeSearchTab, setActiveSearchTab] = useState<"all" | "chats" | "memory">("all");
  const [isSearching, setIsSearching] = useState(false);

  // Projects State
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [loadingProjects, setLoadingProjects] = useState(false);
  const [editingProject, setEditingProject] = useState<ProjectItem | null>(null);
  const [isNewProjectModal, setIsNewProjectModal] = useState(false);
  const [projectFormData, setProjectFormData] = useState<{
    name: string;
    description: string;
    deadline: string;
    status: string;
    progress: number;
  }>({ name: "", description: "", deadline: "", status: "active", progress: 0 });

  const [projectMilestones, setProjectMilestones] = useState<string[]>([]);
  const [newMilestoneInput, setNewMilestoneInput] = useState("");

  // Settings State
  const [userName, setUserName] = useState("User");
  const [userAvatar, setUserAvatar] = useState("");
  const [jarvisAddressAs, setJarvisAddressAs] = useState("Sir");
  const [enableSecrets, setEnableSecrets] = useState(false);
  const [secretLoaderAlt, setSecretLoaderAlt] = useState(false);
  const [emailAddress, setEmailAddress] = useState("");
  const [emailPassword, setEmailPassword] = useState("");
  const [showEmailPassword, setShowEmailPassword] = useState(false);
  const [voiceModel, setVoiceModel] = useState("en_US-ryan-high");
  const [downloadedVoices, setDownloadedVoices] = useState<string[]>([]);
  const [wakeWord, setWakeWord] = useState("Jarvis");

  const [mcpServers, setMcpServers] = useState<Array<{
    id: string;
    name: string;
    command: string;
    args?: string;
    status: string;
    enabled: boolean;
  }>>([
    {
      id: "filesystem",
      name: "Local Filesystem MCP",
      command: "npx -y @modelcontextprotocol/server-filesystem",
      args: "C:\\Users\\User\\Desktop",
      status: "connected",
      enabled: true,
    },
    {
      id: "github",
      name: "GitHub Tools MCP",
      command: "npx -y @modelcontextprotocol/server-github",
      args: "",
      status: "connected",
      enabled: true,
    },
  ]);

  const [isAddMcpModal, setIsAddMcpModal] = useState(false);
  const [mcpFormData, setMcpFormData] = useState({ name: "", command: "", args: "" });
  const [isClearDataModal, setIsClearDataModal] = useState(false);
  const [isClearingData, setIsClearingData] = useState(false);
  const [saveToastMsg, setSaveToastMsg] = useState<string | null>(null);

  // Terminal Modal States & Real-Time Sync
  const [isTerminalModal, setIsTerminalModal] = useState(false);
  const [terminalLogs, setTerminalLogs] = useState<TerminalLogEntry[]>([]);
  const [terminalInput, setTerminalInput] = useState("");
  const [executingTerminalCmd, setExecutingTerminalCmd] = useState(false);
  const [userScrolledUp, setUserScrolledUp] = useState(false);
  const terminalLogsEndRef = useRef<HTMLDivElement | null>(null);
  const terminalContainerRef = useRef<HTMLDivElement | null>(null);

  const loadTerminalLogs = async () => {
    const logs = await fetchTerminalLogs();
    setTerminalLogs(logs);
  };

  useEffect(() => {
    if (!isTerminalModal) return;
    loadTerminalLogs();
    const interval = setInterval(() => {
      loadTerminalLogs();
    }, 1000);
    return () => clearInterval(interval);
  }, [isTerminalModal]);

  const handleTerminalScroll = () => {
    const el = terminalContainerRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    if (distanceFromBottom > 80) {
      setUserScrolledUp(true);
    } else {
      setUserScrolledUp(false);
    }
  };

  useEffect(() => {
    if (isTerminalModal && !userScrolledUp && terminalLogsEndRef.current) {
      terminalLogsEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [terminalLogs, isTerminalModal, userScrolledUp]);

  const handleRunTerminalCommand = async () => {
    if (!terminalInput.trim() || executingTerminalCmd) return;
    const cmd = terminalInput.trim();
    setTerminalInput("");
    setExecutingTerminalCmd(true);
    setUserScrolledUp(false);
    await executeTerminalCommand(cmd);
    await loadTerminalLogs();
    setExecutingTerminalCmd(false);
  };

  // Global Ctrl+K / Cmd+K and Escape listener
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      } else if (e.key === "Escape") {
        if (isTerminalModal) {
          setIsTerminalModal(false);
        } else if (isAddMcpModal) {
          setIsAddMcpModal(false);
        } else if (isClearDataModal) {
          setIsClearDataModal(false);
        } else if (editingProject) {
          setEditingProject(null);
        } else if (isNewProjectModal) {
          setIsNewProjectModal(false);
        } else if (searchOpen) {
          setSearchOpen(false);
        } else if (deleteTarget) {
          setDeleteTarget(null);
        } else if (activeView === "settings" || activeView === "projects") {
          setActiveView("chat");
        }
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isTerminalModal, isAddMcpModal, isClearDataModal, editingProject, isNewProjectModal, searchOpen, deleteTarget, activeView]);

  // Secret loading video toggle listener (press 'A' or 'a' during active loading)
  useEffect(() => {
    const handleSecretKeyToggle = (e: KeyboardEvent) => {
      if (loading && enableSecrets && e.key.toLowerCase() === "a") {
        const activeElement = document.activeElement;
        const isInput =
          activeElement &&
          (activeElement.tagName === "INPUT" ||
            activeElement.tagName === "TEXTAREA" ||
            activeElement.isContentEditable);
        if (!isInput) {
          e.preventDefault();
          setSecretLoaderAlt((prev) => !prev);
        }
      }
    };
    window.addEventListener("keydown", handleSecretKeyToggle);
    return () => window.removeEventListener("keydown", handleSecretKeyToggle);
  }, [loading, enableSecrets]);

  // Debounced memory search
  useEffect(() => {
    if (!searchQuery.trim()) {
      setSearchResults([]);
      setIsSearching(false);
      return;
    }
    setIsSearching(true);
    const timer = setTimeout(async () => {
      try {
        const results = await searchMemory(searchQuery);
        setSearchResults(results);
      } catch {
        setSearchResults([]);
      } finally {
        setIsSearching(false);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const applyTheme = (isDark: boolean) => {
    if (isDark) {
      document.documentElement.classList.add("dark");
      document.body.classList.add("dark");
    } else {
      document.documentElement.classList.remove("dark");
      document.body.classList.remove("dark");
    }
  };

  useEffect(() => {
    const preloadTimer = setTimeout(() => {
      document.body.classList.remove("preload");
    }, 150);

    fetchUserPreferences().then((prefs) => {
      if (prefs) {
        if (prefs.user_name) setUserName(prefs.user_name);
        if (prefs.user_avatar) setUserAvatar(prefs.user_avatar);
        if (prefs.jarvis_address_as) setJarvisAddressAs(prefs.jarvis_address_as);
        if (prefs.enable_secrets !== undefined) setEnableSecrets(Boolean(prefs.enable_secrets));
        if (prefs.email_address !== undefined) setEmailAddress(prefs.email_address);
        if (prefs.email_password !== undefined) setEmailPassword(prefs.email_password);
        if (prefs.voice_model) setVoiceModel(prefs.voice_model);
        if (prefs.wake_word) setWakeWord(prefs.wake_word);
        if (prefs.mcp_servers && Array.isArray(prefs.mcp_servers)) setMcpServers(prefs.mcp_servers);

        if (prefs.theme && (prefs.theme === "light" || prefs.theme === "dark")) {
          const prefTheme = prefs.theme;
          setTheme((curr) => {
            if (curr !== prefTheme) {
              window.localStorage.setItem("jarvis-theme", prefTheme);
              applyTheme(prefTheme === "dark");
              return prefTheme;
            }
            return curr;
          });
        }
      }
    });

    const savedModel = window.localStorage.getItem("jarvis-chat-model");
    if (savedModel === "qwen" || savedModel === "ollama") {
      setChatModel(savedModel);
    }

    // Fetch initial recents & voice status
    fetchConversations().then(setRecents);
    fetchVoiceStatus().then(setVoiceStatus);
    fetchVoiceModels().then((models) => {
      if (models && Array.isArray(models) && models.length > 0) {
        setDownloadedVoices(models);
      }
    });

    // Setup WebSocket listener
    jarvisWs.connect();
    const unsubscribe = jarvisWs.subscribe((data) => {
      if (data.type === "voice.status") {
        setVoiceStatus((prev) => ({
          ...prev,
          listening: data.listening ?? prev.listening,
          speaking: data.speaking ?? prev.speaking,
        }));
      } else if (data.type === "voice.transcript") {
        if (data.text) {
          setMessages((current) => [...current, { id: Date.now(), role: "user", text: data.text }]);
          setLoading("normal");
        }
      } else if (data.type === "chat.response.done") {
        setMessages((current) => [
          ...current,
          {
            id: Date.now(),
            role: "assistant",
            text: data.content,
            tools_used: data.tools_used,
          },
        ]);
        if (data.conversation_id) setConversationId(data.conversation_id);
        setLoading(null);
      }
    });

    // Poll voice status periodically
    const pollTimer = setInterval(() => {
      fetchVoiceStatus().then(setVoiceStatus);
    }, 5000);

    return () => {
      clearTimeout(preloadTimer);
      unsubscribe();
      clearInterval(pollTimer);
    };
  }, []);

  const [catState, setCatState] = useState<"hidden" | "fading-in" | "fading-out">("hidden");
  const [catGifKey, setCatGifKey] = useState(0);

  const toggleTheme = () => {
    const nextTheme = theme === "dark" ? "light" : "dark";

    if (enableSecrets && theme === "dark" && nextTheme === "light") {
      if (Math.random() < 0.25) {
        setCatGifKey(Date.now());
        setCatState("fading-in");
        try {
          const audio = new Audio(fahhhAudio);
          audio.currentTime = 0;
          audio.play().catch((e) => console.log("Audio play failed:", e));
        } catch (err) {
          console.error("Audio error:", err);
        }

        setTimeout(() => {
          setCatState("fading-out");
        }, 1050);

        setTimeout(() => {
          setCatState("hidden");
        }, 1400);
      }
    }

    setTheme(nextTheme);
    window.localStorage.setItem("jarvis-theme", nextTheme);
    saveUserPreferences({ theme: nextTheme });
    applyTheme(nextTheme === "dark");
  };

  const changeChatModel = (value: string) => {
    if (value !== "qwen" && value !== "ollama") return;
    setChatModel(value);
    window.localStorage.setItem("jarvis-chat-model", value);
  };

  const loadConversation = async (id: string) => {
    setActiveView("chat");
    setConversationId(id);
    setLoading("normal");
    try {
      const msgs = await fetchConversationMessages(id);
      setMessages(msgs);
    } catch (err) {
      console.error("Failed to load conversation:", err);
    } finally {
      setLoading(null);
    }
  };

  const startNewChat = () => {
    setActiveView("chat");
    setMessages([]);
    setConversationId(undefined);
  };

  const openSettingsView = () => {
    setActiveView("settings");
  };

  const handleSavePreferences = async (overrides?: Record<string, any>) => {
    const updated = {
      user_name: userName,
      user_avatar: userAvatar,
      jarvis_address_as: jarvisAddressAs,
      enable_secrets: enableSecrets,
      email_address: emailAddress,
      email_password: emailPassword,
      voice_model: voiceModel,
      wake_word: wakeWord,
      mcp_servers: mcpServers,
      theme: theme,
      ...overrides,
    };
    await saveUserPreferences(updated);
    setSaveToastMsg("Settings saved persistently!");
    setTimeout(() => setSaveToastMsg(null), 2500);
  };

  const handleToggleSecrets = (newVal: boolean) => {
    setEnableSecrets(newVal);
    handleSavePreferences({ enable_secrets: newVal });
  };

  // Projects logic
  const loadProjectsList = async () => {
    setLoadingProjects(true);
    try {
      const list = await fetchProjects();
      setProjects(list);
    } finally {
      setLoadingProjects(false);
    }
  };

  const openProjectsView = () => {
    setActiveView("projects");
    loadProjectsList();
  };

  const openEditProject = (proj: ProjectItem) => {
    setEditingProject(proj);
    setProjectFormData({
      name: proj.name || "",
      description: proj.description || "",
      deadline: proj.deadline ? proj.deadline.split("T")[0] : "",
      status: proj.status || "active",
      progress: proj.progress || 0,
    });
    setProjectMilestones(parseMilestones(proj.milestones));
    setNewMilestoneInput("");
  };

  const openNewProject = () => {
    setIsNewProjectModal(true);
    setProjectFormData({
      name: "",
      description: "",
      deadline: "",
      status: "active",
      progress: 0,
    });
    setProjectMilestones([]);
    setNewMilestoneInput("");
  };

  const handleAvatarFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const reader = new FileReader();
    reader.onload = (event) => {
      const result = event.target?.result;
      if (typeof result === "string") {
        setUserAvatar(result);
        handleSavePreferences({ user_avatar: result });
      }
    };
    reader.readAsDataURL(file);
  };

  const handleAddMilestoneInModal = () => {
    const trimmed = newMilestoneInput.trim();
    if (!trimmed) return;
    if (!projectMilestones.includes(trimmed)) {
      setProjectMilestones((prev) => [...prev, trimmed]);
    }
    setNewMilestoneInput("");
  };

  const handleSaveProject = async () => {
    if (!projectFormData.name.trim()) return;
    const milestonesDict = serializeMilestones(projectMilestones);

    if (editingProject) {
      const updated = await updateProject(editingProject.id, {
        name: projectFormData.name,
        description: projectFormData.description,
        status: projectFormData.status,
        progress: projectFormData.progress,
        deadline: projectFormData.deadline || null,
        milestones: milestonesDict,
      });
      if (updated) {
        setProjects((prev) =>
          prev.map((p) =>
            p.id === editingProject.id
              ? {
                  ...p,
                  name: projectFormData.name,
                  description: projectFormData.description,
                  status: projectFormData.status,
                  progress: projectFormData.progress,
                  deadline: projectFormData.deadline || null,
                  milestones: milestonesDict,
                }
              : p
          )
        );
      }
      setEditingProject(null);
    } else if (isNewProjectModal) {
      const created = await createProject({
        name: projectFormData.name,
        description: projectFormData.description,
        deadline: projectFormData.deadline || undefined,
      });
      if (created) {
        if (projectMilestones.length > 0 || projectFormData.status !== "active" || projectFormData.progress !== 0) {
          await updateProject(created.id, {
            status: projectFormData.status,
            progress: projectFormData.progress,
            milestones: milestonesDict,
          });
        }
        loadProjectsList();
      }
      setIsNewProjectModal(false);
    }
  };

  const handleDeleteProject = async (id: string) => {
    const success = await deleteProject(id);
    if (success) {
      setProjects((prev) => prev.filter((p) => p.id !== id));
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    const targetId = deleteTarget.id;
    setDeleteTarget(null);
    const success = await deleteConversation(targetId);
    if (success) {
      setRecents((prev) => prev.filter((item) => item.id !== targetId));
      if (conversationId === targetId) {
        startNewChat();
      }
    }
  };

  const send = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || loading) return;

    setActiveView("chat");
    const userMsgId = Date.now();
    setMessages((current) => [...current, { id: userMsgId, role: "user", text: trimmed }]);
    setInput("");

    const isSpecial = trimmed.toLowerCase() === "a";
    setLoading(isSpecial ? "special" : "normal");

    try {
      const res = await sendChatMessage(trimmed, conversationId, chatModel);
      if (res.conversation_id) {
        setConversationId(res.conversation_id);
      }
      setMessages((current) => [
        ...current,
        {
          id: Date.now(),
          role: "assistant",
          text: res.response || res.error || "No response received.",
          tools_used: res.tools_used,
        },
      ]);
      fetchConversations().then(setRecents);
    } catch (err: any) {
      setMessages((current) => [
        ...current,
        {
          id: Date.now(),
          role: "assistant",
          text: "Connection error: Unable to contact JARVIS core.",
        },
      ]);
    } finally {
      setLoading(null);
    }
  };

  const handleTTSSpeakLast = () => {
    const lastAssistantMsg = [...messages].reverse().find((m) => m.role === "assistant");
    if (lastAssistantMsg?.text) {
      triggerTTS(lastAssistantMsg.text);
    } else {
      triggerTTS("JARVIS online and listening.");
    }
  };

  return (
    <TooltipProvider>
      <main className="flex h-dvh bg-background text-foreground">
        {sidebarOpen && (
          <aside className="hidden w-64 shrink-0 flex-col border-r border-border bg-sidebar p-3 md:flex h-full overflow-hidden">
            {activeView === "settings" ? (
              <>
                <div className="flex items-center justify-between px-2 py-1.5 border-b border-border/50 pb-3">
                  <div className="flex items-center gap-2.5 font-semibold text-sm">
                    <Settings2 className="size-5 text-primary" />
                    <span>JARVIS Settings</span>
                  </div>
                  <Button variant="ghost" size="icon-sm" onClick={() => setActiveView("chat")} title="Close Settings">
                    <X className="size-4" />
                  </Button>
                </div>

                <Button className="mt-4 justify-start gap-3 shadow-none text-xs" variant="outline" onClick={startNewChat}>
                  <ArrowLeft className="size-3.5" /> Back to Chat
                </Button>

                <div className="mt-6 px-3 text-xs font-semibold text-muted-foreground uppercase tracking-wider">
                  Settings Categories
                </div>

                <nav className="mt-2 flex-1 min-h-0 space-y-1.5 text-sm overflow-y-auto scrollbar-hide px-1">
                  {SETTINGS_TABS.map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => setSettingsTab(tab.id as any)}
                      className={`settings-tab-button ${settingsTab === tab.id ? "active" : ""}`}
                    >
                      <div className="flex items-center gap-2.5">
                        <span className={settingsTab === tab.id ? "text-primary" : "text-muted-foreground"}>
                          {tab.icon}
                        </span>
                        <span>{tab.label}</span>
                      </div>
                      <span className="settings-tab-dot" />
                    </button>
                  ))}
                </nav>

                <div className="mt-auto pt-3 border-t border-border px-2">
                  <Button
                    className="w-full justify-start gap-3 text-muted-foreground text-xs"
                    variant="ghost"
                    onClick={openProjectsView}
                  >
                    <FolderKanban className="size-4" />Projects
                  </Button>
                  <div className="mt-2 flex items-center gap-3 pt-2">
                    <div className="flex size-8 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-foreground overflow-hidden">
                      {userAvatar ? (
                        <img src={userAvatar} alt={userName} className="size-full object-cover" />
                      ) : (
                        getInitials(userName)
                      )}
                    </div>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">{userName}</p>
                      <p className="text-xs text-muted-foreground font-mono">JARVIS v0.1.0</p>
                    </div>
                  </div>
                </div>
              </>
            ) : (
              <>
                <div className="flex items-center justify-between px-2 py-1.5">
                  <div className="flex items-center gap-2.5 font-semibold">
                    <img src={assistantMark} alt="JARVIS" width={30} height={30} className="size-7 rounded-md" />
                    <span>J.A.R.V.I.S.</span>
                  </div>
                  <Button variant="ghost" size="icon-sm" onClick={() => setSidebarOpen(false)} aria-label="Collapse sidebar">
                    <PanelLeftClose />
                  </Button>
                </div>
                <Button className="mt-4 justify-start gap-3 shadow-none" variant="ghost" onClick={startNewChat}>
                  <Plus />New chat
                </Button>
                <Button
                  className="justify-start gap-3 shadow-none text-muted-foreground w-full group relative"
                  variant="ghost"
                  onClick={() => setSearchOpen(true)}
                >
                  <Search className="size-4" />
                  <span className="flex-1 text-left">Search memory</span>
                  <kbd className="hidden group-hover:inline-block rounded border border-border bg-muted px-1.5 py-0.5 text-[10px] font-mono text-muted-foreground">
                    Ctrl K
                  </kbd>
                </Button>
                <div className="mt-7 px-3 text-xs font-medium text-muted-foreground">Recent Conversations</div>
                <nav className="mt-2 flex-1 min-h-0 space-y-1 text-sm overflow-y-auto scrollbar-hide">
                  {recents.length === 0 ? (
                    <p className="px-3 text-xs text-muted-foreground italic">No past chats yet</p>
                  ) : (
                    recents.map((item) => (
                      <div key={item.id} className="group relative flex items-center w-full">
                        <Button
                          className={`w-full justify-start overflow-hidden font-normal text-xs pr-8 ${item.id === conversationId && activeView === "chat" ? "" : "text-muted-foreground"}`}
                          variant={item.id === conversationId && activeView === "chat" ? "secondary" : "ghost"}
                          onClick={() => loadConversation(item.id)}
                        >
                          <span className="truncate">{item.title || "Conversation"}</span>
                        </Button>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            setDeleteTarget(item);
                          }}
                          className="absolute right-1.5 opacity-0 group-hover:opacity-100 transition-opacity p-1 text-muted-foreground hover:text-red-500 rounded hover:bg-muted/80"
                          title="Delete conversation"
                          aria-label="Delete conversation"
                        >
                          <Trash2 className="size-3.5" />
                        </button>
                      </div>
                    ))
                  )}
                </nav>
                <div className="mt-auto space-y-1">
                  <Button
                    className={`w-full justify-start gap-3 ${activeView === "projects" ? "bg-accent text-accent-foreground font-medium" : "text-muted-foreground"}`}
                    variant={activeView === "projects" ? "secondary" : "ghost"}
                    onClick={openProjectsView}
                  >
                    <FolderKanban className="size-4" />Projects
                  </Button>
                  <Button
                    className="w-full justify-start gap-3 text-muted-foreground"
                    variant="ghost"
                    onClick={openSettingsView}
                  >
                    <Settings2 />Settings
                  </Button>
                  <div className="mt-2 flex items-center gap-3 border-t border-border px-2 pt-4">
                    <div className="flex size-8 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-foreground overflow-hidden">
                      {userAvatar ? (
                        <img src={userAvatar} alt={userName} className="size-full object-cover" />
                      ) : (
                        getInitials(userName)
                      )}
                    </div>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">{userName}</p>
                      <p className="text-xs text-muted-foreground font-mono">JARVIS v0.1.0</p>
                    </div>
                  </div>
                </div>
              </>
            )}
          </aside>
        )}

        <section className="flex min-w-0 flex-1 flex-col">
          {activeView === "settings" ? (
            <div className="flex flex-col h-full overflow-hidden bg-background">
              <header className="flex h-14 shrink-0 items-center justify-between border-b border-border px-6">
                <div className="flex items-center gap-3">
                  {!sidebarOpen && (
                    <Button variant="ghost" size="icon-sm" onClick={() => setSidebarOpen(true)} aria-label="Open sidebar">
                      <Menu />
                    </Button>
                  )}
                  <Button variant="ghost" size="sm" onClick={() => setActiveView("chat")} className="gap-2 text-muted-foreground hover:text-foreground">
                    <ArrowLeft className="size-4" /> Back to Chat
                  </Button>
                  <div className="h-4 w-px bg-border" />
                  <span className="font-semibold text-sm flex items-center gap-2">
                    <Settings2 className="size-4 text-primary" /> Settings / {SETTINGS_TABS.find((t) => t.id === settingsTab)?.label}
                  </span>
                </div>

                <div className="flex items-center gap-3">
                  {saveToastMsg && (
                    <span className="text-xs font-medium text-emerald-500 bg-emerald-500/10 border border-emerald-500/20 px-3 py-1 rounded-full animate-in fade-in duration-200">
                      ✓ {saveToastMsg}
                    </span>
                  )}
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    onClick={toggleTheme}
                    aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
                    className="transition-transform duration-300 hover:rotate-12 active:scale-90"
                  >
                    {theme === "dark" ? (
                      <Sun className="size-4 text-amber-400" />
                    ) : (
                      <Moon className="size-4 text-slate-600 dark:text-slate-300" />
                    )}
                  </Button>
                </div>
              </header>

              <div className="flex-1 overflow-y-auto p-6 md:p-8 max-w-4xl mx-auto w-full space-y-6">
                {/* TAB 1: Profile & Identity */}
                {settingsTab === "profile" && (
                  <div className="space-y-6 animate-in fade-in duration-200">
                    <div>
                      <h2 className="text-xl font-semibold tracking-tight">Profile & Identity</h2>
                      <p className="text-xs text-muted-foreground mt-1">
                        Customize how JARVIS recognizes you and refers to you in conversations and voice responses.
                      </p>
                    </div>

                    <div className="rounded-xl border border-border bg-card p-6 shadow-xs space-y-5">
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
                        <div>
                          <label className="block text-xs font-medium text-foreground mb-1.5">Your Full Name</label>
                          <input
                            type="text"
                            value={userName}
                            onChange={(e) => setUserName(e.target.value)}
                            placeholder="e.g. Alex Johnson"
                            className="w-full rounded-lg border border-border bg-muted/40 px-3.5 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                          />
                          <p className="text-[11px] text-muted-foreground mt-1">Displayed across your dashboard and profile badge.</p>
                        </div>

                        <div>
                          <label className="block text-xs font-medium text-foreground mb-1.5">JARVIS Addressing Title</label>
                          <input
                            type="text"
                            value={jarvisAddressAs}
                            onChange={(e) => setJarvisAddressAs(e.target.value)}
                            placeholder="e.g. Sir, Boss, Alex, Master"
                            className="w-full rounded-lg border border-border bg-muted/40 px-3.5 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                          />
                          <p className="text-[11px] text-muted-foreground mt-1">What name or honorific JARVIS uses when addressing you.</p>
                        </div>
                      </div>

                      <div>
                        <label className="block text-xs font-medium text-foreground mb-2">Profile Picture / Avatar</label>
                        <div className="flex items-center gap-4">
                          <div
                            onClick={() => document.getElementById("avatar-file-input")?.click()}
                            className="group relative flex size-14 items-center justify-center rounded-xl bg-primary/10 border border-primary/20 text-lg font-bold text-primary shrink-0 overflow-hidden shadow-xs cursor-pointer hover:opacity-90 transition-all"
                            title="Click to upload profile picture"
                          >
                            {userAvatar ? (
                              <img src={userAvatar} alt={userName} className="size-full object-cover" />
                            ) : (
                              getInitials(userName)
                            )}
                            <div className="absolute inset-0 bg-black/50 opacity-0 group-hover:opacity-100 flex items-center justify-center transition-opacity text-white text-[10px] font-medium">
                              <Upload className="size-4" />
                            </div>
                          </div>
                          <div className="flex-1 space-y-2">
                            <div className="flex items-center gap-2">
                              <input
                                type="text"
                                value={userAvatar}
                                onChange={(e) => setUserAvatar(e.target.value)}
                                placeholder="Paste Image URL or Base64 data string..."
                                className="flex-1 rounded-lg border border-border bg-muted/40 px-3.5 py-2 text-xs focus:outline-none focus:ring-1 focus:ring-primary"
                              />
                              <input
                                type="file"
                                id="avatar-file-input"
                                accept="image/*"
                                onChange={handleAvatarFileSelect}
                                className="hidden"
                              />
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                onClick={() => document.getElementById("avatar-file-input")?.click()}
                                className="gap-1.5 text-xs shrink-0 font-medium"
                              >
                                <Upload className="size-3.5 text-primary" /> Choose File
                              </Button>
                            </div>
                            <div className="flex items-center gap-2 text-xs">
                              <span className="text-muted-foreground text-[11px]">Or select avatar preset:</span>
                              <button
                                type="button"
                                onClick={() => setUserAvatar("")}
                                className="px-2 py-0.5 rounded bg-muted hover:bg-muted/80 text-[11px] border border-border"
                              >
                                Initials ({getInitials(userName)})
                              </button>
                              <button
                                type="button"
                                onClick={() => setUserAvatar("https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150")}
                                className="px-2 py-0.5 rounded bg-muted hover:bg-muted/80 text-[11px] border border-border"
                              >
                                Cyberpunk
                              </button>
                              <button
                                type="button"
                                onClick={() => setUserAvatar("https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=150")}
                                className="px-2 py-0.5 rounded bg-muted hover:bg-muted/80 text-[11px] border border-border"
                              >
                                Executive
                              </button>
                            </div>
                          </div>
                        </div>
                      </div>

                      {/* Live Preview Card */}
                      <div className="p-4 rounded-lg bg-muted/30 border border-border/60 text-xs space-y-1.5">
                        <div className="font-semibold text-foreground flex items-center gap-2">
                          <Sparkles className="size-3.5 text-primary" /> JARVIS Live Preview
                        </div>
                        <p className="text-muted-foreground italic leading-relaxed">
                          "Good evening, {jarvisAddressAs || "sir"}. All JARVIS core subsystems are online and ready for your command."
                        </p>
                      </div>

                      <div className="flex justify-end pt-2">
                        <Button size="sm" onClick={() => handleSavePreferences()} className="gap-2 font-medium">
                          <Save className="size-4" /> Save Profile Settings
                        </Button>
                      </div>
                    </div>
                  </div>
                )}

                {/* TAB 2: Email Accounts */}
                {settingsTab === "email" && (
                  <div className="space-y-6 animate-in fade-in duration-200">
                    <div>
                      <h2 className="text-xl font-semibold tracking-tight">Email Accounts</h2>
                      <p className="text-xs text-muted-foreground mt-1">
                        Configure your email credentials so JARVIS can send emails, read unread messages, and manage calendar invitations.
                      </p>
                    </div>

                    <div className="rounded-xl border border-border bg-card p-6 shadow-xs space-y-5">
                      <div className="space-y-4">
                        <div>
                          <label className="block text-xs font-medium text-foreground mb-1.5">Email Address</label>
                          <div className="relative">
                            <input
                              type="email"
                              value={emailAddress}
                              onChange={(e) => setEmailAddress(e.target.value)}
                              placeholder="e.g. yourname@gmail.com"
                              className="w-full rounded-lg border border-border bg-muted/40 pl-10 pr-3.5 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                            />
                            <Mail className="size-4 text-muted-foreground absolute left-3.5 top-2.5" />
                          </div>
                        </div>

                        <div>
                          <label className="block text-xs font-medium text-foreground mb-1.5">Email App Password / Secret Token</label>
                          <div className="relative">
                            <input
                              type={showEmailPassword ? "text" : "password"}
                              value={emailPassword}
                              onChange={(e) => setEmailPassword(e.target.value)}
                              placeholder="App-specific password (e.g. xxxx-xxxx-xxxx-xxxx)"
                              className="w-full rounded-lg border border-border bg-muted/40 pl-10 pr-10 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary font-mono"
                            />
                            <Key className="size-4 text-muted-foreground absolute left-3.5 top-2.5" />
                            <button
                              type="button"
                              onClick={() => setShowEmailPassword(!showEmailPassword)}
                              className="absolute right-3.5 top-2.5 text-muted-foreground hover:text-foreground"
                            >
                              {showEmailPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                            </button>
                          </div>
                          <p className="text-[11px] text-muted-foreground mt-1.5">
                            For Gmail, use a 16-character App Password generated from your Google Account Security settings. Credentials are stored encrypted locally.
                          </p>
                        </div>
                      </div>

                      <div className="p-3.5 rounded-lg bg-blue-500/10 border border-blue-500/20 text-xs text-blue-400 flex items-start gap-2.5">
                        <ShieldCheck className="size-4 shrink-0 mt-0.5" />
                        <div className="leading-relaxed">
                          JARVIS uses these credentials strictly for executing email commands requested by you in voice or chat.
                        </div>
                      </div>

                      <div className="flex justify-end pt-2">
                        <Button size="sm" onClick={() => handleSavePreferences()} className="gap-2 font-medium">
                          <Save className="size-4" /> Save Credentials
                        </Button>
                      </div>
                    </div>
                  </div>
                )}

                {/* TAB 3: Voice & Speech */}
                {settingsTab === "voice" && (
                  <div className="space-y-6 animate-in fade-in duration-200">
                    <div>
                      <h2 className="text-xl font-semibold tracking-tight">Voice & Speech Settings</h2>
                      <p className="text-xs text-muted-foreground mt-1">
                        Choose speech synthesis voice models, test TTS output, and customize your voice wake-up phrase.
                      </p>
                    </div>

                    <div className="rounded-xl border border-border bg-card p-6 shadow-xs space-y-6">
                      <div>
                        <div className="flex items-center justify-between mb-2">
                          <label className="text-xs font-medium text-foreground">Select JARVIS Voice Model</label>
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => triggerTTS(`Greeting ${jarvisAddressAs || 'sir'}. Voice mode testing.`)}
                            className="text-xs gap-1.5"
                          >
                            <Volume2 className="size-3.5 text-primary" /> Test Voice Audio
                          </Button>
                        </div>

                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                          {[
                            { id: "en_US-ryan-high", name: "Ryan (Deep Male - Default)", lang: "EN-US", desc: "Warm, authoritative male voice" },
                            { id: "en_US-hfc_female-medium", name: "HFC Female (Medium)", lang: "EN-US", desc: "Clear American female voice" },
                            { id: "en_GB-northern_english_male-medium", name: "Northern English Male", lang: "EN-GB", desc: "Northern British male accent" },
                            { id: "en_GB-cori-high", name: "Cori (High Quality Female)", lang: "EN-GB", desc: "High fidelity British female voice" },
                            { id: "en_GB-alan-medium", name: "Alan (Classic British Male)", lang: "EN-GB", desc: "Traditional J.A.R.V.I.S. accent" },
                            { id: "en_US-lessac-high", name: "Lessac (Natural Female)", lang: "EN-US", desc: "Clear, articulate assistant" },
                            { id: "en_US-amy-medium", name: "Amy (Soft Female)", lang: "EN-US", desc: "Gentle conversational tone" },
                            { id: "en_GB-southern_english_female-low", name: "Southern Female", lang: "EN-GB", desc: "British female voice" },
                            { id: "en_US-danny-low", name: "Danny (Expressive Male)", lang: "EN-US", desc: "Energetic natural male" },
                          ]
                          .filter((v) => (downloadedVoices.length > 0 ? downloadedVoices : ["en_US-ryan-high", "en_US-hfc_female-medium", "en_GB-northern_english_male-medium", "en_GB-cori-high"]).includes(v.id))
                          .map((v) => (
                            <div
                              key={v.id}
                              onClick={() => {
                                setVoiceModel(v.id);
                                handleSavePreferences({ voice_model: v.id });
                              }}
                              className={`p-3.5 rounded-xl border transition-all cursor-pointer flex flex-col justify-between ${
                                voiceModel === v.id
                                  ? "border-primary bg-primary/10 shadow-xs"
                                  : "border-border bg-muted/20 hover:bg-muted/60"
                              }`}
                            >
                              <div className="flex items-start justify-between">
                                <div>
                                  <h4 className="text-xs font-semibold text-foreground">{v.name}</h4>
                                  <p className="text-[11px] text-muted-foreground mt-0.5">{v.desc}</p>
                                </div>
                                <span className="text-[9px] font-mono font-semibold px-1.5 py-0.5 rounded bg-muted border border-border">
                                  {v.lang}
                                </span>
                              </div>
                              {voiceModel === v.id && (
                                <div className="mt-2 text-[10px] font-medium text-primary flex items-center gap-1">
                                  ✓ Active Voice
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>
                  </div>
                )}

                {/* TAB 4: MCP Connections & Tools */}
                {settingsTab === "mcp" && (
                  <div className="space-y-6 animate-in fade-in duration-200">
                    <div className="flex items-center justify-between">
                      <div>
                        <h2 className="text-xl font-semibold tracking-tight">MCP Connections & Tools</h2>
                        <p className="text-xs text-muted-foreground mt-1">
                          Manage Model Context Protocol (MCP) server integrations to give JARVIS custom tool access.
                        </p>
                      </div>
                      <Button size="sm" onClick={() => setIsAddMcpModal(true)} className="gap-2 text-xs font-medium">
                        <Plus className="size-4" /> Add MCP Server
                      </Button>
                    </div>

                    <div className="space-y-3">
                      {mcpServers.length === 0 ? (
                        <div className="text-center py-12 border border-dashed border-border rounded-xl p-6">
                          <Cpu className="size-10 text-muted-foreground/50 mx-auto mb-2" />
                          <p className="text-xs text-muted-foreground">No MCP servers connected.</p>
                        </div>
                      ) : (
                        mcpServers.map((server) => (
                          <div
                            key={server.id}
                            className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-4 rounded-xl border border-border bg-card shadow-xs hover:border-primary/40 transition-all"
                          >
                            <div className="flex items-start gap-3">
                              <div className="p-2.5 rounded-lg bg-primary/10 border border-primary/20 text-primary mt-0.5">
                                <Terminal className="size-4" />
                              </div>
                              <div>
                                <div className="flex items-center gap-2">
                                  <h4 className="font-semibold text-sm text-foreground">{server.name}</h4>
                                  <span className={`text-[9px] font-medium uppercase px-2 py-0.5 rounded-full border ${server.enabled ? "bg-emerald-500/10 text-emerald-500 border-emerald-500/20" : "bg-muted text-muted-foreground"}`}>
                                    {server.enabled ? "Active" : "Disabled"}
                                  </span>
                                </div>
                                <p className="text-xs font-mono text-muted-foreground mt-1 bg-muted/50 px-2 py-0.5 rounded border border-border/40 inline-block">
                                  {server.command} {server.args}
                                </p>
                              </div>
                            </div>

                            <div className="flex items-center gap-2.5 self-end sm:self-auto">
                              <button
                                type="button"
                                onClick={() => {
                                  const updated = mcpServers.map((s) =>
                                    s.id === server.id ? { ...s, enabled: !s.enabled } : s
                                  );
                                  setMcpServers(updated);
                                  handleSavePreferences({ mcp_servers: updated });
                                }}
                                className={`px-3 py-1 rounded-lg text-xs font-medium border transition-colors ${
                                  server.enabled
                                    ? "bg-muted text-foreground border-border hover:bg-muted/80"
                                    : "bg-primary text-primary-foreground border-primary"
                                }`}
                              >
                                {server.enabled ? "Disable" : "Enable"}
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  const updated = mcpServers.filter((s) => s.id !== server.id);
                                  setMcpServers(updated);
                                  handleSavePreferences({ mcp_servers: updated });
                                }}
                                className="p-1.5 text-muted-foreground hover:text-red-500 hover:bg-red-500/10 rounded"
                                title="Remove MCP Connection"
                              >
                                <Trash2 className="size-4" />
                              </button>
                            </div>
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                )}

                {/* TAB 5: System & Theme */}
                {settingsTab === "system" && (
                  <div className="space-y-6 animate-in fade-in duration-200">
                    <div>
                      <h2 className="text-xl font-semibold tracking-tight">System & General Preferences</h2>
                      <p className="text-xs text-muted-foreground mt-1">
                        Configure system runtime preferences, defaults, and interface appearance.
                      </p>
                    </div>

                    <div className="rounded-xl border border-border bg-card p-6 shadow-xs space-y-5">
                      <div className="flex items-center justify-between py-2 border-b border-border/50">
                        <div>
                          <h4 className="text-xs font-semibold text-foreground">Appearance Theme</h4>
                          <p className="text-[11px] text-muted-foreground">Switch between Dark Mode and Light Mode.</p>
                        </div>
                        <Button size="sm" variant="outline" onClick={toggleTheme} className="gap-2 text-xs">
                          {theme === "dark" ? <Sun className="size-4 text-amber-400" /> : <Moon className="size-4 text-slate-600" />}
                          {theme === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode"}
                        </Button>
                      </div>

                      <div className="flex items-center justify-between py-2 border-b border-border/50">
                        <div>
                          <h4 className="text-xs font-semibold text-foreground">Primary Chat Model</h4>
                          <p className="text-[11px] text-muted-foreground">Default LLM engine used for response generation.</p>
                        </div>
                        <select
                          value={chatModel}
                          onChange={(e) => changeChatModel(e.target.value)}
                          className="rounded-lg border border-border bg-muted/40 px-3 py-1.5 text-xs font-medium focus:outline-none focus:ring-1 focus:ring-primary"
                        >
                          <option value="qwen">Qwen 2.5 (3B Local)</option>
                          <option value="ollama">Ollama Llama 3.1 (8B Local)</option>
                        </select>
                      </div>

                      <div className="flex justify-end pt-2">
                        <Button size="sm" onClick={() => handleSavePreferences()} className="gap-2 font-medium">
                          <Save className="size-4" /> Save System Settings
                        </Button>
                      </div>
                    </div>

                    {/* Danger Zone: Clear Data */}
                    <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-6 shadow-xs space-y-3">
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                        <div>
                          <h4 className="text-sm font-semibold text-red-500 flex items-center gap-2">
                            <Trash2 className="size-4" /> Reset All System & User Data
                          </h4>
                          <p className="text-xs text-muted-foreground mt-1">
                            Permanently wipe all chat history, memory facts, profile preferences, and custom settings.
                          </p>
                        </div>
                        <Button
                          variant="destructive"
                          size="sm"
                          onClick={() => setIsClearDataModal(true)}
                          className="gap-2 font-medium bg-red-600 hover:bg-red-700 text-white shrink-0"
                        >
                          <Trash2 className="size-4" /> Clear All Data
                        </Button>
                      </div>
                    </div>
                  </div>
                )}

                {/* TAB 6: Secret Mode */}
                {settingsTab === "secret" && (
                  <div className="space-y-6 animate-in fade-in duration-200">
                    <div>
                      <h2 className="text-xl font-semibold tracking-tight flex items-center gap-2">
                        <Sparkles className="size-5 text-amber-400" /> Secret Mode
                      </h2>
                    </div>

                    <div className="rounded-xl border border-border bg-card p-6 shadow-xs">
                      <div className="flex items-center justify-between gap-4">
                        <span className="text-sm font-semibold text-foreground">Secret Mode</span>
                        <button
                          type="button"
                          onClick={() => handleToggleSecrets(!enableSecrets)}
                          className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none ${
                            enableSecrets ? "bg-primary" : "bg-muted"
                          }`}
                          role="switch"
                          aria-checked={enableSecrets}
                        >
                          <span
                            className={`pointer-events-none inline-block size-5 transform rounded-full bg-background shadow-lg ring-0 transition duration-200 ease-in-out ${
                              enableSecrets ? "translate-x-5" : "translate-x-0"
                            }`}
                          />
                        </button>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </div>
          ) : activeView === "projects" ? (
            <div className="flex flex-col h-full overflow-hidden bg-background">
              <header className="flex h-14 shrink-0 items-center justify-between border-b border-border px-6">
                <div className="flex items-center gap-3">
                  {!sidebarOpen && (
                    <Button variant="ghost" size="icon-sm" onClick={() => setSidebarOpen(true)} aria-label="Open sidebar">
                      <Menu />
                    </Button>
                  )}
                  <Button variant="ghost" size="sm" onClick={() => setActiveView("chat")} className="gap-2 text-muted-foreground hover:text-foreground">
                    <ArrowLeft className="size-4" /> Back to Chat
                  </Button>
                  <div className="h-4 w-px bg-border" />
                  <span className="font-semibold text-sm flex items-center gap-2">
                    <FolderKanban className="size-4 text-primary" /> Projects Directory
                  </span>
                </div>

                <div className="flex items-center gap-3">
                  <Button size="sm" onClick={openNewProject} className="gap-2 text-xs font-medium">
                    <Plus className="size-4" /> New Project
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    onClick={toggleTheme}
                    aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
                    className="transition-transform duration-300 hover:rotate-12 active:scale-90"
                  >
                    {theme === "dark" ? (
                      <Sun className="size-4 text-amber-400" />
                    ) : (
                      <Moon className="size-4 text-slate-600 dark:text-slate-300" />
                    )}
                  </Button>
                </div>
              </header>

              <div className="flex-1 overflow-y-auto p-6 md:p-8 max-w-6xl mx-auto w-full space-y-6">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-border/60 pb-5">
                  <div>
                    <h1 className="text-2xl font-semibold tracking-tight">Projects Dashboard</h1>
                    <p className="text-xs text-muted-foreground mt-1">
                      Manage your active projects, log completed work milestones, set deadlines, and update progress.
                    </p>
                  </div>
                  <div className="flex items-center gap-2 text-xs text-muted-foreground bg-muted/40 px-3 py-1.5 rounded-lg border border-border/50">
                    <span>Press <kbd className="font-mono bg-muted px-1 rounded">ESC</kbd> to return to chat</span>
                  </div>
                </div>

                {loadingProjects ? (
                  <div className="flex flex-col items-center justify-center py-20 text-muted-foreground gap-3">
                    <Loader2 className="size-8 animate-spin text-primary" />
                    <p className="text-sm">Loading projects...</p>
                  </div>
                ) : projects.length === 0 ? (
                  <div className="flex flex-col items-center justify-center py-20 text-center border border-dashed border-border rounded-xl p-8 bg-card/50">
                    <FolderKanban className="size-12 text-muted-foreground/50 mb-3" />
                    <h3 className="text-base font-medium">No projects found</h3>
                    <p className="text-xs text-muted-foreground max-w-sm mt-1 mb-4">
                      You haven't created any projects yet. Click below to start organizing your work.
                    </p>
                    <Button size="sm" onClick={openNewProject} className="gap-2">
                      <Plus className="size-4" /> Create First Project
                    </Button>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                    {projects.map((proj) => {
                      const statusColors: Record<string, string> = {
                        active: "bg-emerald-500/10 text-emerald-500 border-emerald-500/20",
                        completed: "bg-blue-500/10 text-blue-500 border-blue-500/20",
                        pending: "bg-amber-500/10 text-amber-500 border-amber-500/20",
                        failed: "bg-red-500/10 text-red-500 border-red-500/20",
                        cancelled: "bg-slate-500/10 text-slate-400 border-slate-500/20",
                      };
                      const statusBadgeClass = statusColors[proj.status] || statusColors.active;
                      const milestonesList = parseMilestones(proj.milestones);

                      return (
                        <div
                          key={proj.id}
                          className="group relative flex flex-col justify-between rounded-xl border border-border bg-card p-5 shadow-xs hover:shadow-md hover:border-primary/40 transition-all duration-200"
                        >
                          <div>
                            <div className="flex items-start justify-between gap-3 mb-2">
                              <h3 className="font-semibold text-base tracking-tight truncate text-foreground group-hover:text-primary transition-colors">
                                {proj.name}
                              </h3>
                              <span className={`text-[10px] font-medium uppercase tracking-wider px-2 py-0.5 rounded-full border ${statusBadgeClass}`}>
                                {proj.status}
                              </span>
                            </div>
                            <p className="text-xs text-muted-foreground line-clamp-2 mb-3 leading-relaxed">
                              {proj.description || "No description provided."}
                            </p>

                            {/* Milestones List on Card */}
                            {milestonesList.length > 0 && (
                              <div className="mt-3 pt-3 border-t border-border/40">
                                <div className="flex items-center justify-between text-[11px] font-medium text-muted-foreground mb-2">
                                  <span className="flex items-center gap-1.5">
                                    <Flag className="size-3 text-primary" /> Milestones
                                  </span>
                                  <span className="font-mono text-[10px]">
                                    {milestonesList.length} completed
                                  </span>
                                </div>
                                <div className="space-y-1.5 max-h-36 overflow-y-auto scrollbar-hide pr-1">
                                  {milestonesList.map((ms, idx) => (
                                    <div
                                      key={idx}
                                      className="flex items-center gap-2 py-0.5 px-1.5 text-xs text-foreground"
                                    >
                                      <span className="size-1.5 rounded-full bg-primary shrink-0" />
                                      <span className="truncate">{ms}</span>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            )}
                          </div>

                          <div className="space-y-3 pt-3 border-t border-border/50 mt-4">
                            <div>
                              <div className="flex items-center justify-between text-[11px] text-muted-foreground mb-1">
                                <span>Progress</span>
                                <span className="font-mono font-medium text-foreground">{proj.progress}%</span>
                              </div>
                              <div className="h-2 w-full rounded-full bg-muted overflow-hidden">
                                <div
                                  className="h-full bg-primary transition-all duration-300 rounded-full"
                                  style={{ width: `${Math.min(100, Math.max(0, proj.progress))}%` }}
                                />
                              </div>
                            </div>

                            <div className="flex items-center justify-between text-xs text-muted-foreground pt-1">
                              <div className="flex items-center gap-1.5 font-mono text-[11px]">
                                <Calendar className="size-3.5 shrink-0" />
                                <span>
                                  {proj.deadline ? new Date(proj.deadline).toLocaleDateString() : "No deadline"}
                                </span>
                              </div>
                              <div className="flex items-center gap-1">
                                <Button
                                  variant="ghost"
                                  size="icon-sm"
                                  onClick={() => openEditProject(proj)}
                                  className="hover:text-primary hover:bg-muted"
                                  title="Edit project details"
                                >
                                  <Edit3 className="size-3.5" />
                                </Button>
                                <Button
                                  variant="ghost"
                                  size="icon-sm"
                                  onClick={() => handleDeleteProject(proj.id)}
                                  className="hover:text-red-500 hover:bg-red-500/10"
                                  title="Delete project"
                                >
                                  <Trash2 className="size-3.5" />
                                </Button>
                              </div>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          ) : (
            <>
              <header className="flex h-14 shrink-0 items-center justify-between border-b border-border px-4">
                <div className="flex items-center gap-2">
                  {!sidebarOpen && (
                    <Button variant="ghost" size="icon-sm" onClick={() => setSidebarOpen(true)} aria-label="Open sidebar">
                      <Menu />
                    </Button>
                  )}
                  <Button variant="ghost" size="sm" className="gap-1 shadow-none">
                    JARVIS Core <ChevronDown className="size-3.5" />
                  </Button>
                </div>

                <div className="flex items-center gap-3">
                  <div className="flex items-center gap-2 rounded-full border border-border bg-muted/50 px-3 py-1 text-xs">
                    <span
                      className={`size-2 rounded-full ${
                        voiceStatus.listening
                          ? "bg-red-500 animate-ping"
                          : voiceStatus.speaking
                          ? "bg-blue-500 animate-pulse"
                          : voiceStatus.wake_word_active
                          ? "bg-emerald-500"
                          : "bg-amber-500"
                      }`}
                    />
                    <span className="font-medium text-muted-foreground">
                      {voiceStatus.listening
                        ? "Listening..."
                        : voiceStatus.speaking
                        ? "Speaking..."
                        : voiceStatus.wake_word_active
                        ? "Voice Active ('Jarvis')"
                        : "Voice Standby"}
                    </span>
                  </div>

                  <Button
                    variant="ghost"
                    size="icon-sm"
                    onClick={toggleTheme}
                    aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
                    className="transition-transform duration-300 hover:rotate-12 active:scale-90"
                  >
                    {theme === "dark" ? (
                      <Sun className="size-4 text-amber-400 transition-all duration-300 transform hover:rotate-45" />
                    ) : (
                      <Moon className="size-4 text-slate-600 dark:text-slate-300 transition-all duration-300 transform hover:-rotate-12" />
                    )}
                  </Button>
                </div>
              </header>

              <div className="mx-auto flex min-h-0 w-full max-w-3xl flex-1 flex-col">
                <Conversation className="min-h-0">
                  <ConversationContent className="mx-auto w-full max-w-2xl gap-7 px-5 pb-8 pt-10 md:px-8">
                    {messages.length === 0 && !loading ? (
                      <div className="flex min-h-[56vh] flex-col items-center justify-center text-center">
                        <img src={assistantMark} alt="JARVIS" width={512} height={512} className="mb-5 size-14 rounded-xl" />
                        <h1 className="font-serif text-3xl font-medium md:text-4xl">
                          How can I assist you, {jarvisAddressAs || "sir"}?
                        </h1>
                        <p className="mt-3 max-w-md text-sm leading-6 text-muted-foreground">
                          Type your command below, click the microphone, or say <kbd className="rounded border border-border bg-muted px-1.5 py-0.5 font-mono text-xs">"{wakeWord || 'Jarvis'}"</kbd> out loud at any time.
                        </p>
                      </div>
                    ) : (
                      messages.map((message) => (
                        <Message from={message.role} key={message.id}>
                          <MessageContent className={message.role === "user" ? "bg-secondary" : "max-w-[42rem] leading-7"}>
                            <MessageResponse>{message.text}</MessageResponse>
                            {message.tools_used && message.tools_used.length > 0 && (
                              <div className="mt-2 text-[11px] font-mono text-muted-foreground">
                                Tools: {message.tools_used.join(", ")}
                              </div>
                            )}
                          </MessageContent>
                        </Message>
                      ))
                    )}
                    {loading === "special" ? (
                      <SpecialLoader />
                    ) : loading ? (
                      <NormalLoader />
                    ) : null}
                  </ConversationContent>
                  <ConversationScrollButton />
                </Conversation>

                <div className="shrink-0 px-4 pb-4 md:px-8 md:pb-6">
                  <PromptInput
                    className="rounded-xl border-border bg-card shadow-sm"
                    onSubmit={({ text }) => send(text)}
                  >
                    <PromptInputTextarea
                      value={input}
                      onChange={(event) => setInput(event.target.value)}
                      placeholder="Message JARVIS or ask a command…"
                      className="min-h-16 px-4 pt-4 text-[15px]"
                    />
                    <PromptInputFooter className="px-2 pb-2">
                      <PromptInputTools>
                        <PromptInputButton
                          tooltip="Open Terminal (JARVIS Execution Logs)"
                          onClick={() => {
                            setIsTerminalModal(true);
                            loadTerminalLogs();
                          }}
                        >
                          <Terminal className="size-4 text-emerald-400" />
                        </PromptInputButton>
                        <PromptInputSelect value={chatModel} onValueChange={changeChatModel}>
                          <PromptInputSelectTrigger aria-label="Choose chat model" className="h-8 w-[104px] text-xs">
                            <PromptInputSelectValue />
                          </PromptInputSelectTrigger>
                          <PromptInputSelectContent>
                            <PromptInputSelectItem value="qwen">Qwen</PromptInputSelectItem>
                            <PromptInputSelectItem value="ollama">Ollama</PromptInputSelectItem>
                          </PromptInputSelectContent>
                        </PromptInputSelect>
                        <PromptInputButton
                          tooltip={voiceStatus.listening ? "Microphone active" : "Speak to JARVIS / Test voice"}
                          onClick={handleTTSSpeakLast}
                        >
                          {voiceStatus.speaking ? <Volume2 className="text-blue-500 animate-bounce" /> : <Mic />}
                        </PromptInputButton>
                      </PromptInputTools>
                      {loading ? (
                        <PromptInputSubmit disabled status="submitted" className="rounded-lg" />
                      ) : (
                        <PromptInputSubmit disabled={!input.trim()} className="rounded-lg" />
                      )}
                    </PromptInputFooter>
                  </PromptInput>
                  <p className="mt-2 text-center text-[11px] text-muted-foreground">
                    JARVIS continuous voice listening active. Minimize or close window to run in system tray.
                  </p>
                </div>
              </div>
            </>
          )}
        </section>

        {/* Modal Dialog for Adding MCP Server */}
        {isAddMcpModal && (
          <div
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4 animate-in fade-in duration-150"
            onClick={() => setIsAddMcpModal(false)}
          >
            <div
              className="w-full max-w-lg rounded-2xl border border-border bg-card p-6 shadow-2xl animate-in zoom-in-95 duration-150 text-foreground space-y-4"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center justify-between border-b border-border pb-3">
                <h3 className="text-lg font-semibold flex items-center gap-2">
                  <Cpu className="size-5 text-primary" /> Add MCP Server Connection
                </h3>
                <Button variant="ghost" size="icon-sm" onClick={() => setIsAddMcpModal(false)}>
                  <X className="size-4" />
                </Button>
              </div>

              <div className="space-y-4 text-xs">
                <div>
                  <label className="block font-medium text-foreground mb-1">Server Name *</label>
                  <input
                    type="text"
                    value={mcpFormData.name}
                    onChange={(e) => setMcpFormData({ ...mcpFormData, name: e.target.value })}
                    placeholder="e.g. Postgres Database MCP"
                    className="w-full rounded-lg border border-border bg-muted/40 px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                    autoFocus
                  />
                </div>

                <div>
                  <label className="block font-medium text-foreground mb-1">Executable Command *</label>
                  <input
                    type="text"
                    value={mcpFormData.command}
                    onChange={(e) => setMcpFormData({ ...mcpFormData, command: e.target.value })}
                    placeholder="e.g. npx -y @modelcontextprotocol/server-postgres"
                    className="w-full rounded-lg border border-border bg-muted/40 px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary font-mono"
                  />
                </div>

                <div>
                  <label className="block font-medium text-foreground mb-1">Arguments / Connection Parameters</label>
                  <input
                    type="text"
                    value={mcpFormData.args}
                    onChange={(e) => setMcpFormData({ ...mcpFormData, args: e.target.value })}
                    placeholder="e.g. postgresql://localhost/mydb"
                    className="w-full rounded-lg border border-border bg-muted/40 px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary font-mono"
                  />
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-3 border-t border-border">
                <Button variant="ghost" size="sm" onClick={() => setIsAddMcpModal(false)}>
                  Cancel
                </Button>
                <Button
                  size="sm"
                  disabled={!mcpFormData.name.trim() || !mcpFormData.command.trim()}
                  onClick={() => {
                    const newServer = {
                      id: Date.now().toString(),
                      name: mcpFormData.name,
                      command: mcpFormData.command,
                      args: mcpFormData.args,
                      status: "connected",
                      enabled: true,
                    };
                    const updated = [...mcpServers, newServer];
                    setMcpServers(updated);
                    handleSavePreferences({ mcp_servers: updated });
                    setIsAddMcpModal(false);
                    setMcpFormData({ name: "", command: "", args: "" });
                  }}
                  className="gap-2 font-medium"
                >
                  <Plus className="size-4" /> Add Server
                </Button>
              </div>
            </div>
          </div>
        )}

        {/* Modal Dialog for Confirming Clear All Data */}
        {isClearDataModal && (
          <div
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4 animate-in fade-in duration-150"
            onClick={() => setIsClearDataModal(false)}
          >
            <div
              className="w-full max-w-md rounded-2xl border border-red-500/40 bg-card p-6 shadow-2xl animate-in zoom-in-95 duration-150 text-foreground space-y-4"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center justify-between border-b border-border pb-3">
                <h3 className="text-lg font-semibold text-red-500 flex items-center gap-2">
                  <Trash2 className="size-5" /> Confirm Clear All Data
                </h3>
                <Button variant="ghost" size="icon-sm" onClick={() => setIsClearDataModal(false)}>
                  <X className="size-4" />
                </Button>
              </div>

              <p className="text-xs text-muted-foreground leading-relaxed">
                Are you sure you want to clear <strong>ALL DATA</strong>? This will permanently delete your chat history, memory facts, profile settings, and custom preferences. This action <strong>cannot be undone</strong>.
              </p>

              <div className="flex items-center justify-end gap-2 pt-3 border-t border-border">
                <Button variant="ghost" size="sm" onClick={() => setIsClearDataModal(false)}>
                  Cancel
                </Button>
                <Button
                  variant="destructive"
                  size="sm"
                  disabled={isClearingData}
                  onClick={async () => {
                    setIsClearingData(true);
                    const success = await clearAllSystemData();
                    setIsClearingData(false);
                    if (success) {
                      setIsClearDataModal(false);
                      setMessages([]);
                      setConversations([]);
                      setUserName("User");
                      setUserAvatar("");
                      setJarvisAddressAs("Sir");
                      setEnableSecrets(false);
                      setSaveToastMsg("All system and user data has been cleared successfully.");
                      setTimeout(() => setSaveToastMsg(null), 4000);
                    }
                  }}
                  className="gap-2 font-medium bg-red-600 hover:bg-red-700 text-white"
                >
                  {isClearingData ? <Loader2 className="size-4 animate-spin" /> : <Trash2 className="size-4" />}
                  Yes, Clear All Data
                </Button>
              </div>
            </div>
          </div>
        )}

        {/* Modal Dialog for Edit / Create Project */}
        {(editingProject || isNewProjectModal) && (
          <div
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4 animate-in fade-in duration-150"
            onClick={() => {
              setEditingProject(null);
              setIsNewProjectModal(false);
            }}
          >
            <div
              className="w-full max-w-lg rounded-2xl border border-border bg-card p-6 shadow-2xl animate-in zoom-in-95 duration-150 text-foreground space-y-4 max-h-[90vh] overflow-y-auto"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center justify-between border-b border-border pb-3">
                <h3 className="text-lg font-semibold flex items-center gap-2">
                  {editingProject ? <Edit3 className="size-5 text-primary" /> : <Plus className="size-5 text-primary" />}
                  {editingProject ? "Edit Project Details" : "Create New Project"}
                </h3>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  onClick={() => {
                    setEditingProject(null);
                    setIsNewProjectModal(false);
                  }}
                >
                  <X className="size-4" />
                </Button>
              </div>

              <div className="space-y-4 text-xs">
                <div>
                  <label className="block font-medium text-foreground mb-1">Project Name *</label>
                  <input
                    type="text"
                    value={projectFormData.name}
                    onChange={(e) => setProjectFormData({ ...projectFormData, name: e.target.value })}
                    placeholder="e.g. JARVIS Core Integration"
                    className="w-full rounded-lg border border-border bg-muted/40 px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                    autoFocus
                  />
                </div>

                <div>
                  <label className="block font-medium text-foreground mb-1">Description</label>
                  <textarea
                    rows={3}
                    value={projectFormData.description}
                    onChange={(e) => setProjectFormData({ ...projectFormData, description: e.target.value })}
                    placeholder="Describe the scope and objectives of this project..."
                    className="w-full rounded-lg border border-border bg-muted/40 px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary resize-none"
                  />
                </div>

                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block font-medium text-foreground mb-1">Status</label>
                    <select
                      value={projectFormData.status}
                      onChange={(e) => setProjectFormData({ ...projectFormData, status: e.target.value })}
                      className="w-full rounded-lg border border-border bg-muted/40 px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                    >
                      <option value="active">Active</option>
                      <option value="pending">Pending</option>
                      <option value="completed">Completed</option>
                      <option value="failed">Failed</option>
                      <option value="cancelled">Cancelled</option>
                    </select>
                  </div>

                  <div>
                    <label className="block font-medium text-foreground mb-1">Target Deadline</label>
                    <input
                      type="date"
                      value={projectFormData.deadline}
                      onChange={(e) => setProjectFormData({ ...projectFormData, deadline: e.target.value })}
                      className="w-full rounded-lg border border-border bg-muted/40 px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                    />
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between font-medium text-foreground mb-1">
                    <span>Completion Progress</span>
                    <span className="font-mono text-primary font-bold">{projectFormData.progress}%</span>
                  </div>
                  <div className="flex items-center gap-3">
                    <input
                      type="range"
                      min={0}
                      max={100}
                      step={5}
                      value={projectFormData.progress}
                      onChange={(e) => setProjectFormData({ ...projectFormData, progress: Number(e.target.value) })}
                      className="w-full accent-primary h-2 bg-muted rounded-lg cursor-pointer"
                    />
                    <input
                      type="number"
                      min={0}
                      max={100}
                      value={projectFormData.progress}
                      onChange={(e) => setProjectFormData({ ...projectFormData, progress: Math.min(100, Math.max(0, Number(e.target.value))) })}
                      className="w-16 rounded-lg border border-border bg-muted/40 px-2 py-1 text-center font-mono text-sm"
                    />
                  </div>
                </div>

                {/* Milestones Management Section in Modal (No Checkbox) */}
                <div className="pt-2 border-t border-border/60">
                  <div className="flex items-center justify-between mb-2">
                    <label className="font-medium text-foreground flex items-center gap-1.5">
                      <Flag className="size-4 text-primary" /> Completed Milestones ({projectMilestones.length})
                    </label>
                  </div>

                  <div className="space-y-1.5 mb-3 max-h-40 overflow-y-auto pr-1">
                    {projectMilestones.length === 0 ? (
                      <p className="text-muted-foreground text-[11px] italic py-1">No milestones logged yet.</p>
                    ) : (
                      projectMilestones.map((ms, idx) => (
                        <div key={idx} className="flex items-center justify-between gap-2 p-2 rounded-lg border border-border/60 bg-muted/30 hover:bg-muted/50 transition-colors">
                          <div className="flex items-center gap-2 min-w-0 flex-1">
                            <span className="size-1.5 rounded-full bg-primary shrink-0" />
                            <span className="text-xs truncate text-foreground font-medium">{ms}</span>
                          </div>
                          <button
                            type="button"
                            onClick={() => {
                              setProjectMilestones(projectMilestones.filter((_, i) => i !== idx));
                            }}
                            className="text-muted-foreground hover:text-red-500 p-1 rounded"
                            title="Remove milestone"
                          >
                            <Trash2 className="size-3.5" />
                          </button>
                        </div>
                      ))
                    )}
                  </div>

                  <div className="flex items-center gap-2">
                    <input
                      type="text"
                      value={newMilestoneInput}
                      onChange={(e) => setNewMilestoneInput(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          e.preventDefault();
                          handleAddMilestoneInModal();
                        }
                      }}
                      placeholder="Add completed milestone (e.g. basic research done)..."
                      className="w-full rounded-lg border border-border bg-muted/40 px-3 py-1.5 text-xs focus:outline-none focus:ring-1 focus:ring-primary"
                    />
                    <Button
                      type="button"
                      size="sm"
                      variant="secondary"
                      onClick={handleAddMilestoneInModal}
                      disabled={!newMilestoneInput.trim()}
                      className="text-xs shrink-0"
                    >
                      <Plus className="size-3.5" /> Add
                    </Button>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-3 border-t border-border">
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setEditingProject(null);
                    setIsNewProjectModal(false);
                  }}
                >
                  Cancel
                </Button>
                <Button
                  size="sm"
                  disabled={!projectFormData.name.trim()}
                  onClick={handleSaveProject}
                  className="gap-2 font-medium"
                >
                  <Save className="size-4" /> Save Project
                </Button>
              </div>
            </div>
          </div>
        )}

        {deleteTarget && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4 animate-in fade-in duration-150">
            <div className="w-full max-w-sm rounded-xl border border-border bg-card p-5 shadow-2xl animate-in zoom-in-95 duration-150 text-foreground">
              <h3 className="text-base font-semibold">Delete Conversation</h3>
              <p className="mt-2 text-xs leading-relaxed text-muted-foreground">
                Do you really want to delete this conversation?
              </p>
              <div className="mt-5 flex items-center justify-end gap-2.5">
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setDeleteTarget(null)}
                  className="text-xs"
                >
                  Cancel
                </Button>
                <Button
                  variant="destructive"
                  size="sm"
                  onClick={confirmDelete}
                  className="text-xs bg-red-600 hover:bg-red-700 text-white font-medium"
                >
                  Confirm
                </Button>
              </div>
            </div>
          </div>
        )}

        {searchOpen && (
          <div
            className="fixed inset-0 z-50 flex items-start justify-center pt-16 md:pt-24 bg-black/60 backdrop-blur-sm p-4 animate-in fade-in duration-150"
            onClick={() => setSearchOpen(false)}
          >
            <div
              className="w-full max-w-2xl rounded-2xl border border-border bg-card shadow-2xl overflow-hidden flex flex-col max-h-[80vh] text-foreground animate-in zoom-in-95 duration-150"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center px-4 py-3.5 border-b border-border bg-muted/20">
                <Search className="size-5 text-muted-foreground mr-3 shrink-0" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Escape") {
                      e.preventDefault();
                      setSearchOpen(false);
                    }
                  }}
                  placeholder="Search past chats & memory (Ctrl+K)..."
                  className="w-full bg-transparent text-sm focus:outline-none placeholder:text-muted-foreground font-normal"
                  autoFocus
                />
                {isSearching ? (
                  <Loader2 className="size-4 animate-spin text-muted-foreground mr-2 shrink-0" />
                ) : searchQuery ? (
                  <button
                    type="button"
                    onClick={() => setSearchQuery("")}
                    className="p-1 hover:bg-muted rounded text-muted-foreground mr-2"
                    title="Clear search query"
                  >
                    <X className="size-4" />
                  </button>
                ) : null}
                <button
                  type="button"
                  onClick={() => setSearchOpen(false)}
                  className="p-1 hover:bg-muted rounded text-muted-foreground transition-colors flex items-center gap-1"
                  title="Close search modal"
                >
                  <kbd className="hidden sm:inline-block rounded border border-border bg-muted px-1.5 py-0.5 text-[10px] font-mono text-muted-foreground shrink-0 cursor-pointer">
                    ESC
                  </kbd>
                  <X className="size-4 sm:hidden" />
                </button>
              </div>

              <div className="flex items-center gap-2 px-4 py-2 border-b border-border/50 text-xs bg-muted/10">
                <button
                  type="button"
                  onClick={() => setActiveSearchTab("all")}
                  className={`px-2.5 py-1 rounded-md transition-colors ${
                    activeSearchTab === "all" ? "bg-primary text-primary-foreground font-medium" : "text-muted-foreground hover:bg-muted"
                  }`}
                >
                  All
                </button>
                <button
                  type="button"
                  onClick={() => setActiveSearchTab("chats")}
                  className={`px-2.5 py-1 rounded-md transition-colors ${
                    activeSearchTab === "chats" ? "bg-primary text-primary-foreground font-medium" : "text-muted-foreground hover:bg-muted"
                  }`}
                >
                  Conversations ({recents.filter((c) => !searchQuery.trim() || (c.title || "").toLowerCase().includes(searchQuery.toLowerCase())).length})
                </button>
                <button
                  type="button"
                  onClick={() => setActiveSearchTab("memory")}
                  className={`px-2.5 py-1 rounded-md transition-colors ${
                    activeSearchTab === "memory" ? "bg-primary text-primary-foreground font-medium" : "text-muted-foreground hover:bg-muted"
                  }`}
                >
                  Memory Core ({searchResults.length})
                </button>
              </div>

              <div className="flex-1 overflow-y-auto p-3 space-y-4 max-h-[50vh] scrollbar-hide">
                {(activeSearchTab === "all" || activeSearchTab === "chats") && (
                  <div>
                    <div className="px-2 py-1 text-[11px] font-semibold tracking-wider uppercase text-muted-foreground flex items-center gap-1.5">
                      <MessageSquare className="size-3.5" /> Recent Conversations
                    </div>
                    {recents.filter((c) => !searchQuery.trim() || (c.title || "").toLowerCase().includes(searchQuery.toLowerCase())).length === 0 ? (
                      <p className="px-2 py-2 text-xs text-muted-foreground italic">No matching conversations</p>
                    ) : (
                      <div className="mt-1 space-y-1">
                        {recents
                          .filter((c) => !searchQuery.trim() || (c.title || "").toLowerCase().includes(searchQuery.toLowerCase()))
                          .slice(0, 10)
                          .map((item) => (
                            <button
                              key={item.id}
                              type="button"
                              onClick={() => {
                                loadConversation(item.id);
                                setSearchOpen(false);
                              }}
                              className="w-full text-left p-2.5 rounded-lg hover:bg-accent transition-colors flex items-center justify-between group cursor-pointer"
                            >
                              <div className="flex items-center gap-2.5 min-w-0">
                                <MessageSquare className="size-4 text-blue-400 shrink-0" />
                                <span className="truncate text-xs font-medium text-foreground group-hover:text-accent-foreground">
                                  {item.title || "Conversation"}
                                </span>
                              </div>
                              <span className="text-[10px] text-muted-foreground shrink-0 font-mono">
                                {item.created_at ? new Date(item.created_at).toLocaleDateString() : ""}
                              </span>
                            </button>
                          ))}
                      </div>
                    )}
                  </div>
                )}

                {(activeSearchTab === "all" || activeSearchTab === "memory") && (
                  <div>
                    <div className="px-2 py-1 text-[11px] font-semibold tracking-wider uppercase text-muted-foreground flex items-center gap-1.5">
                      <Brain className="size-3.5 text-purple-400" /> Memory Knowledge Base
                    </div>
                    {searchResults.length === 0 ? (
                      <p className="px-2 py-2 text-xs text-muted-foreground italic">
                        {searchQuery.trim() ? "No semantic memories found for this query" : "Type a query above to search memory core"}
                      </p>
                    ) : (
                      <div className="mt-1 space-y-1.5">
                        {searchResults.map((mem, idx) => (
                          <div
                            key={idx}
                            onClick={() => {
                              if (mem.conversation_id) {
                                loadConversation(mem.conversation_id);
                                setSearchOpen(false);
                              }
                            }}
                            className={`p-2.5 rounded-lg border border-border/50 bg-muted/30 transition-colors ${
                              mem.conversation_id ? "hover:bg-accent cursor-pointer" : ""
                            }`}
                          >
                            <div className="flex items-start gap-2">
                              <Sparkles className="size-3.5 text-purple-400 mt-0.5 shrink-0" />
                              <div className="flex-1 min-w-0">
                                <p className="text-xs leading-relaxed text-foreground">{mem.content}</p>
                                <div className="mt-1.5 flex items-center gap-2 text-[10px] text-muted-foreground">
                                  {mem.category && (
                                    <span className="px-1.5 py-0.5 rounded bg-muted font-mono uppercase text-[9px]">
                                      {mem.category}
                                    </span>
                                  )}
                                  {mem.score !== undefined && (
                                    <span>Score: {(mem.score * 100).toFixed(0)}%</span>
                                  )}
                                  {mem.conversation_id && (
                                    <span className="text-primary font-medium">Click to open chat →</span>
                                  )}
                                </div>
                              </div>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>

              <div className="px-4 py-2 border-t border-border bg-muted/20 text-[11px] text-muted-foreground flex items-center justify-between">
                <span>Press <kbd className="font-mono bg-muted px-1 rounded">ESC</kbd> to exit</span>
                <span>JARVIS Long-Term Memory Core</span>
              </div>
            </div>
          </div>
        )}

        {/* Terminal Modal Dialog */}
        {isTerminalModal && (
          <div
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-md p-4 animate-in fade-in duration-150"
            onClick={() => setIsTerminalModal(false)}
          >
            <div
              className="w-full max-w-4xl h-[85vh] rounded-2xl border border-slate-700/80 bg-[#090d16] text-slate-100 shadow-2xl flex flex-col overflow-hidden font-mono animate-in zoom-in-95 duration-150"
              onClick={(e) => e.stopPropagation()}
            >
              {/* Terminal Header */}
              <div className="flex items-center justify-between border-b border-slate-800 bg-[#0e1424] px-4 py-3 shrink-0">
                <div className="flex items-center gap-3">
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    onClick={() => setIsTerminalModal(false)}
                    className="h-7 w-7 text-slate-400 hover:text-slate-100 hover:bg-slate-800/80 rounded-lg transition-colors"
                    title="Close Terminal (Esc)"
                  >
                    <X className="size-4" />
                  </Button>
                  <div className="h-4 w-px bg-slate-700/60" />
                  <span className="text-xs font-semibold tracking-wider text-slate-200 flex items-center gap-2">
                    <Terminal className="size-4 text-emerald-400" /> JARVIS Core Shell & Execution Terminal
                  </span>
                </div>

                <div className="flex items-center gap-2">
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={loadTerminalLogs}
                    className="h-7 px-2.5 text-[11px] text-slate-400 hover:text-slate-100 hover:bg-slate-800/80 gap-1.5"
                    title="Refresh Logs"
                  >
                    <Sparkles className="size-3 text-emerald-400" /> Sync Live Logs
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={async () => {
                      await clearTerminalLogsApi();
                      await loadTerminalLogs();
                    }}
                    className="h-7 px-2.5 text-[11px] text-slate-400 hover:text-red-400 hover:bg-red-500/10 gap-1.5"
                    title="Clear Terminal Logs"
                  >
                    <Trash2 className="size-3" /> Clear
                  </Button>
                </div>
              </div>

              {/* Terminal Logs Output View */}
              <div
                ref={terminalContainerRef}
                onScroll={handleTerminalScroll}
                className="relative flex-1 overflow-y-auto p-4 space-y-4 text-xs font-mono scrollbar-thin scrollbar-thumb-slate-800 scrollbar-track-transparent"
              >
                {terminalLogs.length === 0 ? (
                  <div className="flex flex-col items-center justify-center py-20 text-slate-500 gap-2">
                    <Terminal className="size-8 opacity-40 text-emerald-400" />
                    <p>No terminal commands logged yet.</p>
                  </div>
                ) : (
                  terminalLogs.map((log) => (
                    <div
                      key={log.id}
                      className="rounded-lg border border-slate-800/80 bg-[#0d121f] p-3 space-y-2 shadow-xs"
                    >
                      <div className="flex items-center justify-between text-[11px] text-slate-400 border-b border-slate-800/60 pb-1.5">
                        <div className="flex items-center gap-2 font-mono">
                          <span className="text-emerald-400">$</span>
                          <span className="font-semibold text-slate-200 select-all">{log.command}</span>
                        </div>
                        <div className="flex items-center gap-2 font-mono text-[10px]">
                          <span
                            className={`px-1.5 py-0.5 rounded text-[10px] font-semibold uppercase ${
                              log.type === "system"
                                ? "bg-blue-500/10 text-blue-400 border border-blue-500/20"
                                : log.returncode === 0
                                ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/20"
                                : "bg-red-500/10 text-red-400 border border-red-500/20"
                            }`}
                          >
                            {log.type === "system" ? "SYSTEM" : `Exit ${log.returncode}`}
                          </span>
                          <span>{log.timestamp}</span>
                        </div>
                      </div>
                      <pre className="text-[11px] leading-relaxed text-slate-300 overflow-x-auto whitespace-pre-wrap font-mono selection:bg-emerald-500/30 selection:text-emerald-200">
                        {log.output}
                      </pre>
                    </div>
                  ))
                )}
                <div ref={terminalLogsEndRef} />

                {userScrolledUp && (
                  <button
                    type="button"
                    onClick={() => {
                      setUserScrolledUp(false);
                      terminalLogsEndRef.current?.scrollIntoView({ behavior: "smooth" });
                    }}
                    className="sticky bottom-2 left-1/2 -translate-x-1/2 z-10 flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-emerald-600/90 hover:bg-emerald-500 text-white text-[11px] font-semibold shadow-lg backdrop-blur-xs transition-all animate-in fade-in"
                  >
                    <ArrowDown className="size-3.5" /> Scroll to Bottom
                  </button>
                )}
              </div>

              {/* Interactive Command Prompt Line */}
              <div className="border-t border-slate-800 bg-[#0b0f1a] p-3 shrink-0">
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    handleRunTerminalCommand();
                  }}
                  className="flex items-center gap-2 bg-[#060911] border border-slate-800 rounded-lg px-3 py-1.5 focus-within:border-emerald-500/60 transition-colors"
                >
                  <span className="text-emerald-400 font-bold select-none text-sm">$</span>
                  <input
                    type="text"
                    value={terminalInput}
                    onChange={(e) => setTerminalInput(e.target.value)}
                    placeholder="Type terminal command (e.g. dir, python --version, git status)..."
                    className="w-full bg-transparent text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none font-mono"
                    disabled={executingTerminalCmd}
                  />
                  {executingTerminalCmd ? (
                    <Loader2 className="size-4 animate-spin text-emerald-400 shrink-0" />
                  ) : (
                    <Button
                      type="submit"
                      size="sm"
                      disabled={!terminalInput.trim()}
                      className="h-7 text-[11px] font-medium bg-emerald-600 hover:bg-emerald-500 text-white shrink-0 px-3"
                    >
                      Run
                    </Button>
                  )}
                </form>
              </div>
            </div>
          </div>
        )}

        {catState !== "hidden" && (
          <div
            className={`fixed inset-0 z-50 flex items-center justify-center bg-black/20 backdrop-blur-[2px] pointer-events-none transition-opacity duration-350 ease-in-out ${
              catState === "fading-in" ? "opacity-100" : "opacity-0"
            }`}
          >
            <img
              key={catGifKey}
              src={`${catGif}?t=${catGifKey}`}
              alt="BetterTTV Cat"
              className={`size-64 md:size-80 object-contain drop-shadow-2xl transition-all duration-350 ease-out ${
                catState === "fading-in"
                  ? "opacity-100 scale-100 translate-y-0"
                  : "opacity-0 scale-95 translate-y-3"
              }`}
            />
          </div>
        )}
      </main>
    </TooltipProvider>
  );
}

export default Index;
