import { DownOutlined } from "@ant-design/icons";
import { Dropdown } from "antd";
import { useNavigate } from "react-router";
import { useDraftMemory } from "./DraftMemory";
import { RouteButton } from "./RouteButton";
import { Button } from "./ui-contract/components";

export type TableAction = { key: string; label: string } & ({ to: string } | { onClick: () => void });

export function TableActions({ actions }: { actions: TableAction[] }) {
  const memory = useDraftMemory();
  const navigate = useNavigate();
  if (actions.length > 3) return <Dropdown trigger={["click"]} menu={{
    items: actions.map(({ key, label }) => ({ key, label })),
    onClick: ({ key }) => {
      const action = actions.find(item => item.key === key);
      if (!action) return;
      if ("onClick" in action) action.onClick();
      else if (!memory?.guardNavigation({ to: action.to })) navigate(action.to);
    },
  }}>
    <Button size="small" color="primary" variant="text" aria-haspopup="menu" icon={<DownOutlined aria-hidden="true" />} iconPlacement="end">更多</Button>
  </Dropdown>;
  return <div className="table-row-actions">
    {actions.map(action => "to" in action
      ? <RouteButton key={action.key} to={action.to} size="small" type="text">{action.label}</RouteButton>
      : <Button key={action.key} size="small" color="primary" variant="text" onClick={action.onClick}>{action.label}</Button>)}
  </div>;
}
