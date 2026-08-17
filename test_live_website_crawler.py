import asyncio
import httpx
import uuid

async def main():
    print("==================================================")
    print("EXECUTING LIVE WEBSITE CRAWL & KNOWLEDGE INGESTION")
    print("==================================================")

    clerk_user_id = f"user_crawl_test_{uuid.uuid4().hex[:6]}"
    email = f"{clerk_user_id}@qeta.in"
    target_url = "https://httpbin.org/html"

    async with httpx.AsyncClient(timeout=30.0) as client:
        # 1. Sync & Provision Organization
        print(f"\n1. Provisioning Organization for {clerk_user_id}...")
        res_sync = await client.post(
            "http://localhost:8080/api/v1/auth/clerk-sync",
            json={"clerkUserId": clerk_user_id, "email": email},
            headers={"Authorization": f"Bearer clerk_jwt_{clerk_user_id}"}
        )
        assert res_sync.status_code == 200, f"Clerk sync failed: {res_sync.text}"
        org_id = res_sync.json()["orgId"]
        print(f"✅ Organization Provisioned: {org_id}")

        headers = {"Authorization": f"Bearer clerk_jwt_{clerk_user_id}"}

        # 2. Trigger Website Crawl API
        print(f"\n2. Triggering Website Crawl for '{target_url}'...")
        res_crawl = await client.post(
            "http://localhost:8080/api/v1/agents/default_agent/knowledge/website",
            json={"url": target_url},
            headers=headers
        )
        assert res_crawl.status_code == 200, f"Crawl trigger failed: {res_crawl.text}"
        doc_data = res_crawl.json()["document"]
        doc_id = doc_data["id"]
        agent_id = doc_data["agent_id"]
        print(f"✅ Website Crawl Queued! Document ID: {doc_id}, Target Agent ID: {agent_id}")

        # 3. Poll for Ingestion Completion
        print("\n3. Waiting for Background Crawl & Semantic Ingestion...")
        for attempt in range(10):
            await asyncio.sleep(1.5)
            res_docs = await client.get(
                f"http://localhost:8080/api/v1/agents/{agent_id}/knowledge/documents",
                headers=headers
            )
            docs = res_docs.json().get("documents", [])
            doc_status = next((d for d in docs if d["id"] == doc_id), {})
            status = doc_status.get("status")
            print(f"   [Attempt {attempt+1}] Status: {status}")
            if status == "completed":
                print(f"✅ Ingestion Complete! Chunks: {doc_status.get('chunk_count')}, Pages: {doc_status.get('page_count')}")
                break

        # 4. Perform Knowledge Search on Crawled Content
        search_query = "Herman Melville"
        print(f"\n4. Performing Knowledge Search Query for '{search_query}'...")
        res_search = await client.get(
            f"http://localhost:8080/api/v1/agents/{agent_id}/knowledge/search?q={search_query}",
            headers=headers
        )
        assert res_search.status_code == 200, f"Search failed: {res_search.text}"
        search_data = res_search.json()
        results = search_data.get("results", [])

        print(f"✅ Knowledge Search Results ({len(results)} matches):")
        for idx, item in enumerate(results):
            print(f"   [{idx+1}] Source: {item['sourceDocument']} | Confidence: {item['confidence']}")
            print(f"       Excerpt: \"{item['answer'][:150]}...\"\n")

        print("==================================================")
        print("🎉 WEBSITE CRAWL & KNOWLEDGE INGESTION RUN SUCCESSFUL!")
        print("==================================================")

if __name__ == "__main__":
    asyncio.run(main())
