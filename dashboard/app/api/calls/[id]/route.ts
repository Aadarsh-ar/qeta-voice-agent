import { NextResponse } from 'next/server';
import { auth } from '@clerk/nextjs/server';

export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
    try {
        const { getToken } = await auth();
        const token = await getToken();
        const { id } = await params;
        const backendUrl = `http://localhost:8080/api/calls/${id}`;

        const headers: Record<string, string> = {};
        if (token) {
            headers['Authorization'] = `Bearer ${token}`;
        }

        const res = await fetch(backendUrl, {
            cache: 'no-store',
            headers
        });
        if (!res.ok) {
            return NextResponse.json({ error: 'Call not found' }, { status: 404 });
        }
        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        return NextResponse.json({ error: error.message }, { status: 500 });
    }
}
