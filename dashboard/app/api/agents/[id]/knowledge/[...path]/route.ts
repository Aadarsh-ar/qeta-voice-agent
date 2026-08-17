import { NextResponse } from 'next/server';
import { auth } from '@clerk/nextjs/server';

export async function GET(request: Request, { params }: { params: Promise<{ id: string; path: string[] }> }) {
    try {
        const { id, path } = await params;
        const { getToken } = await auth();
        const token = await getToken();
        const subPath = path.join('/');

        const url = new URL(request.url);
        const search = url.search;

        const headers: Record<string, string> = {};
        if (token) headers['Authorization'] = `Bearer ${token}`;

        const backendUrl = `http://localhost:8080/api/v1/agents/${id}/knowledge/${subPath}${search}`;

        const res = await fetch(backendUrl, {
            cache: 'no-store',
            headers
        });

        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            return NextResponse.json({ error: err.detail || "Knowledge request failed" }, { status: res.status });
        }

        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        return NextResponse.json({ error: error.message }, { status: 500 });
    }
}

export async function POST(request: Request, { params }: { params: Promise<{ id: string; path: string[] }> }) {
    try {
        const { id, path } = await params;
        const { getToken } = await auth();
        const token = await getToken();
        const subPath = path.join('/');

        const headers: Record<string, string> = {};
        if (token) headers['Authorization'] = `Bearer ${token}`;

        const contentType = request.headers.get('content-type') || '';
        let body: any;

        if (contentType.includes('multipart/form-data')) {
            body = await request.formData();
        } else {
            headers['Content-Type'] = 'application/json';
            body = JSON.stringify(await request.json().catch(() => ({})));
        }

        const backendUrl = `http://localhost:8080/api/v1/agents/${id}/knowledge/${subPath}`;

        const res = await fetch(backendUrl, {
            method: 'POST',
            headers,
            body
        });

        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            return NextResponse.json({ error: err.detail || "Knowledge action failed" }, { status: res.status });
        }

        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        return NextResponse.json({ error: error.message }, { status: 500 });
    }
}

export async function PATCH(request: Request, { params }: { params: Promise<{ id: string; path: string[] }> }) {
    try {
        const { id, path } = await params;
        const { getToken } = await auth();
        const token = await getToken();
        const subPath = path.join('/');

        const headers: Record<string, string> = { 'Content-Type': 'application/json' };
        if (token) headers['Authorization'] = `Bearer ${token}`;

        const backendUrl = `http://localhost:8080/api/v1/agents/${id}/knowledge/${subPath}`;

        const res = await fetch(backendUrl, {
            method: 'PATCH',
            headers,
            body: JSON.stringify(await request.json().catch(() => ({})))
        });

        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            return NextResponse.json({ error: err.detail || "Knowledge update failed" }, { status: res.status });
        }

        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        return NextResponse.json({ error: error.message }, { status: 500 });
    }
}

export async function DELETE(request: Request, { params }: { params: Promise<{ id: string; path: string[] }> }) {
    try {
        const { id, path } = await params;
        const { getToken } = await auth();
        const token = await getToken();
        const subPath = path.join('/');

        const headers: Record<string, string> = {};
        if (token) headers['Authorization'] = `Bearer ${token}`;

        const backendUrl = `http://localhost:8080/api/v1/agents/${id}/knowledge/${subPath}`;

        const res = await fetch(backendUrl, {
            method: 'DELETE',
            headers
        });

        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            return NextResponse.json({ error: err.detail || "Knowledge deletion failed" }, { status: res.status });
        }

        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        return NextResponse.json({ error: error.message }, { status: 500 });
    }
}
