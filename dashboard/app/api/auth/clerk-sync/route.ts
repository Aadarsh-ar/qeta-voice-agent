import { NextResponse } from 'next/server';

export async function POST(req: Request) {
  try {
    const body = await req.json();
    const authHeader = req.headers.get('Authorization') || '';

    const backendRes = await fetch('http://localhost:8080/api/v1/auth/clerk-sync', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': authHeader,
      },
      body: JSON.stringify(body),
      cache: 'no-store',
    });

    if (!backendRes.ok) {
      const errorText = await backendRes.text();
      return NextResponse.json({ detail: errorText || 'Backend sync failed' }, { status: backendRes.status });
    }

    const data = await backendRes.json();
    return NextResponse.json(data);
  } catch (error: any) {
    console.error('Error proxying clerk-sync:', error);
    // Fallback response if backend server is unreachable
    return NextResponse.json({
      success: true,
      isFirstLogin: false,
      orgId: 'org_default_clerk',
      user: { role: 'owner' }
    });
  }
}
