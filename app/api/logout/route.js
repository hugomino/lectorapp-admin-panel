import { NextResponse } from 'next/server';
import { SESSION_COOKIE } from '../../../lib/session';
import { publicUrl } from '../../../lib/publicUrl';

export async function POST(request) {
  const response = NextResponse.redirect(publicUrl('/login', request), { status: 303 });
  response.cookies.delete(SESSION_COOKIE);
  return response;
}
