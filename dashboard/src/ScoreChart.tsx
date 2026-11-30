import { useState } from "react";
import { formatShare } from "./labels";
import { shiftPoint } from "./settingFields";
import type { Version } from "./versions";

const WIDTH = 540;
const HEIGHT = 220;
// Room around the plot for the axis labels and the dots.
const LEFT = 48;
const RIGHT = 16;
const TOP = 24;
const BOTTOM = 32;

/** One measure drawn on its own scale, in whole units. */
interface Scale {
  title: string;
  /** The top of the scale, in the same units as `units`. */
  top: number;
  ticks: number[];
  /** A score as a whole number of units: the chart's only arithmetic. */
  units: (text: string) => number;
  tick: (units: number) => string;
  value: (text: string) => string;
  score: (version: Version) => string | null;
  floor: string;
}

const accuracyScale = (floor: string): Scale => ({
  title: "Held-out accuracy",
  top: 10_000,
  ticks: [0, 2500, 5000, 7500, 10_000],
  units: (text) => Number(shiftPoint(text, 4)),
  tick: (units) => `${String(units / 100)}%`,
  value: formatShare,
  score: (version) => version.held_out?.accuracy ?? null,
  floor,
});

const gradeScale = (floor: string): Scale => ({
  title: "Held-out judge's grade, out of 3",
  top: 300,
  ticks: [0, 100, 200, 300],
  units: (text) => Number(shiftPoint(text, 2).split(".")[0]),
  tick: (units) => String(units / 100),
  value: (text) => text,
  score: (version) => version.held_out?.grade ?? null,
  floor,
});

interface Point {
  version: number;
  x: number;
  y: number;
  label: string;
  kept: boolean;
}

function Chart({
  scale,
  versions,
}: Readonly<{ scale: Scale; versions: Version[] }>) {
  const [shown, setShown] = useState<number | null>(null);
  const plotWidth = WIDTH - LEFT - RIGHT;
  const height = (units: number) =>
    TOP + (HEIGHT - TOP - BOTTOM) * (1 - units / scale.top);
  const column = plotWidth / Math.max(versions.length, 1);
  const points: Point[] = versions.flatMap((version, index) => {
    const text = scale.score(version);
    if (text === null) return [];
    const kept = version.standing !== "rolled_back";
    const outcome = kept ? "" : ", rolled back";
    return [
      {
        version: version.version,
        x: LEFT + column * (index + 0.5),
        y: height(scale.units(text)),
        label: `Version ${String(version.version)}: ${scale.value(text)}${outcome}`,
        kept,
      },
    ];
  });
  const floor = height(scale.units(scale.floor));
  const active = points.find((point) => point.version === shown);
  return (
    <figure className="chart">
      <figcaption>{scale.title}</figcaption>
      <svg
        viewBox={`0 0 ${String(WIDTH)} ${String(HEIGHT)}`}
        role="group"
        aria-label={`${scale.title} of each version scored`}
      >
        {scale.ticks.map((tick) => (
          <g key={tick}>
            <line
              className="gridline"
              x1={LEFT}
              x2={WIDTH - RIGHT}
              y1={height(tick)}
              y2={height(tick)}
            />
            <text className="axis" x={LEFT - 8} y={height(tick) + 4}>
              {scale.tick(tick)}
            </text>
          </g>
        ))}
        <line
          className="floor"
          x1={LEFT}
          x2={WIDTH - RIGHT}
          y1={floor}
          y2={floor}
        />
        <text className="floor-label" x={WIDTH - RIGHT} y={floor - 6}>
          Floor {scale.value(scale.floor)}
        </text>
        {versions.map((version, index) => (
          <text
            key={version.version}
            className="category"
            x={LEFT + column * (index + 0.5)}
            y={HEIGHT - 10}
          >
            v{version.version}
          </text>
        ))}
        {points.map((point) => (
          <g
            key={point.version}
            className={point.kept ? "point" : "point rolled-back"}
            role="img"
            aria-label={point.label}
            tabIndex={0}
            onMouseEnter={() => {
              setShown(point.version);
            }}
            onMouseLeave={() => {
              setShown(null);
            }}
            onFocus={() => {
              setShown(point.version);
            }}
            onBlur={() => {
              setShown(null);
            }}
          >
            {/* A target larger than the mark. */}
            <circle className="target" cx={point.x} cy={point.y} r={16} />
            <circle className="mark" cx={point.x} cy={point.y} r={6} />
          </g>
        ))}
        {active && (
          <text
            className="tooltip"
            x={Math.min(Math.max(active.x, 110), WIDTH - 110)}
            y={Math.max(active.y - 14, 14)}
          >
            {active.label}
          </text>
        )}
      </svg>
    </figure>
  );
}

/**
 * The held-out accuracy and grade of every version the rounds have scored, each
 * on its own scale, with the business's floors.
 */
export function ScoreChart({
  versions,
  floors,
}: Readonly<{
  versions: Version[];
  floors: { accuracy: string; grade: string };
}>) {
  const scored = versions
    .filter((version) => version.held_out !== null)
    .toSorted((a, b) => a.version - b.version);
  return (
    <section className="panel card" aria-label="Scores of each version">
      <h2>Scores of each version tried</h2>
      {scored.length === 0 ? (
        <p className="muted">
          No version has been scored yet. A round&apos;s first evaluations score
          the current one.
        </p>
      ) : (
        <>
          <div className="charts">
            <Chart scale={accuracyScale(floors.accuracy)} versions={scored} />
            <Chart scale={gradeScale(floors.grade)} versions={scored} />
          </div>
          <p className="chart-key small muted">
            <span className="key-kept">Kept or current</span>
            <span className="key-rolled-back">Rolled back</span>
          </p>
        </>
      )}
    </section>
  );
}
