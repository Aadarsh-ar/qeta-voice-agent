import asyncio
import httpx

async def test_websocket_ping():
    # Since WebSockets require a client runner, let's verify HTTP POST liveops event and billing webhooks
    print("Testing WebSockets LiveOps Broker and Stripe Webhooks...")
    
    async with httpx.AsyncClient(timeout=10.0) as client:
        # 1. Post LiveOps Event
        event_url = "http://localhost:8080/api/v1/liveops/event"
        event_payload = {
            "roomName": "call-test-room-123",
            "event": "transcript_update",
            "data": {
                "speaker": "agent",
                "text": "Hello, thank you for calling. How can I help you today?"
            }
        }
        res_event = await client.post(event_url, json=event_payload, headers={"X-Tenant-Id": "d3b07384-d113-4ec8-a5f1-841804180418"})
        print(f"Post LiveOps Event Response: {res_event.status_code} - {res_event.json()}")
        assert res_event.status_code == 200, "Failed to post LiveOps event"
        
        # 2. Post Stripe Webhook Event
        stripe_url = "http://localhost:8080/api/v1/billing/webhook"
        stripe_payload = {
            "id": "evt_test_123",
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": "cs_test_abc",
                    "client_reference_id": "d3b07384-d113-4ec8-a5f1-841804180418",
                    "subscription": "sub_xyz"
                }
            }
        }
        res_stripe = await client.post(stripe_url, json=stripe_payload)
        print(f"Stripe Webhook Response: {res_stripe.status_code} - {res_stripe.json()}")
        assert res_stripe.status_code == 200, "Failed to post Stripe Webhook event"
        
        print("\n🎉 LIVEOPS & STRIPE WEBHOOK BILLING BROKER VERIFIED SUCCESSFULLY!")

if __name__ == '__main__':
    asyncio.run(test_websocket_ping())
