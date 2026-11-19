import { ArrowLeft } from "lucide-react";
import { useNavigate } from "react-router";
import { useDraftMemory } from "./DraftMemory";
import { Button } from "./ui-contract/components";

type Props = { to: string; label?: string; disabled?: boolean; state?: object; beforeNavigate?: () => Promise<boolean> };

export function BackIconButton({ to, label = "返回", disabled, state, beforeNavigate }: Props) {
  const navigate = useNavigate();
  const memory = useDraftMemory();
  return (
    <Button
      className="page-back"
      shape="circle"
      aria-label={label}
      icon={<ArrowLeft size={18} />}
      disabled={disabled}
      onClick={async () => {
        if (memory?.guardNavigation({ to, options: { state } })) return;
        if (beforeNavigate && !(await beforeNavigate())) return;
        navigate(to, { state });
      }}
    />
  );
}
