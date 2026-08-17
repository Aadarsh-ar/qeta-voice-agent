import { NextResponse } from 'next/server';
import { getProxyHeaders } from '@/lib/server-utils';

export async function GET(request: Request) {
    try {
        const headers = await getProxyHeaders();

        const res = await fetch('http://localhost:8080/api/v1/agents', {
            cache: 'no-store',
            headers
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            return NextResponse.json({ error: err.detail || "Failed to fetch agents" }, { status: res.status });
        }
        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        return NextResponse.json({ error: error.message }, { status: 500 });
    }
}

export async function POST(request: Request) {
    try {
        const headers = await getProxyHeaders();
        const body = await request.json();

        const res = await fetch('http://localhost:8080/api/v1/agents', {
            method: 'POST',
            headers,
            body: JSON.stringify(body)
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            return NextResponse.json({ error: err.detail || "Failed to create agent" }, { status: res.status });
        }
        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        return NextResponse.json({ error: error.message }, { status: 500 });
    }
}

