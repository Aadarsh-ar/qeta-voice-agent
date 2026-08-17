import { NextRequest, NextResponse } from 'next/server';
import { getProxyHeaders } from '@/lib/server-utils';

const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8080';

export async function GET(req: NextRequest) {
    try {
        const headers = await getProxyHeaders();
        const { searchParams } = new URL(req.url);
        const stage = searchParams.get('stage') || '';
        const search = searchParams.get('search') || '';

        const url = new URL(`${BACKEND_URL}/api/v1/crm/profiles`);
        if (stage) url.searchParams.set('stage', stage);
        if (search) url.searchParams.set('search', search);

        const res = await fetch(url.toString(), {
            headers
        });

        const data = await res.json();
        return NextResponse.json(data, { status: res.status });
    } catch (error: any) {
        return NextResponse.json({ error: error.message || 'Internal Server Error' }, { status: 500 });
    }
}

export async function POST(req: NextRequest) {
    try {
        const headers = await getProxyHeaders();
        const body = await req.json();

        const res = await fetch(`${BACKEND_URL}/api/v1/crm/profiles`, {
            method: 'POST',
            headers,
            body: JSON.stringify(body)
        });

        const data = await res.json();
        return NextResponse.json(data, { status: res.status });
    } catch (error: any) {
        return NextResponse.json({ error: error.message || 'Internal Server Error' }, { status: 500 });
    }
}

