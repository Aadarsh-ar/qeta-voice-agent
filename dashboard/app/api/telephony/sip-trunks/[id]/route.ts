import { NextRequest, NextResponse } from 'next/server';
import { auth } from '@clerk/nextjs/server';

const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8080';

export async function DELETE(
    req: NextRequest,
    { params }: { params: Promise<{ id: string }> }
) {
    try {
        const { id } = await params;
        const { getToken, userId } = await auth();
        const token = await getToken();

        const res = await fetch(`${BACKEND_URL}/api/v1/telephony/sip-trunks/${id}`, {
            method: 'DELETE',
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
