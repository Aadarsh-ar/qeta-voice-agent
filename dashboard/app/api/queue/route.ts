import { NextResponse } from 'next/server';
import { auth } from '@clerk/nextjs/server';

export async function POST(request: Request) {
    try {
        const { getToken } = await auth();
        const token = await getToken();
        const body = await request.json();
        const { numbers, prompt, modelProvider, voice, agentId } = body;

        const headers: Record<string, string> = {
            'Content-Type': 'application/json',
        };
        if (token) {
            headers['Authorization'] = `Bearer ${token}`;
        }

        const res = await fetch('http://localhost:8080/api/queue', {
            method: 'POST',
            headers,
            body: JSON.stringify({
                numbers,
                prompt,
                modelProvider,
                voice,
                agentId
            }),
        });

        if (!res.ok) {
            const errData = await res.json();
            return NextResponse.json({ error: errData.detail || "Failed to queue calls" }, { status: res.status });
        }

        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        console.error("Error proxying queue:", error);
        return NextResponse.json({ error: error.message || "Internal Server Error" }, { status: 500 });
    }
}
