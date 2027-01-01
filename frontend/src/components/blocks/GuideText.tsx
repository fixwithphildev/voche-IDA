import ReactMarkdown, { type Components } from 'react-markdown';

/** The guide's Markdown in the site's type. Raw HTML in it is never rendered. */
const MARKDOWN: Components = {
  h1: ({ node: _, ...props }) => <h2 className="text-2xl font-bold mt-6" {...props} />,
  h2: ({ node: _, ...props }) => <h2 className="text-xl font-bold mt-6" {...props} />,
  h3: ({ node: _, ...props }) => <h3 className="text-lg font-bold mt-4" {...props} />,
  ul: ({ node: _, ...props }) => <ul className="list-disc ps-6 space-y-1" {...props} />,
  ol: ({ node: _, ...props }) => <ol className="list-decimal ps-6 space-y-1" {...props} />,
  blockquote: ({ node: _, ...props }) => (
    <blockquote className="border-s-4 border-[hsl(var(--border))] ps-4 text-muted-foreground" {...props} />
  ),
  img: ({ node: _, alt, ...props }) => <img alt={alt ?? ''} className="max-w-full rounded-lg" {...props} />,
  a: ({ node: _, href, ...props }) => (
    <a
      href={href}
      className="text-primary-color underline"
      {...(/^https?:/i.test(href ?? '') ? { target: '_blank', rel: 'noopener noreferrer' } : {})}
      {...props}
    />
  ),
};

export function GuideText({ children }: { children: string }) {
  return <ReactMarkdown components={MARKDOWN}>{children}</ReactMarkdown>;
}
