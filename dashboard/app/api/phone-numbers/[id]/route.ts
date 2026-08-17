import { NextResponse, NextRequest } from 'next/server';
import { auth } from '@clerk/nextjs/server';

export async function DELETE(
    request: NextRequest,
    { params }: { params: Promise<{ id: string }> }
) {
    try {
        const { getToken } = await auth();
        const token = await getToken();
        const { id } = await params;
        const backendUrl = `http://localhost:8080/api/v1/phone-numbers/${id}`;

        const headers: Record<string, string> = {};
        if (token) {
            headers['Authorization'] = `Bearer ${token}`;
        }

        const res = await fetch(backendUrl, {
            method: 'DELETE',
            headers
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
