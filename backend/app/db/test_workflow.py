import asyncio
import httpx
from backend.app.services.workflow_engine import WorkflowEngine

async def main():
    print("Testing Visual Workflow State Engine & API...")
    
    # 1. Define a mock visual flow graph
    mock_flow = {
        "nodes": [
            {"id": "start_node", "type": "start", "data": {"greeting": "Hi, welcome to Mamaearth Support! How can I help you?"}},
            {"id": "collect_name", "type": "collect", "data": {"variable": "customer_name", "prompt": "Can I have your name, please?"}},
            {"id": "end_node", "type": "end", "data": {"message": "Thank you! We will update you shortly."}}
        ],
        "edges": [
            {"source": "start_node", "target": "collect_name"},
            {"source": "collect_name", "target": "end_node"}
        ]
    }
    
    # 2. Test state machine transitions
    print("\nExecuting State Machine locally...")
    context = {}
    
    # Step 1: Start
    step1 = WorkflowEngine.execute_step(mock_flow, "start_node", context)
    print(f"Step 1 Output: {step1}")
    assert step1["prompt"] == "Hi, welcome to Mamaearth Support! How can I help you?"
    assert step1["next_node_id"] == "collect_name"
    
    # Step 2: Collect (variable empty)
    step2 = WorkflowEngine.execute_step(mock_flow, "collect_name", context)
    print(f"Step 2 Output (empty context): {step2}")
    assert step2["prompt"] == "Can I have your name, please?"
    assert step2["variable"] == "customer_name"
    
    # Step 3: Collect (variable filled)
    context["customer_name"] = "Eswar"
    step3 = WorkflowEngine.execute_step(mock_flow, "collect_name", context)
    print(f"Step 3 Output (filled context): {step3}")
    assert step3["prompt"] == "Thank you! We will update you shortly."
    assert step3["next_node_id"] is None
    
    # 3. Test API upload and fetch
    async with httpx.AsyncClient(timeout=10.0) as client:
        save_url = "http://localhost:8080/api/v1/workflows"
        payload = {
            "name": "Mamaearth Support Flow",
            "flow_json": mock_flow
        }
        res_save = await client.post(save_url, json=payload, headers={"X-Tenant-Id": "d3b07384-d113-4ec8-a5f1-841804180418"})
        print(f"\nSave Workflow API Response: {res_save.status_code} - {res_save.json()}")
        assert res_save.status_code == 200, "Failed to save workflow via API"
        
        saved_id = res_save.json()["workflow"]["id"]
        
        get_url = f"http://localhost:8080/api/v1/workflows"
        res_get = await client.get(get_url, headers={"X-Tenant-Id": "d3b07384-d113-4ec8-a5f1-841804180418"})
        print(f"Get Workflows API Response: {res_get.status_code} - {res_get.json()}")
        assert res_get.status_code == 200, "Failed to retrieve workflows list"
        
        print("\n🎉 WORKFLOW ENGINE & API VERIFIED SUCCESSFULLY!")

if __name__ == '__main__':
    asyncio.run(main())
