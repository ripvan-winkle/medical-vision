import { useHref, useLinkClickHandler } from "react-router";
import type { ReactNode, MouseEvent } from "react";
import { useDraftMemory } from "./DraftMemory";
import { Button } from "./ui-contract/components";

export function RouteButton({
  to,
  children,
  type = "link",
  state,
  replace,
}: {
  to: string;
  children: ReactNode;
  type?: "default" | "link";
  state?: { reportFrom: string };
  replace?: boolean;
}) {
  const memory = useDraftMemory();
  const href = useHref(to);
  const options = { state, replace };
  const onClick = useLinkClickHandler<HTMLAnchorElement>(to, options);
  return (
    <Button
      href={href}
      type={type}
      onClick={(event) => {
        if (
          event.button === 0 &&
          !event.metaKey &&
          !event.ctrlKey &&
          !event.shiftKey &&
          !event.altKey &&
          memory?.guardNavigation({ to, options })
        ) {
          event.preventDefault();
          return;
        }
        onClick(event as MouseEvent<HTMLAnchorElement>);
      }}
    >
      {children}
    </Button>
  );
}
