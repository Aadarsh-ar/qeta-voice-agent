import asyncio
import httpx

async def main():
    print("Testing Phone Number Inventory & Campaign Analytics APIs...")
    async with httpx.AsyncClient(timeout=10.0) as client:
        # 1. Rent a phone number
        rent_url = "http://localhost:8080/api/v1/numbers/rent"
        payload = {"phoneNumber": "+1234567890"}
        res_rent = await client.post(rent_url, json=payload, headers={"X-Tenant-Id": "d3b07384-d113-4ec8-a5f1-841804180418"})
        print(f"Rent Number Response: {res_rent.status_code} - {res_rent.json()}")
        assert res_rent.status_code == 200 or res_rent.status_code == 201, "Failed to rent number"
        
        # 2. Get rented numbers
        get_url = "http://localhost:8080/api/v1/numbers"
        res_get = await client.get(get_url, headers={"X-Tenant-Id": "d3b07384-d113-4ec8-a5f1-841804180418"})
        print(f"Get Numbers Response: {res_get.status_code} - {res_get.json()}")
        assert res_get.status_code == 200, "Failed to fetch rented numbers"
        
        # 3. Assign phone number to agent
        assign_url = "http://localhost:8080/api/v1/numbers/assign"
        assign_payload = {"phoneNumber": "+1234567890", "agentId": "test-agent-id"}
        res_assign = await client.post(assign_url, json=assign_payload, headers={"X-Tenant-Id": "d3b07384-d113-4ec8-a5f1-841804180418"})
        print(f"Assign Number Response: {res_assign.status_code} - {res_assign.json()}")
        assert res_assign.status_code == 200, "Failed to assign number"
        
        # 4. Get Campaign Analytics
        analytics_url = "http://localhost:8080/api/v1/campaigns/analytics"
        res_analytics = await client.get(analytics_url, headers={"X-Tenant-Id": "d3b07384-d113-4ec8-a5f1-841804180418"})
        print(f"Campaign Analytics Response: {res_analytics.status_code} - {res_analytics.json()}")
        assert res_analytics.status_code == 200, "Failed to fetch campaign analytics"
        
        print("\n🎉 PHONE NUMBERS & CAMPAIGN METRICS MODULES VERIFIED SUCCESSFULLY!")

if __name__ == '__main__':
    asyncio.run(main())
