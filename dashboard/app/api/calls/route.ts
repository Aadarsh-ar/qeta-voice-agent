import { NextResponse } from 'next/server';
import { getProxyHeaders } from '@/lib/server-utils';

export async function GET(request: Request) {
    try {
        const headers = await getProxyHeaders();

        const { searchParams } = new URL(request.url);
        const search = searchParams.get('search') || '';
        const status = searchParams.get('status') || '';
        
        const backendUrl = new URL('http://localhost:8080/api/calls');
        if (search) backendUrl.searchParams.set('search', search);
        if (status) backendUrl.searchParams.set('status', status);

        const res = await fetch(backendUrl.toString(), {
            cache: 'no-store',
            headers
        });
        if (!res.ok) {
            throw new Error(`Backend error: ${res.statusText}`);
        }
        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        console.error("Error fetching calls from FastAPI:", error);
        return NextResponse.json({ calls: [] });
    }
}

