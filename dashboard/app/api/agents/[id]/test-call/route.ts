import { NextRequest, NextResponse } from 'next/server';
import { auth } from '@clerk/nextjs/server';

const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8080';

export async function POST(req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
    try {
        const { id } = await params;
        const { getToken, userId, orgId } = await auth();
        const token = await getToken().catch(() => null);
        const body = await req.json();

        const headers: Record<string, string> = {
            'Content-Type': 'application/json'
        };

        if (token) {
            headers['Authorization'] = `Bearer ${token}`;
        } else if (userId) {
            headers['Authorization'] = `Bearer clerk_jwt_${userId}`;
        }

        if (orgId) {
            headers['X-Clerk-Organization-Id'] = orgId;
            headers['X-Tenant-ID'] = orgId;
        }

        if (userId) {
            headers['X-Clerk-User-Id'] = userId;
        }

        const res = await fetch(`${BACKEND_URL}/api/v1/agents/${id}/test-call`, {
            method: 'POST',
            headers,
            body: JSON.stringify(body)
        });

        const data = await res.json().catch(() => ({ detail: res.statusText }));
        return NextResponse.json(data, { status: res.status });
    } catch (error: any) {
        console.error("Test call proxy error:", error);
        return NextResponse.json({ detail: error.message || "Failed to dispatch test call" }, { status: 500 });
    }
}
