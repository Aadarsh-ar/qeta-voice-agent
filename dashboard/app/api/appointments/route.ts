import { NextResponse } from 'next/server';
import { getProxyHeaders } from '@/lib/server-utils';

export async function GET() {
    try {
        const headers = await getProxyHeaders();

        const res = await fetch('http://localhost:8080/api/appointments', {
            cache: 'no-store',
            headers
        });
        if (!res.ok) throw new Error("Failed to fetch appointments");
        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        return NextResponse.json({ error: error.message }, { status: 500 });
    }
}

