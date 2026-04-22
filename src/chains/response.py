"""Response formatting chain for generating natural language responses.

This module provides both template-based and LLM-based response formatting
to generate clear, helpful natural language responses for users.
"""

import logging
from typing import Optional, List, Dict, Any

try:
    from langchain_openai import ChatOpenAI
    from langchain_core.prompts import ChatPromptTemplate
    from langchain_core.output_parsers import StrOutputParser
    LLM_LIBS_AVAILABLE = True
except ImportError:
    ChatOpenAI = Any
    ChatPromptTemplate = None
    StrOutputParser = None
    LLM_LIBS_AVAILABLE = False

from src.graph.state import IntentType, RiskLevel
from src.utils.config import settings


logger = logging.getLogger(__name__)


# Template-based responses for common scenarios
_RESPONSE_TEMPLATES = {
    IntentType.DISK_MONITOR: {
        "success": (
            "I've checked the disk usage for {path}. "
            "The filesystem is at {used_percent}% capacity "
            "with {available_gb}GB of space available."
        ),
        "error": "I encountered an error while checking disk usage: {error}",
    },
    IntentType.FILE_SEARCH: {
        "success": "{summary}",  # Will be dynamically generated
        "error": "I encountered an error while searching for files: {error}",
    },
    IntentType.PROCESS_MONITOR: {
        "success": (
            "I've checked the process status. "
            "{process_info}"
        ),
        "error": "I encountered an error while checking processes: {error}",
    },
    IntentType.PORT_MONITOR: {
        "success": (
            "I've checked the port status. "
            "{port_info}"
        ),
        "error": "I encountered an error while checking ports: {error}",
    },
    IntentType.USER_CREATE: {
        "success": (
            "I've successfully created the user '{username}'. "
            "{additional_info}"
        ),
        "error": "I encountered an error while creating the user: {error}",
    },
    IntentType.USER_LIST: {
        "success": "{user_info}",
        "error": "I encountered an error while listing users: {error}",
    },
    IntentType.USER_DELETE: {
        "success": (
            "I've successfully deleted the user '{username}'. "
            "{additional_info}"
        ),
        "error": "I encountered an error while deleting the user: {error}",
    },
    IntentType.ENVIRONMENT_DETECT: {
        "success": (
            "I've detected the system environment. "
            "{system_info}"
        ),
        "error": "I encountered an error while detecting the environment: {error}",
    },
    IntentType.MULTI_STEP: {
        "success": (
            "I've completed {completed} of {total} operations. "
            "{summary}"
        ),
        "error": "I encountered an error during the multi-step operation: {error}",
    },
    IntentType.UNKNOWN: {
        "success": "I've completed your request. {summary}",
        "error": "I encountered an error: {error}",
    },
}


# System prompt for LLM-based response formatting
_RESPONSE_SYSTEM_PROMPT = """You are a helpful Linux system operations assistant.

Your task is to generate clear, natural language responses to user requests
about system operations.

Guidelines:
- Be clear and concise
- Explain what was done and why
- Include relevant details from the operation results
- If there was an error, explain it in user-friendly terms
- If the operation was risky, mention what safety checks were performed
- Format technical information in a readable way
- Be professional but friendly

Respond with a natural language response only, no markdown formatting unless needed.
"""


def _create_response_chain(llm: ChatOpenAI):
    """Create the response formatting chain.

    Args:
        llm: The LLM instance to use for response generation

    Returns:
        A LangChain chain that formats responses
    """
    if not LLM_LIBS_AVAILABLE:
        raise RuntimeError("LLM dependencies are not installed")

    parser = StrOutputParser()

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", _RESPONSE_SYSTEM_PROMPT),
            (
                "user",
                "User request: {user_input}\n"
                "Intent: {intent}\n"
                "Success: {success}\n"
                "Data: {data}\n"
                "Error: {error}\n"
                "Risk level: {risk_level}\n"
                "Generate a helpful response:",
            ),
        ]
    )

    return prompt | llm | parser


def _create_llm(
    model: Optional[str] = None,
    temperature: float = 0.7,
    timeout: Optional[int] = None,
) -> ChatOpenAI:
    """Create an LLM instance for response formatting.

    Args:
        model: Model name to use (defaults to settings)
        temperature: Temperature for generation
        timeout: Request timeout in seconds

    Returns:
        Configured ChatOpenAI instance
    """
    if not LLM_LIBS_AVAILABLE:
        raise RuntimeError("LLM dependencies are not installed")

    if model is None:
        model = settings.llm.model
    if timeout is None:
        timeout = settings.llm.timeout

    kwargs = {
        "model": model,
        "temperature": temperature,
        "timeout": timeout,
    }

    # Add API key and base URL if configured
    if settings.llm.api_key:
        kwargs["api_key"] = settings.llm.api_key
    if settings.llm.api_base:
        kwargs["base_url"] = settings.llm.api_base

    return ChatOpenAI(**kwargs)


def _format_data_value(data: Dict[str, Any], key: str, default: str = "") -> str:
    """Helper to safely format data values.

    Args:
        data: Data dictionary
        key: Key to look up
        default: Default value if key not found

    Returns:
        Formatted string value
    """
    value = data.get(key, default)
    if value is None:
        return default
    return str(value)


def format_template_response(
    intent: IntentType,
    success: bool,
    data: Dict[str, Any],
    error: Optional[str] = None,
) -> str:
    """Format a response using templates (no LLM required).

    This function provides fast, deterministic responses for common scenarios
    without requiring an LLM call.

    Args:
        intent: The type of operation that was performed
        success: Whether the operation succeeded
        data: Operation result data
        error: Error message if operation failed

    Returns:
        Formatted natural language response

    Example:
        >>> response = format_template_response(
        ...     intent=IntentType.DISK_MONITOR,
        ...     success=True,
        ...     data={"path": "/", "used_percent": 75, "available_gb": 25}
        ... )
        >>> print(response)
        I've checked the disk usage for /. The filesystem is at 75% capacity...
    """
    templates = _RESPONSE_TEMPLATES.get(intent, _RESPONSE_TEMPLATES[IntentType.UNKNOWN])
    template_key = "success" if success else "error"
    template = templates.get(template_key, templates["success"])

    try:
        # Format template based on intent type
        if intent == IntentType.DISK_MONITOR and success:
            # Format disk usage from tool_results
            tool_results = data.get("tool_results", [])
            if tool_results and isinstance(tool_results, list) and len(tool_results) > 0:
                api_result = tool_results[0]
                raw_result = api_result.get("_raw", api_result) if isinstance(api_result, dict) else api_result

                if isinstance(raw_result, dict) and raw_result.get("success"):
                    disk_usage = raw_result.get("disk_usage", [])
                    if disk_usage:
                        # Get the most relevant filesystem (usually root or the one with most usage)
                        fs = disk_usage[0]
                        mount_point = fs.get("mount_point", "/")
                        avail_gb = fs.get("avail_gb", 0)
                        used_percent = fs.get("percent_used", "N/A")
                        total_gb = fs.get("total_gb", 0)

                        # Generate natural response
                        if used_percent != "N/A":
                            used_percent_val = float(used_percent) if isinstance(used_percent, (int, float)) else 0
                            if used_percent_val > 90:
                                status = "⚠️ 磁盘空间紧张！"
                            elif used_percent_val > 70:
                                status = "⚡ 磁盘使用率较高"
                            else:
                                status = "✅ 磁盘空间充足"

                            return (f"{status}\n\n"
                                   f"挂载点: `{mount_point}`\n"
                                   f"使用率: **{used_percent}%**\n"
                                   f"可用空间: **{avail_gb}GB** / 总共 {total_gb}GB")
            # Fallback
            return "磁盘信息获取成功，但无法解析详细数据。"
        elif intent == IntentType.FILE_SEARCH and success:
            # Format file search results from tool_results
            tool_results = data.get("tool_results", [])
            if tool_results and isinstance(tool_results, list) and len(tool_results) > 0:
                api_result = tool_results[0]
                raw_result = api_result.get("_raw", api_result) if isinstance(api_result, dict) else api_result

                if isinstance(raw_result, dict) and raw_result.get("success"):
                    count = raw_result.get("count", 0)
                    files = raw_result.get("files", [])
                    pattern = raw_result.get("pattern", "*")
                    search_path = raw_result.get("search_path", "/")

                    # Generate natural language response
                    if count == 0:
                        return f"我在 {search_path} 目录下搜索包含 '{pattern}' 的文件，但没有找到任何匹配项。"
                    elif count == 1:
                        item = files[0]
                        if isinstance(item, dict):
                            item_path = item.get("path", "")
                            is_dir = item.get("is_dir", False)
                            item_type = "目录" if is_dir else "文件"

                            # Build details string
                            details = []
                            if item.get("size"):
                                details.append(f"大小: {item['size']}")
                            if item.get("owner"):
                                details.append(f"所有者: {item['owner']}")
                            if item.get("modified"):
                                details.append(f"修改时间: {item['modified']}")

                            detail_str = f" ({', '.join(details)})" if details else ""

                            if is_dir:
                                return (f"我在 {search_path} 下找到了一个名为 '{pattern}' 的目录：`{item_path}`{detail_str}\n\n"
                                       f"这是一个目录，如果你想查看里面的文件，可以告诉我：'列出 {item_path} 下的文件'")
                            else:
                                return f"我在 {search_path} 下找到了一个文件：`{item_path}`{detail_str}"
                        else:
                            return f"我在 {search_path} 下找到了 1 个匹配项：{item}"
                    else:
                        # Multiple items
                        if files and isinstance(files[0], dict):
                            dirs = [f for f in files if f.get("is_dir", False)]
                            regular_files = [f for f in files if not f.get("is_dir", False)]

                            parts = []
                            if dirs:
                                parts.append(f"{len(dirs)} 个目录")
                            if regular_files:
                                parts.append(f"{len(regular_files)} 个文件")

                            intro = f"我在 {search_path} 下找到了 {count} 个匹配项（{' + '.join(parts)}）："

                            # List items (up to 10)
                            items_list = []
                            for f in files[:10]:
                                item_path = f.get("path", "")
                                is_dir = f.get("is_dir", False)
                                icon = "📁" if is_dir else "📄"
                                size = f.get("size", "")
                                size_str = f" ({size})" if size else ""
                                items_list.append(f"{icon} `{item_path}`{size_str}")

                            if count > 10:
                                items_list.append(f"... 还有 {count - 10} 项")

                            return intro + "\n" + "\n".join(items_list)
                        else:
                            # Simple list format
                            items_str = "\n".join([f"  - {f}" for f in files[:10]])
                            if count > 10:
                                items_str += f"\n  ... 还有 {count - 10} 项"
                            return f"我在 {search_path} 下找到了 {count} 个匹配项：\n{items_str}"
            # Fallback
            return template.format(
                matches="0",
                match_type="files",
                pattern=_format_data_value(data.get("parameters", {}), "pattern", "*"),
                location=_format_data_value(data.get("parameters", {}), "path", "/"),
                summary="Search completed.",
            )
        elif intent == IntentType.PROCESS_MONITOR and success:
            if isinstance(data, dict) and not data.get("tool_results"):
                process_name = _format_data_value(data, "process_name", "")
                pid = _format_data_value(data, "pid", "")
                cpu_percent = _format_data_value(data, "cpu_percent", "")
                if process_name:
                    summary = f"Process {process_name}"
                    if pid:
                        summary += f" (PID: {pid})"
                    if cpu_percent:
                        summary += f" is active with CPU usage {cpu_percent}%."
                    else:
                        summary += " is active."
                    return summary

            # Prefer the normalized process-display path. The older branch below
            # is left in place for compatibility with legacy encoded strings.
            tool_results = data.get("tool_results", [])
            if tool_results and isinstance(tool_results, list) and len(tool_results) > 0:
                api_result = tool_results[0]
                raw_result = api_result.get("_raw", api_result) if isinstance(api_result, dict) else api_result

                if isinstance(raw_result, dict) and "processes" in raw_result:
                    processes = raw_result.get("processes", [])
                    count = raw_result.get("count", 0)
                    returned_count = raw_result.get("returned_count", len(processes))

                    params = data.get("parameters", {})
                    specific_process = params.get("process_name", "") or raw_result.get("process_name", "")
                    filter_by = params.get("filter_by", "") or raw_result.get("filter_by", "")

                    if count == 0:
                        if specific_process:
                            return f"No running process matched '{specific_process}'."
                        return "No matching running processes were found."

                    if specific_process:
                        matching = [p for p in processes if specific_process.lower() in p.get("command", "").lower()]
                        if not matching:
                            return f"No running process matched '{specific_process}'."

                        process_list = []
                        for p in matching[:5]:
                            cmd = p.get("command", "")[:50]
                            cpu = p.get("cpu_percent", 0)
                            mem = p.get("mem_percent", 0)
                            pid = p.get("pid", "N/A")
                            process_list.append(f"- {cmd} (PID: {pid}) - CPU: {cpu}%, MEM: {mem}%")

                        return f"Found {len(matching)} process matches for '{specific_process}':\n" + "\n".join(process_list)

                    process_list = []
                    for p in processes:
                        cmd = p.get("command", "")[:45]
                        cpu = p.get("cpu_percent", 0)
                        mem = p.get("mem_percent", 0)
                        rss_mib = p.get("rss_mib")
                        pid = p.get("pid", "N/A")
                        if filter_by == "memory":
                            rss_text = f", RSS: {rss_mib} MiB" if rss_mib is not None else ""
                            process_list.append(
                                f"- {cmd} (PID: {pid}) - MEM: {mem}%{rss_text}, CPU: {cpu}%"
                            )
                        else:
                            process_list.append(f"- {cmd} (PID: {pid}) - CPU: {cpu}%, MEM: {mem}%")

                    if filter_by == "memory":
                        return (
                            f"There are {count} running processes. "
                            f"Top {returned_count} by memory usage:\n" + "\n".join(process_list)
                        )
                    if filter_by == "cpu":
                        return (
                            f"There are {count} running processes. "
                            f"Top {returned_count} by CPU usage:\n" + "\n".join(process_list)
                        )

                    return (
                        f"There are {count} running processes. "
                        f"Here are {returned_count} current processes:\n" + "\n".join(process_list)
                    )

            # Format process information from tool_results
            tool_results = data.get("tool_results", [])
            if tool_results and isinstance(tool_results, list) and len(tool_results) > 0:
                api_result = tool_results[0]
                raw_result = api_result.get("_raw", api_result) if isinstance(api_result, dict) else api_result

                if isinstance(raw_result, dict):
                    processes = raw_result.get("processes", [])
                    count = raw_result.get("count", 0)

                    # Check if user was looking for a specific process
                    params = data.get("parameters", {})
                    specific_process = params.get("process_name", "")

                    if count == 0:
                        if specific_process:
                            return f"没有找到名为 '{specific_process}' 的进程在运行。"
                        return "系统上没有找到匹配的进程。"
                    elif specific_process:
                        # Filter for the specific process
                        matching = [p for p in processes if specific_process.lower() in p.get('command', '').lower()]
                        if matching:
                            process_list = []
                            for p in matching[:5]:
                                cmd = p.get('command', '')[:50]
                                cpu = p.get('cpu_percent', 0)
                                mem = p.get('mem_percent', 0)
                                pid = p.get('pid', 'N/A')
                                process_list.append(f"📊 {cmd} (PID: {pid}) - CPU: {cpu}%, 内存: {mem}%")
                            return f"找到了 {len(matching)} 个 '{specific_process}' 相关的进程：\n" + "\n".join(process_list)
                        else:
                            return f"没有找到名为 '{specific_process}' 的进程。"
                    else:
                        # Show top processes by CPU
                        if count > 0:
                            top_processes = sorted(processes, key=lambda p: p.get("cpu_percent", 0), reverse=True)[:8]
                            process_list = []
                            for p in top_processes:
                                cmd = p.get('command', '')[:45]
                                cpu = p.get('cpu_percent', 0)
                                mem = p.get('mem_percent', 0)
                                pid = p.get('pid', 'N/A')
                                process_list.append(f"📊 {cmd} (PID: {pid}) - CPU: {cpu}%, 内存: {mem}%")

                            return f"系统上有 {count} 个进程在运行，按 CPU 使用率排序：\n" + "\n".join(process_list)
            return "进程信息获取完成。"
        elif intent == IntentType.PORT_MONITOR and success:
            # Format port information from tool_results
            tool_results = data.get("tool_results", [])
            if tool_results and isinstance(tool_results, list) and len(tool_results) > 0:
                result = tool_results[0]
                raw_result = result.get("_raw", result) if isinstance(result, dict) else result

                if isinstance(raw_result, dict):
                    ports = raw_result.get("ports", [])
                    count = raw_result.get("count", 0)

                    # Check if user was asking about a specific port
                    params = data.get("parameters", {})
                    specific_port = params.get("port", "")

                    if count == 0:
                        if specific_port:
                            return f"端口 {specific_port} **没有被占用**，可以正常使用。"
                        return "没有找到监听的端口。"
                    elif specific_port:
                        # Check if the specific port is in the results
                        port_found = any(str(p.get('port', '')) == str(specific_port) for p in ports)
                        if port_found:
                            port_info = next((p for p in ports if str(p.get('port', '')) == str(specific_port)), None)
                            if port_info:
                                address = port_info.get('address', 'N/A')
                                process = port_info.get('process', 'unknown')
                                return f"是的，端口 {specific_port} **已被占用**。\n\n监听地址: `{address}`\n占用进程: **{process}**"
                        else:
                            return f"端口 {specific_port} **没有被占用**，可以正常使用。"
                    else:
                        # General port list
                        if count > 0:
                            port_list = []
                            for p in ports[:10]:
                                port_num = p.get('port', 'N/A')
                                address = p.get('address', 'N/A')
                                process = p.get('process', 'unknown')
                                port_list.append(f"🔌 端口 {port_num}: `{address}` ({process})")

                            if count > 10:
                                port_list.append(f"... 还有 {count - 10} 个端口")

                            return f"找到了 {count} 个监听端口：\n" + "\n".join(port_list)
            return "端口信息获取完成。"
        elif intent == IntentType.USER_CREATE and success:
            # Extract username from parameters or tool result
            username = "user"
            tool_results = data.get("tool_results", [])
            if tool_results and isinstance(tool_results, list) and len(tool_results) > 0:
                api_result = tool_results[0]
                raw_result = api_result.get("_raw", api_result) if isinstance(api_result, dict) else api_result
                if isinstance(raw_result, dict):
                    username = raw_result.get("username", username)
            # Also check parameters as fallback
            if not username or username == "user":
                params = data.get("parameters", {})
                username = params.get("username", "user")

            # Generate natural response
            additional_info = _format_data_value(data, "additional_info", "")
            if additional_info:
                return f"已成功创建用户 '{username}'。{additional_info}"
            return f"已成功创建用户 '{username}'。"
        elif intent == IntentType.USER_DELETE and success:
            # Extract username from parameters or tool result
            username = "user"
            tool_results = data.get("tool_results", [])
            if tool_results and isinstance(tool_results, list) and len(tool_results) > 0:
                api_result = tool_results[0]
                raw_result = api_result.get("_raw", api_result) if isinstance(api_result, dict) else api_result
                if isinstance(raw_result, dict):
                    username = raw_result.get("username", username)
            # Also check parameters as fallback
            if not username or username == "user":
                params = data.get("parameters", {})
                username = params.get("username", "user")

            # Generate natural response
            additional_info = _format_data_value(data, "additional_info", "")
            if additional_info:
                return f"已成功删除用户 '{username}'。{additional_info}"
            return f"已成功删除用户 '{username}'。"
        elif intent == IntentType.USER_LIST and success:
            # Format user list from tool_results
            tool_results = data.get("tool_results", [])
            if tool_results and isinstance(tool_results, list) and len(tool_results) > 0:
                api_result = tool_results[0]
                raw_result = api_result.get("_raw", api_result) if isinstance(api_result, dict) else api_result

                if isinstance(raw_result, dict) and raw_result.get("success"):
                    users = raw_result.get("users", [])
                    count = raw_result.get("count", 0)

                    if count == 0:
                        return "系统上没有找到匹配的用户。"
                    elif count == 1:
                        u = users[0]
                        return (f"系统上有 1 个用户：\n"
                               f"👤 **{u['username']}** (UID: {u['uid']})\n"
                               f"   - 主目录: {u['home']}\n"
                               f"   - Shell: {u['shell']}")
                    else:
                        # Multiple users
                        user_lines = []
                        for u in users[:15]:
                            shell_short = u['shell'].split('/')[-1] if u['shell'] else 'nologin'
                            user_lines.append(f"👤 {u['username']} (UID: {u['uid']}, Shell: {shell_short})")

                        if count > 15:
                            user_lines.append(f"... 还有 {count - 15} 个用户")

                        return f"系统上有 {count} 个用户：\n" + "\n".join(user_lines)
            # Fallback
            return "无法获取用户信息。"
        elif intent == IntentType.ENVIRONMENT_DETECT and success:
            info = None
            resources = None

            tool_results = data.get("tool_results", [])
            if tool_results and isinstance(tool_results, list):
                result = tool_results[0]
                raw_result = result.get("_raw", result) if isinstance(result, dict) else result
                if isinstance(raw_result, dict) and raw_result.get("success"):
                    info = raw_result.get("environment") or raw_result.get("system_info")
                    resources = raw_result.get("resources")

            if not info and isinstance(data, dict):
                info = data.get("environment") or data.get("system_info")
                if not resources:
                    resources = data.get("resources")
                if not info and any(
                    key in data for key in ("os", "version", "kernel", "hostname", "uptime")
                ):
                    info = {
                        "os": data.get("os", "Unknown"),
                        "version": data.get("version", ""),
                        "kernel": data.get("kernel", ""),
                        "hostname": data.get("hostname", ""),
                        "uptime": data.get("uptime", ""),
                    }

            if info:
                os_info = info.get("os", "Unknown")
                if isinstance(os_info, dict):
                    os_name = os_info.get("name", "Unknown")
                    os_version = os_info.get("version", "") or info.get("version", "")
                else:
                    os_name = str(os_info or "Unknown")
                    os_version = str(info.get("version", "") or "")

                kernel = str(info.get("kernel", "") or "")
                architecture = str(info.get("architecture", info.get("arch", "")) or "")
                hostname = str(info.get("hostname", "") or "")
                current_time = str(info.get("current_time", "") or "")
                uptime = str(info.get("uptime", "") or "")

                response_parts = ["🖥️ **系统信息**"]

                os_display = os_name
                if os_version and os_version not in os_name:
                    os_display = f"{os_name} {os_version}".strip()
                response_parts.append(f"- 操作系统: `{os_display}`")

                if hostname:
                    response_parts.append(f"- 主机名: `{hostname}`")
                if current_time:
                    response_parts.append(f"- 当前时间: `{current_time}`")
                if kernel:
                    kernel_line = f"- 内核: `{kernel}`"
                    if architecture:
                        kernel_line = f"- 内核: `{kernel}` ({architecture})"
                    response_parts.append(kernel_line)
                if uptime:
                    response_parts.append(f"- 运行时间: {uptime}")

                if resources:
                    cpu_info = resources.get("cpu", "")
                    mem_info = resources.get("memory", "")
                    if cpu_info and isinstance(cpu_info, str) and cpu_info != "Unknown":
                        cpu_lines = [l.strip() for l in cpu_info.strip().split("\n") if l.strip()][:3]
                        if cpu_lines:
                            response_parts.append(f"- CPU: {'; '.join(cpu_lines)}")
                    if mem_info and isinstance(mem_info, str) and mem_info != "Unknown":
                        mem_lines = [l.strip() for l in mem_info.strip().split("\n") if l.strip()]
                        for line in mem_lines:
                            if "Mem:" in line or "内存" in line:
                                response_parts.append(f"- 内存: `{line}`")
                                break
                        else:
                            if mem_lines:
                                response_parts.append(f"- 内存: `{mem_lines[0]}`")

                return "\n".join(response_parts)

            return "系统信息已获取，但详情不可用。"
        elif intent == IntentType.MULTI_STEP and success:
            return template.format(
                completed=_format_data_value(data, "completed_steps", "0"),
                total=_format_data_value(data, "total_steps", "0"),
                summary=_format_data_value(data, "summary", "All operations completed."),
            )
        elif intent == IntentType.UNKNOWN:
            return (
                "抱歉，我暂时无法理解您的请求。\n\n"
                "我可以帮您完成以下操作：\n"
                "- 💾 磁盘使用查询\n"
                "- 📁 文件或目录搜索\n"
                "- ⚙️ 进程和端口状态检查\n"
                "- 👤 用户创建与删除\n"
                "- 🖥️ 系统环境检测\n\n"
                "请用自然语言告诉我您需要什么帮助。"
            )
        elif success:
            return template.format(summary=_format_data_value(data, "summary", "Done."))
        else:
            # Error case - provide natural Chinese error messages
            if error:
                # Map common errors to friendly messages
                if "sudo requires a password" in error.lower():
                    return "❌ 执行失败：需要 sudo 密码。请在服务器上配置免密 sudo，或者联系管理员。"
                elif "Cannot connect to SSH" in error:
                    return "❌ 无法连接到服务器，请检查网络连接和服务器状态。"
                elif "Permission denied" in error or "permission denied" in error.lower():
                    return "❌ 权限不足：无法执行该操作，可能需要管理员权限。"
                elif "user already exists" in error.lower():
                    return "❌ 创建失败：该用户名已存在。"
                elif "user does not exist" in error.lower():
                    return "❌ 操作失败：用户不存在。"
                else:
                    return f"❌ 操作失败：{error}"
            return "❌ 操作失败，请稍后重试。"

    except (KeyError, ValueError) as e:
        logger.warning(f"Template formatting error: {e}")
        # Fallback response
        if success:
            return f"Operation completed successfully. {_format_data_value(data, 'summary', '')}"
        else:
            return f"Operation failed: {error or 'Unknown error'}"


def format_response(
    user_input: str,
    intent: IntentType,
    success: bool,
    data: Dict[str, Any],
    error: Optional[str] = None,
    risk_level: RiskLevel = RiskLevel.UNKNOWN,
    context: Optional[List[Dict[str, Any]]] = None,
    llm: Optional[ChatOpenAI] = None,
    use_template: bool = False,
) -> str:
    """Format a natural language response for the user.

    This function uses LLM-based formatting by default for more natural
    responses, but can fall back to template-based formatting.

    Args:
        user_input: The original user request
        intent: The type of operation that was performed
        success: Whether the operation succeeded
        data: Operation result data
        error: Error message if operation failed
        risk_level: Risk level of the operation (for context)
        context: Optional conversation history
        llm: Optional LLM instance (creates default if not provided)
        use_template: Force template-based formatting instead of LLM

    Returns:
        Formatted natural language response

    Example:
        >>> response = format_response(
        ...     user_input="Check disk usage",
        ...     intent=IntentType.DISK_MONITOR,
        ...     success=True,
        ...     data={"/": {"used_percent": 75}}
        ... )
    """
    if not LLM_LIBS_AVAILABLE:
        return format_template_response(intent, success, data, error)

    # Use template if requested or if data is simple
    if use_template or (llm is None and _is_simple_response(intent, success, data)):
        return format_template_response(intent, success, data, error)

    try:
        # Create or use provided LLM
        if llm is None:
            llm = _create_llm(temperature=0.7)

        # Create the chain
        chain = _create_response_chain(llm)

        # Prepare input
        chain_input = {
            "user_input": user_input,
            "intent": intent.value,
            "success": success,
            "data": str(data),
            "error": error or "",
            "risk_level": risk_level.value,
        }

        # Add context if available
        if context:
            context_str = "\n".join(
                f"{msg.get('role', 'user')}: {msg.get('content', '')}"
                for msg in context[-3:]
            )
            chain_input["user_input"] = (
                f"Conversation context:\n{context_str}\n\n"
                f"Current request: {user_input}"
            )

        # Invoke the chain
        response = chain.invoke(chain_input)
        return response

    except Exception as e:
        logger.error(f"Error in LLM response formatting: {e}")
        # Fall back to template
        return format_template_response(intent, success, data, error)


async def format_response_async(
    user_input: str,
    intent: IntentType,
    success: bool,
    data: Dict[str, Any],
    error: Optional[str] = None,
    risk_level: RiskLevel = RiskLevel.UNKNOWN,
    context: Optional[List[Dict[str, Any]]] = None,
    llm: Optional[ChatOpenAI] = None,
    use_template: bool = False,
) -> str:
    """Async version of format_response.

    Args:
        user_input: The original user request
        intent: The type of operation that was performed
        success: Whether the operation succeeded
        data: Operation result data
        error: Error message if operation failed
        risk_level: Risk level of the operation (for context)
        context: Optional conversation history
        llm: Optional LLM instance (creates default if not provided)
        use_template: Force template-based formatting instead of LLM

    Returns:
        Formatted natural language response
    """
    if not LLM_LIBS_AVAILABLE:
        return format_template_response(intent, success, data, error)

    # Use template if requested or if data is simple
    if use_template or (llm is None and _is_simple_response(intent, success, data)):
        return format_template_response(intent, success, data, error)

    try:
        # Create or use provided LLM
        if llm is None:
            llm = _create_llm(temperature=0.7)

        # Create the chain
        chain = _create_response_chain(llm)

        # Prepare input
        chain_input = {
            "user_input": user_input,
            "intent": intent.value,
            "success": success,
            "data": str(data),
            "error": error or "",
            "risk_level": risk_level.value,
        }

        # Add context if available
        if context:
            context_str = "\n".join(
                f"{msg.get('role', 'user')}: {msg.get('content', '')}"
                for msg in context[-3:]
            )
            chain_input["user_input"] = (
                f"Conversation context:\n{context_str}\n\n"
                f"Current request: {user_input}"
            )

        # Invoke the chain asynchronously
        response = await chain.ainvoke(chain_input)
        return response

    except Exception as e:
        logger.error(f"Error in LLM response formatting: {e}")
        # Fall back to template
        return format_template_response(intent, success, data, error)


def _is_simple_response(intent: IntentType, success: bool, data: Dict[str, Any]) -> bool:
    """Check if response is simple enough for template formatting.

    Args:
        intent: The operation type
        success: Whether operation succeeded
        data: Operation data

    Returns:
        True if template formatting is sufficient
    """
    # Use template for simple success cases with structured data
    if success and intent in [
        IntentType.DISK_MONITOR,
        IntentType.USER_CREATE,
        IntentType.USER_DELETE,
        IntentType.ENVIRONMENT_DETECT,
    ]:
        return bool(data)  # Has structured data
    return False


class ResponseFormatter:
    """Reusable response formatter with configuration.

    This class provides a configurable response formatter that can be
    instantiated once and reused across multiple requests.
    """

    def __init__(
        self,
        llm: Optional[ChatOpenAI] = None,
        model: Optional[str] = None,
        temperature: float = 0.7,
        prefer_template: bool = False,
    ):
        """Initialize the response formatter.

        Args:
            llm: Optional LLM instance
            model: Model name (if llm not provided)
            temperature: Temperature for generation
            prefer_template: Whether to prefer templates over LLM
        """
        if llm is not None:
            self.llm = llm
        else:
            self.llm = _create_llm(model=model, temperature=temperature)

        self.prefer_template = prefer_template

    def format(
        self,
        user_input: str,
        intent: IntentType,
        success: bool,
        data: Dict[str, Any],
        error: Optional[str] = None,
        risk_level: RiskLevel = RiskLevel.UNKNOWN,
        context: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        """Format a natural language response.

        Args:
            user_input: The original user request
            intent: The type of operation that was performed
            success: Whether the operation succeeded
            data: Operation result data
            error: Error message if operation failed
            risk_level: Risk level of the operation
            context: Optional conversation history

        Returns:
            Formatted natural language response
        """
        return format_response(
            user_input=user_input,
            intent=intent,
            success=success,
            data=data,
            error=error,
            risk_level=risk_level,
            context=context,
            llm=self.llm,
            use_template=self.prefer_template,
        )

    async def format_async(
        self,
        user_input: str,
        intent: IntentType,
        success: bool,
        data: Dict[str, Any],
        error: Optional[str] = None,
        risk_level: RiskLevel = RiskLevel.UNKNOWN,
        context: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        """Async version of format.

        Args:
            user_input: The original user request
            intent: The type of operation that was performed
            success: Whether the operation succeeded
            data: Operation result data
            error: Error message if operation failed
            risk_level: Risk level of the operation
            context: Optional conversation history

        Returns:
            Formatted natural language response
        """
        return await format_response_async(
            user_input=user_input,
            intent=intent,
            success=success,
            data=data,
            error=error,
            risk_level=risk_level,
            context=context,
            llm=self.llm,
            use_template=self.prefer_template,
        )


# Global formatter instance
_formatter: Optional[ResponseFormatter] = None


def get_formatter() -> ResponseFormatter:
    """Get the global response formatter instance.

    Returns:
        The shared ResponseFormatter instance
    """
    global _formatter
    if _formatter is None:
        _formatter = ResponseFormatter()
    return _formatter


__all__ = [
    "format_response",
    "format_response_async",
    "format_template_response",
    "ResponseFormatter",
    "get_formatter",
]
