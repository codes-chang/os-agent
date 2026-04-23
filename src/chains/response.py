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


# Prompt for LLM-based process summary
_PROCESS_SUMMARY_PROMPT = """你是一个 Linux 系统运维助手。请分析以下进程列表，生成简洁的中文总结。

进程信息：
{process_info}

用户查询：{user_query}

【重要】必须严格按照以下格式输出，每部分用 === 分隔：

=== 总体情况 ===
系统共有 X 个进程在运行

=== 高 CPU 占用进程 ===
（仅列出 CPU 使用率 > 5% 的进程，如果没有则写"无"）
- 进程名 (PID: xxx) - CPU: xx%, 内存: xx%

=== 高内存占用进程 ===
（仅列出内存使用率 > 10% 的进程，如果没有则写"无"）
- 进程名 (PID: xxx) - CPU: xx%, 内存: xx%

=== 值得关注的进程 ===
（仅列出异常进程：僵尸进程[Z]、停止进程[T]、异常用户的进程、或者系统关键进程。不要重复列出已经在上面两部分出现的进程！如果没有则写"无"）
- 进程名 (PID: xxx) - 原因

=== 建议 ===
（基于以上分析的优化建议）

【严格要求】：
1. 高 CPU 和高内存是两个独立的部分，必须分别列出
2. "值得关注的进程" 部分：绝对不要重复列出已经在"高 CPU"或"高内存"部分出现的进程！只列出真正的异常进程（僵尸、停止、异常用户等）
3. 阈值：CPU > 5%, 内存 > 10%
4. 使用简洁的中文
"""


_DISK_SUMMARY_PROMPT = """你是一个 Linux 系统运维助手。请分析以下磁盘使用情况，生成简洁的中文总结。

磁盘信息：
{disk_info}

用户查询：{user_query}

请按以下格式输出：

=== 总体情况 ===
系统有 X 个挂载点，整体存储状况：健康/需要关注/紧急

=== 紧急警告 ===
（使用率 > 90% 的挂载点，如果没有则写"无"）
- 挂载点: 使用率 XX% (已用 YY GB / 总计 ZZ GB)

=== 需要关注 ===
（使用率 > 80% 的挂载点，如果没有则写"无"）
- 挂载点: 使用率 XX% (已用 YY GB / 总计 ZZ GB)

=== 正常挂载点 ===
（其他挂载点简要列表）

=== 清理建议 ===
（哪些目录可以清理，如何优化存储）

注意：
1. 使用简洁的中文
2. 重点关注使用率高的分区
3. 给出具体的清理建议
"""


_FILE_SEARCH_SUMMARY_PROMPT = """你是一个 Linux 系统运维助手。请分析以下文件搜索结果，生成简洁的中文总结。

文件信息：
{file_info}

用户查询：{user_query}

请按以下格式输出：

=== 总体情况 ===
在 {search_path} 下找到 {count} 个匹配项（文件/目录）

=== 分类统计 ===
- 目录：X 个
- 文件：Y 个
- 大文件（>100MB）：Z 个（如果有）

=== 推荐关注 ===
（值得关注的文件：大文件、最近修改、特定类型等）

=== 操作建议 ===
（对搜索结果的操作建议）

注意：
1. 使用简洁的中文
2. 不要罗列所有文件
3. 重点关注大文件和重要文件
"""


_PORT_SUMMARY_PROMPT = """你是一个 Linux 系统运维助手。请分析以下端口监听情况，生成简洁的中文总结。

端口信息：
{port_info}

用户查询：{user_query}

请按以下格式输出：

=== 总体情况 ===
系统有 X 个端口在监听

=== 关键服务状态 ===
（检查 SSH(22), HTTP(80), HTTPS(443), 数据库端口等）
- 服务名: 端口 xxx - 状态

=== 安全检查 ===
（是否有危险端口开放，如非标准端口的高危服务）

=== 所有监听端口 ===
（简要列表）

=== 安全建议 ===
（端口安全相关建议）

注意：
1. 使用简洁的中文
2. 重点关注关键服务和安全问题
3. 给出具体的安全建议
"""


_ENVIRONMENT_SUMMARY_PROMPT = """你是一个 Linux 系统运维助手。请分析以下系统环境信息，生成简洁的中文总结。

环境信息：
{env_info}

用户查询：{user_query}

请按以下格式输出：

=== 系统概况 ===
- 操作系统：{os_info}
- 内核版本：{kernel}
- 系统架构：{arch}
- 主机名：{hostname}
- 运行时间：{uptime}

=== 资源状况 ===
（分析 CPU 和内存使用情况）

=== 系统健康度 ===
（评估系统整体健康状况：优秀/良好/一般/需关注）

=== 优化建议 ===
（系统优化、更新建议等）

注意：
1. 使用简洁的中文
2. 重点关注系统资源和性能
3. 给出具体的优化建议
"""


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


def _summarize_processes(
    processes: List[Dict[str, Any]],
    user_query: str = "查看进程",
    filter_by: str = "",
    llm: Optional[ChatOpenAI] = None,
) -> str:
    """Use LLM to summarize process information.

    Args:
        processes: List of process dictionaries with command, pid, cpu_percent, mem_percent
        user_query: The original user query
        filter_by: How processes were filtered (cpu, memory, or empty)
        llm: Optional LLM instance (creates default if not provided)

    Returns:
        Summarized process information in Chinese
    """
    if not LLM_LIBS_AVAILABLE or not processes:
        return None

    try:
        if llm is None:
            llm = _create_llm(temperature=0.3)

        # Format process information for the prompt
        process_info_lines = []
        for p in processes[:20]:  # Limit to 20 processes to avoid token overflow
            cmd = p.get("command", "")[:60]
            cpu = p.get("cpu_percent", 0)
            mem = p.get("mem_percent", 0)
            pid = p.get("pid", "N/A")
            user = p.get("user", "N/A")
            process_info_lines.append(
                f"- {cmd} (PID: {pid}, 用户: {user}, CPU: {cpu}%, 内存: {mem}%)"
            )

        process_info = "\n".join(process_info_lines)

        # Add filter context
        filter_context = ""
        if filter_by == "cpu":
            filter_context = "（按 CPU 使用率排序）"
        elif filter_by == "memory":
            filter_context = "（按内存使用率排序）"

        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", "你是一个 Linux 系统运维助手。请用简洁的中文总结进程信息。"),
                (
                    "user",
                    _PROCESS_SUMMARY_PROMPT,
                ),
            ]
        )

        chain = prompt | llm | StrOutputParser()
        summary = chain.invoke({
            "process_info": process_info + f"\n\n排序方式: {filter_context or '默认'}",
            "user_query": user_query,
        })

        return summary.strip()

    except Exception as e:
        logger.warning(f"进程信息总结失败: {e}")
        return None


def _summarize_disk_usage(
    disk_data: List[Dict[str, Any]],
    user_query: str = "检查磁盘使用情况",
    llm: Optional[ChatOpenAI] = None,
) -> str:
    """Use LLM to summarize disk usage information.

    Args:
        disk_data: List of disk usage dictionaries with filesystem, total_gb, used_gb, avail_gb, percent_used, mount_point
        user_query: The original user query
        llm: Optional LLM instance (creates default if not provided)

    Returns:
        Summarized disk usage information in Chinese
    """
    if not LLM_LIBS_AVAILABLE or not disk_data:
        return None

    try:
        if llm is None:
            llm = _create_llm(temperature=0.3)

        # Format disk information for the prompt
        disk_info_lines = []
        for d in disk_data:
            mount = d.get("mount_point", "unknown")
            percent = d.get("percent_used", 0)
            total = d.get("total_gb", 0)
            used = d.get("used_gb", 0)
            avail = d.get("avail_gb", 0)
            fs = d.get("filesystem", "unknown")
            disk_info_lines.append(
                f"- {mount}: {percent}% (已用 {used:.1f}GB / 总计 {total:.1f}GB, 可用 {avail:.1f}GB) [{fs}]"
            )

        disk_info = "\n".join(disk_info_lines)

        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", "你是一个 Linux 系统运维助手。请用简洁的中文总结磁盘使用情况。"),
                ("user", _DISK_SUMMARY_PROMPT),
            ]
        )

        chain = prompt | llm | StrOutputParser()
        summary = chain.invoke({
            "disk_info": disk_info,
            "user_query": user_query,
        })

        return summary.strip()

    except Exception as e:
        logger.warning(f"磁盘使用情况总结失败: {e}")
        return None


def _summarize_file_search(
    files: List[Dict[str, Any]],
    search_path: str,
    count: int,
    user_query: str = "搜索文件",
    llm: Optional[ChatOpenAI] = None,
) -> str:
    """Use LLM to summarize file search results.

    Args:
        files: List of file dictionaries with path, permissions, owner, size, modified, is_dir
        search_path: The path where files were searched
        count: Total number of files found
        user_query: The original user query
        llm: Optional LLM instance (creates default if not provided)

    Returns:
        Summarized file search results in Chinese
    """
    if not LLM_LIBS_AVAILABLE or not files:
        return None

    try:
        if llm is None:
            llm = _create_llm(temperature=0.3)

        # Format file information for the prompt
        file_info_lines = []
        dir_count = sum(1 for f in files if f.get("is_dir", False))
        file_count = count - dir_count

        # Count large files (>100MB)
        large_files = []
        for f in files[:50]:  # Limit to 50 files
            path = f.get("path", "")
            size = f.get("size", "")
            is_dir = f.get("is_dir", False)
            if not is_dir and size:
                # Parse size (format like "1234B", "10MB", "1GB")
                size_upper = size.upper()
                if "MB" in size_upper or "GB" in size_upper:
                    try:
                        size_val = float(size_upper.replace("MB", "").replace("GB", "").replace("B", "").strip())
                        if "GB" in size_upper or size_val > 100:
                            large_files.append(f"  - {path} ({size})")
                    except:
                        pass

        file_info_lines.append(f"目录: {dir_count} 个")
        file_info_lines.append(f"文件: {file_count} 个")
        if large_files:
            file_info_lines.append(f"大文件（>100MB）: {len(large_files)} 个")
            file_info_lines.extend(large_files[:10])  # Show up to 10 large files

        # Show sample of files
        file_info_lines.append("\n文件示例（前10个）:")
        for f in files[:10]:
            path = f.get("path", "")
            size = f.get("size", "")
            is_dir = f.get("is_dir", False)
            icon = "📁" if is_dir else "📄"
            file_info_lines.append(f"{icon} {path} ({size})")

        file_info = "\n".join(file_info_lines)

        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", "你是一个 Linux 系统运维助手。请用简洁的中文总结文件搜索结果。"),
                ("user", _FILE_SEARCH_SUMMARY_PROMPT),
            ]
        )

        chain = prompt | llm | StrOutputParser()
        summary = chain.invoke({
            "file_info": file_info,
            "search_path": search_path,
            "count": count,
            "user_query": user_query,
        })

        return summary.strip()

    except Exception as e:
        logger.warning(f"文件搜索结果总结失败: {e}")
        return None


def _summarize_ports(
    ports: List[Dict[str, Any]],
    user_query: str = "查看端口",
    llm: Optional[ChatOpenAI] = None,
) -> str:
    """Use LLM to summarize port monitoring information.

    Args:
        ports: List of port dictionaries with address, port, state, process
        user_query: The original user query
        llm: Optional LLM instance (creates default if not provided)

    Returns:
        Summarized port information in Chinese
    """
    if not LLM_LIBS_AVAILABLE or not ports:
        return None

    try:
        if llm is None:
            llm = _create_llm(temperature=0.3)

        # Format port information for the prompt
        port_info_lines = []
        critical_ports = {
            22: "SSH",
            80: "HTTP",
            443: "HTTPS",
            3306: "MySQL",
            5432: "PostgreSQL",
            6379: "Redis",
            27017: "MongoDB",
        }

        found_critical = {}
        for p in ports:
            port = p.get("port", 0)
            state = p.get("state", "")
            process = p.get("process", "unknown")
            address = p.get("address", "")

            if port in critical_ports:
                found_critical[port] = f"{critical_ports[port]}: {address} - {process} ({state})"

            port_info_lines.append(f"- 端口 {port}: {address} - {process} ({state})")

        # Build summary info
        info_parts = [f"共有 {len(ports)} 个端口在监听\n"]

        if found_critical:
            info_parts.append("【关键服务】")
            for port, info in found_critical.items():
                info_parts.append(f"  - {info}")

        info_parts.append("\n【所有端口】")
        info_parts.extend(port_info_lines[:20])

        port_info = "\n".join(info_parts)

        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", "你是一个 Linux 系统运维助手。请用简洁的中文总结端口监听情况。"),
                ("user", _PORT_SUMMARY_PROMPT),
            ]
        )

        chain = prompt | llm | StrOutputParser()
        summary = chain.invoke({
            "port_info": port_info,
            "user_query": user_query,
        })

        return summary.strip()

    except Exception as e:
        logger.warning(f"端口信息总结失败: {e}")
        return None


def _summarize_environment(
    env_data: Dict[str, Any],
    user_query: str = "检查系统环境",
    llm: Optional[ChatOpenAI] = None,
) -> str:
    """Use LLM to summarize environment detection information.

    Args:
        env_data: Environment data dictionary with environment, resources fields
        user_query: The original user query
        llm: Optional LLM instance (creates default if not provided)

    Returns:
        Summarized environment information in Chinese
    """
    if not LLM_LIBS_AVAILABLE or not env_data:
        return None

    try:
        if llm is None:
            llm = _create_llm(temperature=0.3)

        # Extract environment info
        env = env_data.get("environment", {})
        resources = env_data.get("resources", {})

        os_info = env.get("os", {})
        os_name = os_info.get("name", "unknown")
        os_version = os_info.get("version", "")

        kernel = env.get("kernel", "unknown")
        arch = env.get("architecture", "unknown")
        hostname = env.get("hostname", "unknown")
        uptime = env.get("uptime", "unknown")

        cpu_info = resources.get("cpu", "N/A")
        memory_info = resources.get("memory", "N/A")

        env_info = f"""操作系统: {os_name} {os_version}
内核版本: {kernel}
系统架构: {arch}
主机名: {hostname}
运行时间: {uptime}

CPU 信息:
{cpu_info}

内存信息:
{memory_info}"""

        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", "你是一个 Linux 系统运维助手。请用简洁的中文总结系统环境信息。"),
                ("user", _ENVIRONMENT_SUMMARY_PROMPT),
            ]
        )

        chain = prompt | llm | StrOutputParser()
        summary = chain.invoke({
            "env_info": env_info,
            "os_info": f"{os_name} {os_version}",
            "kernel": kernel,
            "arch": arch,
            "hostname": hostname,
            "uptime": uptime,
            "user_query": user_query,
        })

        return summary.strip()

    except Exception as e:
        logger.warning(f"环境信息总结失败: {e}")
        return None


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
    user_input: str = "",
    llm: Optional[ChatOpenAI] = None,
) -> str:
    """Format a response using templates (no LLM required).

    This function provides fast, deterministic responses for common scenarios
    without requiring an LLM call. For process monitoring, it can optionally
    use LLM to summarize process information.

    Args:
        intent: The type of operation that was performed
        success: Whether the operation succeeded
        data: Operation result data
        error: Error message if operation failed
        user_input: The original user request (for process summary context)
        llm: Optional LLM instance for process summary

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
                        # Use LLM to summarize disk usage
                        summary = _summarize_disk_usage(
                            disk_data=disk_usage,
                            user_query=user_input or "检查磁盘使用情况",
                            llm=llm,
                        )

                        if summary:
                            return summary

                        # Fallback to template-based response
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

                    # Use LLM to summarize file search results
                    summary = _summarize_file_search(
                        files=files,
                        search_path=search_path,
                        count=count,
                        user_query=user_input or f"搜索文件 {pattern}",
                        llm=llm,
                    )

                    if summary:
                        return summary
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
                    summary = f"进程 {process_name}"
                    if pid:
                        summary += f" (PID: {pid})"
                    if cpu_percent:
                        summary += f" 正在运行，CPU 使用率 {cpu_percent}%。"
                    else:
                        summary += " 正在运行。"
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
                            return f"没有找到与 '{specific_process}' 匹配的运行进程。"
                        return "没有找到匹配的运行进程。"

                    if specific_process:
                        matching = [p for p in processes if specific_process.lower() in p.get("command", "").lower()]
                        if not matching:
                            return f"没有找到与 '{specific_process}' 匹配的运行进程。"

                        # Use LLM to summarize matching processes
                        summary = _summarize_processes(
                            processes=matching,
                            user_query=user_input or f"查找进程 {specific_process}",
                            filter_by=filter_by,
                            llm=llm,
                        )

                        if summary:
                            return summary

                        # Fallback to template-based response
                        process_list = []
                        for p in matching[:5]:
                            cmd = p.get("command", "")[:50]
                            cpu = p.get("cpu_percent", 0)
                            mem = p.get("mem_percent", 0)
                            pid = p.get("pid", "N/A")
                            process_list.append(f"- {cmd} (PID: {pid}) - CPU: {cpu}%, 内存: {mem}%")

                        return f"找到 {len(matching)} 个与 '{specific_process}' 匹配的进程：\n" + "\n".join(process_list)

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

                    # Use LLM to summarize process information
                    summary = _summarize_processes(
                        processes=processes,
                        user_query=user_input or "查看进程",
                        filter_by=filter_by,
                        llm=llm,
                    )

                    if summary:
                        return summary

                    # Fallback to template-based response
                    if filter_by == "memory":
                        return (
                            f"系统上有 {count} 个运行进程。"
                            f"按内存使用率排序的前 {returned_count} 个：\n" + "\n".join(process_list)
                        )
                    if filter_by == "cpu":
                        return (
                            f"系统上有 {count} 个运行进程。"
                            f"按 CPU 使用率排序的前 {returned_count} 个：\n" + "\n".join(process_list)
                        )

                    return (
                        f"系统上有 {count} 个运行进程。"
                        f"以下是 {returned_count} 个当前进程：\n" + "\n".join(process_list)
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

                            # Use LLM to summarize
                            summary = _summarize_processes(
                                processes=top_processes,
                                user_query=user_input or "查看进程",
                                filter_by="cpu",
                                llm=llm,
                            )

                            if summary:
                                return summary

                            # Fallback to template-based response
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
                            # Use LLM to summarize port information
                            summary = _summarize_ports(
                                ports=ports,
                                user_query=user_input or "查看端口",
                                llm=llm,
                            )

                            if summary:
                                return summary

                            # Fallback to template-based response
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

                # Use LLM to summarize environment information
                env_data = {
                    "environment": info,
                    "resources": resources or {},
                }

                summary = _summarize_environment(
                    env_data=env_data,
                    user_query=user_input or "检查系统环境",
                    llm=llm,
                )

                if summary:
                    return summary

                # Fallback to template-based response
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
        return format_template_response(intent, success, data, error, user_input, llm)

    # Use template if requested or if data is simple
    if use_template or (llm is None and _is_simple_response(intent, success, data)):
        return format_template_response(intent, success, data, error, user_input, llm)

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
        return format_template_response(intent, success, data, error, user_input, llm)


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
        return format_template_response(intent, success, data, error, user_input, llm)

    # Use template if requested or if data is simple
    if use_template or (llm is None and _is_simple_response(intent, success, data)):
        return format_template_response(intent, success, data, error, user_input, llm)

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
        return format_template_response(intent, success, data, error, user_input, llm)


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
