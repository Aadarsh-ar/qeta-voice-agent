import { NextResponse } from 'next/server';
import { auth } from '@clerk/nextjs/server';

export async function GET() {
    try {
        const { getToken } = await auth();
        const token = await getToken();
        const backendUrl = 'http://localhost:8080/api/analytics';

        const headers: Record<string, string> = {};
        if (token) {
            headers['Authorization'] = `Bearer ${token}`;
        }

        const res = await fetch(backendUrl, {
            cache: 'no-store',
            headers
        });
        if (!res.ok) {
            throw new Error(`Backend error: ${res.statusText}`);
        }
        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        return NextResponse.json({ error: error.message }, { status: 500 });
    }
}
