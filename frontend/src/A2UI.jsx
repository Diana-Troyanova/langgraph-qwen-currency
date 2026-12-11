import { useEffect, useMemo, useRef } from "react";
import Markdown from "react-markdown";
import { A2uiSurface, MarkdownComponentContext } from "@a2ui/react";
import { MessageProcessor } from "@a2ui/web_core";
import {
  basicCatalog,
  injectBasicCatalogStyles,
} from "@a2ui/web_core/catalogs/basic/v1";

injectBasicCatalogStyles();
const MarkdownText = ({ markdown }) => (
  <Markdown
    components={{
      p: ({ children }) => (
        <span style={{ display: "block", marginBottom: 8 }}>{children}</span>
      ),
    }}
  >
    {markdown}
  </Markdown>
);

export default function A2UI({ messages, onAction }) {
  const callback = useRef(onAction);
  useEffect(() => {
    callback.current = onAction;
  }, [onAction]);
  const processor = useMemo(() => {
    const p = new MessageProcessor([basicCatalog], (action) => {
      const message = action.context?.message;
      if (typeof message === "string" && message.trim())
        callback.current?.(message);
    });
    // В SDK есть уязвимость Zod на огромных коллекциях: ограничиваем вход до разбора.
    const bounded =
      Array.isArray(messages) &&
      messages.length <= 8 &&
      JSON.stringify(messages).length <= 60000 &&
      messages.every((m) => (m.createSurface?.components?.length || 0) <= 100);
    if (bounded)
      try {
        p.processMessagesWithErrors(messages);
      } catch {
        /* Markdown остаётся доступен */
      }
    return p;
  }, [messages]);
  return (
    <div className="a2ui">
      <MarkdownComponentContext.Provider value={MarkdownText}>
        {Array.from(processor.model.surfacesMap.values()).map((surface) => (
          <A2uiSurface key={surface.id} surface={surface} />
        ))}
      </MarkdownComponentContext.Provider>
    </div>
  );
}
