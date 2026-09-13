import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { ArrowRight, Maximize2 } from "lucide-react";
import {
  ResponsiveContainer, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ReferenceLine, ReferenceArea,
} from "recharts";
import { fetchValidation } from "@/lib/api";
import { useStore, DEPTHS } from "@/state/store";
import ExpandModal from "@/components/hud/ExpandModal";

/* The band the problem statement locates the operational value in, and the one
 * `evaluate.py` aggregates over. Shaded on every chart so the thermocline is
 * not something a reader has to know to find. */
const THERMOCLINE = [50, 200];

const SERIES = {
  unet: { color: "#00f0ff", name: "Reconstruction" },
  glorys: { color: "#94a3b8", name: "GLORYS (target)" },
  climatology: { color: "#ffb800", name: "Climatology (floor)" },
};

function fmt(v, digits = 3) {
  return v == null || !isFinite(v) ? "—" : v.toFixed(digits);
}

function signed(v, digits = 2) {
  return v == null || !isFinite(v) ? "—" : `${v >= 0 ? "+" : ""}${v.toFixed(digits)}`;
}

const TOOLTIP = {
  background: "#021124",
  border: "1px solid rgba(0,240,255,0.4)",
  fontSize: 11,
  borderRadius: 8,
};

/** The two aggregates this project defends, for one model, as "0.854 ± 0.016". */
function aggregate(meta, column, key) {
  const entry = meta?.aggregates?.models?.[column];
  if (!entry || entry[key] == null) return null;
  return { value: entry[key], spread: entry.spread?.[key] ?? null, seeds: entry.seeds ?? 1 };
}

function withSpread(agg, digits = 3) {
  if (!agg) return "—";
  return agg.spread == null
    ? agg.value.toFixed(digits)
    : `${agg.value.toFixed(digits)} ± ${agg.spread.toFixed(digits)}`;
}

/* ------------------------------------------------------------------ */
/* Tier A — the selected depth                                         */
/* ------------------------------------------------------------------ */

/**
 * What is known at the depth the user has selected.
 *
 * Still basin-wide: these are 24 months of monthly means on a 1 degree grid,
 * sliced to one level. That is a real per-level measurement and the problem
 * statement asks for skill "at standard depth levels". It is not the error at
 * a point, and the card below says so rather than leaving it to be assumed.
 */
function ActiveDepthCard({ row, depth }) {
  const unet = row?.models?.unet;
  const glorys = row?.models?.glorys;

  /* Gate on the measurement being absent, not on `depth === 0`. INCOIS gridded
   * ARGO's shallowest level is 5 m, so 0 m has no independent observation - but
   * the reason to say nothing here is that the number is null, and if the
   * reference product ever changed the copy would follow the data instead of
   * contradicting it. */
  if (!unet || unet.rmse == null) {
    return (
      <div
        data-testid="no-argo-at-0m"
        className="rounded-lg border border-amber-400/25 bg-amber-400/[0.06] p-3"
      >
        <div className="label-caps text-amber-300/90 mb-1.5">No observation at {depth} m</div>
        <p className="text-[11px] text-slate-200 leading-snug font-mono">
          INCOIS gridded ARGO starts at <span className="text-amber-200">5 m</span>, so there is
          nothing independent to score {depth} m against. The 5 m value is not substituted.
          The reconstruction still produces {depth} m — only the skill number is absent.
        </p>
      </div>
    );
  }

  const gap = glorys?.rmse != null ? glorys.rmse - unet.rmse : null;
  const verdict =
    gap == null ? null
      : Math.abs(gap) < 0.02 ? { text: "level with GLORYS", cls: "text-slate-300" }
        : gap > 0 ? { text: "closer to the floats than GLORYS", cls: "text-cyan-300" }
          : { text: "further from the floats than GLORYS", cls: "text-amber-300" };

  return (
    <div data-testid="active-depth-card" className="rounded-lg border border-cyan-400/20 bg-cyan-400/[0.04] p-3">
      <div className="flex items-baseline justify-between mb-2">
        <div className="label-caps text-cyan-300/90">At {depth} m</div>
        <div className="text-[9px] font-mono text-slate-400">RMSE vs ARGO</div>
      </div>

      <div className="flex items-end gap-3">
        <div>
          <div className="data-value text-2xl text-cyan-300 glow-cyan leading-none">
            {fmt(unet.rmse)}
          </div>
          <div className="text-[9px] text-slate-300 mt-1">°C · reconstruction</div>
        </div>
        <div className="pb-0.5">
          <div className="data-value text-base text-slate-400 leading-none">{fmt(glorys?.rmse)}</div>
          <div className="text-[9px] text-slate-300 mt-1">°C · GLORYS</div>
        </div>
      </div>

      {verdict && (
        <div className={`text-[10px] font-mono mt-2 ${verdict.cls}`}>
          {signed(gap)} °C — {verdict.text}
        </div>
      )}

      <div className="grid grid-cols-2 gap-2 mt-3 pt-2.5 border-t border-white/5">
        <div>
          <div className="text-[9px] uppercase tracking-widest text-slate-300 font-bold">Bias</div>
          <div className="data-value text-amber-300 text-sm mt-0.5">{signed(unet.bias)}</div>
          <div className="text-[9px] text-slate-400">+ = model warm</div>
        </div>
        <div>
          <div className="text-[9px] uppercase tracking-widest text-slate-300 font-bold">Correlation</div>
          <div className="data-value text-emerald-300 text-sm mt-0.5">{fmt(unet.correlation, 3)}</div>
          <div className="text-[9px] text-slate-400">
            GLORYS {fmt(glorys?.correlation, 3)}
          </div>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* The depth profile chart                                             */
/* ------------------------------------------------------------------ */

/**
 * RMSE against depth, with depth running downward.
 *
 * It was a bar chart with depth along X. Recharts drops ticks it cannot fit,
 * so 300 m and 700 m were unlabelled while their bars stayed - a reader
 * counting bars got the wrong level. Depth on a downward axis is also how
 * every oceanographic profile is drawn, and it matches the depth rail
 * immediately to the left of this panel.
 */
function DepthChart({ stats, metric, activeDepth, showClimatology, onPickDepth, height = "100%" }) {
  const data = useMemo(
    () => stats.map((r) => ({
      depth: r.depth,
      unet: r.models?.unet?.[metric] ?? null,
      glorys: r.models?.glorys?.[metric] ?? null,
      climatology: r.models?.climatology?.[metric] ?? null,
    })),
    [stats, metric],
  );

  const keys = showClimatology ? ["unet", "glorys", "climatology"] : ["unet", "glorys"];

  return (
    <ResponsiveContainer width="100%" height={height} minHeight={160}>
      <LineChart
        data={data}
        layout="vertical"
        margin={{ top: 4, right: 8, left: -8, bottom: 0 }}
        onClick={(e) => {
          const i = DEPTHS.indexOf(Number(e?.activeLabel));
          if (i >= 0 && onPickDepth) onPickDepth(i);
        }}
      >
        <CartesianGrid stroke="rgba(255,255,255,0.05)" />
        <ReferenceArea
          y1={THERMOCLINE[0]}
          y2={THERMOCLINE[1]}
          fill="rgba(255,184,0,0.05)"
          stroke="none"
        />
        <XAxis
          type="number"
          tick={{ fill: "#94a3b8", fontSize: 9, fontFamily: "JetBrains Mono" }}
          domain={[0, "auto"]}
        />
        <YAxis
          type="category"
          dataKey="depth"
          tick={{ fill: "#94a3b8", fontSize: 9, fontFamily: "JetBrains Mono" }}
          width={34}
          interval={0}
        />
        <Tooltip
          contentStyle={TOOLTIP}
          labelStyle={{ color: "#e2e8f0", fontWeight: 700 }}
          itemStyle={{ color: "#e2e8f0" }}
          formatter={(v, n) => [v == null ? "—" : v.toFixed(3), SERIES[n]?.name ?? n]}
          labelFormatter={(d) => `${d} m`}
        />
        {activeDepth != null && (
          <ReferenceLine y={activeDepth} stroke="#00f0ff" strokeDasharray="3 3" strokeOpacity={0.7} />
        )}
        {keys.map((k) => (
          <Line
            key={k}
            type="monotone"
            dataKey={k}
            name={k}
            stroke={SERIES[k].color}
            strokeWidth={k === "unet" ? 2.2 : 1.4}
            strokeDasharray={k === "climatology" ? "4 3" : undefined}
            dot={{ r: 1.8 }}
            activeDot={{ r: 4 }}
            connectNulls={false}
            isAnimationActive={false}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

/* ------------------------------------------------------------------ */
/* The full table, in the modal                                        */
/* ------------------------------------------------------------------ */

function FullTable({ stats, models }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[12px] font-mono border-collapse">
        <thead>
          <tr className="text-slate-200">
            <th className="text-left py-2 px-2 sticky left-0 bg-[#020610]">m</th>
            {models.map((m) => (
              <th key={m.key} colSpan={3} className="py-2 px-2 border-l border-white/5 text-center">
                <span style={{ color: SERIES[m.key]?.color ?? "#94a3b8" }}>{m.label}</span>
              </th>
            ))}
          </tr>
          <tr className="text-slate-300 text-[10px]">
            <th className="sticky left-0 bg-[#020610]" />
            {models.map((m) => (
              <Fragment key={m.key}>
                <th className="py-1 px-2 border-l border-white/5 font-normal">RMSE</th>
                <th className="py-1 px-2 font-normal">bias</th>
                <th className="py-1 px-2 font-normal">r</th>
              </Fragment>
            ))}
          </tr>
        </thead>
        <tbody>
          {stats.map((row) => {
            const thermo = row.depth >= THERMOCLINE[0] && row.depth <= THERMOCLINE[1];
            const missing = row.models?.unet?.rmse == null;
            return (
              <tr
                key={row.depth}
                data-testid={`skill-row-${row.depth}`}
                className={`border-t border-white/10 ${thermo ? "text-white font-bold bg-amber-400/[0.07]" : "text-slate-200"}`}
              >
                <td className="py-1.5 px-2 sticky left-0 bg-[#020610]">{row.depth}</td>
                {missing ? (
                  <td colSpan={models.length * 3} className="py-1.5 px-2 text-amber-200 font-normal italic">
                    no independent observation — INCOIS gridded ARGO begins at 5 m
                  </td>
                ) : (
                  models.map((m) => (
                    <Fragment key={m.key}>
                      <td className="py-1.5 px-2 border-l border-white/5 text-right">
                        {fmt(row.models?.[m.key]?.rmse)}
                      </td>
                      <td className="py-1.5 px-2 text-right">
                        {signed(row.models?.[m.key]?.bias, 3)}
                      </td>
                      <td className="py-1.5 px-2 text-right">
                        {fmt(row.models?.[m.key]?.correlation)}
                      </td>
                    </Fragment>
                  ))
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** Cleaning counts, the axis check and the masking sensitivity.
 *
 * The orientation row is the most persuasive number this project has and it
 * has never been on screen: reading the product as-is correlates 0.914 with
 * GLORYS at 5 m, and reading it with latitude reversed correlates 0.48. That
 * is the difference between the right ocean and a plausible-looking wrong one.
 */
function Provenance({ meta }) {
  const p = meta?.provenance;
  if (!p) return null;
  const orient = p.orientation_r_5m || {};
  const clean = p.cleaning || {};
  return (
    <div className="mt-6 pt-4 border-t border-white/10 space-y-4 text-[11px] font-mono text-slate-200">
      <div>
        <div className="label-caps text-cyan-300/80 mb-1.5">Orientation check at 5 m, against GLORYS</div>
        <div className="flex flex-wrap gap-x-5 gap-y-1">
          {Object.entries(orient).map(([k, v]) => (
            <span key={k} className={k === "as read" ? "text-emerald-300 font-bold" : "text-slate-300"}>
              {k} r = {Number(v).toFixed(3)}
            </span>
          ))}
        </div>
        <p className="text-slate-300 mt-1 leading-snug">
          A variable's dimension order is not something an axis can tell you. Reading this
          product with latitude reversed returns an array of exactly the right shape holding
          a different part of the world.
        </p>
      </div>

      <div>
        <div className="label-caps text-cyan-300/80 mb-1.5">Cleaning, over the whole record</div>
        <div className="flex flex-wrap gap-x-5 gap-y-1 text-slate-100">
          <span>{clean.kept?.toLocaleString?.()} values kept</span>
          <span>{clean.undeclared_fill?.toLocaleString?.()} undeclared fill</span>
          <span>{clean.non_physical} outside {clean.physical_range?.join(" to ")} °C</span>
          <span>{clean.unsupported?.toLocaleString?.()} above relative error {clean.max_rel_error}</span>
        </div>
        <p className="text-slate-300 mt-1 leading-snug">
          A variational analysis returns a number in every cell, observed or not. Values the
          product's own error field says are carried by its first guess rather than by floats
          are excluded — otherwise the Persian Gulf and the Andaman Sea count as measurements.
        </p>
      </div>

      {p.sensitivity && (
        <div>
          <div className="label-caps text-cyan-300/80 mb-1.5">Does it depend on where INCOIS is trusted?</div>
          <div className="space-y-0.5 text-slate-100">
            {Object.entries(p.sensitivity).map(([mask, rows]) => (
              <div key={mask}>
                <span className="text-slate-300">{mask}: </span>
                {Object.entries(rows)
                  .sort((a, b) => a[1].rmse_mean_sub - b[1].rmse_mean_sub)
                  .map(([lab, v]) => `${lab} ${v.rmse_mean_sub.toFixed(3)}`)
                  .join("  <  ")}
              </div>
            ))}
          </div>
          <p className="text-slate-300 mt-1 leading-snug">
            Below-surface RMSE, best first. The ordering is not the same under every mask,
            so the headline depends on where the product is trusted.
          </p>
        </div>
      )}

      <div className="text-slate-300">
        {p.scoring_event && <>Scoring event <span className="text-cyan-200">{p.scoring_event}</span> · </>}
        Regenerate: <span className="text-cyan-200">{p.regenerate}</span>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */

function ValidationView({ onMeta, fill }) {
  const { state, dispatch } = useStore();
  const [body, setBody] = useState(null);
  const [error, setError] = useState(null);
  const [showClimatology, setShowClimatology] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [showCaveat, setShowCaveat] = useState(false);

  useEffect(() => {
    let live = true;
    // No point is passed: skill is basin-wide and there is no per-point number
    // to ask for. See fetchValidation.
    fetchValidation()
      .then((r) => {
        if (!live) return;
        setBody(r);
        if (onMeta) onMeta(r.meta || null);
      })
      .catch((e) => live && setError(e.message || String(e)));
    return () => { live = false; };
  }, [onMeta]);

  const pickDepth = useCallback(
    (i) => dispatch({ type: "SET_DEPTH_INDEX", value: i }),
    [dispatch],
  );

  if (error) {
    return (
      <div
        data-testid="validation-error"
        className="text-[11px] font-mono text-rose-300 bg-rose-500/10 border border-rose-500/30 rounded-lg p-3 leading-snug"
      >
        Could not load the validation report.
        <div className="text-rose-400/70 mt-1">{error}</div>
      </div>
    );
  }
  if (!body) return <div className="text-xs text-slate-300 font-mono">Loading metrics…</div>;

  const { stats, meta } = body;
  // Older builds of the API served only the network. Synthesising the envelope
  // here keeps the panel readable against one rather than throwing.
  const models = body.models?.length
    ? body.models
    : [{ key: "unet", column: "U-Net (Stage B)", label: "Reconstruction", primary: true }];

  const row = stats[state.depthIndex];
  const visible = showClimatology ? models : models.filter((m) => m.key !== "climatology");
  const hasClimatology = models.some((m) => m.key === "climatology");

  const unetSub = aggregate(meta, "U-Net (Stage B)", "rmse_mean_sub");
  const glorysSub = aggregate(meta, "GLORYS (target)", "rmse_mean_sub");
  const unetThermo = aggregate(meta, "U-Net (Stage B)", "rmse_thermocline");
  const glorysThermo = aggregate(meta, "GLORYS (target)", "rmse_thermocline");

  return (
    <div className="space-y-3.5">
      <ActiveDepthCard row={row} depth={DEPTHS[state.depthIndex]} />

      <div>
        <div className="flex items-center justify-between mb-1.5">
          <div className="label-caps text-cyan-300/80">RMSE by depth (°C)</div>
          <button
            data-testid="validation-expand"
            onClick={() => setExpanded(true)}
            className="hud-btn rounded-md p-1 text-slate-400"
            title="Every level, every model"
          >
            <Maximize2 size={11} />
          </button>
        </div>
        <div className={fill ? "h-[300px]" : "h-[220px]"}>
          <DepthChart
            stats={stats}
            metric="rmse"
            activeDepth={DEPTHS[state.depthIndex]}
            showClimatology={showClimatology}
            onPickDepth={pickDepth}
          />
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] font-mono text-slate-300 mt-1">
          {visible.map((m) => (
            <span key={m.key} className="flex items-center gap-1">
              <span
                className="inline-block w-2.5 h-0.5 rounded"
                style={{ background: SERIES[m.key]?.color ?? "#94a3b8" }}
              />
              {SERIES[m.key]?.name ?? m.label}
            </span>
          ))}
          <span className="text-amber-300/90">▌ thermocline 50–200 m</span>
        </div>
      </div>

      {/* The two aggregates this project defends. The three "Mean RMSE / Mean
          Bias / Mean R" tiles that were here averaged over every level: an
          aggregate that appears in no report, cannot be regenerated by
          `python -m okeanos.report`, and in the case of signed bias describes
          nothing at all - +1.50 at 100 m partly cancels -0.32 at 1000 m. */}
      <div className="grid grid-cols-2 gap-2 pt-1">
        {[
          { label: "Below-surface", sub: "below 0 m", u: unetSub, g: glorysSub },
          { label: "Thermocline", sub: "50–200 m", u: unetThermo, g: glorysThermo },
        ].map((t) => (
          <div key={t.label} className="bg-white/[0.02] border border-white/5 rounded-lg p-2.5">
            <div className="text-[9px] uppercase tracking-widest text-slate-300 font-bold">{t.label}</div>
            <div className="text-[9px] text-slate-400 mb-1">{t.sub}</div>
            <div className="data-value text-cyan-300 text-[13px]">{withSpread(t.u)}</div>
            <div className="text-[10px] font-mono text-slate-300 mt-0.5">
              GLORYS {fmt(t.g?.value)}
            </div>
          </div>
        ))}
      </div>

      {hasClimatology && (
        <button
          data-testid="toggle-climatology"
          onClick={() => setShowClimatology((v) => !v)}
          className={`hud-btn w-full rounded-lg py-1.5 text-[10px] uppercase tracking-widest font-bold ${showClimatology ? "active" : ""}`}
        >
          {showClimatology ? "Hide" : "Show"} climatology floor
        </button>
      )}

      <button
        onClick={() => setShowCaveat((v) => !v)}
        className="w-full text-left text-[10px] font-mono text-slate-400 hover:text-cyan-200 transition-colors"
      >
        {showCaveat ? "▾" : "▸"} What these numbers are not
      </button>
      {showCaveat && (
        <p className="text-[10px] font-mono text-slate-300 leading-snug bg-white/[0.03] border border-white/10 rounded-lg p-2.5">
          {meta?.matched_months ?? 24} months of <span className="text-slate-200">basin-wide</span> monthly
          means on a 1° grid, against a daily 0.25° reconstruction. Nothing here is the error at
          a point, and none of it is measured per cell. GLORYS is the training target, so being
          closer to the floats than GLORYS is not the same as being right.
        </p>
      )}

      <ExpandModal
        open={expanded}
        onClose={() => setExpanded(false)}
        testId="validation-modal"
        title="Skill against independent ARGO"
        subtitle={
          meta
            ? `${meta.product} · ${meta.matched_months} months, ${meta.first_month}–${meta.last_month} · ${meta.scope} · ${meta.seeds}-seed mean`
            : "every level, every scored model"
        }
      >
        <FullTable stats={stats} models={models} />
        {meta?.aggregates?.definition && (
          <p className="text-[11px] font-mono text-slate-300 mt-3 leading-snug">
            Thermocline rows in bold. Below-surface = {meta.aggregates.definition.below_surface}.
            Thermocline = {meta.aggregates.definition.thermocline}.
          </p>
        )}
        <Provenance meta={meta} />
      </ExpandModal>
    </div>
  );
}

export default function HUDRightPanel({ isMobileMode, selectedPoint, onSelectFloat }) {
  // `skillMeta`, not `meta`: the component is also passed the /metadata prop,
  // and the two used to share a name here.
  const [skillMeta, setSkillMeta] = useState(null);

  return (
    <div
      data-testid="hud-right"
      className={isMobileMode ? "w-full flex flex-col gap-4" : "max-md:hidden fixed right-6 top-24 bottom-20 w-[360px] z-40 flex flex-col gap-3 pointer-events-auto"}
    >
      <div className={`hud-panel p-5 relative overflow-hidden ${isMobileMode ? "" : "flex-1 min-h-0 flex flex-col"}`}>
        <div className="absolute top-0 right-0 w-32 h-32 bg-cyan-500/10 rounded-full blur-3xl -mr-12 -mt-12 pointer-events-none" />
        <div className="flex items-center gap-2 mb-4 relative z-10 shrink-0">
          <div className="w-1 h-3 rounded-full bg-cyan-400"></div>
          <div>
            <div className="label-caps text-cyan-300 tracking-[0.2em]">Validation</div>
            {/* Basin-wide, always. This title used to become "Model vs
                Observation (lat°, lon°)" on a click, over numbers the API had
                scaled by a sine of those coordinates. Nothing is measured per
                point: the comparison is monthly means on a 1° grid. */}
            <div className="font-display text-lg font-bold mt-0.5 text-white glow-cyan">
              Basin-wide skill
            </div>
            <div className="text-[10px] font-mono text-slate-400 mt-0.5 leading-tight">
              vs {skillMeta?.product || "independent gridded ARGO"}
              {skillMeta?.matched_months
                ? ` · ${skillMeta.matched_months} months, ${skillMeta.first_month}–${skillMeta.last_month}`
                : ""}
              {skillMeta?.seeds > 1 ? ` · ${skillMeta.seeds}-seed mean` : ""}
            </div>
          </div>
        </div>

        <div className={`relative z-10 ${isMobileMode ? "" : "flex-1 min-h-0 overflow-y-auto hidden-scrollbar pr-0.5"}`}>
          <ValidationView onMeta={setSkillMeta} fill={!isMobileMode} />
        </div>
      </div>

      {onSelectFloat && (
        <button
          data-testid="open-explorer"
          onClick={() => onSelectFloat(selectedPoint)}
          className="hud-panel shrink-0 group flex items-center justify-between gap-3 px-4 py-3 text-left transition-colors hover:border-cyan-400/40"
        >
          <span className="min-w-0">
            <span className="block label-caps text-cyan-300">This point, this month</span>
            <span className="block text-[10px] font-mono text-slate-300 mt-0.5 leading-tight">
              {selectedPoint?.lat != null
                ? `Reconstruction, GLORYS and observed ARGO at ${selectedPoint.lat.toFixed(2)}°N ${selectedPoint.lon.toFixed(2)}°E`
                : "Open the depth explorer to compare all three profiles"}
            </span>
          </span>
          <ArrowRight size={16} className="shrink-0 text-cyan-300 transition-transform group-hover:translate-x-0.5" />
        </button>
      )}
    </div>
  );
}
