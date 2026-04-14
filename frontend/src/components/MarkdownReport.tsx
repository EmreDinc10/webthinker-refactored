"use client";

import type { Components } from "react-markdown";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const markdownComponents: Partial<Components> = {
  a: ({ href, children, ...props }) => (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="break-words font-medium text-blue-600 underline decoration-blue-400/60 underline-offset-2 hover:text-blue-700 hover:decoration-blue-600 dark:text-blue-400 dark:decoration-blue-500/50 dark:hover:text-blue-300 dark:hover:decoration-blue-400"
      {...props}
    >
      {children}
    </a>
  ),
};

type MarkdownReportProps = {
  children: string;
};

/**
 * Renders agent markdown with GFM (autolink bare URLs, tables) and external links in a new tab.
 */
export function MarkdownReport({ children }: MarkdownReportProps) {
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>
      {children}
    </ReactMarkdown>
  );
}
