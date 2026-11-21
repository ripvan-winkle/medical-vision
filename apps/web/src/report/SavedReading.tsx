import type { attributedReading } from "./reading";

export function SavedReading({ value }: { value: ReturnType<typeof attributedReading> }) {
  return <>
    {value.machineReading && <p style={{whiteSpace: "pre-wrap"}}><strong>机器解读：</strong>{value.machineReading}</p>}
    {value.machineOriginal && <p style={{whiteSpace: "pre-wrap"}}>
      <strong>{value.machineReading ? "机器原句：" : "机器解读："}</strong>{value.machineOriginal}
    </p>}
    {value.humanEdits.map((edit, index) => <p key={index} style={{whiteSpace: "pre-wrap"}}>
      <strong>{edit.after ? "本人改写：" : "本人删除："}</strong>{edit.after || edit.before}
    </p>)}
    {value.changed && !value.humanEdits.length && <p>本人调整了正文中的共同限制。</p>}
  </>;
}
