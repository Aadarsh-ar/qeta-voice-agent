import { NextRequest, NextResponse } from 'next/server';
import { auth } from '@clerk/nextjs/server';

const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8080';

async function handleProxy(req: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
    try {
        const { path } = await params;
        const subPath = path ? path.join('/') : '';
        const { getToken, userId, orgId } = await auth();
        const token = await getToken().catch(() => null);

        const targetUrl = new URL(`${BACKEND_URL}/api/v1/${subPath}`);
        
        // Copy query search parameters
        const reqUrl = new URL(req.url);
        reqUrl.searchParams.forEach((val, key) => {
            targetUrl.searchParams.set(key, val);
        });

        const headers: Record<string, string> = {
            'Content-Type': req.headers.get('content-type') || 'application/json'
        };

        if (token) {
            headers['Authorization'] = `Bearer ${token}`;
        } else if (userId) {
            headers['Authorization'] = `Bearer clerk_jwt_${userId}`;
        }

        if (orgId) {
            headers['X-Clerk-Organization-Id'] = orgId;
            headers['X-Tenant-ID'] = orgId;
        }

        if (userId) {
            headers['X-Clerk-User-Id'] = userId;
        }

        const fetchOptions: RequestInit = {
            method: req.method,
            headers
        };

        if (req.method !== 'GET' && req.method !== 'HEAD') {
            const contentType = req.headers.get('content-type') || '';
            if (contentType.includes('multipart/form-data')) {
                // Pass FormData through as-is; delete Content-Type header so fetch sets it with boundary
                delete headers['Content-Type'];
                fetchOptions.headers = headers;
                fetchOptions.body = await req.blob();
            } else {
                const bodyText = await req.text();
                if (bodyText) {
                    fetchOptions.body = bodyText;
                }
            }
        }

        const res = await fetch(targetUrl.toString(), fetchOptions);
        const data = await res.json().catch(() => ({ detail: res.statusText }));
        return NextResponse.json(data, { status: res.status });
    } catch (error: any) {
        console.error(`Next.js API v1 Proxy Error:`, error);
        return NextResponse.json({ detail: error.message || 'Internal API Proxy Error' }, { status: 500 });
    }
}

export async function GET(req: NextRequest, context: { params: Promise<{ path: string[] }> }) {
    return handleProxy(req, context);
}

export async function POST(req: NextRequest, context: { params: Promise<{ path: string[] }> }) {
    return handleProxy(req, context);
}

export async function PUT(req: NextRequest, context: { params: Promise<{ path: string[] }> }) {
    return handleProxy(req, context);
}

export async function PATCH(req: NextRequest, context: { params: Promise<{ path: string[] }> }) {
    return handleProxy(req, context);
}

export async function DELETE(req: NextRequest, context: { params: Promise<{ path: string[] }> }) {
    return handleProxy(req, context);
}
