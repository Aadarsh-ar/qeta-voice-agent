import asyncio
from backend.app.db.database import get_customer_memory, get_or_create_crm_profile
from backend.app.services.rag_service import add_document, query_knowledge

async def main():
    print("Testing CRM profiles & RAG Section Sync...")
    
    # 1. Test CRM profile get/create and customer memory lookups
    print("\nVerifying CRM profile instantiation and loading...")
    phone = "+919900990099"
    tenant = "d3b07384-d113-4ec8-a5f1-841804180418"
    
    profile = await get_or_create_crm_profile(phone, tenant)
    print(f"CRM Profile: {profile}")
    assert profile["phone_number"] == phone
    
    mem = await get_customer_memory(phone, tenant)
    print(f"Customer Memory Summary: {mem}")
    assert "Customer Name:" in mem, "Failed to prepend CRM details to customer memory context"

    # 2. Test RAG FAQ Extraction
    print("\nVerifying RAG FAQ structure parsing...")
    doc_text = """
    # Mamaearth Return Policy FAQs
    
    Q: What is your return window?
    A: We accept returns within 7 days of purchase.
    
    Q: How long does refund take?
    A: Refunds are processed back to your original payment method in 3 to 5 business days.
    """
    
    await add_document(tenant, "return-policy", doc_text)
    
    results = await query_knowledge(tenant, "refund window")
    print(f"RAG Queries Results: {results}")
    assert len(results) > 0, "No RAG matches found"
    
    faq_match = any(doc.get("metadata", {}).get("type") == "faq" for doc in results)
    assert faq_match, "Failed to parse and store FAQ segment type metadata"
    
    print("\n🎉 CRM PROFILE AND FAQ RAG MODULES VERIFIED SUCCESSFULLY!")

if __name__ == '__main__':
    asyncio.run(main())
