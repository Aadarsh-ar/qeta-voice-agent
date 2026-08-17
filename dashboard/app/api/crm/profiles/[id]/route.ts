import { NextRequest, NextResponse } from 'next/server';
import { getProxyHeaders } from '@/lib/server-utils';

const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8080';

export async function GET(
    req: NextRequest,
    { params }: { params: Promise<{ id: string }> }
) {
    try {
        const { id } = await params;
        const headers = await getProxyHeaders();

        const res = await fetch(`${BACKEND_URL}/api/v1/crm/profiles/${id}`, {
            headers
        });

        const data = await res.json();
        return NextResponse.json(data, { status: res.status });
    } catch (error: any) {
        return NextResponse.json({ error: error.message || 'Internal Server Error' }, { status: 500 });
    }
}

export async function DELETE(
    req: NextRequest,
    { params }: { params: Promise<{ id: string }> }
) {
    try {
        const { id } = await params;
        const headers = await getProxyHeaders();

        const res = await fetch(`${BACKEND_URL}/api/v1/crm/profiles/${id}`, {
            method: 'DELETE',
            headers
        });

        const data = await res.json();
        return NextResponse.json(data, { status: res.status });
    } catch (error: any) {
        return NextResponse.json({ error: error.message || 'Internal Server Error' }, { status: 500 });
    }
}

