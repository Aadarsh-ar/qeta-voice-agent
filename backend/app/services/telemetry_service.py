import logging
from typing import Dict, Any, Optional
from backend.app.db.database import (
    get_knowledge_health_stats,
    get_telemetry_summary_for_tenant,
    record_agent_health_audit,
    get_latest_agent_health_audit
)

logger = logging.getLogger("telemetry_service")

class TelemetryService:
    async def run_agent_health_audit(self, tenant_id: str, agent_id: str) -> Dict[str, Any]:
        """Compute comprehensive Agent Health Audit Diagnostic Scorecard."""
        # 1. Knowledge Score
        k_stats = await get_knowledge_health_stats(tenant_id, agent_id)
        knowledge_score = k_stats.get("knowledgeScore", 100)

        # 2. Latency Score
        t_summary = await get_telemetry_summary_for_tenant(tenant_id)
        ttft = t_summary.get("avgTTFTMs", 400.0)
        if ttft <= 500:
            latency_score = 100
        elif ttft <= 800:
            latency_score = 85
        elif ttft <= 1200:
            latency_score = 65
        else:
            latency_score = 40

        # 3. Accuracy Score
        error_pct = t_summary.get("errorRatePct", 0.0)
        accuracy_score = max(0, int(100 - (error_pct * 10)))

        overall = int((knowledge_score * 0.4) + (latency_score * 0.4) + (accuracy_score * 0.2))

        report = {
            "status": "HEALTHY" if overall >= 80 else ("NEEDS_ATTENTION" if overall >= 60 else "DEGRADED"),
            "knowledgeStats": k_stats,
            "latencySummary": t_summary,
            "recommendations": []
        }

        if knowledge_score < 80:
            report["recommendations"].append("Upload more training documents or fix failed Knowledge Base indexes.")
        if latency_score < 80:
            report["recommendations"].append("Switch LLM provider model to turbo/flash mode for faster TTFT response (<800ms).")

        result = await record_agent_health_audit(
            tenant_id=tenant_id,
            agent_id=agent_id,
            overall_score=overall,
            knowledge_score=knowledge_score,
            latency_score=latency_score,
            accuracy_score=accuracy_score,
            audit_report=report
        )
        return result

telemetry_service = TelemetryService()
