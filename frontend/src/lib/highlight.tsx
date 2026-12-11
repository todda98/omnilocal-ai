import type { ReactNode } from 'react';

/**
 * Fase 4: evidenziazione sintassi leggera per i blocchi di codice delle
 * bolle (nessuna dipendenza esterna). Produce nodi React con le classi
 * tok-* definite in index.css — niente dangerouslySetInnerHTML.
 */
const KEYWORDS = new Set([
  // js/ts
  'const', 'let', 'var', 'function', 'return', 'if', 'else', 'for', 'while',
  'class', 'import', 'export', 'from', 'default', 'new', 'async', 'await',
  'try', 'catch', 'finally', 'throw', 'switch', 'case', 'break', 'continue',
  'interface', 'type', 'enum', 'public', 'private', 'protected', 'static',
  'extends', 'implements', 'typeof', 'instanceof', 'in', 'of', 'this',
  'super', 'yield', 'delete', 'void',
  // python
  'def', 'elif', 'lambda', 'None', 'True', 'False', 'and', 'or', 'not',
  'pass', 'with', 'as', 'raise', 'global', 'nonlocal', 'assert', 'yield',
  // go/rust/altro
  'func', 'package', 'chan', 'defer', 'go', 'select', 'map', 'range',
  'struct', 'impl', 'pub', 'fn', 'mut', 'let', 'match', 'mod', 'use',
  // bash/shell
  'echo', 'set', 'local', 'fi', 'esac', 'then', 'do', 'done', 'until', 'esac',
]);

const TOKEN_RE =
  /(\/\/[^\n]*|#[^\n]*|\/\*[\s\S]*?\*\/)|('(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|`(?:\\.|[^`\\])*`)|(\b\d+(?:\.\d+)?\b)|([A-Za-z_$][\w$]*)/g;

export function highlightCode(code: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  let last = 0;
  let key = 0;
  let m: RegExpExecArray | null;
  TOKEN_RE.lastIndex = 0;

  const pushPlain = (text: string) => {
    if (text) nodes.push(<span key={key++}>{text}</span>);
  };

  while ((m = TOKEN_RE.exec(code)) !== null) {
    pushPlain(code.slice(last, m.index));
    const [full, comment, str, num, ident] = m;
    if (comment !== undefined) {
      nodes.push(
        <span key={key++} className="tok-com">
          {full}
        </span>,
      );
    } else if (str !== undefined) {
      nodes.push(
        <span key={key++} className="tok-str">
          {full}
        </span>,
      );
    } else if (num !== undefined) {
      nodes.push(
        <span key={key++} className="tok-num">
          {full}
        </span>,
      );
    } else if (ident !== undefined) {
      const after = code.slice(m.index + full.length).match(/^\s*\(/);
      if (KEYWORDS.has(full)) {
        nodes.push(
          <span key={key++} className="tok-kw">
            {full}
          </span>,
        );
      } else if (after) {
        nodes.push(
          <span key={key++} className="tok-fn">
            {full}
          </span>,
        );
      } else {
        pushPlain(full);
      }
    }
    last = m.index + full.length;
  }
  pushPlain(code.slice(last));
  return nodes;
}