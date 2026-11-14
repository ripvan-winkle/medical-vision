import { useHref, useLinkClickHandler } from "react-router";
import type { ReactNode } from "react";
import { Button } from "./ui-contract/components";

export function RouteButton({
  to,
  children,
  type = "link",
}: {
  to: string;
  children: ReactNode;
  type?: "default" | "link";
}) {
  const href = useHref(to);
  const onClick = useLinkClickHandler<HTMLAnchorElement>(to);
  return (
    <Button href={href} type={type} onClick={onClick}>
      {children}
    </Button>
  );
}
