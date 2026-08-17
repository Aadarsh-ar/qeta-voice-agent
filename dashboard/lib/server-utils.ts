import { RoomServiceClient, SipClient } from 'livekit-server-sdk';

export function getRoomService() {
  const LIVEKIT_URL = process.env.LIVEKIT_URL;
  const LIVEKIT_API_KEY = process.env.LIVEKIT_API_KEY;
  const LIVEKIT_API_SECRET = process.env.LIVEKIT_API_SECRET;

  if (!LIVEKIT_URL || !LIVEKIT_API_KEY || !LIVEKIT_API_SECRET) {
    throw new Error("Missing LiveKit Credentials");
  }
  return new RoomServiceClient(LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET);
}

export function getSipClient() {
  const LIVEKIT_URL = process.env.LIVEKIT_URL;
  const LIVEKIT_API_KEY = process.env.LIVEKIT_API_KEY;
  const LIVEKIT_API_SECRET = process.env.LIVEKIT_API_SECRET;

  if (!LIVEKIT_URL || !LIVEKIT_API_KEY || !LIVEKIT_API_SECRET) {
    throw new Error("Missing LiveKit Credentials");
  }
  return new SipClient(LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET);
}

export const roomService = {
  createRoom: (...args: Parameters<RoomServiceClient['createRoom']>) => getRoomService().createRoom(...args),
};

export const sipClient = {
  createSipParticipant: (...args: Parameters<SipClient['createSipParticipant']>) => getSipClient().createSipParticipant(...args),
};

import { auth } from '@clerk/nextjs/server';

export async function getProxyHeaders(): Promise<Record<string, string>> {
  const { getToken, userId, orgId } = await auth();
  const token = await getToken().catch(() => null);

  const headers: Record<string, string> = {
    'Content-Type': 'application/json'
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

  return headers;
}

