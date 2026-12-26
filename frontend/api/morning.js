/**
 * Vercel calls this every working day between 6 and 7 UTC ("crons" in vercel.json). The free server
 * sleeps when nobody visits: this wakes it up, and it then sends the morning emails to the staff.
 * That can take longer than we wait for the answer, and it goes on without us.
 * Asking twice does no harm: nobody gets the same email again.
 */
export async function GET() {
  const server = (process.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '');
  if (!server) return Response.json({ status: 'VITE_API_BASE_URL is missing' }, { status: 500 });
  try {
    const answer = await fetch(`${server}/api/v1/system/morning`, { method: 'POST', signal: AbortSignal.timeout(50_000) });
    return Response.json({ status: answer.ok ? 'started' : `the server answered ${answer.status}` }, { status: answer.ok ? 200 : 502 });
  } catch (error) {
    const waking = error instanceof DOMException && error.name === 'TimeoutError';
    return Response.json({ status: waking ? 'the server is waking up' : 'the server did not answer' }, { status: waking ? 202 : 502 });
  }
}
