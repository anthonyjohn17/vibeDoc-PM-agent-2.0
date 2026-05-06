"""
Transparency / trace narrative for the planning pipeline (SOP-style checklist).
"""

import logging
from typing import Dict, List, Any, Optional
from datetime import datetime
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class ProcessingStage(Enum):
    """Upstream pipeline stages."""
    INPUT_VALIDATION = "input_validation"
    PROMPT_OPTIMIZATION = "prompt_optimization"
    KNOWLEDGE_RETRIEVAL = "knowledge_retrieval"
    AI_GENERATION = "ai_generation"
    QUALITY_ASSESSMENT = "quality_assessment"
    CONTENT_FORMATTING = "content_formatting"
    RESULT_VALIDATION = "result_validation"


@dataclass
class ProcessingStep:
    """One recorded pipeline step."""
    stage: ProcessingStage
    title: str
    description: str
    timestamp: str
    duration: float
    success: bool
    details: Dict[str, Any]
    quality_score: Optional[float] = None
    evidence: Optional[str] = None


class ExplanationManager:
    """Formats an audit-style explanation from recorded steps."""

    def __init__(self):
        self.processing_steps: List[ProcessingStep] = []
        self.sop_guidelines = self._load_sop_guidelines()
        self.quality_metrics = {}

    def start_processing(self):
        """Clear state for a new generation run."""
        self.processing_steps.clear()
        self.quality_metrics.clear()
        logger.info("🔄 Starting pipeline trace")

    def add_processing_step(
        self,
        stage: ProcessingStage,
        title: str,
        description: str,
        success: bool,
        details: Dict[str, Any],
        duration: float = 0.0,
        quality_score: Optional[float] = None,
        evidence: Optional[str] = None,
    ):
        """Append one step."""
        step = ProcessingStep(
            stage=stage,
            title=title,
            description=description,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            duration=duration,
            success=success,
            details=details,
            quality_score=quality_score,
            evidence=evidence,
        )

        self.processing_steps.append(step)
        logger.info(f"📝 Trace step: {title} — {'PASS' if success else 'FAIL'}")

    def get_processing_explanation(self) -> str:
        """Markdown narrative for the UI."""
        if not self.processing_steps:
            return "No processing trace recorded yet."

        explanation = self._generate_explanation_header()
        explanation += self._generate_sop_compliance_report()
        explanation += self._generate_processing_steps_report()
        explanation += self._generate_quality_metrics_report()
        explanation += self._generate_evidence_summary()

        return explanation

    def _generate_explanation_header(self) -> str:
        total_steps = len(self.processing_steps)
        successful_steps = sum(1 for step in self.processing_steps if step.success)
        success_rate = (successful_steps / total_steps * 100) if total_steps > 0 else 0

        return f"""
# 🔍 Generation trace

## 📊 Overview
- **Total steps**: {total_steps}
- **Successful steps**: {successful_steps}
- **Success rate**: {success_rate:.1f}%
- **Report time**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

---

"""

    def _generate_sop_compliance_report(self) -> str:
        return f"""
## 📋 SOP-style checklist

### 🎯 Quality bar
{self._format_sop_guidelines()}

### ✅ Gate status
- **Input validation**: {'✅ PASS' if self._check_sop_compliance('input_validation') else '❌ FAIL'}
- **Knowledge retrieval**: {'✅ PASS' if self._check_sop_compliance('knowledge_retrieval') else '❌ FAIL'}
- **AI generation**: {'✅ PASS' if self._check_sop_compliance('ai_generation') else '❌ FAIL'}
- **Quality assessment**: {'✅ PASS' if self._check_sop_compliance('quality_assessment') else '❌ FAIL'}
- **Content formatting**: {'✅ PASS' if self._check_sop_compliance('content_formatting') else '❌ FAIL'}

---

"""

    def _generate_processing_steps_report(self) -> str:
        report = "## 🔄 Detailed steps\n\n"

        for i, step in enumerate(self.processing_steps, 1):
            status_icon = "✅" if step.success else "❌"
            quality_info = (
                f" (quality: {step.quality_score:.1f})" if step.quality_score else ""
            )

            report += f"""
### Step {i}: {step.title} {status_icon}

- **Stage**: {self._get_stage_name(step.stage)}
- **Time**: {step.timestamp}
- **Duration**: {step.duration:.2f}s{quality_info}
- **Summary**: {step.description}

**Details**:
{self._format_step_details(step.details)}

"""

            if step.evidence:
                report += f"**Evidence**: {step.evidence}\n\n"

        return report + "---\n\n"

    def _generate_quality_metrics_report(self) -> str:
        if not self.quality_metrics:
            return ""

        report = "## 📈 Quality metrics\n\n"

        for metric_name, metric_value in self.quality_metrics.items():
            report += f"- **{metric_name}**: {metric_value}\n"

        return report + "\n---\n\n"

    def _generate_evidence_summary(self) -> str:
        evidence_steps = [step for step in self.processing_steps if step.evidence]

        if not evidence_steps:
            return ""

        report = "## 🧾 Evidence index\n\n"

        for i, step in enumerate(evidence_steps, 1):
            report += f"**{i}. {step.title}**\n{step.evidence}\n\n"

        return report

    def _load_sop_guidelines(self) -> Dict[str, Any]:
        """Reference checklist (display only)."""
        return {
            "input_validation": {
                "title": "Input validation",
                "requirements": [
                    "User text length ≥ 10 characters",
                    "Input describes a product / problem",
                    "No obvious malicious or sensitive payload",
                ],
            },
            "knowledge_retrieval": {
                "title": "External knowledge",
                "requirements": [
                    "MCP endpoints probed when URLs are present",
                    "Reference URL reachability checked where possible",
                    "Retrieved text reviewed for obvious error strings",
                ],
            },
            "ai_generation": {
                "title": "AI generation",
                "requirements": [
                    "Structured system + user prompts applied",
                    "Output includes plan + coding prompt section",
                    "Technical depth appropriate to the idea",
                ],
            },
            "quality_assessment": {
                "title": "Quality assessment",
                "requirements": [
                    "Basic completeness heuristics",
                    "Mermaid blocks sanity-checked",
                    "Link hygiene passes",
                    "Schedule years look current",
                ],
            },
            "content_formatting": {
                "title": "Formatting",
                "requirements": [
                    "Markdown structure preserved",
                    "Metadata header when applicable",
                    "Prompt blocks easy to copy",
                ],
            },
        }

    def _format_sop_guidelines(self) -> str:
        formatted = ""
        for _key, guideline in self.sop_guidelines.items():
            formatted += f"**{guideline['title']}**:\n"
            for requirement in guideline["requirements"]:
                formatted += f"- {requirement}\n"
            formatted += "\n"
        return formatted

    def _check_sop_compliance(self, stage_name: str) -> bool:
        relevant_steps = [
            step for step in self.processing_steps if step.stage.value == stage_name
        ]
        return len(relevant_steps) > 0 and all(step.success for step in relevant_steps)

    def _get_stage_name(self, stage: ProcessingStage) -> str:
        stage_names = {
            ProcessingStage.INPUT_VALIDATION: "Input validation",
            ProcessingStage.PROMPT_OPTIMIZATION: "Prompt optimization",
            ProcessingStage.KNOWLEDGE_RETRIEVAL: "Knowledge retrieval",
            ProcessingStage.AI_GENERATION: "AI generation",
            ProcessingStage.QUALITY_ASSESSMENT: "Quality assessment",
            ProcessingStage.CONTENT_FORMATTING: "Content formatting",
            ProcessingStage.RESULT_VALIDATION: "Result validation",
        }
        return stage_names.get(stage, stage.value)

    def _format_step_details(self, details: Dict[str, Any]) -> str:
        formatted = ""
        for key, value in details.items():
            if isinstance(value, dict):
                formatted += f"  - **{key}**: {self._format_nested_dict(value)}\n"
            elif isinstance(value, list):
                formatted += f"  - **{key}**: {', '.join(str(item) for item in value)}\n"
            else:
                formatted += f"  - **{key}**: {value}\n"
        return formatted

    def _format_nested_dict(self, nested_dict: Dict[str, Any]) -> str:
        items = []
        for key, value in nested_dict.items():
            items.append(f"{key}={value}")
        return f"{{{', '.join(items)}}}"

    def update_quality_metrics(self, metrics: Dict[str, Any]):
        """Merge extra metrics into the report."""
        self.quality_metrics.update(metrics)

    def get_trust_score(self) -> float:
        """Rough 0–100 trust score from step pass rate + quality scores."""
        if not self.processing_steps:
            return 0.0

        success_rate = sum(1 for step in self.processing_steps if step.success) / len(
            self.processing_steps
        )

        quality_scores = [
            step.quality_score for step in self.processing_steps if step.quality_score
        ]
        avg_quality = (
            sum(quality_scores) / len(quality_scores) if quality_scores else 0.5
        )

        trust_score = success_rate * 0.6 + (avg_quality / 100) * 0.4

        return round(trust_score * 100, 1)


explanation_manager = ExplanationManager()
