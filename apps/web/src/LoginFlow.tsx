const inputs = [95, 180, 265];
const nodes = [
  { x: 200, y: 180, label: "CONFIRM", labelX: 200, labelY: 210 },
  { x: 315, y: 180, label: "ANALYSIS", labelX: 315, labelY: 210 },
  { x: 405, y: 110, label: "EVIDENCE", labelX: 432, labelY: 180 },
  { x: 405, y: 250, label: "REVIEW", labelX: 405, labelY: 280 },
  { x: 300, y: 385, label: "REPORT", labelX: 300, labelY: 415 },
];

export function LoginFlow() {
  return (
    <svg className="vision-login-flow" viewBox="0 0 500 520" aria-hidden="true" focusable="false">
      <path className="vision-login-flow-link" d="M70,95 L200,180 M70,180 L200,180 M70,265 L200,180 M200,180 L315,180 M315,180 L405,110 M315,180 L405,250 M405,110 L300,385 M405,250 L300,385" />
      {inputs.map(y => (
        <g key={y}>
          <circle className="vision-login-flow-source" cx={70} cy={y} r={6} />
          <circle className="vision-login-flow-dot" cx={70} cy={y} r={2.2} />
        </g>
      ))}
      <text x={70} y={62} textAnchor="middle">IMAGE</text>
      {nodes.map(({ x, y, label, labelX, labelY }, index) => (
        <g key={label} style={{ animationDelay: `${index * 0.6}s` }}>
          <circle className="vision-login-flow-halo" cx={x} cy={y} r={17} />
          <circle className="vision-login-flow-ring" cx={x} cy={y} r={10} />
          <circle className="vision-login-flow-core" cx={x} cy={y} r={3.2} />
          <text x={labelX} y={labelY} textAnchor={label === "EVIDENCE" ? "start" : "middle"}>{label}</text>
        </g>
      ))}
    </svg>
  );
}
