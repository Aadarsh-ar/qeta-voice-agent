import asyncio
import httpx
import uuid

async def main():
    print("==================================================")
    print("TESTING ENTERPRISE KNOWLEDGE ENGINE & MULTI-TENANT ISOLATION")
    print("==================================================")

    clerk_id_a = f"user_org_a_{uuid.uuid4().hex[:6]}"
    email_a = f"{clerk_id_a}@qeta.in"

    clerk_id_b = f"user_org_b_{uuid.uuid4().hex[:6]}"
    email_b = f"{clerk_id_b}@qeta.in"

    async with httpx.AsyncClient(timeout=30.0) as client:
        # 1. Sync & Provision Organization A & B
        res_a = await client.post("http://localhost:8080/api/v1/auth/clerk-sync", 
            json={"clerkUserId": clerk_id_a, "email": email_a},
            headers={"Authorization": f"Bearer clerk_jwt_{clerk_id_a}"}
        )
        assert res_a.status_code == 200
        org_a_id = res_a.json()["orgId"]

        res_b = await client.post("http://localhost:8080/api/v1/auth/clerk-sync", 
            json={"clerkUserId": clerk_id_b, "email": email_b},
            headers={"Authorization": f"Bearer clerk_jwt_{clerk_id_b}"}
        )
        assert res_b.status_code == 200
        org_b_id = res_b.json()["orgId"]

        headers_a = {"Authorization": f"Bearer clerk_jwt_{clerk_id_a}"}
        headers_b = {"Authorization": f"Bearer clerk_jwt_{clerk_id_b}"}

        # 2. Create Agents for Org A and Org B
        res_agent_a = await client.post("http://localhost:8080/api/v1/agents",
            json={"name": "Knowledge Agent A", "purpose": "Customer Support"},
            headers=headers_a
        )
        agent_a_id = res_agent_a.json()["agent"]["id"]

        res_agent_b = await client.post("http://localhost:8080/api/v1/agents",
            json={"name": "Knowledge Agent B", "purpose": "Customer Support"},
            headers=headers_b
        )
        agent_b_id = res_agent_b.json()["agent"]["id"]

        print(f"✅ Provisioned Org A ({org_a_id}) -> Agent A ({agent_a_id})")
        print(f"✅ Provisioned Org B ({org_b_id}) -> Agent B ({agent_b_id})")

        # 3. Test TXT/Markdown Document Upload for Agent A
        file_content_a = b"Question: What is Organization A refund policy?\nAnswer: Organization A offers full refunds within 30 days of purchase.\n\nOur headquarters address is 100 Innovation Way."
        files_a = {'file': ('org_a_policy.txt', file_content_a, 'text/plain')}
        res_upload_a = await client.post(f"http://localhost:8080/api/v1/agents/{agent_a_id}/knowledge/upload", files=files_a, headers=headers_a)
        assert res_upload_a.status_code == 200
        doc_a_id = res_upload_a.json()["document"]["id"]
        print(f"✅ Uploaded Document to Agent A: {doc_a_id}")

        # 4. Test Manual Notes Addition for Agent B
        res_note_b = await client.post(f"http://localhost:8080/api/v1/agents/{agent_b_id}/knowledge/notes",
            json={"title": "Working Hours", "content": "Organization B office is open Monday to Saturday 9am to 6pm."},
            headers=headers_b
        )
        assert res_note_b.status_code == 200
        doc_b_id = res_note_b.json()["document"]["id"]
        print(f"✅ Added Manual Note to Agent B: {doc_b_id}")

        # Wait 1.5s for background ingestion task
        await asyncio.sleep(1.5)

        # 5. Verify Document Lists for Agent A and Agent B
        docs_a = (await client.get(f"http://localhost:8080/api/v1/agents/{agent_a_id}/knowledge/documents", headers=headers_a)).json()["documents"]
        assert len(docs_a) == 1 and docs_a[0]["id"] == doc_a_id
        print("✅ Org A document list verified.")

        docs_b = (await client.get(f"http://localhost:8080/api/v1/agents/{agent_b_id}/knowledge/documents", headers=headers_b)).json()["documents"]
        assert len(docs_b) == 1 and docs_b[0]["id"] == doc_b_id
        print("✅ Org B document list verified.")

        # 6. Test Knowledge Search Debugger
        search_a = (await client.get(f"http://localhost:8080/api/v1/agents/{agent_a_id}/knowledge/search?q=refund", headers=headers_a)).json()
        assert len(search_a["results"]) > 0 and "30 days" in search_a["results"][0]["answer"]
        print(f"✅ Agent A Knowledge Search Verified: Found '{search_a['results'][0]['sourceDocument']}' with confidence {search_a['results'][0]['confidence']}")

        search_b = (await client.get(f"http://localhost:8080/api/v1/agents/{agent_b_id}/knowledge/search?q=working hours", headers=headers_b)).json()
        assert len(search_b["results"]) > 0 and "Monday to Saturday" in search_b["results"][0]["answer"]
        print(f"✅ Agent B Knowledge Search Verified: Found '{search_b['results'][0]['sourceDocument']}' with confidence {search_b['results'][0]['confidence']}")

        # 7. CROSS-TENANT & CROSS-AGENT KNOWLEDGE ISOLATION ATTACKS
        print("\n--- Verifying Cross-Tenant Knowledge Isolation Attacks ---")

        # Org A trying to search Org B's agent knowledge
        attack_search = await client.get(f"http://localhost:8080/api/v1/agents/{agent_b_id}/knowledge/search?q=refund", headers=headers_a)
        assert attack_search.status_code == 404
        print("✅ Cross-tenant knowledge search attack blocked (404 Not Found).")

        # Org A trying to list Org B's agent documents
        attack_list = await client.get(f"http://localhost:8080/api/v1/agents/{agent_b_id}/knowledge/documents", headers=headers_a)
        assert attack_list.status_code == 404
        print("✅ Cross-tenant document list attack blocked (404 Not Found).")

        # Org A trying to delete Org B's agent document
        attack_delete = await client.delete(f"http://localhost:8080/api/v1/agents/{agent_b_id}/knowledge/documents/{doc_b_id}", headers=headers_a)
        assert attack_delete.status_code == 404
        print("✅ Cross-tenant document delete attack blocked (404 Not Found).")

        # 8. KNOWLEDGE HEALTH STATS
        health_a = (await client.get(f"http://localhost:8080/api/v1/agents/{agent_a_id}/knowledge/health", headers=headers_a)).json()
        assert health_a["health"]["knowledgeScore"] == 100
        print(f"✅ Knowledge Health Score verified: {health_a['health']['knowledgeScore']}%")

        # 9. RE-INDEX & DELETE OPERATIONS
        reindex_res = await client.post(f"http://localhost:8080/api/v1/agents/{agent_a_id}/knowledge/documents/{doc_a_id}/reindex", headers=headers_a)
        assert reindex_res.status_code == 200
        print("✅ Document Re-indexed successfully.")

        delete_res = await client.delete(f"http://localhost:8080/api/v1/agents/{agent_a_id}/knowledge/documents/{doc_a_id}", headers=headers_a)
        assert delete_res.status_code == 200
        print("✅ Document Deleted and vector chunks purged successfully.")

        print("\n==================================================")
        print("🎉 ALL ENTERPRISE KNOWLEDGE ENGINE TESTS PASSED SUCCESSFULLY!")
        print("==================================================")

if __name__ == "__main__":
    asyncio.run(main())
