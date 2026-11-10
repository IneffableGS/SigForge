import React from 'react';

interface BracketedProps {
  label: React.ReactNode;
  /** Text colour class for the value only, e.g. text-up for a passing state. */
  tone?: string;
  children: React.ReactNode;
}

/**
 * A status-line value in the owner's reference style (gaki-portfolio.vercel.app header, "THEME[A]"):
 * LABEL[VALUE]. The brackets are visual punctuation, so screen readers hear only the label and value.
 */
export const Bracketed: React.FC<BracketedProps> = ({ label, tone, children }) => (
  <>
    <span>{label}</span>
    <span aria-hidden="true">[</span>
    <span className={tone}>{children}</span>
    <span aria-hidden="true">]</span>
  </>
);
