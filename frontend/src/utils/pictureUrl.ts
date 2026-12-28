/** Where the browser finds a picture the server keeps (/static/avatars/...), or one from elsewhere. */
export function pictureUrl(picture?: string | null): string | undefined {
  if (!picture) return undefined;
  if (picture.startsWith('http')) return picture;
  const server = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '');
  return `${server}/${picture.replace(/^\//, '')}`;
}
