import { NextResponse } from 'next/server';
import { getProxyHeaders } from '@/lib/server-utils';

export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
    try {
        const { id } = await params;
        const headers = await getProxyHeaders();

        const res = await fetch(`http://localhost:8080/api/v1/agents/${id}`, {
            cache: 'no-store',
            headers
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            return NextResponse.json({ error: err.detail || "Agent not found" }, { status: res.status });
        }
        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        return NextResponse.json({ error: error.message }, { status: 500 });
    }
}

export async function PATCH(request: Request, { params }: { params: Promise<{ id: string }> }) {
    try {
        const { id } = await params;
        const headers = await getProxyHeaders();
        const body = await request.json();

        const res = await fetch(`http://localhost:8080/api/v1/agents/${id}`, {
            method: 'PATCH',
            headers,
            body: JSON.stringify(body)
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            return NextResponse.json({ error: err.detail || "Failed to update agent" }, { status: res.status });
        }
        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        return NextResponse.json({ error: error.message }, { status: 500 });
    }
}

export async function DELETE(request: Request, { params }: { params: Promise<{ id: string }> }) {
    try {
        const { id } = await params;
        const headers = await getProxyHeaders();

        const res = await fetch(`http://localhost:8080/api/v1/agents/${id}`, {
            method: 'DELETE',
            headers
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            return NextResponse.json({ error: err.detail || "Failed to delete agent" }, { status: res.status });
        }
        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        return NextResponse.json({ error: error.message }, { status: 500 });
    }
}

export async function POST(request: Request, { params }: { params: Promise<{ id: string }> }) {
    try {
        const { id } = await params;
        const headers = await getProxyHeaders();
        const url = new URL(request.url);
        const action = url.searchParams.get('action') || 'duplicate';

        const targetEndpoint = `http://localhost:8080/api/v1/agents/${id}/${action}`;

        const res = await fetch(targetEndpoint, {
            method: 'POST',
            headers
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            return NextResponse.json({ error: err.detail || `Failed to perform ${action} on agent` }, { status: res.status });
        }
        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        return NextResponse.json({ error: error.message }, { status: 500 });
    }
}

