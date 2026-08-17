import { NextRequest, NextResponse } from 'next/server';
import { auth } from '@clerk/nextjs/server';

const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8080';

export async function GET(req: NextRequest) {
    try {
        const { getToken, userId } = await auth();
        const token = await getToken();

        const res = await fetch(`${BACKEND_URL}/api/v1/analytics/telemetry/turns`, {
            headers: {
                'Authorization': `Bearer ${token || `clerk_jwt_${userId}`}`,
                'Content-Type': 'application/json'
            }
        });

        const data = await res.json();
        return NextResponse.json(data, { status: res.status });
    } catch (error: any) {
        return NextResponse.json({ error: error.message || 'Internal Server Error' }, { status: 500 });
    }
}

export async function POST(req: NextRequest) {
    try {
        const { getToken, userId } = await auth();
        const token = await getToken();
        const body = await req.json();

        const res = await fetch(`${BACKEND_URL}/api/v1/analytics/telemetry/turns`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token || `clerk_jwt_${userId}`}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(body)
        });

        const data = await res.json();
        return NextResponse.json(data, { status: res.status });
    } catch (error: any) {
        return NextResponse.json({ error: error.message || 'Internal Server Error' }, { status: 500 });
    }
}
