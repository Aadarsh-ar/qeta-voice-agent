import asyncio
import httpx
import uuid

async def main():
    print("==================================================")
    print("TESTING PHASE 7 — REAL-TIME TELEMETRY & ANALYTICS ENGINE")
    print("==================================================")

    user_a = f"user_tel_a_{uuid.uuid4().hex[:6]}"
    user_b = f"user_tel_b_{uuid.uuid4().hex[:6]}"

    async with httpx.AsyncClient(timeout=30.0) as client:
        # 1. Provision Org A and Org B
        print("\n1. Provisioning Tenant Organizations...")
        res_a = await client.post("http://localhost:8080/api/v1/auth/clerk-sync",
            json={"clerkUserId": user_a, "email": f"{user_a}@qeta.in"},
            headers={"Authorization": f"Bearer clerk_jwt_{user_a}"}
        )
        assert res_a.status_code == 200, f"Sync A failed: {res_a.text}"
        org_a = res_a.json()["orgId"]
        headers_a = {"Authorization": f"Bearer clerk_jwt_{user_a}"}

        res_b = await client.post("http://localhost:8080/api/v1/auth/clerk-sync",
            json={"clerkUserId": user_b, "email": f"{user_b}@qeta.in"},
            headers={"Authorization": f"Bearer clerk_jwt_{user_b}"}
        )
        assert res_b.status_code == 200, f"Sync B failed: {res_b.text}"
        org_b = res_b.json()["orgId"]
        headers_b = {"Authorization": f"Bearer clerk_jwt_{user_b}"}

        print(f"✅ Org A Provisioned: {org_a}")
        print(f"✅ Org B Provisioned: {org_b}")

        # 2. Ingest Turn Latency Telemetry for Org A
        print("\n2. Ingesting Turn Latency Telemetry for Org A...")
        res_ingest = await client.post("http://localhost:8080/api/v1/analytics/telemetry/turns",
            json={
                "roomName": "room_benchmark_1",
                "sttMs": 145.0,
                "llmMs": 180.0,
                "ttsSynthesisMs": 95.0,
                "ttftMs": 420.0,
                "interrupted": 0,
                "errorOccurred": 0
            },
            headers=headers_a
        )
        assert res_ingest.status_code == 200, f"Ingest failed: {res_ingest.text}"
        print(f"✅ Telemetry turn ingested for Org A")

        # 3. Retrieve Telemetry Summary SLA Metrics
        print("\n3. Fetching Telemetry Summary SLA Metrics...")
        res_sum = await client.get("http://localhost:8080/api/v1/analytics/telemetry/summary", headers=headers_a)
        assert res_sum.status_code == 200, f"Summary failed: {res_sum.text}"
        summary = res_sum.json()["summary"]
        print(f"✅ Summary SLA: Avg TTFT={summary['avgTTFTMs']}ms, SLA Met={summary['slaMet']}")

        # 4. Trigger Agent Health Audit Diagnostic Scorecard
        print("\n4. Running Agent Health Audit for default_agent...")
        res_audit = await client.post("http://localhost:8080/api/v1/analytics/agents/default_agent/audit", headers=headers_a)
        assert res_audit.status_code == 200, f"Audit failed: {res_audit.text}"
        audit = res_audit.json()["audit"]
        print(f"✅ Agent Health Audit Score: Overall={audit['overall_score']}/100, Knowledge={audit['knowledge_score']}%, Latency={audit['latency_score']}%")

        # 5. Verify Cross-Tenant Security Attacks
        print("\n5. Verifying Cross-Tenant Security Isolation Attacks...")
        res_attack_sum = await client.get("http://localhost:8080/api/v1/analytics/telemetry/summary", headers=headers_b)
        assert res_attack_sum.status_code == 200
        summary_b = res_attack_sum.json()["summary"]
        assert summary_b["totalTurns"] == 0, f"Security Breach! Org B can see Org A turns: {summary_b}"
        print("✅ Security Attack Blocked: Org B telemetry summary -> 0 turns returned.")

        print("\n==================================================")
        print("🎉 ALL PHASE 7 TELEMETRY & ANALYTICS TESTS PASSED!")
        print("==================================================")

if __name__ == "__main__":
    asyncio.run(main())
