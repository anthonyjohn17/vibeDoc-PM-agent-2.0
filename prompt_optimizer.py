"""
Expand and polish user product ideas via the configured chat model before plan generation.
"""

import requests
import json
import logging
from typing import Tuple, Dict, Any

from config import config

logger = logging.getLogger(__name__)


class PromptOptimizer:
    """Thin wrapper around SiliconFlow-compatible chat completions."""

    def __init__(self):
        self.api_key = config.ai_model.api_key
        self.api_url = config.ai_model.api_url
        self.model_name = config.ai_model.model_name

    def optimize_user_input(self, user_idea: str) -> Tuple[bool, str, str]:
        """
        Return (ok, rewritten_idea, human_readable_notes).

        If the API key is missing or input is trivial, callers keep the raw text.
        """
        if not self.api_key:
            return False, user_idea, "API key is not configured; optimization is disabled."

        if not user_idea or len(user_idea.strip()) < 5:
            return False, user_idea, "Input is too short to optimize."

        try:
            optimization_prompt = self._build_optimization_prompt(user_idea)
            response = self._call_ai_service(optimization_prompt)

            if response["success"]:
                result = self._parse_optimization_result(response["data"])
                return True, result["optimized_idea"], result["suggestions"]

            logger.error(f"Optimization failed: {response['error']}")
            return False, user_idea, f"Optimization failed: {response['error']}"

        except Exception as e:
            logger.error(f"Prompt optimizer error: {e}")
            return False, user_idea, f"Optimizer error: {str(e)}"

    def _build_optimization_prompt(self, user_idea: str) -> str:
        return f"""You are a senior PM and tech lead. Rewrite the user's rough idea into a crisp product brief.

Original input:
{user_idea}

Return JSON only with this schema:
{{
    "optimized_idea": "<expanded brief in English, 200–400 words>",
    "key_improvements": ["<bullet>", "<bullet>", "<bullet>"],
    "suggestions": "<one short paragraph with next-step questions>"
}}

The brief must explicitly cover:
1) Core capabilities and user value
2) Target users / personas
3) Primary usage scenarios
4) Notable technical constraints or differentiators
5) Business angle (why it matters / moat)

Rules:
- Preserve the core intent of the original idea.
- Professional but readable English.
- No markdown fences around the JSON."""

    def _call_ai_service(self, prompt: str) -> Dict[str, Any]:
        try:
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            }

            payload = {
                "model": self.model_name,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 1000,
                "temperature": 0.7,
            }

            response = requests.post(
                self.api_url,
                headers=headers,
                json=payload,
                timeout=300,
            )

            if response.status_code == 200:
                data = response.json()
                content = (
                    data.get("choices", [{}])[0]
                    .get("message", {})
                    .get("content", "")
                )
                return {"success": True, "data": content}

            return {
                "success": False,
                "error": f"HTTP {response.status_code}",
            }

        except Exception as e:
            return {"success": False, "error": str(e)}

    def _parse_optimization_result(self, ai_response: str) -> Dict[str, Any]:
        try:
            start_idx = ai_response.find("{")
            end_idx = ai_response.rfind("}") + 1

            if start_idx != -1 and end_idx != -1:
                json_str = ai_response[start_idx:end_idx]
                result = json.loads(json_str)

                return {
                    "optimized_idea": result.get("optimized_idea", ""),
                    "suggestions": result.get("suggestions", ""),
                    "key_improvements": result.get("key_improvements", []),
                }

            return {
                "optimized_idea": ai_response,
                "suggestions": "Model returned text that is not strict JSON.",
                "key_improvements": [],
            }

        except json.JSONDecodeError:
            return {
                "optimized_idea": ai_response,
                "suggestions": "Model returned invalid JSON.",
                "key_improvements": [],
            }

    def get_optimization_examples(self) -> list:
        return [
            {
                "original": "I want to build a shopping site",
                "optimized": (
                    "A storefront for Gen-Z shoppers pairing AI-guided discovery with social proof. "
                    "Multi-category catalogs, federated search, reviews, wallets, and shareable carts "
                    "keep conversion high while personalization stays transparent."
                ),
                "improvements": [
                    "Audience pinned",
                    "Feature stack enumerated",
                    "Differentiators called out",
                ],
            },
            {
                "original": "Learning system idea",
                "optimized": (
                    "An LMS blending structured courses with adaptive practice: multimedia lessons, "
                    "progress dashboards, authoring for instructors, and analytics for outcomes."
                ),
                "improvements": [
                    "Roles clarified",
                    "Workflow expanded",
                    "Ops hooks surfaced",
                ],
            },
        ]


prompt_optimizer = PromptOptimizer()
