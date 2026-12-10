import { useEffect, useState } from "react";
export default function DailyChart({
  points,
}: {
  points: { date: string; clicks: number }[];
}) {
  const [active, setActive] = useState<number | null>(null);
  const [compact, setCompact] = useState(
    () => window.matchMedia?.("(max-width:760px)").matches ?? false,
  );
  useEffect(() => {
    const media = window.matchMedia("(max-width:760px)");
    const update = () => setCompact(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  const width = compact ? 360 : 900,
    height = 260,
    left = 42,
    top = 22,
    bottom = 220;
  const max = Math.max(
    4,
    Math.ceil(Math.max(0, ...points.map((p) => p.clicks)) / 4) * 4,
  );
  const times = points.map((p) => Date.parse(p.date + "T00:00:00Z"));
  const first = times[0] ?? 0;
  const span = (times.at(-1) ?? first) - first;
  const x = (i: number) =>
    left + (span ? (times[i] - first) / span : 0.5) * (width - left - 18);
  const y = (n: number) => bottom - (n / max) * (bottom - top);
  const path = points
    .map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p.clicks)}`)
    .join(" ");
  return (
    <div className="chart-wrap">
      {active !== null && points[active] && (
        <div className="chart-tooltip" role="status">
          {points[active].date} · {points[active].clicks.toLocaleString()}{" "}
          clicks
        </div>
      )}
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={
          points.length
            ? "Daily clicks in UTC. Use the data table below for exact values."
            : "No processed daily clicks yet."
        }
      >
        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <g key={t}>
            <line
              x1={left}
              x2={width - 10}
              y1={y(t * max)}
              y2={y(t * max)}
              stroke="#ededee"
            />
            <text x={left - 12} y={y(t * max) + 4} textAnchor="end">
              {Math.round(t * max).toLocaleString()}
            </text>
          </g>
        ))}
        {points.length > 0 && (
          <>
            <path
              d={`${path} L${x(points.length - 1)},${bottom} L${x(0)},${bottom} Z`}
              fill="#f5f5f6"
            />
            <path
              d={path}
              fill="none"
              stroke="#29292d"
              strokeWidth="2.2"
              strokeLinejoin="round"
            />
            {points.length === 1 && (
              <circle cx={x(0)} cy={y(points[0].clicks)} r={4} fill="#29292d" />
            )}
            {[0, Math.floor((points.length - 1) / 2), points.length - 1]
              .filter((v, i, a) => a.indexOf(v) === i)
              .map((i) => (
                <text
                  key={i}
                  x={x(i)}
                  y={248}
                  textAnchor={
                    i === 0
                      ? "start"
                      : i === points.length - 1
                        ? "end"
                        : "middle"
                  }
                >
                  {points[i].date.slice(5)}
                </text>
              ))}
            {points.map((p, i) => (
              <rect
                key={p.date}
                x={i === 0 ? left : (x(i - 1) + x(i)) / 2}
                width={
                  (i === points.length - 1
                    ? width - 18
                    : (x(i) + x(i + 1)) / 2) -
                  (i === 0 ? left : (x(i - 1) + x(i)) / 2)
                }
                y={top}
                height={bottom - top}
                fill="transparent"
                onMouseEnter={() => setActive(i)}
                onMouseLeave={() => setActive(null)}
              />
            ))}
            {active !== null && (
              <circle
                cx={x(active)}
                cy={y(points[active].clicks)}
                r={4}
                fill="#18181b"
              />
            )}
          </>
        )}
        {!points.length && (
          <text
            x={width / 2}
            y={120}
            textAnchor="middle"
            className="chart-empty"
          >
            No daily data yet
          </text>
        )}
      </svg>
      {points.length > 0 && (
        <details className="chart-data">
          <summary>View daily data</summary>
          <div className="data-table">
            <table>
              <thead>
                <tr>
                  <th>Date · UTC</th>
                  <th>Clicks</th>
                </tr>
              </thead>
              <tbody>
                {points.map((p) => (
                  <tr key={p.date}>
                    <td>{p.date}</td>
                    <td>{p.clicks.toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </div>
  );
}
