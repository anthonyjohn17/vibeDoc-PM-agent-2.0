import gradio as gr
import requests
import os
import logging
import json
import tempfile
import re
import html
from datetime import datetime, timedelta
from typing import Optional, Tuple, Dict, Any, List
from urllib.parse import urlparse

# Modular imports
from config import config
# mcp_direct_client removed; use enhanced_mcp_client
from export_manager import export_manager
from prompt_optimizer import prompt_optimizer
from explanation_manager import explanation_manager, ProcessingStage
from plan_editor import plan_editor

# Logging
logging.basicConfig(
    level=getattr(logging, config.log_level),
    format=config.log_format
)
logger = logging.getLogger(__name__)

# API settings
API_KEY = config.ai_model.api_key
API_URL = config.ai_model.api_url

# Startup logging
logger.info("🚀 VibeDoc PM Agent 2.0 — your AI product manager and architect")
logger.info("📦 Version: 2.0.0 | Open Source Edition")
logger.info(f"📊 Configuration: {json.dumps(config.get_config_summary(), ensure_ascii=False, indent=2)}")

# Validate configuration
config_errors = config.validate_config()
if config_errors:
    for key, error in config_errors.items():
        logger.warning(f"⚠️ Configuration Warning {key}: {error}")

def get_processing_explanation() -> str:
    """Return the processing trace narrative."""
    return explanation_manager.get_processing_explanation()

def show_explanation() -> Tuple[str, str, str]:
    """Show the trace view."""
    explanation = get_processing_explanation()
    return (
        gr.update(visible=False),  # hide plan_output
        gr.update(value=explanation, visible=True),  # show process_explanation
        gr.update(visible=True)   # show hide_explanation_btn
    )

def hide_explanation() -> Tuple[str, str, str]:
    """Restore the plan view."""
    return (
        gr.update(visible=True),   # show plan_output
        gr.update(visible=False),  # hide process_explanation
        gr.update(visible=False)   # hide hide_explanation_btn
    )

def optimize_user_idea(user_idea: str) -> Tuple[str, str]:
    """
    Refine the user's idea text
    
    Args:
        user_idea: raw user text
        
    Returns:
        Tuple[str, str]: (refined text, status markdown)
    """
    if not user_idea or not user_idea.strip():
        return "", "❌ Enter your product idea first."
    
    # Delegate to prompt optimizer
    success, optimized_idea, suggestions = prompt_optimizer.optimize_user_input(user_idea)
    
    if success:
        optimization_info = f"""
## ✨ Idea refined successfully!

**🎯 Notes:**
{suggestions}

**💡 Tips:** The refined text is richer and usually yields a stronger plan. You can:
- Generate the plan straight from this text
- Tweak it manually before generating
- Click "Optimize again" for another variation
"""
        return optimized_idea, optimization_info
    else:
        return user_idea, f"⚠️ Optimization failed: {suggestions}"

def validate_input(user_idea: str) -> Tuple[bool, str]:
    """Validate user idea length/content."""
    if not user_idea or not user_idea.strip():
        return False, "❌ Please enter your product idea."
    
    if len(user_idea.strip()) < 10:
        return False, "❌ Description is too short — add more detail."
    
    return True, ""

def validate_url(url: str) -> bool:
    """Basic URL sanity check."""
    try:
        result = urlparse(url)
        return all([result.scheme, result.netloc])
    except Exception:
        return False

def fetch_knowledge_from_url_via_mcp(url: str) -> tuple[bool, str]:
    """Fetch page knowledge via async MCP adapters."""
    from enhanced_mcp_client import call_fetch_mcp_async, call_deepwiki_mcp_async
    
    # Route to the best MCP tool
    if "deepwiki.org" in url.lower():
        # DeepWiki MCP handles deepwiki.org
        try:
            logger.info(f"🔍 deepwiki.org detected — DeepWiki MCP: {url}")
            result = call_deepwiki_mcp_async(url)
            
            if result.success and result.data and len(result.data.strip()) > 10:
                logger.info(f"✅ DeepWiki MCP ok — {len(result.data)} chars in {result.execution_time:.2f}s")
                return True, result.data
            else:
                logger.warning(f"⚠️ DeepWiki MCP failed — falling back to Fetch: {result.error_message}")
        except Exception as e:
            logger.error(f"❌ DeepWiki MCP error — falling back to Fetch: {str(e)}")
    
    # Generic async Fetch MCP
    try:
        logger.info(f"🌐 Fetch MCP: {url}")
        result = call_fetch_mcp_async(url, max_length=8000)  # higher content cap
        
        if result.success and result.data and len(result.data.strip()) > 10:
            logger.info(f"✅ Fetch MCP ok — {len(result.data)} chars in {result.execution_time:.2f}s")
            return True, result.data
        else:
            logger.warning(f"⚠️ Fetch MCP failed: {result.error_message}")
            return False, f"MCP call failed: {result.error_message or 'unknown error'}"
    except Exception as e:
        logger.error(f"❌ Fetch MCP error: {str(e)}")
        return False, f"MCP exception: {str(e)}"

def get_mcp_status_display() -> str:
    """Markdown summary of MCP health tests."""
    try:
        from enhanced_mcp_client import async_mcp_client

        # Quick connectivity probe
        services_status = []

        # Fetch MCP probe
        fetch_test_result = async_mcp_client.call_mcp_service_async(
            "fetch", "fetch", {"url": "https://httpbin.org/get", "max_length": 100}
        )
        fetch_ok = fetch_test_result.success
        fetch_time = fetch_test_result.execution_time

        # DeepWiki MCP probe
        deepwiki_test_result = async_mcp_client.call_mcp_service_async(
            "deepwiki", "deepwiki_fetch", {"url": "https://deepwiki.org/openai/openai-python", "mode": "aggregate"}
        )
        deepwiki_ok = deepwiki_test_result.success
        deepwiki_time = deepwiki_test_result.execution_time

        # Compose markdown
        fetch_icon = "✅" if fetch_ok else "❌"
        deepwiki_icon = "✅" if deepwiki_ok else "❌"

        status_lines = [
            "## 🚀 Async MCP services",
            f"- {fetch_icon} **Fetch MCP**: {'online' if fetch_ok else 'offline'} (general fetch)"
        ]
        
        if fetch_ok:
            status_lines.append(f"  ⏱️ Latency: {fetch_time:.2f}s")
        
        status_lines.append(f"- {deepwiki_icon} **DeepWiki MCP**: {'online' if deepwiki_ok else 'offline'} (deepwiki.org only)")
        
        if deepwiki_ok:
            status_lines.append(f"  ⏱️ Latency: {deepwiki_time:.2f}s")
        
        status_lines.extend([
            "",
            "🧠 **Async routing:**",
            "- `deepwiki.org` → DeepWiki MCP (async/SSE)",
            "- Everything else → Fetch MCP (async)", 
            "- HTTP 202 → SSE stream → result",
            "- Automatic fallback + recovery"
        ])
        
        return "\n".join(status_lines)
        
    except Exception as e:
        return f"## MCP status\n- ❌ **Health check failed**: {str(e)}\n- 💡 Ensure enhanced_mcp_client.py is present"

def call_mcp_service(url: str, payload: Dict[str, Any], service_name: str, timeout: int = 120) -> Tuple[bool, str]:
    """Unified synchronous MCP HTTP helper
    
    Args:
        url: MCP endpoint URL
        payload: JSON payload
        service_name: label for logs
        timeout: seconds
        
    Returns:
        (success, data): result tuple
    """
    try:
        logger.info(f"🔥 DEBUG: Calling {service_name} MCP service at {url}")
        logger.info(f"🔥 DEBUG: Payload: {json.dumps(payload, ensure_ascii=False, indent=2)}")
        
        response = requests.post(
            url,
            headers={"Content-Type": "application/json"},
            json=payload,
            timeout=timeout
        )
        
        logger.info(f"🔥 DEBUG: Response status: {response.status_code}")
        logger.info(f"🔥 DEBUG: Response headers: {dict(response.headers)}")
        
        try:
            response_data = response.json()
            logger.info(f"🔥 DEBUG: Response JSON: {json.dumps(response_data, ensure_ascii=False, indent=2)}")
        except:
            response_text = response.text[:1000]  # truncate debug log
            logger.info(f"🔥 DEBUG: Response text: {response_text}")
        
        if response.status_code == 200:
            data = response.json()
            
            # Try common response shapes
            content = None
            if "data" in data and data["data"]:
                content = data["data"]
            elif "result" in data and data["result"]:
                content = data["result"]
            elif "content" in data and data["content"]:
                content = data["content"]
            elif "message" in data and data["message"]:
                content = data["message"]
            else:
                # Fallback: stringify entire JSON
                content = str(data)
            
            if content and len(str(content).strip()) > 10:
                logger.info(f"✅ {service_name} MCP service returned {len(str(content))} characters")
                return True, str(content)
            else:
                logger.warning(f"⚠️ {service_name} MCP service returned empty or invalid data: {data}")
                return False, f"❌ {service_name} MCP returned empty or invalid payload"
        else:
            logger.error(f"❌ {service_name} MCP service failed with status {response.status_code}")
            logger.error(f"❌ Response content: {response.text[:500]}")
            return False, f"❌ {service_name} MCP HTTP {response.status_code}"
            
    except requests.exceptions.Timeout:
        logger.error(f"⏰ {service_name} MCP service timeout after {timeout}s")
        return False, f"❌ {service_name} MCP timeout"
    except requests.exceptions.ConnectionError as e:
        logger.error(f"🔌 {service_name} MCP service connection failed: {str(e)}")
        return False, f"❌ {service_name} MCP connection failed"
    except Exception as e:
        logger.error(f"💥 {service_name} MCP service error: {str(e)}")
        return False, f"❌ {service_name} MCP error: {str(e)}"

def fetch_external_knowledge(reference_url: str) -> str:
    """Fetch external knowledge via MCP orchestration (no fabricated links downstream)."""
    if not reference_url or not reference_url.strip():
        return ""
    
    # HEAD request reachability probe
    url = reference_url.strip()
    logger.info(f"🔍 Processing reference URL: {url}")
    
    try:
        # Lightweight HEAD check
        logger.info(f"🌐 Checking URL reachability: {url}")
        response = requests.head(url, timeout=10, allow_redirects=True)
        logger.info(f"📡 HEAD result: HTTP {response.status_code}")
        
        if response.status_code >= 400:
            logger.warning(f"⚠️ URL not reachable: {url} (HTTP {response.status_code})")
            return f"""
## ⚠️ Reference link notice

**🔗 URL provided**: {url}

**❌ Link status**: Not reachable (HTTP {response.status_code})

**💡 Suggestions**: 
- Check that the URL is correct
- Or remove the reference link and use AI-only mode
- The model will draft a professional plan from your idea

---
"""
        else:
            logger.info(f"✅ URL reachable (HTTP {response.status_code})")
            
    except requests.exceptions.Timeout:
        logger.warning(f"⏰ URL validation timeout: {url}")
        return f"""
## 🔗 Reference link handling

**📍 URL provided**: {url}

**⏰ Status**: Link validation timed out

**🤖 Model behavior**: Proceeds from your idea without relying on the link

**💡 Note**: To keep quality high, the model completes the plan from your description and avoids uncertain external text

---
"""
    except Exception as e:
        logger.warning(f"⚠️ URL validation error: {url} — {str(e)}")
        return f"""
## 🔗 Reference link handling

**📍 URL provided**: {url}

**🔍 Status**: Link reachability could not be verified ({str(e)[:100]})

**🤖 Model behavior**: Proceeds from your idea without relying on the link

**💡 Note**: To keep quality high, the model completes the plan from your description and avoids uncertain external text

---
"""
    
    # Invoke MCP fetch
    logger.info("🔄 Invoking MCP knowledge fetch...")
    mcp_start_time = datetime.now()
    success, knowledge = fetch_knowledge_from_url_via_mcp(url)
    mcp_duration = (datetime.now() - mcp_start_time).total_seconds()
    
    logger.info(f"📊 MCP result ok={success} chars={len(knowledge) if knowledge else 0} time={mcp_duration:.2f}s")
    
    if success and knowledge and len(knowledge.strip()) > 50:
        # Successful MCP payload
        logger.info(f"✅ MCP fetched {len(knowledge)} chars")
        
        # Reject payloads that look like hard errors
        if not any(keyword in knowledge.lower() for keyword in ['error', 'failed', 'unavailable']):
            return f"""
## 📚 External knowledge reference

**🔗 Source URL**: {url}

**✅ Retrieval status**: Successfully retrieved via MCP

**📊 Preview**: Retrieved {len(knowledge)} characters of reference text

---

{knowledge}

---
"""
        else:
            logger.warning(f"⚠️ MCP payload looks like an error: {knowledge[:200]}")
    else:
        # MCP unusable → user-facing fallback block
        logger.warning("⚠️ MCP call failed or returned unusable payload")
        
        # Capture MCP markdown status
        mcp_status = get_mcp_status_display()
        logger.info(f"🔍 MCP diagnostics: {mcp_status}")
        
        return f"""
## 🔗 External knowledge handling

**📍 Reference URL**: {url}

**🎯 Mode**: Intelligent synthesis

**🔌 MCP service status**:
{mcp_status}

**💭 Strategy**: External retrieval is unavailable; proceed by:
- ✅ Deep dive from your product description
- ✅ Applying common industry patterns
- ✅ Delivering an end-to-end technical approach
- ✅ Producing actionable coding prompts

**🎉 Benefit**: Keeps outputs reliable by avoiding doubtful external excerpts

**🔧 Diagnostics**: 
- MCP call duration (seconds): {mcp_duration:.2f}
- Returned payload length (characters): {len(knowledge) if knowledge else 0}
- Call outcome: {'succeeded' if success else 'failed'}

---
"""

def generate_enhanced_reference_info(url: str, source_type: str, error_msg: str = None) -> str:
    """Heuristic reference blurbs when MCP is offline."""
    from urllib.parse import urlparse
    
    parsed_url = urlparse(url)
    domain = parsed_url.netloc
    path = parsed_url.path
    
    # Guess content archetype
    content_hints = []
    
    # Well-known domains
    if "github.com" in domain:
        content_hints.append("💻 Source repository")
    elif "stackoverflow.com" in domain:
        content_hints.append("❓ Q&A site")
    elif "medium.com" in domain:
        content_hints.append("📝 Tech blog")
    elif "dev.to" in domain:
        content_hints.append("👨‍💻 Developer community")
    elif "csdn.net" in domain:
        content_hints.append("🇨🇳 CSDN blog")
    elif "juejin.cn" in domain:
        content_hints.append("💎 Juejin article")
    elif "zhihu.com" in domain:
        content_hints.append("🧠 Zhihu thread")
    elif "blog" in domain:
        content_hints.append("📖 Tech blog")
    elif "docs" in domain:
        content_hints.append("📚 Documentation")
    elif "wiki" in domain:
        content_hints.append("📖 Knowledge base")
    else:
        content_hints.append("🔗 Reference material")
    
    # Path heuristics
    if "/article/" in path or "/post/" in path:
        content_hints.append("📄 Article")
    elif "/tutorial/" in path:
        content_hints.append("📚 Tutorial")
    elif "/docs/" in path:
        content_hints.append("📖 Technical docs")
    elif "/guide/" in path:
        content_hints.append("📋 Guide")
    
    hint_text = " | ".join(content_hints) if content_hints else "📄 Web page"
    
    reference_info = f"""
## 🔗 {source_type} reference

**📍 Source:** [{domain}]({url})

**🏷️ Content hints:** {hint_text}

**🤖 Model note:** 
> MCP fetch is unavailable, but the planner will still use the URL and domain context.
> Those hints will steer technology choices where relevant.

**📋 Value:**
- ✅ Informs stack decisions
- ✅ Adds implementation detail
- ✅ Improves feasibility
- ✅ Reinforces best practices

---
"""
    
    if error_msg and not error_msg.startswith("❌"):
        reference_info += f"\n**⚠️ Service status:** {error_msg}\n"
    
    return reference_info

def validate_and_fix_content(content: str) -> str:
    """Post-process Markdown: Mermaid, links, formatting."""
    if not content:
        return content
    
    logger.info("🔍 Validating and fixing generated content")
    
    # changelog of fixes
    fixes_applied = []
    
    # initial heuristic score
    initial_quality_score = calculate_quality_score(content)
    logger.info(f"📊 Initial quality score: {initial_quality_score}/100")
    
    # Fix Mermaid
    original_content = content
    content = fix_mermaid_syntax(content)
    if content != original_content:
        fixes_applied.append("fixed Mermaid diagrams")
    
    # sanitize links
    original_content = content
    content = validate_and_clean_links(content)
    if content != original_content:
        fixes_applied.append("sanitized dubious links")
    
    # normalize stale years
    original_content = content
    content = fix_date_consistency(content)
    if content != original_content:
        fixes_applied.append("normalized dates")
    
    # formatting
    original_content = content
    content = fix_formatting_issues(content)
    if content != original_content:
        fixes_applied.append("adjusted formatting")
    
    # rescore
    final_quality_score = calculate_quality_score(content)
    
    # suppress inline QA report
    if final_quality_score > initial_quality_score + 5:
        improvement = final_quality_score - initial_quality_score
        logger.info(f"📈 Quality: {initial_quality_score}/100 → {final_quality_score}/100 (+{improvement})")
        if fixes_applied:
            logger.info(f"🔧 Fixes: {', '.join(fixes_applied)}")
    
    logger.info(f"✅ Validation done; final quality score: {final_quality_score}/100")
    if fixes_applied:
        logger.info(f"🔧 Applied fixes: {', '.join(fixes_applied)}")
    
    return content

def calculate_quality_score(content: str) -> int:
    """Return a simple 0–100 quality score."""
    if not content:
        return 0
    
    score = 0
    max_score = 100
    
    # 1. Content volume (30 pts)
    if len(content) > 500:
        score += 15
    if len(content) > 2000:
        score += 15
    
    # 2. Structure signals (25 pts)
    structure_checks = [
        '# 🚀 AI-Generated Development Plan',  # title marker
        '## 🤖 AI Coding Assistant Prompts',  # prompts section
        '```mermaid',              # mermaid fences
        'Project development Gantt',           # gantt substring
    ]
    
    for check in structure_checks:
        if check in content:
            score += 6
    
    # 3. Dates (20 pts)
    import re
    current_year = datetime.now().year
    
    # Recent ISO dates boost score
    recent_dates = re.findall(r'202[5-9]-\d{2}-\d{2}', content)
    if recent_dates:
        score += 10
    
    # Penalize very old ISO years
    old_dates = re.findall(r'202[0-3]-\d{2}-\d{2}', content)
    if not old_dates:
        score += 10
    
    # 4. Link hygiene (15 pts)
    fake_link_patterns = [
        r'blog\.csdn\.net/username',
        r'github\.com/username', 
        r'example\.com',
        r'xxx\.com'
    ]
    
    has_fake_links = any(re.search(pattern, content, re.IGNORECASE) for pattern in fake_link_patterns)
    if not has_fake_links:
        score += 15
    
    # 5. Basic Mermaid hygiene (10 pts)
    mermaid_issues = [
        r'## 🎯 [A-Z]',
        r'```mermaid\n## 🎯',
    ]
    
    has_mermaid_issues = any(re.search(pattern, content, re.MULTILINE) for pattern in mermaid_issues)
    if not has_mermaid_issues:
        score += 10
    
    return min(score, max_score)

def fix_mermaid_syntax(content: str) -> str:
    """Fix common Mermaid issues before render."""
    import re
    
    # Common transforms
    fixes = [
        # Strip stray headings inside diagrams
        (r'## 🎯 ([A-Z]\s*-->)', r'\1'),
        (r'## 🎯 (section [^)]+)', r'\1'),
        (r'(\n|\r\n)## 🎯 ([A-Z]\s*-->)', r'\n    \2'),
        (r'(\n|\r\n)## 🎯 (section [^\n]+)', r'\n    \2'),
        
        # Fix odd node declarations
        (r'## 🎯 ([A-Z]\[[^\]]+\])', r'\1'),
        
        # Normalize fences
        (r'```mermaid\n## 🎯', r'```mermaid'),
        
        # Remove stray heading markers
        (r'\n##+ 🎯 ([A-Z])', r'\n    \1'),
        
        # Quote non-ASCII node labels
        (r'([A-Z]+)\["([^"]+)"\]', r'\1["\2"]'),
        (r'([A-Z]+)\[""([^"]+)""\]', r'\1["\2"]'),
        (r'([A-Z]+)\["⚡"([^"]+)""\]', r'\1["\2"]'),
        (r'([A-Z]+)\[([^\]]*[^\x00-\x7F][^\]]*)\]', r'\1["\2"]'),
        
        # De-duplicate graph headers
        (r'graph TB\n\s*graph', r'graph TB'),
        (r'flowchart TD\n\s*flowchart', r'flowchart TD'),
        
        # Normalize arrows
        (r'-->', r' --> '),
        (r'-->([A-Z])', r'--> \1'),
        (r'([A-Z])-->', r'\1 -->'),
    ]
    
    for pattern, replacement in fixes:
        content = re.sub(pattern, replacement, content, flags=re.MULTILINE)
    
    # keep mermaid fences lean
    content = enhance_mermaid_blocks(content)
    
    return content

def enhance_mermaid_blocks(content: str) -> str:
    """Keep Mermaid blocks lightweight."""
    import re
    
    # Preserve cleaned mermaid blocks
    
    mermaid_pattern = r'```mermaid\n(.*?)\n```'
    
    def clean_mermaid_block(match):
        mermaid_content = match.group(1)
        # Echo cleaned fence
        return f'```mermaid\n{mermaid_content}\n```'
    
    content = re.sub(mermaid_pattern, clean_mermaid_block, content, flags=re.DOTALL)
    
    return content

def validate_and_clean_links(content: str) -> str:
    """Remove suspicious fabricated links / normalize references."""
    import re
    
    # regex list for dubious URLs
    fake_link_patterns = [
        # markdown link forms
        r'\[([^\]]+)\]\(https?://blog\.csdn\.net/username/article/details/\d+\)',
        r'\[([^\]]+)\]\(https?://github\.com/username/[^\)]+\)',
        r'\[([^\]]+)\]\(https?://[^/]*example\.com[^\)]*\)',
        r'\[([^\]]+)\]\(https?://[^/]*xxx\.com[^\)]*\)',
        r'\[([^\]]+)\]\(https?://[^/]*test\.com[^\)]*\)',
        r'\[([^\]]+)\]\(https?://localhost[^\)]*\)',
        
        # expanded suspicious patterns
        r'\[([^\]]+)\]\(https?://medium\.com/@[^/]+/[^\)]*\d{9,}[^\)]*\)',  # fake Medium slug
        r'\[([^\]]+)\]\(https?://github\.com/[^/]+/[^/\)]*education[^\)]*\)',  # fake GitHub edu paths
        r'\[([^\]]+)\]\(https?://www\.kdnuggets\.com/\d{4}/\d{2}/[^\)]*\)',  # fake KDnuggets slug
        r'\[([^\]]+)\]\(https0://[^\)]+\)',  # typo protocol
        
        # bare URL duplicates
        r'https?://blog\.csdn\.net/username/article/details/\d+',
        r'https?://github\.com/username/[^\s\)]+',
        r'https?://[^/]*example\.com[^\s\)]*',
        r'https?://[^/]*xxx\.com[^\s\)]*',
        r'https?://[^/]*test\.com[^\s\)]*',
        r'https?://localhost[^\s\)]*',
        r'https0://[^\s\)]+',  # typo protocol
        r'https?://medium\.com/@[^/]+/[^\s]*\d{9,}[^\s]*',
        r'https?://github\.com/[^/]+/[^/\s]*education[^\s]*',
        r'https?://www\.kdnuggets\.com/\d{4}/\d{2}/[^\s]*',
    ]
    
    for pattern in fake_link_patterns:
        # replace matches with prose
        def replace_fake_link(match):
            if match.groups():
                return f"**{match.group(1)}** (industry baseline)"
            else:
                return "(industry best practices)"
        
        content = re.sub(pattern, replace_fake_link, content, flags=re.IGNORECASE)
    
    # downgrade untrusted markdown links
    content = enhance_real_links(content)
    
    return content

def enhance_real_links(content: str) -> str:
    """Light-touch validation for outbound markdown links."""
    import re
    
    # scan markdown links
    link_pattern = r'\[([^\]]+)\]\(([^)]+)\)'
    
    def validate_link(match):
        link_text = match.group(1)
        link_url = match.group(2)
        
        # urlparse sanity
        if not validate_url(link_url):
            return f"**{link_text}** (reference)"
        
        # trusted doc domains retain URL
        trusted_domains = [
            'docs.python.org', 'nodejs.org', 'reactjs.org', 'vuejs.org',
            'angular.io', 'flask.palletsprojects.com', 'fastapi.tiangolo.com',
            'docker.com', 'kubernetes.io', 'github.com', 'gitlab.com',
            'stackoverflow.com', 'developer.mozilla.org', 'w3schools.com',
            'jwt.io', 'redis.io', 'mongodb.com', 'postgresql.org',
            'mysql.com', 'nginx.org', 'apache.org'
        ]
        
        # keep canonical docs
        for domain in trusted_domains:
            if domain in link_url.lower():
                return f"[{link_text}]({link_url})"
        
        # reduce risky outbound links
        return f"**{link_text}** (tech reference)"
    
    content = re.sub(link_pattern, validate_link, content)
    
    return content

def fix_date_consistency(content: str) -> str:
    """Bump obviously stale milestone years forward."""
    import re
    from datetime import datetime
    
    current_year = datetime.now().year
    
    # coerce pre-2024 ISO dates forward
    old_year_patterns = [
        r'202[0-3]-\d{2}-\d{2}',  # stale ISO dates in 2020–2023
        r"202[0-3]\u5e74",  # legacy Chinese year suffix (2020–2023)
    ]
    
    for pattern in old_year_patterns:
        def replace_old_date(match):
            old_date = match.group(0)
            if '-' in old_date:
                # YYYY-MM-DD branch
                parts = old_date.split('-')
                return f"{current_year}-{parts[1]}-{parts[2]}"
            else:
                return str(current_year)
        
        content = re.sub(pattern, replace_old_date, content)
    
    return content

def fix_formatting_issues(content: str) -> str:
    """Normalize common Markdown formatting glitches (English output)."""
    import re

    fixes = [
        (r'#### 🚀 \*\*$', r'#### 🚀 **Development phase**'),
        (r'#### 🚀 Phase\s*[:：]\s*\*\*$', r'#### 🚀 **Phase 1:**'),
        (r'### 📋 (\d+)\. \*\*Phase\s*\d+', r'### 📋 \1. **Phase \1**'),
        (r'\n## 🎯 \| ([^|]+) \| ([^|]+) \| ([^|]+) \|', r'\n| \1 | \2 | \3 |'),
        (r'\n### 📋 (\d+)\. \*\*([^*]+)\*\*[：:]', r'\n**\1. \2:**'),
        (r'\n### 📋 (\d+)\. \*\*([^*]+)\*\*$', r'\n**\1. \2**'),
        (r'\n{4,}', r'\n\n\n'),
        (
            r'##\n\n---',
            r'## Summary\n\nThis concludes the development plan and technical narrative.\n\n---',
        ),
    ]
    
    for pattern, replacement in fixes:
        content = re.sub(pattern, replacement, content, flags=re.MULTILINE)
    
    return content

def generate_development_plan(user_idea: str, reference_url: str = "") -> Tuple[str, str, str]:
    """
    Generate a Markdown development plan plus coding-assistant prompts from the user's idea.

    Returns:
        (plan_markdown, prompts_excerpt, temp_markdown_path_or_empty)
    """
    explanation_manager.start_processing()
    start_time = datetime.now()

    # Step 1 — input validation
    validation_start = datetime.now()
    is_valid, error_msg = validate_input(user_idea)
    validation_duration = (datetime.now() - validation_start).total_seconds()
    
    explanation_manager.add_processing_step(
        stage=ProcessingStage.INPUT_VALIDATION,
        title="Input validation",
        description="Check that the product idea meets minimum length and sanity checks.",
        success=is_valid,
        details={
            "input_chars": len(user_idea.strip()) if user_idea else 0,
            "reference_url_provided": bool(reference_url),
            "result": "pass" if is_valid else error_msg,
        },
        duration=validation_duration,
        quality_score=100 if is_valid else 0,
        evidence=(
            f"Idea excerpt: '{user_idea[:50]}...' "
            f"({len(user_idea.strip()) if user_idea else 0} chars)"
        ),
    )
    
    if not is_valid:
        return error_msg, "", None
    
    # Step 2 — API key
    api_check_start = datetime.now()
    if not API_KEY:
        api_check_duration = (datetime.now() - api_check_start).total_seconds()
        explanation_manager.add_processing_step(
            stage=ProcessingStage.AI_GENERATION,
            title="API key check",
            description="Verify SILICONFLOW_API_KEY is configured.",
            success=False,
            details={"error": "API key not configured"},
            duration=api_check_duration,
            quality_score=0,
            evidence="SILICONFLOW_API_KEY is missing from the environment",
        )

        logger.error("API key not configured")
        error_msg = """
## ❌ Configuration error: missing API key

### 🔧 Fix

1. **Get a key**
   - Open [SiliconFlow](https://siliconflow.cn)
   - Create an account and issue an API key

2. **Export it locally**
   ```bash
   export SILICONFLOW_API_KEY=your_api_key_here
   ```

3. **Hosted / ModelScope-style spaces**
   - Add an environment variable named `SILICONFLOW_API_KEY`
   - Set the value to your real key

### 📋 Restart the app after saving the variable.

---

**💡 Note:** Generation cannot run until this key is present.
"""
        return error_msg, "", None

    # Step 3 — optional reference fetch (MCP)
    knowledge_start = datetime.now()
    retrieved_knowledge = fetch_external_knowledge(reference_url)
    knowledge_duration = (datetime.now() - knowledge_start).total_seconds()
    
    explanation_manager.add_processing_step(
        stage=ProcessingStage.KNOWLEDGE_RETRIEVAL,
        title="Knowledge retrieval",
        description="Pull reference context from MCP when a URL is supplied.",
        success=bool(retrieved_knowledge and "Successfully retrieved" in retrieved_knowledge),
        details={
            "reference_url": reference_url or "(none)",
            "mcp_status": get_mcp_status_display(),
            "retrieved_chars": len(retrieved_knowledge) if retrieved_knowledge else 0,
        },
        duration=knowledge_duration,
        quality_score=80 if retrieved_knowledge else 50,
        evidence=(
            f"Snippet: '{retrieved_knowledge[:100]}...' "
            f"({len(retrieved_knowledge) if retrieved_knowledge else 0} chars)"
        ),
    )

    current_date = datetime.now()
    # Next Monday anchor (gives reviewers a weekday start)
    days_until_monday = (7 - current_date.weekday()) % 7
    if days_until_monday == 0:
        days_until_monday = 7
    project_start_date = current_date + timedelta(days=days_until_monday)
    project_start_str = project_start_date.strftime("%Y-%m-%d")
    current_year = current_date.year
    
    # System prompt: English output, forbid fabricated links, include visuals
    system_prompt = f"""You are a senior technical program manager skilled in product planning and in writing prompts for AI coding assistants (GitHub Copilot, ChatGPT, Cursor, and similar tools).

📅 **Time context:** Today is {current_date.strftime("%Y-%m-%d")}. The current calendar year is {current_year}. Plan all milestones from today forward.

🔴 **Requirements:**
1. When external reference material is provided, cite and integrate it in the plan.
2. Near the beginning, mention the type of reference (e.g. GitHub repository, official docs) when relevant.
3. Adjust technology choices and implementation guidance to reflect that reference.
4. Use clear wording such as "According to the provided reference…" where appropriate.
5. Number delivery phases explicitly (Phase 1, Phase 2, …).

🚫 **Forbidden:**
- Never invent URLs, footnotes, or reading lists.
- Do NOT output placeholder links (Medium/GitHub/CSDN patterns, example.com, test.com, or https0://).
- Do not add a "References" section with links unless the user supplied those URLs.
- Do not fabricate "Further reading" sections.

✅ **When references are missing or unusable:**
- Omit reference sections unless the user provided URLs.
- Say explicitly that the plan follows industry best practices.

📊 **Visual deliverables:**
- Mermaid architecture diagram within the technical approach.
- Mermaid Gantt chart for the schedule.
- Mermaid flowchart for at least one important module.
- Technology comparison table.
- Milestone table or timeline.

🎯 **Mermaid rules:**
- Never use doubled quotes like `A[""label""]`.
- No markdown headings inside fenced mermaid blocks.
- No emoji inside node labels; use short English labels.

**Architecture example**
```mermaid
flowchart TD
    A["User interface"] --> B["Application layer"]
    B --> C["Data access"]
    C --> D["Database"]
    B --> E["External APIs"]
    F["Cache"] --> B
```

**Flow example**
```mermaid
flowchart TD
    Start([Start]) --> Input[Input]
    Input --> Validate{{Validate}}
    Validate -->|Valid| Process[Process]
    Validate -->|Invalid| Error[Show error]
    Process --> Save[Persist]
    Save --> Success[Done]
    Error --> Input
    Success --> End([End])
```

**Gantt example (use the real start date)**
```mermaid
gantt
    title Project development Gantt
    dateFormat YYYY-MM-DD
    axisFormat %m-%d
    section Requirements
    Discovery     :done, req1, {project_start_str}, 3d
    Synthesis     :done, req2, after req1, 4d
    section Design
    Architecture  :active, design1, after req2, 7d
    UX            :design2, after design1, 5d
    section Build
    Backend       :dev1, after design2, 14d
    Frontend      :dev2, after design2, 14d
    Integration   :test1, after dev1, 7d
    section Release
    Prep          :deploy1, after test1, 3d
    Go_live       :deploy2, after deploy1, 2d
```

⚠️ **Dates:** Anchor the first workday to {project_start_str} (next Monday rule in code). Use {current_year} or later; do not use stale years like 2023 in schedules.

🎯 **Prompt section (mandatory):**
After the main plan, output a section whose heading is exactly: `# AI Coding Assistant Prompts`
- One detailed prompt per major feature, each inside a fenced code block.
- Prompts must be specific to this product (not generic templates).

Use this structure for every prompt:
## [Feature name] — coding prompt
```
Build [feature] for [product].

Context:
[From the plan]

Requirements:
1. ...
2. ...

Technical constraints:
- ...

Deliver:
- Runnable code
- Comments for non-obvious logic
- Error handling
- Tests or concrete test cases
```
Write the entire document in English. Output the development plan first, then the `# AI Coding Assistant Prompts` section."""

    user_prompt = f"""Product idea: {user_idea}"""

    if retrieved_knowledge and not any(
        kw in retrieved_knowledge
        for kw in [
            "❌",
            "⚠️",
            "Reference link notice",
            "temporarily unavailable",
            "Processing note",
            "temporarily offline",
        ]
    ):
        user_prompt += f"""

# External reference material
{retrieved_knowledge}

Produce the deliverables below using BOTH the external material and the product idea:"""
    else:
        user_prompt += """

Produce the deliverables below:"""

    user_prompt += """
1. A full development plan (overview, technical approach, delivery roadmap, deployment, go-to-market).
2. Coding assistant prompts for each major capability.

Prompts must be concrete and paste-ready for AI coding tools. Use English throughout."""

    try:
        logger.info("🚀 Calling LLM API to generate plan...")

        ai_prep_start = datetime.now()

        request_data = {
            "model": "Qwen/Qwen2.5-72B-Instruct",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": 4096,  # SiliconFlow-compatible ceiling for this deployment
            "temperature": 0.7,
        }
        
        ai_prep_duration = (datetime.now() - ai_prep_start).total_seconds()
        
        explanation_manager.add_processing_step(
            stage=ProcessingStage.AI_GENERATION,
            title="AI request assembly",
            description="Compose chat payload for the SiliconFlow-compatible endpoint.",
            success=True,
            details={
                "model": request_data["model"],
                "system_prompt_chars": len(system_prompt),
                "user_prompt_chars": len(user_prompt),
                "max_tokens": request_data["max_tokens"],
                "temperature": request_data["temperature"],
            },
            duration=ai_prep_duration,
            quality_score=95,
            evidence=(
                f"Targeting {request_data['model']} with "
                f"{len(system_prompt + user_prompt)} total prompt chars"
            ),
        )

        logger.info(f"📊 Model: {request_data['model']}")
        logger.info(f"📏 System prompt chars: {len(system_prompt)}")
        logger.info(f"📏 User prompt chars: {len(user_prompt)}")

        api_call_start = datetime.now()
        logger.info(f"🌐 POST {API_URL}")

        response = requests.post(
            API_URL,
            headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
            json=request_data,
            timeout=300,
        )
        
        api_call_duration = (datetime.now() - api_call_start).total_seconds()
        
        logger.info(f"📈 HTTP status: {response.status_code}")
        logger.info(f"⏱️ Round-trip: {api_call_duration:.2f}s")
        
        if response.status_code == 200:
            content = response.json().get("choices", [{}])[0].get("message", {}).get("content", "")
            
            content_length = len(content) if content else 0
            logger.info(f"📝 Generation length: {content_length} chars")

            explanation_manager.add_processing_step(
                stage=ProcessingStage.AI_GENERATION,
                title="AI content generation",
                description="Primary Markdown plan returned by the chat model.",
                success=bool(content),
                details={
                    "http_status": response.status_code,
                    "chars": content_length,
                    "latency_s": round(api_call_duration, 2),
                    "chars_per_s": (
                        round(content_length / api_call_duration, 1)
                        if api_call_duration > 0
                        else "n/a"
                    ),
                },
                duration=api_call_duration,
                quality_score=90 if content_length > 1000 else 70,
                evidence=f"Received {content_length} chars (plan + coding prompts)",
            )

            if content:
                postprocess_start = datetime.now()

                final_plan_text = format_response(content)

                final_plan_text = validate_and_fix_content(final_plan_text)
                
                postprocess_duration = (datetime.now() - postprocess_start).total_seconds()
                
                explanation_manager.add_processing_step(
                    stage=ProcessingStage.CONTENT_FORMATTING,
                    title="Post-processing",
                    description="Normalize Markdown, diagrams, dates, and links.",
                    success=True,
                    details={
                        "pipeline": "markdown cleanup + validators",
                        "final_chars": len(final_plan_text),
                        "duration_s": round(postprocess_duration, 2),
                    },
                    duration=postprocess_duration,
                    quality_score=85,
                    evidence=f"Final artifact length {len(final_plan_text)} chars",
                )

                temp_file = create_temp_markdown_file(final_plan_text)

                if not temp_file:
                    temp_file = None

                total_duration = (datetime.now() - start_time).total_seconds()
                logger.info(f"🎉 Plan generation finished in {total_duration:.2f}s")
                
                return final_plan_text, extract_prompts_section(final_plan_text), temp_file
            else:
                explanation_manager.add_processing_step(
                    stage=ProcessingStage.AI_GENERATION,
                    title="Generation failed",
                    description="Upstream returned HTTP 200 with an empty assistant message.",
                    success=False,
                    details={
                        "http_status": response.status_code,
                        "reason": "empty assistant completion",
                    },
                    duration=api_call_duration,
                    quality_score=0,
                    evidence="HTTP 200 but no assistant text payload",
                )

                logger.error("API returned empty content")
                return "❌ The model returned no text. Retry shortly.", "", None
        else:
            logger.error(f"API request failed with status {response.status_code}")
            try:
                error_detail = response.json()
                logger.error(f"Upstream error payload: {error_detail}")
                error_message = error_detail.get("message", "unknown error")
                error_code = error_detail.get("code", "")

                explanation_manager.add_processing_step(
                    stage=ProcessingStage.AI_GENERATION,
                    title="AI API failure",
                    description="Upstream chat completion rejected the request.",
                    success=False,
                    details={
                        "http_status": response.status_code,
                        "error_code": error_code,
                        "error_message": error_message,
                    },
                    duration=api_call_duration,
                    quality_score=0,
                    evidence=f"HTTP {response.status_code} — {error_message}",
                )

                return (
                    f"❌ API error: HTTP {response.status_code}"
                    + (f" (code {error_code})" if error_code else "")
                    + f" — {error_message}",
                    "",
                    None,
                )
            except Exception:
                logger.error(f"Raw body: {response.text[:500]}")

                explanation_manager.add_processing_step(
                    stage=ProcessingStage.AI_GENERATION,
                    title="AI API failure",
                    description="Upstream error body was not JSON.",
                    success=False,
                    details={
                        "http_status": response.status_code,
                        "body_excerpt": response.text[:200],
                    },
                    duration=api_call_duration,
                    quality_score=0,
                    evidence=f"HTTP {response.status_code} with non-JSON body",
                )

                return (
                    f"❌ API error: HTTP {response.status_code} — {response.text[:200]}",
                    "",
                    None,
                )

    except requests.exceptions.Timeout:
        logger.error("API request timeout")
        return "❌ Request timed out — try again in a minute.", "", None
    except requests.exceptions.ConnectionError:
        logger.error("API connection failed")
        return "❌ Network failure — verify connectivity/firewall.", "", None
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        return f"❌ Unexpected error: {str(e)}", "", None


def create_temp_markdown_file(content: str) -> str:
    """Persist Markdown to a temp file for Gradio downloads."""
    try:
        import tempfile
        import os

        with tempfile.NamedTemporaryFile(
            mode='w', 
            suffix='.md', 
            delete=False, 
            encoding='utf-8'
        ) as temp_file:
            temp_file.write(content)
            temp_file_path = temp_file.name
        
        if os.path.exists(temp_file_path):
            logger.info(f"✅ Temp file ready: {temp_file_path}")
            return temp_file_path

        logger.warning("⚠️ Temp path missing immediately after write")
        return ""

    except PermissionError as e:
        logger.error(f"❌ Temp file blocked by permissions: {e}")
        return ""
    except Exception as e:
        logger.error(f"❌ Temp file error: {e}")
        return ""

def enable_plan_editing(plan_content: str) -> Tuple[str, str]:
    """Expose the segmented editor for a rendered plan."""
    try:
        plan_editor.parse_plan_content(plan_content)
        editable_sections = plan_editor.get_editable_sections()

        edit_interface = generate_edit_interface(editable_sections)

        summary = plan_editor.get_edit_summary()
        edit_summary = f"""
## 📝 Section editing enabled

**📊 Stats**
- Sections parsed: {summary['total_sections']}
- Editable blocks: {summary['editable_sections']}
- Saves recorded: {summary['edited_sections']}

**💡 Tips**
- Click any block below to patch it inline
- Every save is appended to history
- Use reset to discard local edits

---
"""

        return edit_interface, edit_summary

    except Exception as e:
        logger.error(f"Editor bootstrap failed: {str(e)}")
        return "", f"❌ Could not enable editing: {str(e)}"

def generate_edit_interface(editable_sections: List[Dict]) -> str:
    """Build the segmented editor markup + helpers."""
    interface_html = """
<div class="plan-editor-container">
    <div class="editor-header">
        <h3>📝 Section editor</h3>
        <p>Tap a block to edit; saves sync back into the Markdown pipeline.</p>
    </div>
    
    <div class="sections-container">
"""
    
    for section in editable_sections:
        section_html = f"""
        <div class="editable-section" data-section-id="{section['id']}" data-section-type="{section['type']}">
            <div class="section-header">
                <span class="section-type">{get_section_type_emoji(section['type'])}</span>
                <span class="section-title">{section['title']}</span>
                <button class="edit-section-btn" onclick="editSection('{section['id']}')">
                    ✏️ Edit
                </button>
            </div>
            
            <div class="section-preview">
                <div class="preview-content">{section['preview']}</div>
                <div class="section-content" style="display: none;">{_html_escape(section['content'])}</div>
            </div>
        </div>
"""
        interface_html += section_html
    
    interface_html += """
    </div>
    
    <div class="editor-actions">
        <button class="apply-changes-btn" onclick="applyAllChanges()">
            ✅ Apply changes
        </button>
        <button class="reset-changes-btn" onclick="resetAllChanges()">
            🔄 Discard local edits
        </button>
    </div>
</div>

<script>
function editSection(sectionId) {
    const section = document.querySelector(`[data-section-id="${sectionId}"]`);
    const content = section.querySelector('.section-content').textContent;
    const type = section.getAttribute('data-section-type');
    
    const isDark = document.documentElement.classList.contains('dark');

    const editDialog = document.createElement('div');
    editDialog.style.cssText = `
        position: fixed;
        top: 0;
        left: 0;
        width: 100%;
        height: 100%;
        background: rgba(0, 0, 0, 0.6);
        display: flex;
        justify-content: center;
        align-items: center;
        z-index: 10000;
    `;
    
    editDialog.innerHTML = `
        <div style="
            background: ${isDark ? '#2d3748' : 'white'};
            color: ${isDark ? '#f7fafc' : '#2d3748'};
            padding: 2rem;
            border-radius: 1rem;
            max-width: 90%;
            max-height: 90%;
            overflow-y: auto;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.3);
        ">
            <h3 style="margin-bottom: 1rem; color: ${isDark ? '#f7fafc' : '#2d3748'};">
                ✏️ Editing ${type}
            </h3>
            <textarea
                id="section-editor-${sectionId}"
                style="
                    width: 100%;
                    height: 400px;
                    padding: 1rem;
                    border: 2px solid ${isDark ? '#4a5568' : '#e2e8f0'};
                    border-radius: 0.5rem;
                    font-family: 'Fira Code', monospace;
                    font-size: 0.9rem;
                    resize: vertical;
                    line-height: 1.6;
                    background: ${isDark ? '#1a202c' : 'white'};
                    color: ${isDark ? '#f7fafc' : '#2d3748'};
                "
                placeholder="Edit this block..."
            >${content}</textarea>
            <div style="margin-top: 1rem;">
                <label style="display: block; margin-bottom: 0.5rem;">Change note (optional)</label>
                <input
                    type="text"
                    id="edit-comment-${sectionId}"
                    style="
                        width: 100%;
                        padding: 0.5rem;
                        border: 1px solid ${isDark ? '#4a5568' : '#e2e8f0'};
                        border-radius: 0.25rem;
                        background: ${isDark ? '#1a202c' : 'white'};
                        color: ${isDark ? '#f7fafc' : '#2d3748'};
                    "
                    placeholder="Why did you change this?"
                />
            </div>
            <div style="margin-top: 1.5rem; display: flex; gap: 1rem; justify-content: flex-end;">
                <button
                    onclick="document.body.removeChild(this.closest('.edit-dialog-overlay'))"
                    style="
                        padding: 0.5rem 1rem;
                        border: 1px solid ${isDark ? '#4a5568' : '#cbd5e0'};
                        background: ${isDark ? '#2d3748' : 'white'};
                        color: ${isDark ? '#f7fafc' : '#4a5568'};
                        border-radius: 0.5rem;
                        cursor: pointer;
                    "
                >Cancel</button>
                <button
                    onclick="saveSectionEdit('${sectionId}')"
                    style="
                        padding: 0.5rem 1rem;
                        background: linear-gradient(45deg, #667eea, #764ba2);
                        color: white;
                        border: none;
                        border-radius: 0.5rem;
                        cursor: pointer;
                    "
                >Save</button>
            </div>
        </div>
    `;
    
    editDialog.className = 'edit-dialog-overlay';
    document.body.appendChild(editDialog);
    
    const escapeHandler = (e) => {
        if (e.key === 'Escape') {
            document.body.removeChild(editDialog);
            document.removeEventListener('keydown', escapeHandler);
        }
    };
    document.addEventListener('keydown', escapeHandler);
    
    editDialog.addEventListener('click', (e) => {
        if (e.target === editDialog) {
            document.body.removeChild(editDialog);
            document.removeEventListener('keydown', escapeHandler);
        }
    });
}

function saveSectionEdit(sectionId) {
    const newContent = document.getElementById(`section-editor-${sectionId}`).value;
    const comment = document.getElementById(`edit-comment-${sectionId}`).value;
    
    const sectionIdInput = document.querySelector('#section_id_input textarea');
    const sectionContentInput = document.querySelector('#section_content_input textarea'); 
    const sectionCommentInput = document.querySelector('#section_comment_input textarea');
    const updateTrigger = document.querySelector('#section_update_trigger textarea');
    
    if (sectionIdInput && sectionContentInput && sectionCommentInput && updateTrigger) {
        sectionIdInput.value = sectionId;
        sectionContentInput.value = newContent;
        sectionCommentInput.value = comment;
        updateTrigger.value = Date.now().toString();

        sectionIdInput.dispatchEvent(new Event('input'));
        sectionContentInput.dispatchEvent(new Event('input'));
        sectionCommentInput.dispatchEvent(new Event('input'));
        updateTrigger.dispatchEvent(new Event('input'));
    }
    
    document.body.removeChild(document.querySelector('.edit-dialog-overlay'));

    const section = document.querySelector(`[data-section-id="${sectionId}"]`);
    const preview = section.querySelector('.preview-content');
    preview.textContent = newContent.substring(0, 100) + '...';
    
    showNotification('✅ Section saved', 'success');
}

function showNotification(message, type = 'info') {
    const notification = document.createElement('div');
    notification.style.cssText = `
        position: fixed;
        top: 20px;
        right: 20px;
        padding: 1rem 1.5rem;
        background: ${type === 'success' ? '#48bb78' : '#4299e1'};
        color: white;
        border-radius: 0.5rem;
        box-shadow: 0 4px 15px rgba(0, 0, 0, 0.2);
        z-index: 10001;
        animation: slideIn 0.3s ease-out;
    `;
    notification.textContent = message;
    
    document.body.appendChild(notification);
    
    setTimeout(() => {
        notification.style.animation = 'slideOut 0.3s ease-in forwards';
        setTimeout(() => document.body.removeChild(notification), 300);
    }, 3000);
}

const style = document.createElement('style');
style.textContent = `
    @keyframes slideIn {
        from { transform: translateX(100%); opacity: 0; }
        to { transform: translateX(0); opacity: 1; }
    }
    
    @keyframes slideOut {
        from { transform: translateX(0); opacity: 1; }
        to { transform: translateX(100%); opacity: 0; }
    }
`;
document.head.appendChild(style);
</script>
"""
    
    return interface_html

def _html_escape(text: str) -> str:
    """Escape user Markdown for embedding inside HTML placeholders."""
    import html
    return html.escape(text)

def get_section_type_emoji(section_type: str) -> str:
    """Small visual cue per section role."""
    type_emojis = {
        'heading': '📋',
        'paragraph': '📝',
        'list': '📄',
        'code': '💻',
        'table': '📊'
    }
    return type_emojis.get(section_type, '📝')

def update_section_content(section_id: str, new_content: str, comment: str) -> str:
    """Apply a patched section through `plan_editor` and re-render HTML."""
    try:
        success = plan_editor.update_section(section_id, new_content, comment)

        if success:
            updated_content = plan_editor.get_modified_content()

            formatted_content = format_response(updated_content)

            logger.info(f"Section {section_id} updated")
            return formatted_content

        logger.error(f"Section {section_id} rejected")
        return "❌ Update failed"

    except Exception as e:
        logger.error(f"Section update crashed: {str(e)}")
        return f"❌ Update failed: {str(e)}"

def get_edit_history() -> str:
    """Render the tail of edit history."""
    try:
        history = plan_editor.get_edit_history()

        if not history:
            return "No edits recorded yet."

        history_html = """
<div class="edit-history">
    <h3>📜 Edit history</h3>
    <div class="history-list">
"""

        for i, edit in enumerate(reversed(history[-10:]), 1):
            timestamp = datetime.fromisoformat(edit['timestamp']).strftime('%Y-%m-%d %H:%M:%S')
            history_html += f"""
            <div class="history-item">
                <div class="history-header">
                    <span class="history-index">#{i}</span>
                    <span class="history-time">{timestamp}</span>
                    <span class="history-section">Block: {edit['section_id']}</span>
                </div>
                <div class="history-comment">{edit['user_comment'] or '(no note)'}</div>
            </div>
"""
        
        history_html += """
    </div>
</div>
"""
        
        return history_html
        
    except Exception as e:
        logger.error(f"History render failed: {str(e)}")
        return f"❌ Failed to render history: {str(e)}"

def reset_plan_edits() -> str:
    """Drop local edits and re-parse source Markdown."""
    try:
        plan_editor.reset_to_original()
        logger.info("Plan edits cleared")
        return "✅ Reverted to downloaded plan"
    except Exception as e:
        logger.error(f"Reset failed: {str(e)}")
        return f"❌ Reset failed: {str(e)}"

def fix_links_for_new_window(content: str) -> str:
    """Force outbound links through `target=_blank` (hosted Gradio quirks)."""
    import re

    def replace_markdown_link(match):
        text = match.group(1)
        url = match.group(2)
        return f'<a href="{url}" target="_blank" rel="noopener noreferrer">{text}</a>'
    
    content = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', replace_markdown_link, content)

    def add_target_blank(match):
        full_tag = match.group(0)
        if 'target=' not in full_tag:
            return full_tag.replace('>', ' target="_blank" rel="noopener noreferrer">')
        return full_tag

    content = re.sub(r'<a [^>]*href=[^>]*>', add_target_blank, content)
    
    return content

def format_response(content: str) -> str:
    """Wrap the raw model Markdown with metadata + prompt chrome."""

    content = fix_links_for_new_window(content)

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    parts = content.split('# AI Coding Assistant Prompts')

    if len(parts) >= 2:
        plan_content = parts[0].strip()
        prompts_content = '# AI Coding Assistant Prompts' + parts[1]

        enhanced_prompts = enhance_prompts_display(prompts_content)

        formatted_content = f"""
<div class="plan-header">

# 🚀 AI-Generated Development Plan

<div class="meta-info">

**⏰ Generated at:** {timestamp}  
**🤖 Model:** Qwen2.5-72B-Instruct  
**💡 Expanded from your product idea + guardrails above**  
**🔗 MCP augmentation when reference URLs succeed**

</div>

</div>

---

{enhance_markdown_structure(plan_content)}

---

{enhanced_prompts}
"""
    else:
        formatted_content = f"""
<div class="plan-header">

# 🚀 AI-Generated Development Plan

<div class="meta-info">

**⏰ Generated at:** {timestamp}  
**🤖 Model:** Qwen2.5-72B-Instruct  
**💡 Expanded from your product idea + guardrails above**  
**🔗 MCP augmentation when reference URLs succeed**

</div>

</div>

---

{enhance_markdown_structure(content)}
"""

    return formatted_content

def enhance_prompts_display(prompts_content: str) -> str:
    """Add lightweight chrome around exported coding prompts."""
    lines = prompts_content.split("\n")
    enhanced_lines = []
    in_code_block = False

    for line in lines:
        stripped = line.strip()

        if stripped.startswith('# AI Coding Assistant Prompts'):
            enhanced_lines.append("")
            enhanced_lines.append('<div class="prompts-highlight">')
            enhanced_lines.append("")
            enhanced_lines.append("# 🤖 Coding assistant prompts")
            enhanced_lines.append("")
            enhanced_lines.append(
                "> 💡 **How to use:** Each block is tuned to this plan — paste into Copilot, "
                "ChatGPT, Claude, Cursor, or your preferred agent."
            )
            enhanced_lines.append("")
            continue

        if stripped.startswith('## ') and not in_code_block:
            title = stripped[3:].strip()
            enhanced_lines.append("")
            enhanced_lines.append(f"### 🎯 {title}")
            enhanced_lines.append("")
            continue

        if stripped.startswith('```') and not in_code_block:
            in_code_block = True
            enhanced_lines.append("")
            enhanced_lines.append("```")
            continue

        if stripped.startswith('```') and in_code_block:
            in_code_block = False
            enhanced_lines.append('```')
            enhanced_lines.append("")
            continue

        enhanced_lines.append(line)

    enhanced_lines.append("")
    enhanced_lines.append("</div>")

    return "\n".join(enhanced_lines)

def extract_prompts_section(content: str) -> str:
    """Pull the `# AI Coding Assistant Prompts` tail for clipboard export."""
    parts = content.split('# AI Coding Assistant Prompts')

    if len(parts) >= 2:
        prompts_content = '# AI Coding Assistant Prompts' + parts[1]
        clean_prompts = clean_prompts_for_copy(prompts_content)
        return clean_prompts

    lines = content.split("\n")
    prompts_section = []
    in_prompts_section = False

    for line in lines:
        if any(
            keyword in line
            for keyword in ["coding prompts", "Coding assistant", "Prompt", "AI assistant"]
        ):
            in_prompts_section = True
        if in_prompts_section:
            prompts_section.append(line)

    return (
        "\n".join(prompts_section) if prompts_section else "No coding prompts section found"
    )

def clean_prompts_for_copy(prompts_content: str) -> str:
    """Strip presentation HTML before copying prompts."""
    import re

    clean_content = re.sub(r'<[^>]+>', '', prompts_content)

    lines = clean_content.split('\n')
    cleaned_lines = []
    
    for line in lines:
        stripped = line.strip()
        if stripped:
            cleaned_lines.append(line)
        elif cleaned_lines and cleaned_lines[-1].strip():
            cleaned_lines.append('')

    return '\n'.join(cleaned_lines)


def enhance_markdown_structure(content: str) -> str:
    """Add accents for recurring English headings (best-effort, idempotent-ish)."""
    lines = content.split("\n")
    enhanced_lines = []

    section_hints = (
        "Overview",
        "Technical",
        "Roadmap",
        "Deployment",
        "Go-to-market",
        "Marketing",
        "Milestone",
        "Risk",
        "Testing",
        "Operations",
        "Coding assistant",
        "Assistant prompts",
        "Executive",
    )

    tech_stack_hints = {"Frontend", "Backend", "AI model", "Tooling", "Data", "Security"}

    for line in lines:
        stripped = line.strip()

        if (
            stripped
            and not stripped.startswith("#")
            and len(stripped) < 50
            and "：" not in stripped
            and ":" not in stripped[:5]
            and any(hint.lower() in stripped.lower() for hint in section_hints)
        ):
            enhanced_lines.append(f"\n## 🎯 {stripped}\n")
            continue

        if (
            stripped
            and len(stripped) < 120
            and stripped[0].isdigit()
            and "." in stripped[:5]
        ):
            enhanced_lines.append(f"\n### 📋 {stripped}\n")
            continue

        low = stripped.lower()
        if low.startswith(("key features", "primary users", "target users")):
            enhanced_lines.append(f"\n#### 🔹 {stripped}\n")
            continue

        if stripped in tech_stack_hints:
            enhanced_lines.append(f"\n#### 🛠️ {stripped}\n")
            continue

        if stripped.lower().startswith("phase ") or stripped.lower().startswith("sprint "):
            enhanced_lines.append(f"\n#### 🚀 {stripped}\n")
            continue

        if stripped.lower().startswith("task ") or stripped.lower().startswith("tasks:"):
            enhanced_lines.append(f"\n**📝 {stripped}**\n")
            continue

        enhanced_lines.append(line)

    return "\n".join(enhanced_lines)


custom_css = """
.main-container {
    max-width: 1200px;
    margin: 0 auto;
    padding: 20px;
}

.header-gradient {
    background: linear-gradient(135deg, #1e40af 0%, #3b82f6 50%, #60a5fa 100%);
    color: white;
    padding: 2.5rem;
    border-radius: 1.5rem;
    text-align: center;
    margin-bottom: 2rem;
    box-shadow: 0 10px 30px rgba(59, 130, 246, 0.3);
    position: relative;
    overflow: hidden;
}

.header-gradient::before {
    content: "";
    position: absolute;
    top: -50%;
    left: -50%;
    width: 200%;
    height: 200%;
    background: linear-gradient(45deg, transparent 40%, rgba(255,255,255,0.1) 50%, transparent 60%);
    animation: shine 3s infinite;
}

@keyframes shine {
    0% { transform: translateX(-100%) translateY(-100%) rotate(45deg); }
    100% { transform: translateX(100%) translateY(100%) rotate(45deg); }
}

.content-card {
    background: linear-gradient(135deg, #ffffff 0%, #f8fafc 100%);
    padding: 2rem;
    border-radius: 1.5rem;
    box-shadow: 0 8px 25px rgba(59, 130, 246, 0.1);
    margin: 1rem 0;
    border: 1px solid #e2e8f0;
}

.dark .content-card {
    background: linear-gradient(135deg, #1f2937 0%, #111827 100%);
    border-color: #374151;
}

.result-container {
    background: linear-gradient(135deg, #f8fafc 0%, #f1f5f9 100%);
    border-radius: 1.5rem;
    padding: 2rem;
    margin: 2rem 0;
    border: 2px solid #3b82f6;
    box-shadow: 0 10px 30px rgba(59, 130, 246, 0.15);
}

.dark .result-container {
    background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
    border-color: #60a5fa;
}

.generate-btn {
    background: linear-gradient(45deg, #3b82f6, #1d4ed8) !important;
    border: none !important;
    color: white !important;
    padding: 1rem 2.5rem !important;
    border-radius: 2rem !important;
    font-weight: 700 !important;
    font-size: 1.1rem !important;
    transition: all 0.4s ease !important;
    box-shadow: 0 8px 25px rgba(59, 130, 246, 0.4) !important;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    position: relative;
    overflow: hidden;
}

.generate-btn:hover {
    transform: translateY(-3px) !important;
    box-shadow: 0 12px 35px rgba(59, 130, 246, 0.5) !important;
    background: linear-gradient(45deg, #1d4ed8, #1e40af) !important;
}

.generate-btn::before {
    content: "";
    position: absolute;
    top: 0;
    left: -100%;
    width: 100%;
    height: 100%;
    background: linear-gradient(90deg, transparent, rgba(255,255,255,0.2), transparent);
    transition: left 0.5s;
}

.generate-btn:hover::before {
    left: 100%;
}

.tips-box {
    background: linear-gradient(135deg, #eff6ff 0%, #dbeafe 100%);
    padding: 1.5rem;
    border-radius: 1.2rem;
    margin: 1.5rem 0;
    border: 2px solid #93c5fd;
    box-shadow: 0 6px 20px rgba(147, 197, 253, 0.2);
}

.dark .tips-box {
    background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
    border-color: #60a5fa;
}

.tips-box h4 {
    color: #1d4ed8;
    margin-bottom: 1rem;
    font-weight: 700;
    font-size: 1.2rem;
}

.dark .tips-box h4 {
    color: #60a5fa;
}

.tips-box ul {
    margin: 10px 0;
    padding-left: 20px;
}

.tips-box li {
    margin: 8px 0;
    color: #333;
}

.prompts-section {
    background: #f0f8ff;
    border: 2px dashed #007bff;
    border-radius: 10px;
    padding: 20px;
    margin: 20px 0;
}

/* Enhanced Plan Header */
.plan-header {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
    padding: 2rem;
    border-radius: 15px;
    margin-bottom: 2rem;
    text-align: center;
}

.meta-info {
    background: rgba(255,255,255,0.1);
    padding: 1rem;
    border-radius: 10px;
    margin-top: 1rem;
}

/* Enhanced Markdown Styling */
#plan_result {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Roboto', 'Oxygen', 'Ubuntu', 'Cantarell', sans-serif;
    line-height: 1.7;
    color: #2d3748;
}

#plan_result h1 {
    font-size: 2.5rem;
    font-weight: 700;
    color: #1a202c;
    margin-top: 2rem;
    margin-bottom: 1rem;
    padding-bottom: 0.5rem;
    border-bottom: 3px solid #4299e1;
}

#plan_result h2 {
    font-size: 2rem;
    font-weight: 600;
    color: #2d3748;
    margin-top: 2rem;
    margin-bottom: 1rem;
    padding-bottom: 0.3rem;
    border-bottom: 2px solid #68d391;
    position: relative;
}

#plan_result h2::before {
    content: "";
    position: absolute;
    left: 0;
    bottom: -2px;
    width: 50px;
    height: 2px;
    background: linear-gradient(90deg, #4299e1, #68d391);
}

#plan_result h3 {
    font-size: 1.5rem;
    font-weight: 600;
    color: #4a5568;
    margin-top: 1.5rem;
    margin-bottom: 0.75rem;
    display: flex;
    align-items: center;
    padding: 0.5rem 1rem;
    background: linear-gradient(90deg, #f7fafc, #edf2f7);
    border-left: 4px solid #4299e1;
    border-radius: 0.5rem;
}

#plan_result h4 {
    font-size: 1.25rem;
    font-weight: 600;
    color: #5a67d8;
    margin-top: 1.25rem;
    margin-bottom: 0.5rem;
    padding-left: 1rem;
    border-left: 3px solid #5a67d8;
}

#plan_result h5, #plan_result h6 {
    font-size: 1.1rem;
    font-weight: 600;
    color: #667eea;
    margin-top: 1rem;
    margin-bottom: 0.5rem;
}

#plan_result p {
    margin-bottom: 1rem;
    font-size: 1rem;
    line-height: 1.8;
}

#plan_result ul, #plan_result ol {
    margin: 1rem 0;
    padding-left: 2rem;
}

#plan_result li {
    margin-bottom: 0.5rem;
    line-height: 1.7;
}

#plan_result ul li {
    list-style-type: none;
    position: relative;
}

#plan_result ul li:before {
    content: "▶";
    color: #4299e1;
    font-weight: bold;
    position: absolute;
    left: -1.5rem;
}

#plan_result blockquote {
    border-left: 4px solid #4299e1;
    background: #ebf8ff;
    padding: 1rem 1.5rem;
    margin: 1.5rem 0;
    border-radius: 0.5rem;
    font-style: italic;
    color: #2b6cb0;
}

#plan_result code {
    background: #f7fafc;
    border: 1px solid #e2e8f0;
    border-radius: 0.25rem;
    padding: 0.125rem 0.375rem;
    font-family: 'Fira Code', 'Monaco', 'Consolas', monospace;
    font-size: 0.875rem;
    color: #d53f8c;
}

#plan_result pre {
    background: #1a202c;
    color: #f7fafc;
    border-radius: 0.5rem;
    padding: 1.5rem;
    margin: 1.5rem 0;
    overflow-x: auto;
    box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
}

#plan_result pre code {
    background: transparent;
    border: none;
    padding: 0;
    color: #f7fafc;
    font-size: 0.9rem;
}

#plan_result table {
    width: 100%;
    border-collapse: collapse;
    margin: 1.5rem 0;
    background: white;
    border-radius: 0.5rem;
    overflow: hidden;
    box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
}

#plan_result th {
    background: #4299e1;
    color: white;
    padding: 0.75rem 1rem;
    text-align: left;
    font-weight: 600;
}

#plan_result td {
    padding: 0.75rem 1rem;
    border-bottom: 1px solid #e2e8f0;
}

#plan_result tr:nth-child(even) {
    background: #f7fafc;
}

#plan_result tr:hover {
    background: #ebf8ff;
}

#plan_result strong {
    color: #2d3748;
    font-weight: 600;
}

#plan_result em {
    color: #5a67d8;
    font-style: italic;
}

#plan_result hr {
    border: none;
    height: 2px;
    background: linear-gradient(90deg, #4299e1 0%, #68d391 100%);
    margin: 2rem 0;
    border-radius: 1px;
}

/* Special styling for reference info */
.reference-info {
    background: linear-gradient(135deg, #f0f8ff 0%, #e6f3ff 100%);
    border: 2px solid #4299e1;
    border-radius: 1rem;
    padding: 1.5rem;
    margin: 1.5rem 0;
    box-shadow: 0 4px 15px rgba(66, 153, 225, 0.1);
}

/* Special styling for prompts section */
#plan_result .prompts-highlight {
    background: linear-gradient(135deg, #f0f8ff 0%, #e6f3ff 100%);
    border: 2px solid #4299e1;
    border-radius: 1rem;
    padding: 1.5rem;
    margin: 1.5rem 0;
    position: relative;
}

#plan_result .prompts-highlight:before {
    content: "🤖";
    position: absolute;
    top: -0.5rem;
    left: 1rem;
    background: #4299e1;
    color: white;
    padding: 0.5rem;
    border-radius: 50%;
    font-size: 1.2rem;
}

/* Improved section dividers */
#plan_result .section-divider {
    background: linear-gradient(90deg, transparent 0%, #4299e1 20%, #68d391 80%, transparent 100%);
    height: 1px;
    margin: 2rem 0;
}

/* Dedicated styling for exported coding prompts */
.prompts-highlight {
    background: linear-gradient(135deg, #f0f8ff 0%, #e6f3ff 100%);
    border: 2px solid #4299e1;
    border-radius: 1rem;
    padding: 2rem;
    margin: 2rem 0;
    position: relative;
    box-shadow: 0 8px 25px rgba(66, 153, 225, 0.15);
}

.prompts-highlight:before {
    content: "🤖";
    position: absolute;
    top: -0.8rem;
    left: 1.5rem;
    background: linear-gradient(135deg, #4299e1, #667eea);
    color: white;
    padding: 0.8rem;
    border-radius: 50%;
    font-size: 1.5rem;
    box-shadow: 0 4px 12px rgba(66, 153, 225, 0.3);
}

.prompt-section {
    background: rgba(255, 255, 255, 0.8);
    border-radius: 0.8rem;
    padding: 1.5rem;
    margin: 1.5rem 0;
    border-left: 4px solid #667eea;
    box-shadow: 0 3px 10px rgba(0, 0, 0, 0.05);
}

.prompt-code-block {
    position: relative;
    margin: 1rem 0;
}

.prompt-code-block pre {
    background: linear-gradient(135deg, #1a202c 0%, #2d3748 100%) !important;
    border: 2px solid #4299e1;
    border-radius: 0.8rem;
    padding: 1.5rem;
    box-shadow: 0 4px 15px rgba(0, 0, 0, 0.2);
    position: relative;
    overflow-x: auto;
}

.prompt-code-block pre:before {
    content: "📋 Click to copy this prompt";
    position: absolute;
    top: -0.5rem;
    right: 1rem;
    background: linear-gradient(45deg, #667eea, #764ba2);
    color: white;
    padding: 0.3rem 0.8rem;
    border-radius: 1rem;
    font-size: 0.8rem;
    font-weight: 500;
    box-shadow: 0 2px 8px rgba(102, 126, 234, 0.3);
}

.prompt-code-block code {
    color: #e2e8f0 !important;
    font-family: 'Fira Code', 'Monaco', 'Consolas', monospace !important;
    font-size: 0.95rem !important;
    line-height: 1.6 !important;
    background: transparent !important;
    border: none !important;
}

/* Prompt keyword accents */
.prompt-code-block code .keyword {
    color: #81e6d9 !important;
    font-weight: 600;
}

.prompt-code-block code .requirement {
    color: #fbb6ce !important;
}

.prompt-code-block code .output {
    color: #c6f6d5 !important;
}

/* Optimizer buttons */
.optimize-btn {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%) !important;
    border: none !important;
    color: white !important;
    font-weight: 600 !important;
    margin-right: 10px !important;
    transition: all 0.3s ease !important;
    padding: 0.6rem 1.2rem !important;
    border-radius: 1.5rem !important;
}

.optimize-btn:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 4px 12px rgba(102, 126, 234, 0.4) !important;
}

.reset-btn {
    background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%) !important;
    border: none !important;
    color: white !important;
    font-weight: 600 !important;
    transition: all 0.3s ease !important;
    padding: 0.6rem 1.2rem !important;
    border-radius: 1.5rem !important;
}

.reset-btn:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 4px 12px rgba(240, 147, 251, 0.4) !important;
}

.optimization-result {
    margin-top: 15px !important;
    padding: 15px !important;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%) !important;
    border-radius: 8px !important;
    color: white !important;
    border-left: 4px solid #4facfe !important;
}

.optimization-result h2 {
    color: #fff !important;
    margin-bottom: 10px !important;
}

.optimization-result strong {
    color: #e0e6ff !important;
}

/* Trace / explanation pane */
.process-explanation {
    background: linear-gradient(135deg, #f8fafc 0%, #e2e8f0 100%) !important;
    border: 2px solid #cbd5e0 !important;
    border-radius: 1rem !important;
    padding: 2rem !important;
    margin: 1rem 0 !important;
    font-family: 'Inter', -apple-system, system-ui, sans-serif !important;
}

.process-explanation h1 {
    color: #2b6cb0 !important;
    font-size: 1.8rem !important;
    margin-bottom: 1rem !important;
    border-bottom: 3px solid #3182ce !important;
    padding-bottom: 0.5rem !important;
}

.process-explanation h2 {
    color: #2c7a7b !important;
    font-size: 1.4rem !important;
    margin-top: 1.5rem !important;
    margin-bottom: 1rem !important;
    background: linear-gradient(135deg, #e6fffa 0%, #f0fff4 100%) !important;
    padding: 0.8rem !important;
    border-radius: 0.5rem !important;
    border-left: 4px solid #38b2ac !important;
}

.process-explanation h3 {
    color: #38a169 !important;
    font-size: 1.2rem !important;
    margin-top: 1rem !important;
    margin-bottom: 0.5rem !important;
}

.process-explanation strong {
    color: #e53e3e !important;
    font-weight: 600 !important;
}

.process-explanation ul {
    padding-left: 1.5rem !important;
}

.process-explanation li {
    margin-bottom: 0.5rem !important;
    color: #4a5568 !important;
}

.explanation-btn {
    background: linear-gradient(135deg, #4299e1 0%, #3182ce 100%) !important;
    border: none !important;
    color: white !important;
    font-weight: 600 !important;
    transition: all 0.3s ease !important;
    padding: 0.6rem 1.2rem !important;
    border-radius: 1.5rem !important;
    margin-right: 10px !important;
}

.explanation-btn:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 4px 12px rgba(66, 153, 225, 0.4) !important;
}

/* Stronger clipboard affordances */
.copy-btn {
    background: linear-gradient(45deg, #667eea, #764ba2) !important;
    border: none !important;
    color: white !important;
    padding: 0.8rem 1.5rem !important;
    border-radius: 2rem !important;
    font-size: 0.9rem !important;
    font-weight: 600 !important;
    transition: all 0.3s ease !important;
    box-shadow: 0 4px 15px rgba(102, 126, 234, 0.3) !important;
}

.copy-btn:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 8px 25px rgba(102, 126, 234, 0.4) !important;
    background: linear-gradient(45deg, #5a67d8, #667eea) !important;
}

.copy-btn:active {
    transform: translateY(0) !important;
}

/* Responsive tweaks */
@media (max-width: 768px) {
    .main-container {
        max-width: 100%;
        padding: 10px;
    }
    
    .prompts-highlight {
        padding: 1rem;
        margin: 1rem 0;
    }
    
    .prompt-section {
        padding: 1rem;
    }
    
    .prompt-code-block pre {
        padding: 1rem;
        font-size: 0.85rem;
    }
    
    .prompt-copy-section {
        margin: 0.5rem 0;
        padding: 0.25rem;
        flex-direction: column;
        align-items: stretch;
    }
    
    .individual-copy-btn {
        width: 100% !important;
        justify-content: center !important;
        margin: 0.25rem 0 !important;
        padding: 0.5rem 1rem !important;
        font-size: 0.8rem !important;
    }
    
    #plan_result h1 {
        font-size: 2rem;
    }
    
    #plan_result h2 {
        font-size: 1.5rem;
    }
    
    #plan_result h3 {
        font-size: 1.25rem;
        padding: 0.375rem 0.75rem;
    }
}

@media (max-width: 1024px) and (min-width: 769px) {
    .main-container {
        max-width: 95%;
        padding: 15px;
    }
    
    .individual-copy-btn {
        padding: 0.45rem 0.9rem !important;
        font-size: 0.78rem !important;
    }
    
    .prompt-copy-section {
        margin: 0.6rem 0;
    }
}

/* Mermaid polish */
.mermaid {
    background: linear-gradient(135deg, #f8fafc 0%, #f1f5f9 100%) !important;
    border: 2px solid #3b82f6 !important;
    border-radius: 1rem !important;
    padding: 2rem !important;
    margin: 2rem 0 !important;
    text-align: center !important;
    box-shadow: 0 8px 25px rgba(59, 130, 246, 0.15) !important;
}

.dark .mermaid {
    background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%) !important;
    border-color: #60a5fa !important;
    color: #f8fafc !important;
}

/* Mermaid wrappers */
.mermaid-wrapper {
    margin: 2rem 0;
    position: relative;
    overflow: hidden;
    border-radius: 1rem;
    background: linear-gradient(135deg, #eff6ff 0%, #dbeafe 100%);
    border: 2px solid #3b82f6;
    box-shadow: 0 10px 30px rgba(59, 130, 246, 0.2);
}

.mermaid-render {
    min-height: 200px;
    padding: 1.5rem;
    display: flex;
    align-items: center;
    justify-content: center;
}

.dark .mermaid-wrapper {
    background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
    border-color: #60a5fa;
}

/* Diagram fallback state */
.mermaid-error {
    background: #fef2f2;
    border: 2px solid #f87171;
    color: #991b1b;
    padding: 1rem;
    border-radius: 0.5rem;
    text-align: center;
    font-family: monospace;
}

.dark .mermaid-error {
    background: #7f1d1d;
    border-color: #ef4444;
    color: #fecaca;
}

/* Mermaid host containers */
.chart-container {
    background: linear-gradient(135deg, #eff6ff 0%, #dbeafe 100%);
    border: 3px solid #3b82f6;
    border-radius: 1.5rem;
    padding: 2rem;
    margin: 2rem 0;
    text-align: center;
    position: relative;
    box-shadow: 0 10px 30px rgba(59, 130, 246, 0.2);
}

.chart-container::before {
    content: "📊";
    position: absolute;
    top: -1rem;
    left: 2rem;
    background: linear-gradient(135deg, #3b82f6, #1d4ed8);
    color: white;
    padding: 0.8rem;
    border-radius: 50%;
    font-size: 1.5rem;
    box-shadow: 0 4px 15px rgba(59, 130, 246, 0.4);
}

.dark .chart-container {
    background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
    border-color: #60a5fa;
}

.dark .chart-container::before {
    background: linear-gradient(135deg, #60a5fa, #3b82f6);
}

/* Table styling */
.enhanced-table {
    width: 100%;
    border-collapse: collapse;
    margin: 2rem 0;
    background: white;
    border-radius: 1rem;
    overflow: hidden;
    box-shadow: 0 8px 25px rgba(0, 0, 0, 0.1);
    border: 2px solid #e5e7eb;
}

.enhanced-table th {
    background: linear-gradient(135deg, #3b82f6 0%, #1d4ed8 100%);
    color: white;
    padding: 1.2rem;
    text-align: left;
    font-weight: 700;
    font-size: 1rem;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}

.enhanced-table td {
    padding: 1rem 1.2rem;
    border-bottom: 1px solid #e5e7eb;
    vertical-align: top;
    font-size: 0.95rem;
    line-height: 1.6;
}

.enhanced-table tr:nth-child(even) {
    background: linear-gradient(90deg, #f8fafc 0%, #f1f5f9 100%);
}

.enhanced-table tr:hover {
    background: linear-gradient(90deg, #eff6ff 0%, #dbeafe 100%);
    transform: translateY(-1px);
    transition: all 0.3s ease;
    box-shadow: 0 4px 15px rgba(59, 130, 246, 0.1);
}

.dark .enhanced-table {
    background: #1f2937;
    border-color: #374151;
}

.dark .enhanced-table th {
    background: linear-gradient(135deg, #1f2937 0%, #111827 100%);
    color: #f9fafb;
}

.dark .enhanced-table td {
    border-bottom-color: #374151;
    color: #f9fafb;
}

.dark .enhanced-table tr:nth-child(even) {
    background: linear-gradient(90deg, #374151 0%, #1f2937 100%);
}

.dark .enhanced-table tr:hover {
    background: linear-gradient(90deg, #4b5563 0%, #374151 100%);
}

/* Per-prompt copy/edit controls */
.prompt-copy-section {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    margin: 0.75rem 0;
    padding: 0.375rem;
    background: rgba(66, 153, 225, 0.05);
    border-radius: 0.375rem;
}

.individual-copy-btn {
    background: linear-gradient(45deg, #4299e1, #3182ce) !important;
    border: none !important;
    color: white !important;
    padding: 0.4rem 0.8rem !important;
    border-radius: 0.75rem !important;
    font-size: 0.75rem !important;
    font-weight: 500 !important;
    cursor: pointer !important;
    transition: all 0.2s ease !important;
    box-shadow: 0 1px 4px rgba(66, 153, 225, 0.2) !important;
    display: inline-flex !important;
    align-items: center !important;
    gap: 0.25rem !important;
    min-width: auto !important;
    max-height: 32px !important;
}

.individual-copy-btn:hover {
    transform: translateY(-1px) !important;
    box-shadow: 0 2px 8px rgba(66, 153, 225, 0.3) !important;
    background: linear-gradient(45deg, #3182ce, #2c5aa0) !important;
}

.individual-copy-btn:active {
    transform: translateY(0) !important;
}

.edit-prompt-btn {
    background: linear-gradient(45deg, #667eea, #764ba2) !important;
    border: none !important;
    color: white !important;
    padding: 0.4rem 0.8rem !important;
    border-radius: 0.75rem !important;
    font-size: 0.75rem !important;
    font-weight: 500 !important;
    cursor: pointer !important;
    transition: all 0.2s ease !important;
    box-shadow: 0 1px 4px rgba(102, 126, 234, 0.2) !important;
    display: inline-flex !important;
    align-items: center !important;
    gap: 0.25rem !important;
    min-width: auto !important;
    max-height: 32px !important;
    margin-left: 0.5rem !important;
}

.edit-prompt-btn:hover {
    transform: translateY(-1px) !important;
    box-shadow: 0 2px 8px rgba(102, 126, 234, 0.3) !important;
    background: linear-gradient(45deg, #5a67d8, #667eea) !important;
}

.edit-prompt-btn:active {
    transform: translateY(0) !important;
}

.copy-success-msg {
    font-size: 0.85rem;
    font-weight: 600;
    animation: fadeInOut 2s ease-in-out;
}

@keyframes fadeInOut {
    0% { opacity: 0; transform: translateX(-10px); }
    20% { opacity: 1; transform: translateX(0); }
    80% { opacity: 1; transform: translateX(0); }
    100% { opacity: 0; transform: translateX(10px); }
}

.dark .prompt-copy-section {
    background: rgba(99, 179, 237, 0.1);
}

.dark .individual-copy-btn {
    background: linear-gradient(45deg, #63b3ed, #4299e1) !important;
    box-shadow: 0 1px 4px rgba(99, 179, 237, 0.2) !important;
}

.dark .individual-copy-btn:hover {
    background: linear-gradient(45deg, #4299e1, #3182ce) !important;
    box-shadow: 0 2px 8px rgba(99, 179, 237, 0.3) !important;
}

.dark .edit-prompt-btn {
    background: linear-gradient(45deg, #9f7aea, #805ad5) !important;
    box-shadow: 0 1px 4px rgba(159, 122, 234, 0.2) !important;
}

.dark .edit-prompt-btn:hover {
    background: linear-gradient(45deg, #805ad5, #6b46c1) !important;
    box-shadow: 0 2px 8px rgba(159, 122, 234, 0.3) !important;
}

/* Fix accordion height collapse on hosted stacks */
.gradio-accordion {
    transition: all 0.3s ease !important;
    overflow: hidden !important;
}

.gradio-accordion[data-testid$="accordion"] {
    min-height: auto !important;
    height: auto !important;
}

.gradio-accordion .gradio-accordion-content {
    transition: max-height 0.3s ease !important;
    overflow: hidden !important;
}

/* Gradio accordion internals */
details.gr-accordion {
    transition: all 0.3s ease !important;
}

details.gr-accordion[open] {
    height: auto !important;
    min-height: auto !important;
}

details.gr-accordion:not([open]) {
    height: auto !important;
    min-height: 50px !important;
}

/* Preserve layout after accordion toggles */
.gr-block.gr-box {
    transition: height 0.3s ease !important;
    height: auto !important;
}

/* Fix for quick start text contrast */
#quick_start_container p {
    color: #4A5568;
}

.dark #quick_start_container p {
    color: #E2E8F0;
}

/* Dark mode: aggressively lift contrast for long-form Markdown */

/* Primary generated output pane */
.dark #plan_result {
    color: #F7FAFC !important;
    background: #2D3748 !important;
}

.dark #plan_result p {
    color: #F7FAFC !important;
}

.dark #plan_result strong {
    color: #FFFFFF !important;
}

/* Dark mode placeholders */
.dark #plan_result div[style*="background: linear-gradient"] {
    background: linear-gradient(135deg, #2D3748 0%, #4A5568 100%) !important;
    border-color: #63B3ED !important;
}

.dark #plan_result h3 {
    color: #63B3ED !important;
}

.dark #plan_result div[style*="background: linear-gradient(90deg"] {
    background: linear-gradient(90deg, #2D3748 0%, #1A202C 100%) !important;
    border-left-color: #4FD1C7 !important;
}

.dark #plan_result div[style*="background: linear-gradient(45deg"] {
    background: linear-gradient(45deg, #4A5568 0%, #2D3748 100%) !important;
}

/* Dark mode accents */
.dark #plan_result span[style*="color: #e53e3e"] {
    color: #FC8181 !important;
}

.dark #plan_result span[style*="color: #38a169"] {
    color: #68D391 !important;
}

.dark #plan_result span[style*="color: #3182ce"] {
    color: #63B3ED !important;
}

.dark #plan_result span[style*="color: #805ad5"] {
    color: #B794F6 !important;
}

.dark #plan_result strong[style*="color: #d69e2e"] {
    color: #F6E05E !important;
}

.dark #plan_result strong[style*="color: #e53e3e"] {
    color: #FC8181 !important;
}

.dark #plan_result p[style*="color: #2c7a7b"] {
    color: #4FD1C7 !important;
}

.dark #plan_result p[style*="color: #c53030"] {
    color: #FC8181 !important;
}

/* “How it works” explainer pane */
.dark #ai_helper_instructions {
    color: #F7FAFC !important;
    background: rgba(45, 55, 72, 0.8) !important;
}

.dark #ai_helper_instructions p {
    color: #F7FAFC !important;
}

.dark #ai_helper_instructions li {
    color: #F7FAFC !important;
}

.dark #ai_helper_instructions strong {
    color: #FFFFFF !important;
}

/* Markdown subtree inside #plan_result */
.dark #plan_result {
    color: #FFFFFF !important;
    background: #1A202C !important;
}

.dark #plan_result h1,
.dark #plan_result h2,
.dark #plan_result h3,
.dark #plan_result h4,
.dark #plan_result h5,
.dark #plan_result h6 {
    color: #FFFFFF !important;
}

.dark #plan_result p {
    color: #FFFFFF !important;
}

.dark #plan_result li {
    color: #FFFFFF !important;
}

.dark #plan_result strong {
    color: #FFFFFF !important;
}

.dark #plan_result em {
    color: #E2E8F0 !important;
}

.dark #plan_result td {
    color: #FFFFFF !important;
    background: #2D3748 !important;
}

.dark #plan_result th {
    color: #FFFFFF !important;
    background: #1A365D !important;
}

/* Fallback: brighten every descendant */
.dark #plan_result * {
    color: #FFFFFF !important;
}

/* Keep code readability */
.dark #plan_result code {
    color: #81E6D9 !important;
    background: #1A202C !important;
}

.dark #plan_result pre {
    background: #0D1117 !important;
    color: #F0F6FC !important;
}

.dark #plan_result blockquote {
    color: #FFFFFF !important;
    background: #2D3748 !important;
    border-left-color: #63B3ED !important;
}

/* Plan chrome in dark surfaces */
.dark .plan-header {
    background: linear-gradient(135deg, #4A5568 0%, #2D3748 100%) !important;
    color: #FFFFFF !important;
}

.dark .meta-info {
    background: rgba(255,255,255,0.2) !important;
    color: #FFFFFF !important;
}

/* Prompt highlight cards (dark) */
.dark .prompts-highlight {
    background: linear-gradient(135deg, #2D3748 0%, #4A5568 100%) !important;
    border: 2px solid #63B3ED !important;
    color: #F7FAFC !important;
}

.dark .prompt-section {
    background: rgba(45, 55, 72, 0.9) !important;
    color: #F7FAFC !important;
    border-left: 4px solid #63B3ED !important;
}

/* Inputs on dark backdrop */
.dark textarea,
.dark input {
    color: #F7FAFC !important;
    background: #2D3748 !important;
}

.dark .gr-markdown {
    color: #F7FAFC !important;
}

/* Tips callout readability */
.dark .tips-box {
    background: #2D3748 !important;
    color: #F7FAFC !important;
}

.dark .tips-box h4 {
    color: #63B3ED !important;
}

.dark .tips-box li {
    color: #F7FAFC !important;
}

/* Copy buttons remain legible */
.dark .copy-btn {
    color: #FFFFFF !important;
}

/* Accordion readability */
.dark .gr-accordion {
    color: #F7FAFC !important;
    background: #2D3748 !important;
}

/* Input column titles */
.dark #input_idea_title {
    color: #FFFFFF !important;
}

.dark #input_idea_title h2 {
    color: #FFFFFF !important;
}

.dark #download_success_info {
    background: #2D3748 !important;
    color: #F7FAFC !important;
    border: 1px solid #4FD1C7 !important;
}

.dark #download_success_info strong {
    color: #68D391 !important;
}

.dark #download_success_info span {
    color: #F7FAFC !important;
}

.dark #usage_tips {
    background: #2D3748 !important;
    color: #F7FAFC !important;
    border: 1px solid #63B3ED !important;
}

.dark #usage_tips strong {
    color: #63B3ED !important;
}

/* Loading spinner */
.loading-spinner {
    border: 3px solid #f3f3f3;
    border-top: 3px solid #007bff;
    border-radius: 50%;
    width: 20px;
    height: 20px;
    animation: spin 1s linear infinite;
    display: inline-block;
    margin-right: 10px;
}

@keyframes spin {
    0% { transform: rotate(0deg); }
    100% { transform: rotate(360deg); }
}

/* Copy buttons styling */
.copy-buttons {
    display: flex;
    gap: 10px;
    margin: 1rem 0;
}

.copy-btn {
    background: linear-gradient(45deg, #28a745, #20c997) !important;
    border: none !important;
    color: white !important;
    padding: 8px 16px !important;
    border-radius: 20px !important;
    font-size: 14px !important;
    transition: all 0.3s ease !important;
}

.copy-btn:hover {
    transform: translateY(-1px) !important;
    box-shadow: 0 4px 12px rgba(40, 167, 69, 0.3) !important;
}

/* Segmented Markdown editor chrome */
.plan-editor-container {
    background: linear-gradient(135deg, #f8fafc 0%, #e2e8f0 100%);
    border: 2px solid #cbd5e0;
    border-radius: 1rem;
    padding: 2rem;
    margin: 2rem 0;
    box-shadow: 0 8px 25px rgba(0, 0, 0, 0.1);
}

.editor-header {
    text-align: center;
    margin-bottom: 2rem;
    padding-bottom: 1rem;
    border-bottom: 2px solid #e2e8f0;
}

.editor-header h3 {
    color: #2b6cb0;
    margin-bottom: 0.5rem;
    font-size: 1.5rem;
    font-weight: 700;
}

.editor-header p {
    color: #4a5568;
    margin: 0;
    font-size: 1rem;
}

.sections-container {
    display: grid;
    gap: 1.5rem;
    margin-bottom: 2rem;
}

.editable-section {
    background: white;
    border: 1px solid #e2e8f0;
    border-radius: 0.75rem;
    padding: 1.5rem;
    transition: all 0.3s ease;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
}

.editable-section:hover {
    border-color: #3b82f6;
    box-shadow: 0 4px 15px rgba(59, 130, 246, 0.1);
    transform: translateY(-2px);
}

.section-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 1rem;
    padding-bottom: 0.5rem;
    border-bottom: 1px solid #f1f5f9;
}

.section-type {
    font-size: 1.2rem;
    margin-right: 0.5rem;
}

.section-title {
    font-weight: 600;
    color: #2d3748;
    flex: 1;
}

.edit-section-btn {
    background: linear-gradient(45deg, #667eea, #764ba2) !important;
    border: none !important;
    color: white !important;
    padding: 0.5rem 1rem !important;
    border-radius: 0.5rem !important;
    font-size: 0.9rem !important;
    font-weight: 500 !important;
    cursor: pointer !important;
    transition: all 0.2s ease !important;
    box-shadow: 0 2px 8px rgba(102, 126, 234, 0.2) !important;
}

.edit-section-btn:hover {
    transform: translateY(-1px) !important;
    box-shadow: 0 4px 12px rgba(102, 126, 234, 0.3) !important;
    background: linear-gradient(45deg, #5a67d8, #667eea) !important;
}

.section-preview {
    position: relative;
}

.preview-content {
    color: #4a5568;
    line-height: 1.6;
    font-size: 0.95rem;
    padding: 1rem;
    background: #f8fafc;
    border-radius: 0.5rem;
    border-left: 4px solid #3b82f6;
}

.editor-actions {
    display: flex;
    gap: 1rem;
    justify-content: center;
    align-items: center;
    padding-top: 1.5rem;
    border-top: 2px solid #e2e8f0;
}

.apply-changes-btn {
    background: linear-gradient(45deg, #48bb78, #38a169) !important;
    border: none !important;
    color: white !important;
    padding: 0.8rem 1.5rem !important;
    border-radius: 0.75rem !important;
    font-size: 1rem !important;
    font-weight: 600 !important;
    cursor: pointer !important;
    transition: all 0.3s ease !important;
    box-shadow: 0 4px 15px rgba(72, 187, 120, 0.3) !important;
}

.apply-changes-btn:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 6px 20px rgba(72, 187, 120, 0.4) !important;
    background: linear-gradient(45deg, #38a169, #2f855a) !important;
}

.reset-changes-btn {
    background: linear-gradient(45deg, #f093fb, #f5576c) !important;
    border: none !important;
    color: white !important;
    padding: 0.8rem 1.5rem !important;
    border-radius: 0.75rem !important;
    font-size: 1rem !important;
    font-weight: 600 !important;
    cursor: pointer !important;
    transition: all 0.3s ease !important;
    box-shadow: 0 4px 15px rgba(240, 147, 251, 0.3) !important;
}

.reset-changes-btn:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 6px 20px rgba(240, 147, 251, 0.4) !important;
    background: linear-gradient(45deg, #f5576c, #e53e3e) !important;
}

/* Edit history list */
.edit-history {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 0.75rem;
    padding: 1.5rem;
    margin: 1rem 0;
}

.edit-history h3 {
    color: #2b6cb0;
    margin-bottom: 1rem;
    font-size: 1.25rem;
}

.history-list {
    max-height: 300px;
    overflow-y: auto;
}

.history-item {
    background: white;
    border: 1px solid #e2e8f0;
    border-radius: 0.5rem;
    padding: 1rem;
    margin-bottom: 0.75rem;
    transition: all 0.2s ease;
}

.history-item:hover {
    border-color: #3b82f6;
    box-shadow: 0 2px 8px rgba(59, 130, 246, 0.1);
}

.history-header {
    display: flex;
    align-items: center;
    gap: 1rem;
    margin-bottom: 0.5rem;
    font-size: 0.9rem;
}

.history-index {
    background: #3b82f6;
    color: white;
    padding: 0.25rem 0.5rem;
    border-radius: 0.25rem;
    font-weight: 600;
    font-size: 0.8rem;
}

.history-time {
    color: #6b7280;
    font-family: 'Monaco', monospace;
}

.history-section {
    color: #4a5568;
    font-weight: 500;
}

.history-comment {
    color: #374151;
    font-style: italic;
    padding-left: 1rem;
    border-left: 2px solid #e5e7eb;
}

/* Editor dark tweaks */
.dark .plan-editor-container {
    background: linear-gradient(135deg, #2d3748 0%, #1a202c 100%);
    border-color: #4a5568;
}

.dark .editor-header h3 {
    color: #63b3ed;
}

.dark .editor-header p {
    color: #e2e8f0;
}

.dark .editable-section {
    background: #374151;
    border-color: #4a5568;
}

.dark .editable-section:hover {
    border-color: #60a5fa;
}

.dark .section-title {
    color: #f7fafc;
}

.dark .preview-content {
    color: #e2e8f0;
    background: #2d3748;
    border-left-color: #60a5fa;
}

.dark .edit-history {
    background: #2d3748;
    border-color: #4a5568;
}

.dark .edit-history h3 {
    color: #63b3ed;
}

.dark .history-item {
    background: #374151;
    border-color: #4a5568;
}

.dark .history-item:hover {
    border-color: #60a5fa;
}

.dark .history-time {
    color: #9ca3af;
}

.dark .history-section {
    color: #e2e8f0;
}

.dark .history-comment {
    color: #d1d5db;
    border-left-color: #4a5568;
}

/* Mobile breakpoints */
@media (max-width: 768px) {
    .plan-editor-container {
        padding: 1rem;
        margin: 1rem 0;
    }
    
    .section-header {
        flex-direction: column;
        gap: 0.5rem;
        align-items: flex-start;
    }
    
    .edit-section-btn {
        align-self: flex-end;
    }
    
    .editor-actions {
        flex-direction: column;
        gap: 0.75rem;
    }
    
    .apply-changes-btn,
    .reset-changes-btn {
        width: 100%;
    }
}
"""

# Gradio shell
with gr.Blocks(
    title="VibeDoc PM Agent 2.0 — AI PM & architecture copilot",
    theme=gr.themes.Soft(primary_hue="blue"),
    css=custom_css
) as demo:
    
    gr.HTML("""
    <div class="header-gradient">
        <h1>🚀 VibeDoc PM Agent 2.0 — AI-powered development plan generator</h1>
        <p style="font-size: 18px; margin: 15px 0; opacity: 0.95;">
            🤖 Transform your ideas into comprehensive development plans in 60-180 seconds
        </p>
        <p style="opacity: 0.85;">
            ✨ AI-Driven Planning | 📊 Visual Diagrams | 🎯 Professional Output | 📦 Multi-format Export
        </p>
        <div style="margin-top: 1rem; padding: 0.5rem; background: rgba(255,255,255,0.1); border-radius: 0.5rem;">
            <small style="opacity: 0.9;">
                🌟 Open Source Project | 💡 Built with Qwen2.5-72B-Instruct | ⚡ Fast & Reliable
            </small>
        </div>
    </div>
    
    <!-- Mermaid.js bootstrap -->
    <script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
    <script>
        // Baseline Mermaid config
        mermaid.initialize({ 
            startOnLoad: true,
            theme: 'default',
            flowchart: {
                useMaxWidth: true,
                htmlLabels: true,
                curve: 'basis'
            },
            gantt: {
                useMaxWidth: true,
                gridLineStartPadding: 350,
                fontSize: 13,
                fontFamily: '"Inter", "Source Sans Pro", sans-serif',
                sectionFontSize: 24,
                numberSectionStyles: 4
            },
            themeVariables: {
                primaryColor: '#3b82f6',
                primaryTextColor: '#1f2937',
                primaryBorderColor: '#1d4ed8',
                lineColor: '#6b7280',
                secondaryColor: '#dbeafe',
                tertiaryColor: '#f8fafc',
                background: '#ffffff',
                mainBkg: '#ffffff',
                secondBkg: '#f1f5f9',
                tertiaryBkg: '#eff6ff'
            }
        });
        
        // Retheme Mermaid when Gradio toggles light/dark
        function updateMermaidTheme() {
            const isDark = document.documentElement.classList.contains('dark');
            const theme = isDark ? 'dark' : 'default';
            mermaid.initialize({ 
                startOnLoad: true,
                theme: theme,
                flowchart: {
                    useMaxWidth: true,
                    htmlLabels: true,
                    curve: 'basis'
                },
                gantt: {
                    useMaxWidth: true,
                    gridLineStartPadding: 350,
                    fontSize: 13,
                    fontFamily: '"Inter", "Source Sans Pro", sans-serif',
                    sectionFontSize: 24,
                    numberSectionStyles: 4
                },
                themeVariables: isDark ? {
                    primaryColor: '#60a5fa',
                    primaryTextColor: '#f8fafc',
                    primaryBorderColor: '#3b82f6',
                    lineColor: '#94a3b8',
                    secondaryColor: '#1e293b',
                    tertiaryColor: '#0f172a',
                    background: '#1f2937',
                    mainBkg: '#1f2937',
                    secondBkg: '#374151',
                    tertiaryBkg: '#1e293b'
                } : {
                    primaryColor: '#3b82f6',
                    primaryTextColor: '#1f2937',
                    primaryBorderColor: '#1d4ed8',
                    lineColor: '#6b7280',
                    secondaryColor: '#dbeafe',
                    tertiaryColor: '#f8fafc',
                    background: '#ffffff',
                    mainBkg: '#ffffff',
                    secondBkg: '#f1f5f9',
                    tertiaryBkg: '#eff6ff'
                }
            });
            
            renderMermaidCharts();
        }

        function renderMermaidCharts() {
            try {
                document.querySelectorAll('.mermaid').forEach(element => {
                    if (element.getAttribute('data-processed') !== 'true') {
                        element.removeAttribute('data-processed');
                    }
                });
                
                document.querySelectorAll('.mermaid-render').forEach(element => {
                    const content = element.textContent.trim();
                    if (content && !element.classList.contains('rendered')) {
                        element.innerHTML = content;
                        element.classList.add('mermaid', 'rendered');
                    }
                });
                
                mermaid.init(undefined, document.querySelectorAll('.mermaid:not([data-processed="true"])'));

            } catch (error) {
                console.warn('Mermaid warning:', error);
                document.querySelectorAll('.mermaid-render').forEach(element => {
                    if (!element.classList.contains('rendered')) {
                        element.innerHTML = '<div class="mermaid-error">Rendering diagram…</div>';
                    }
                });
            }
        }

        document.addEventListener('DOMContentLoaded', function() {
            setTimeout(renderMermaidCharts, 1000);
        });
        
        function observeContentChanges() {
            const observer = new MutationObserver(function(mutations) {
                let shouldRender = false;
                mutations.forEach(function(mutation) {
                    if (mutation.type === 'childList') {
                        mutation.addedNodes.forEach(function(node) {
                            if (node.nodeType === Node.ELEMENT_NODE) {
                                if (node.classList && (node.classList.contains('mermaid') || node.querySelector('.mermaid'))) {
                                    shouldRender = true;
                                }
                            }
                        });
                    }
                });
                
                if (shouldRender) {
                    setTimeout(renderMermaidCharts, 500);
                }
            });
            
            observer.observe(document.body, {
                childList: true,
                subtree: true
            });
        }
        
        observeContentChanges();

        function copyIndividualPrompt(promptId, promptContent) {
            const decodedContent = promptContent.replace(/\\n/g, '\n').replace(/\\'/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
            
            if (navigator.clipboard && window.isSecureContext) {
                navigator.clipboard.writeText(decodedContent).then(() => {
                    showCopySuccess(promptId);
                }).catch(err => {
                    console.error('Copy failed:', err);
                    fallbackCopy(decodedContent);
                });
            } else {
                fallbackCopy(decodedContent);
            }
        }
        
        function editIndividualPrompt(promptId, promptContent) {
            const decodedContent = promptContent.replace(/\\n/g, '\n').replace(/\\'/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');

            const isDark = document.documentElement.classList.contains('dark');

            const editDialog = document.createElement('div');
            editDialog.style.cssText = `
                position: fixed;
                top: 0;
                left: 0;
                width: 100%;
                height: 100%;
                background: rgba(0, 0, 0, 0.5);
                display: flex;
                justify-content: center;
                align-items: center;
                z-index: 10000;
            `;
            
            editDialog.innerHTML = `
                <div style="
                    background: ${isDark ? '#2d3748' : 'white'};
                    color: ${isDark ? '#f7fafc' : '#2d3748'};
                    padding: 2rem;
                    border-radius: 1rem;
                    max-width: 80%;
                    max-height: 80%;
                    overflow-y: auto;
                    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.3);
                ">
                    <h3 style="margin-bottom: 1rem; color: ${isDark ? '#f7fafc' : '#2d3748'};">✏️ Edit prompt</h3>
                    <textarea
                        id="prompt-editor-${promptId}"
                        style="
                            width: 100%;
                            height: 300px;
                            padding: 1rem;
                            border: 2px solid ${isDark ? '#4a5568' : '#e2e8f0'};
                            border-radius: 0.5rem;
                            font-family: 'Fira Code', monospace;
                            font-size: 0.9rem;
                            resize: vertical;
                            line-height: 1.5;
                            background: ${isDark ? '#1a202c' : 'white'};
                            color: ${isDark ? '#f7fafc' : '#2d3748'};
                        "
                        placeholder="Tweak this prompt..."
                    >${decodedContent}</textarea>
                    <div style="margin-top: 1rem; display: flex; gap: 1rem; justify-content: flex-end;">
                        <button
                            id="cancel-edit-${promptId}"
                            style="
                                padding: 0.5rem 1rem;
                                border: 1px solid ${isDark ? '#4a5568' : '#cbd5e0'};
                                background: ${isDark ? '#2d3748' : 'white'};
                                color: ${isDark ? '#f7fafc' : '#4a5568'};
                                border-radius: 0.5rem;
                                cursor: pointer;
                                transition: all 0.2s ease;
                            "
                        >Cancel</button>
                        <button
                            id="save-edit-${promptId}"
                            style="
                                padding: 0.5rem 1rem;
                                background: linear-gradient(45deg, #667eea, #764ba2);
                                color: white;
                                border: none;
                                border-radius: 0.5rem;
                                cursor: pointer;
                                transition: all 0.2s ease;
                            "
                        >Save & copy</button>
                    </div>
                </div>
            `;
            
            document.body.appendChild(editDialog);
            
            document.getElementById(`cancel-edit-${promptId}`).addEventListener('click', () => {
                document.body.removeChild(editDialog);
            });
            
            document.getElementById(`save-edit-${promptId}`).addEventListener('click', () => {
                const editedContent = document.getElementById(`prompt-editor-${promptId}`).value;

                if (navigator.clipboard && window.isSecureContext) {
                    navigator.clipboard.writeText(editedContent).then(() => {
                        showCopySuccess(promptId);
                        document.body.removeChild(editDialog);
                    }).catch(err => {
                        console.error('Copy failed:', err);
                        fallbackCopy(editedContent);
                        document.body.removeChild(editDialog);
                    });
                } else {
                    fallbackCopy(editedContent);
                    document.body.removeChild(editDialog);
                }
            });
            
            const escapeHandler = (e) => {
                if (e.key === 'Escape') {
                    document.body.removeChild(editDialog);
                    document.removeEventListener('keydown', escapeHandler);
                }
            };
            document.addEventListener('keydown', escapeHandler);
            
            editDialog.addEventListener('click', (e) => {
                if (e.target === editDialog) {
                    document.body.removeChild(editDialog);
                    document.removeEventListener('keydown', escapeHandler);
                }
            });
        }
        
        function fallbackCopy(text) {
            const textArea = document.createElement('textarea');
            textArea.value = text;
            document.body.appendChild(textArea);
            textArea.select();
            try {
                document.execCommand('copy');
                alert('✅ Prompt copied!');
            } catch (err) {
                alert('❌ Copy failed — select and copy manually');
            }
            document.body.removeChild(textArea);
        }
        
        function showCopySuccess(promptId) {
            const successMsg = document.getElementById('copy-success-' + promptId);
            if (successMsg) {
                successMsg.style.display = 'inline';
                setTimeout(() => {
                    successMsg.style.display = 'none';
                }, 2000);
            }
        }
        
        function bindCopyButtons() {
            document.querySelectorAll('.individual-copy-btn').forEach(button => {
                button.addEventListener('click', function() {
                    const promptId = this.getAttribute('data-prompt-id');
                    const promptContent = this.getAttribute('data-prompt-content');
                    copyIndividualPrompt(promptId, promptContent);
                });
            });
            
            document.querySelectorAll('.edit-prompt-btn').forEach(button => {
                button.addEventListener('click', function() {
                    const promptId = this.getAttribute('data-prompt-id');
                    const promptContent = this.getAttribute('data-prompt-content');
                    editIndividualPrompt(promptId, promptContent);
                });
            });
        }
        
        document.addEventListener('DOMContentLoaded', function() {
            updateMermaidTheme();
            bindCopyButtons();

            const observer = new MutationObserver(function(mutations) {
                mutations.forEach(function(mutation) {
                    if (mutation.type === 'attributes' && mutation.attributeName === 'class') {
                        updateMermaidTheme();
                        setTimeout(() => {
                            document.querySelectorAll('.mermaid').forEach(element => {
                                mermaid.init(undefined, element);
                            });
                        }, 100);
                    }
                });
            });
            observer.observe(document.documentElement, { attributes: true });
            
            const contentObserver = new MutationObserver(function(mutations) {
                mutations.forEach(function(mutation) {
                    if (mutation.type === 'childList') {
                        bindCopyButtons();
                    }
                });
            });
            
            const planResult = document.getElementById('plan_result');
            if (planResult) {
                contentObserver.observe(planResult, { childList: true, subtree: true });
            }
        });
    </script>
    """)
    
    with gr.Row():
        with gr.Column(scale=2, elem_classes="content-card"):
            gr.Markdown("## 💡 Describe your product idea", elem_id="input_idea_title")

            idea_input = gr.Textbox(
                label="Idea",
                placeholder=(
                    "Example: I want a snippet manager for engineers with syntax highlighting, "
                    "tagging, cloud sync, and team sharing…"
                ),
                lines=5,
                max_lines=10,
                show_label=False
            )

            with gr.Row():
                optimize_btn = gr.Button(
                    "✨ Polish with AI",
                    variant="secondary",
                    size="sm",
                    elem_classes="optimize-btn"
                )
                reset_btn = gr.Button(
                    "🔄 Clear inputs",
                    variant="secondary",
                    size="sm",
                    elem_classes="reset-btn"
                )
            
            optimization_result = gr.Markdown(
                visible=False,
                elem_classes="optimization-result"
            )
            
            reference_url_input = gr.Textbox(
                label="Reference URL (optional)",
                placeholder="Paste a docs page, blog article, or repo link for extra context…",
                lines=1,
                show_label=True
            )

            generate_btn = gr.Button(
                "🤖 Generate plan + coding prompts",
                variant="primary",
                size="lg",
                elem_classes="generate-btn"
            )
        
        with gr.Column(scale=1):
            gr.HTML("""
            <div class="tips-box">
                <h4 style="color: #e53e3e;">💡 Three quick steps</h4>
                <div style="font-size: 16px; font-weight: 600; text-align: center; margin: 20px 0;">
                    <span style="color: #e53e3e;">Describe</span> → 
                    <span style="color: #38a169;">Analyze</span> → 
                    <span style="color: #3182ce;">Ship the brief</span>
                </div>
                <h4 style="color: #38a169;">🎯 What you get</h4>
                <ul>
                    <li><span style="color: #e53e3e;">📋</span> Full engineering plan</li>
                    <li><span style="color: #3182ce;">🤖</span> Paste-ready coding prompts</li>
                    <li><span style="color: #38a169;">📊</span> Architecture / timeline visuals</li>
                    <li><span style="color: #d69e2e;">🔗</span> MCP-enriched references (when reachable)</li>
                </ul>
                <h4 style="color: #3182ce;">⏱️ Typical timings</h4>
                <ul>
                    <li><span style="color: #e53e3e;">✨</span> Idea polish ≈ 20&nbsp;s</li>
                    <li><span style="color: #38a169;">📝</span> Full generation ≈ 150–200&nbsp;s</li>
                    <li><span style="color: #d69e2e;">⚡</span> One-click copy + download</li>
                </ul>
            </div>
            """)

    # Results column
    with gr.Column(elem_classes="result-container"):
        plan_output = gr.Markdown(
            value="""
<div style="text-align: center; padding: 2rem; background: linear-gradient(135deg, #f8fafc 0%, #e2e8f0 100%); border-radius: 1rem; border: 2px dashed #cbd5e0;">
    <div style="font-size: 3rem; margin-bottom: 1rem;">🤖</div>
    <h3 style="color: #2b6cb0; margin-bottom: 1rem; font-weight: bold;">AI development plan workspace</h3>
    <p style="color: #4a5568; font-size: 1.1rem; margin-bottom: 1.5rem;">
        💭 <strong style="color: #e53e3e;">Drop in an idea — get architecture, roadmap, and prompts</strong>
    </p>
    <div style="background: linear-gradient(90deg, #edf2f7 0%, #e6fffa 100%); padding: 1rem; border-radius: 0.5rem; margin: 1rem 0; border-left: 4px solid #38b2ac;">
        <p style="color: #2c7a7b; margin: 0; font-weight: 600;">
            🎯 <span style="color: #e53e3e;">Technical approach</span> • <span style="color: #38a169;">Delivery plan</span> • <span style="color: #3182ce;">Coding prompts</span>
        </p>
    </div>
    <p style="color: #a0aec0; font-size: 0.9rem;">
        Press <span style="color: #e53e3e; font-weight: bold;">“🤖 Generate plan + coding prompts”</span> to begin
    </p>
</div>
            """,
            elem_id="plan_result",
            label="Generated Markdown plan",
        )

        process_explanation = gr.Markdown(
            visible=False,
            elem_classes="process-explanation"
        )
        
        with gr.Row():
            show_explanation_btn = gr.Button(
                "🔍 Show generation trace",
                variant="secondary",
                size="sm",
                elem_classes="explanation-btn",
                visible=False
            )
            hide_explanation_btn = gr.Button(
                "📝 Back to plan",
                variant="secondary",
                size="sm",
                elem_classes="explanation-btn",
                visible=False
            )
        
        prompts_for_copy = gr.Textbox(visible=False)
        download_file = gr.File(
            label="📁 Download Markdown export",
            visible=False,
            interactive=False,
            show_label=True
        )
        
        with gr.Row():
            copy_plan_btn = gr.Button(
                "📋 Copy full plan",
                variant="secondary",
                size="sm",
                elem_classes="copy-btn"
            )
            copy_prompts_btn = gr.Button(
                "🤖 Copy coding prompts",
                variant="secondary", 
                size="sm",
                elem_classes="copy-btn"
            )
            
        download_info = gr.HTML(
            value="",
            visible=False,
            elem_id="download_info"
        )
            
        gr.HTML("""
        <div style="padding: 10px; background: #e3f2fd; border-radius: 8px; text-align: center; color: #1565c0;" id="usage_tips">
            💡 Use the buttons above to copy Markdown or grab the downloadable export
        </div>
        """)

    # Curated starters
    gr.Markdown("## 🎯 Example Use Cases", elem_id="quick_start_container")
    gr.Examples(
        examples=[
            [
                "AI-powered customer service system: Multi-turn dialogue, sentiment analysis, knowledge base search, automatic ticket generation, and intelligent responses",
                "https://docs.python.org/3/library/asyncio.html"
            ],
            [
                "Modern web application with React and TypeScript: User authentication, real-time data sync, responsive design, PWA support, and offline capabilities",
                "https://react.dev/learn"
            ],
            [
                "Task management platform: Team collaboration, project tracking, deadline reminders, file sharing, and progress visualization",
                ""
            ],
            [
                "E-commerce marketplace: Product catalog, shopping cart, payment integration, order management, and customer reviews",
                "https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps"
            ],
            [
                "Social media analytics dashboard: Data visualization, sentiment analysis, trend tracking, engagement metrics, and automated reporting",
                ""
            ],
            [
                "Educational learning management system: Course creation, student enrollment, progress tracking, assessments, and certificates",
                "https://www.w3.org/WAI/WCAG21/quickref/"
            ]
        ],
        inputs=[idea_input, reference_url_input],
        label="🎯 Popular Examples - Try These Ideas",
        examples_per_page=6,
        elem_id="enhanced_examples"
    )
    
    # Product narrative / onboarding card
    gr.HTML("""
    <div class="prompts-section" id="ai_helper_instructions">
        <h3>🚀 How It Works - Intelligent Development Planning</h3>
        
        <!-- Analysis highlight -->
        <div style="text-align: center; padding: 20px; background: linear-gradient(135deg, #e8f5e8 0%, #f0fff4 100%); border-radius: 15px; border: 3px solid #28a745; margin: 15px 0;">
            <span style="font-size: 36px;">🧠</span><br>
            <strong style="font-size: 18px; color: #155724;">AI-Powered Analysis</strong><br>
            <small style="color: #155724; font-weight: 600; font-size: 13px;">
                🧭 Intelligent planning • ⚡ Fast generation • ✅ Professional output
            </small>
        </div>
        
        <!-- Visual deliverables -->
        <div style="text-align: center; padding: 15px; background: linear-gradient(135deg, #e3f2fd 0%, #f0f8ff 100%); border-radius: 12px; border: 2px solid #2196f3; margin: 15px 0;">
            <span style="font-size: 30px;">📐</span><br>
            <strong style="font-size: 16px; color: #1976d2;">Visual Diagrams</strong><br>
            <small style="color: #1976d2; font-weight: 600; font-size: 12px;">
                🎨 Architecture • 🔄 Flowcharts • 📅 Gantt charts
            </small>
        </div>
        
        <!-- Pipeline checklist -->
        <div style="background: linear-gradient(135deg, #fff3e0 0%, #fffaf0 100%); padding: 15px; border-radius: 10px; margin: 15px 0; border-left: 4px solid #ff9800;">
            <strong style="color: #f57c00;">⚡ Processing Pipeline:</strong>
            <ol style="margin: 10px 0; padding-left: 20px; font-size: 14px;">
                <li><strong>Input Analysis</strong> → Understanding your requirements</li>
                <li><strong>Prompt Optimization</strong> → Enhancing description quality</li>
                <li><strong>Knowledge Retrieval</strong> → Fetching relevant information</li>
                <li><strong>AI Generation</strong> → Creating comprehensive plan</li>
                <li><strong>Quality Validation</strong> → Ensuring professional output</li>
            </ol>
        </div>
        
        <!-- Value props -->
        <div style="background: #f8f9fa; padding: 15px; border-radius: 10px; margin: 15px 0; border-left: 4px solid #6c757d;">
            <strong style="color: #495057;">🎯 Key Advantages:</strong>
            <ul style="margin: 10px 0; padding-left: 20px; font-size: 14px;">
                <li><strong>Speed</strong> → 60-180 seconds generation time</li>
                <li><strong>Quality</strong> → Professional industry-standard output</li>
                <li><strong>Flexibility</strong> → Multiple export formats</li>
                <li><strong>Integration</strong> → Works with all AI coding assistants</li>
            </ul>
        </div>
        
        <h4>🤖 Perfect for AI Coding Assistants</h4>
        <div style="display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px; margin: 12px 0;">
            <div style="text-align: center; padding: 8px; background: #e3f2fd; border-radius: 6px; border: 1px solid #2196f3; box-shadow: 0 2px 4px rgba(33,150,243,0.2);">
                <span style="font-size: 16px;">🔵</span> <strong style="font-size: 12px;">Claude</strong>
            </div>
            <div style="text-align: center; padding: 8px; background: #e8f5e8; border-radius: 6px; border: 1px solid #4caf50; box-shadow: 0 2px 4px rgba(76,175,80,0.2);">
                <span style="font-size: 16px;">🟢</span> <strong style="font-size: 12px;">GitHub Copilot</strong>
            </div>
            <div style="text-align: center; padding: 8px; background: #fff3e0; border-radius: 6px; border: 1px solid #ff9800; box-shadow: 0 2px 4px rgba(255,152,0,0.2);">
                <span style="font-size: 16px;">🟡</span> <strong style="font-size: 12px;">ChatGPT</strong>
            </div>
            <div style="text-align: center; padding: 8px; background: #fce4ec; border-radius: 6px; border: 1px solid #e91e63; box-shadow: 0 2px 4px rgba(233,30,99,0.2);">
                <span style="font-size: 16px;">🔴</span> <strong style="font-size: 12px;">Cursor</strong>
            </div>
        </div>
        <p style="text-align: center; color: #28a745; font-weight: 700; font-size: 15px; background: #d4edda; padding: 8px; border-radius: 8px; border: 1px solid #c3e6cb;">
            <em>🎉 Professional Development Plans + Ready-to-Use AI Prompts</em>
        </p>
    </div>
    """)
    
    def show_download_info():
        return gr.update(
            value="""
            <div style="padding: 10px; background: #e8f5e8; border-radius: 8px; text-align: center; margin: 10px 0; color: #2d5a2d;" id="download_success_info">
                ✅ <strong style="color: #1a5a1a;">Artifact ready!</strong> Next steps:
                <br>• 📋 <span style="color: #2d5a2d;">Copy the Markdown plan or coding prompts</span>
                <br>• 📁 <span style="color: #2d5a2d;">Use the download control to persist the file</span>
                <br>• 🔄 <span style="color: #2d5a2d;">Tweak the idea and regenerate anytime</span>
            </div>
            """,
            visible=True,
        )

    optimize_btn.click(
        fn=optimize_user_idea,
        inputs=[idea_input],
        outputs=[idea_input, optimization_result]
    ).then(
        fn=lambda: gr.update(visible=True),
        outputs=[optimization_result]
    )
    
    reset_btn.click(
        fn=lambda: ("", gr.update(visible=False)),
        outputs=[idea_input, optimization_result]
    )
    
    show_explanation_btn.click(
        fn=show_explanation,
        outputs=[plan_output, process_explanation, hide_explanation_btn]
    )
    
    hide_explanation_btn.click(
        fn=hide_explanation,
        outputs=[plan_output, process_explanation, hide_explanation_btn]
    )
    
    generate_btn.click(
        fn=generate_development_plan,
        inputs=[idea_input, reference_url_input],
        outputs=[plan_output, prompts_for_copy, download_file],
        api_name="generate_plan"
    ).then(
        fn=lambda: gr.update(visible=True),
        outputs=[download_file]
    ).then(
        fn=lambda: gr.update(visible=True),
        outputs=[show_explanation_btn]
    ).then(
        fn=show_download_info,
        outputs=[download_info]
    )
    
    copy_plan_btn.click(
        fn=None,
        inputs=[plan_output],
        outputs=[],
        js="""(plan_content) => {
            if (navigator.clipboard && window.isSecureContext) {
                navigator.clipboard.writeText(plan_content).then(() => {
                    alert('✅ Development plan copied!');
                }).catch(err => {
                    console.error('Copy failed:', err);
                    alert('❌ Copy failed — select and copy manually');
                });
            } else {
                const textArea = document.createElement('textarea');
                textArea.value = plan_content;
                document.body.appendChild(textArea);
                textArea.select();
                try {
                    document.execCommand('copy');
                    alert('✅ Development plan copied!');
                } catch (err) {
                    alert('❌ Copy failed — select and copy manually');
                }
                document.body.removeChild(textArea);
            }
        }"""
    )
    
    copy_prompts_btn.click(
        fn=None,
        inputs=[prompts_for_copy],
        outputs=[],
        js="""(prompts_content) => {
            if (navigator.clipboard && window.isSecureContext) {
                navigator.clipboard.writeText(prompts_content).then(() => {
                    alert('✅ Coding prompts copied!');
                }).catch(err => {
                    console.error('Copy failed:', err);
                    alert('❌ Copy failed — select and copy manually');
                });
            } else {
                const textArea = document.createElement('textarea');
                textArea.value = prompts_content;
                document.body.appendChild(textArea);
                textArea.select();
                try {
                    document.execCommand('copy');
                    alert('✅ Coding prompts copied!');
                } catch (err) {
                    alert('❌ Copy failed — select and copy manually');
                }
                document.body.removeChild(textArea);
            }
        }"""
    )

if __name__ == "__main__":
    logger.info("🚀 Starting VibeDoc PM Agent 2.0")
    logger.info(f"🌍 Environment: {config.environment}")
    logger.info("📦 Version: 2.0.0 — open source edition")
    logger.info(
        "🛠️ MCP services enabled: %s",
        ", ".join(s.name for s in config.get_enabled_mcp_services()) or "(none)",
    )

    ports_to_try = [7860, 7861, 7862, 7863, 7864]
    launched = False
    
    for port in ports_to_try:
        try:
            logger.info(f"🌐 Attempting to launch on port: {port}")
            demo.launch(
                server_name="0.0.0.0",
                server_port=port,
                share=False,
                show_error=config.debug,
                prevent_thread_lock=False
            )
            launched = True
            logger.info(f"✅ Application successfully launched on port {port}")
            logger.info(f"🔗 Local URL: http://localhost:{port}")
            logger.info(f"🔗 Network URL: http://0.0.0.0:{port}")
            break
        except Exception as e:
            logger.warning(f"⚠️ Port {port} failed: {str(e)}")
            continue
    
    if not launched:
        logger.error("❌ Failed to launch on all ports. Please check network configuration.")
    