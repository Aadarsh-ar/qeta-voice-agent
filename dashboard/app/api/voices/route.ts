import { NextResponse } from 'next/server';

export async function GET() {
    try {
        const res = await fetch('http://localhost:8080/api/voices', { cache: 'no-store' });
        if (!res.ok) {
            throw new Error("Failed to fetch voices");
        }
        const data = await res.json();
        return NextResponse.json(data);
    } catch (error: any) {
        return NextResponse.json({ error: error.message }, { status: 500 });
    }
}
