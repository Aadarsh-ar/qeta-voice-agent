import { NextResponse, NextRequest } from 'next/server';
import { auth } from '@clerk/nextjs/server';

export async function POST(request: NextRequest) {
    try {
        const { getToken } = await auth();
        const token = await getToken();
        const body = await request.json();
        const backendUrl = 'http://localhost:8080/api/v1/phone-numbers/provision';

        const headers: Record<string, string> = {
            'Content-Type': 'application/json'
        };
        if (token) {
            headers['Authorization'] = `Bearer ${token}`;
        }

        const res = await fetch(backendUrl, {
            method: 'POST',
            headers,
            body: JSON.stringify(body)
        });

        if (!res.ok) {
            const errorText = await res.text();
            try {
                const errData = JSON.parse(errorText);
                return NextResponse.json(errData, { status: res.status });
            } catch {
                return NextResponse.json({ error: errorText || `Backend error: ${res.statusText}` }, { status: res.status });
            }
        }
        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        return NextResponse.json({ error: error.message }, { status: 500 });
    }
}
