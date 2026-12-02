import { useEffect, useRef } from 'react';
import { Bold, Heading, Italic, List } from 'lucide-react';

/** Edit formatted lesson text as it will look. No HTML is ever shown to the author.
    The server sanitises whatever is saved. */
export function RichTextEditor({ id, label, initialHtml, onChange }: {
  id: string; label: string; initialHtml: string;
  onChange: (html: string, text: string) => void;
}) {
  const ref = useRef<HTMLDivElement>(null);

  // Set once: React must not rewrite the content while the author is typing.
  useEffect(() => {
    if (ref.current) ref.current.innerHTML = initialHtml;
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const changed = () => {
    if (ref.current) onChange(ref.current.innerHTML, ref.current.innerText.trim());
  };
  const format = (command: string, value?: string) => {
    ref.current?.focus();
    document.execCommand(command, false, value);
    changed();
  };
  const tools = [
    { name: 'Bold', icon: Bold, run: () => format('bold') },
    { name: 'Italic', icon: Italic, run: () => format('italic') },
    { name: 'Heading', icon: Heading, run: () => format('formatBlock', 'h3') },
    { name: 'Bulleted list', icon: List, run: () => format('insertUnorderedList') },
  ];

  return (
    <div className="field">
      <span className="field__label" id={`${id}-label`}>{label}</span>
      <div className="richedit">
        <div className="richedit__bar">
          {tools.map(({ name, icon: Icon, run }) => (
            <button key={name} type="button" className="icon-btn" title={name} aria-label={name}
                    onMouseDown={(e) => e.preventDefault()} onClick={run}>
              <Icon size={15} />
            </button>
          ))}
        </div>
        <div ref={ref} id={id} className="richedit__area block__html" contentEditable
             role="textbox" aria-multiline="true" aria-labelledby={`${id}-label`}
             suppressContentEditableWarning onInput={changed}
             onPaste={(e) => {
               // Paste as plain text, so styles from Word or web pages do not come along.
               e.preventDefault();
               document.execCommand('insertText', false, e.clipboardData.getData('text/plain'));
             }} />
      </div>
    </div>
  );
}
