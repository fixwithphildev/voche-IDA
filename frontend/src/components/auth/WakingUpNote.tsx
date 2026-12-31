/** Shown under a button while the server starts. The box is always there, so screen readers hear the text. */
export function WakingUpNote({ show }: { show: boolean }) {
  return (
    <p role="status" className="text-center text-sm text-muted-foreground">
      {show && 'VOCHE is starting up. This can take up to a minute. Please keep this page open.'}
    </p>
  );
}
