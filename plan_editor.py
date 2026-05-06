"""
Segmented plan editor: split AI-generated Markdown into editable sections.
"""

import re
import logging
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class EditableSection:
    """One editable slice of the plan."""
    section_id: str
    title: str
    content: str
    section_type: str  # 'heading', 'paragraph', 'list', 'code', 'table'
    level: int  # 1–6 for headings, 0 otherwise
    start_line: int
    end_line: int
    is_editable: bool = True


class PlanEditor:
    """Parse and update structured plan Markdown."""

    def __init__(self):
        self.sections: List[EditableSection] = []
        self.original_content = ""
        self.modified_content = ""
        self.edit_history: List[Dict] = []

    def parse_plan_content(self, content: str) -> List[EditableSection]:
        """Split plan text into addressable sections."""
        self.original_content = content
        self.sections = []

        lines = content.split("\n")
        current_section = None
        section_counter = 0

        i = 0
        while i < len(lines):
            line = lines[i].strip()

            # Markdown headings
            if line.startswith("#") and not line.startswith("```"):
                level = len(line) - len(line.lstrip("#"))
                if level <= 6:
                    title = line.lstrip("#").strip()

                    if current_section and current_section.content.strip():
                        self.sections.append(current_section)

                    section_counter += 1
                    current_section = EditableSection(
                        section_id=f"section_{section_counter}",
                        title=title,
                        content=line,
                        section_type="heading",
                        level=level,
                        start_line=i,
                        end_line=i,
                        is_editable=self._is_section_editable(title),
                    )
                    i += 1
                    continue

            # Fenced code blocks
            if line.startswith("```"):
                if current_section and current_section.content.strip():
                    self.sections.append(current_section)

                code_content = [line]
                i += 1
                start_line = i - 1

                while i < len(lines) and not lines[i].strip().startswith("```"):
                    code_content.append(lines[i])
                    i += 1

                if i < len(lines):
                    code_content.append(lines[i])
                    i += 1

                section_counter += 1
                code_section = EditableSection(
                    section_id=f"code_{section_counter}",
                    title="Code block",
                    content="\n".join(code_content),
                    section_type="code",
                    level=0,
                    start_line=start_line,
                    end_line=i - 1,
                    is_editable=True,
                )
                self.sections.append(code_section)
                current_section = None
                continue

            # Tables (pipe rows)
            if "|" in line and line.count("|") >= 2:
                if current_section and current_section.content.strip():
                    self.sections.append(current_section)

                table_content = [line]
                start_line = i
                i += 1

                while i < len(lines) and "|" in lines[i] and lines[i].count("|") >= 2:
                    table_content.append(lines[i])
                    i += 1

                section_counter += 1
                table_section = EditableSection(
                    section_id=f"table_{section_counter}",
                    title="Table",
                    content="\n".join(table_content),
                    section_type="table",
                    level=0,
                    start_line=start_line,
                    end_line=i - 1,
                    is_editable=True,
                )
                self.sections.append(table_section)
                current_section = None
                continue

            # Lists
            if line.startswith(("-", "*", "+")) or re.match(r"^\d+\.", line):
                if current_section and current_section.section_type != "list":
                    if current_section.content.strip():
                        self.sections.append(current_section)

                    section_counter += 1
                    current_section = EditableSection(
                        section_id=f"list_{section_counter}",
                        title="List",
                        content=line,
                        section_type="list",
                        level=0,
                        start_line=i,
                        end_line=i,
                        is_editable=True,
                    )
                elif current_section and current_section.section_type == "list":
                    current_section.content += "\n" + line
                    current_section.end_line = i
                else:
                    section_counter += 1
                    current_section = EditableSection(
                        section_id=f"list_{section_counter}",
                        title="List",
                        content=line,
                        section_type="list",
                        level=0,
                        start_line=i,
                        end_line=i,
                        is_editable=True,
                    )
                i += 1
                continue

            # Paragraphs / body text
            if line:
                if current_section and current_section.section_type == "paragraph":
                    current_section.content += "\n" + line
                    current_section.end_line = i
                elif current_section and current_section.section_type == "heading":
                    section_counter += 1
                    new_section = EditableSection(
                        section_id=f"paragraph_{section_counter}",
                        title="Paragraph",
                        content=line,
                        section_type="paragraph",
                        level=0,
                        start_line=i,
                        end_line=i,
                        is_editable=True,
                    )
                    self.sections.append(current_section)
                    current_section = new_section
                else:
                    if current_section and current_section.content.strip():
                        self.sections.append(current_section)

                    section_counter += 1
                    current_section = EditableSection(
                        section_id=f"paragraph_{section_counter}",
                        title="Paragraph",
                        content=line,
                        section_type="paragraph",
                        level=0,
                        start_line=i,
                        end_line=i,
                        is_editable=True,
                    )

            i += 1

        if current_section and current_section.content.strip():
            self.sections.append(current_section)

        logger.info(f"Parsed {len(self.sections)} editable sections")
        return self.sections

    def _is_section_editable(self, title: str) -> bool:
        """Lock boilerplate headings (ZH + EN variants)."""
        non_editable_patterns = [
            r"generated\s*at",
            r"generation\s*time",
            r"ai\s*model",
            r"based\s*on",
            r"agent",
            r"mcp",
            r"meta-info",
        ]

        title_lower = title.lower()
        return not any(re.search(pattern, title_lower) for pattern in non_editable_patterns)

    def get_editable_sections(self) -> List[Dict]:
        """Sections suitable for the Gradio/HTML editor."""
        editable_sections = []

        for section in self.sections:
            if section.is_editable:
                editable_sections.append(
                    {
                        "id": section.section_id,
                        "title": section.title,
                        "content": section.content,
                        "type": section.section_type,
                        "level": section.level,
                        "preview": self._get_section_preview(section.content),
                    }
                )

        return editable_sections

    def _get_section_preview(self, content: str, max_length: int = 100) -> str:
        preview = re.sub(r"[#*`|]", "", content)
        preview = re.sub(r"\n+", " ", preview).strip()

        if len(preview) > max_length:
            preview = preview[:max_length] + "..."

        return preview

    def update_section(self, section_id: str, new_content: str, user_comment: str = "") -> bool:
        try:
            target_section = None
            for section in self.sections:
                if section.section_id == section_id:
                    target_section = section
                    break

            if not target_section:
                logger.error(f"Section not found: {section_id}")
                return False

            if not target_section.is_editable:
                logger.error(f"Section is read-only: {section_id}")
                return False

            self.edit_history.append(
                {
                    "timestamp": datetime.now().isoformat(),
                    "section_id": section_id,
                    "old_content": target_section.content,
                    "new_content": new_content,
                    "user_comment": user_comment,
                }
            )

            target_section.content = new_content
            self._rebuild_content()

            logger.info(f"Updated section {section_id}")
            return True

        except Exception as e:
            logger.error(f"Section update failed: {str(e)}")
            return False

    def _rebuild_content(self):
        try:
            lines = self.original_content.split("\n")

            sorted_sections = sorted(self.sections, key=lambda x: x.start_line)

            new_lines = []
            current_line = 0

            for section in sorted_sections:
                while current_line < section.start_line:
                    new_lines.append(lines[current_line])
                    current_line += 1

                new_lines.extend(section.content.split("\n"))
                current_line = section.end_line + 1

            while current_line < len(lines):
                new_lines.append(lines[current_line])
                current_line += 1

            self.modified_content = "\n".join(new_lines)

        except Exception as e:
            logger.error(f"Rebuild failed: {str(e)}")
            self.modified_content = self.original_content

    def get_modified_content(self) -> str:
        return self.modified_content if self.modified_content else self.original_content

    def get_edit_history(self) -> List[Dict]:
        return self.edit_history

    def get_edit_summary(self) -> Dict:
        return {
            "total_sections": len(self.sections),
            "editable_sections": len([s for s in self.sections if s.is_editable]),
            "edited_sections": len(self.edit_history),
            "last_edit_time": self.edit_history[-1]["timestamp"] if self.edit_history else None,
        }

    def reset_to_original(self):
        self.modified_content = self.original_content
        self.edit_history = []
        self.parse_plan_content(self.original_content)
        logger.info("Reverted to original plan text")

    def export_edited_content(self, format_type: str = "markdown") -> str:
        content = self.get_modified_content()

        if format_type == "markdown":
            return content
        if format_type == "html":
            import markdown

            return markdown.markdown(content)
        return content


plan_editor = PlanEditor()
