import { createPortal } from "react-dom";
import { motion } from "framer-motion";
import { X } from "lucide-react";

/**
 * The full-screen panel both the validation card and the depth cuboid open.
 *
 * `fixed`, not `absolute`. The cuboid's copy of this was absolute, which works
 * there only because that screen's root is itself a positioned full-bleed
 * element; dropped into the HUD - whose panels are all `fixed` - an absolute
 * inset would anchor to whichever ancestor happened to be positioned. Fixed
 * anchors to the viewport in both.
 *
 * `z-[60]` on purpose: above the side panels (z-40) and the top bar and
 * timeline (z-50), below the mobile overlay (z-100). `DepthCuboid` caps drei's
 * `<Html zIndexRange={[30, 0]}>` so 3D labels cannot punch through it.
 */
export default function ExpandModal({ open, title, subtitle, onClose, children, testId }) {
  /* Unmounted outright when closed, rather than wrapped in `AnimatePresence`.
   *
   * framer-motion 11.18 does not unmount its exiting children under React 19:
   * the exit animation runs to opacity 0 and the node stays in the tree. For a
   * `fixed inset-16` sheet that means an invisible panel goes on swallowing
   * every click across the middle of the screen after the user closes it. An
   * entrance animation is worth having; an exit animation is not worth that.
   */
  if (!open) return null;

  /* Portalled to <body>.
   *
   * `position: fixed` is only viewport-relative while no ancestor establishes
   * a containing block - and `transform`, `filter` and `backdrop-filter` all
   * do. `.hud-panel` carries `backdrop-filter: blur(28px)`, so this modal was
   * being trapped inside the 360px panel that renders it and came out as a
   * narrow column with the title broken one word per line. */
  return createPortal(
    <motion.div
      data-testid={testId}
      initial={{ opacity: 0, scale: 0.95 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.2 }}
      className="fixed inset-6 md:inset-16 z-[60] hud-panel p-5 md:p-8 flex flex-col bg-[#020610]/95 backdrop-blur-xl border border-cyan-500/30 shadow-2xl pointer-events-auto"
    >
      <div className="flex justify-between items-start mb-5 shrink-0 gap-4">
        <div className="min-w-0">
          <h2 className="text-cyan-300 text-base md:text-lg font-bold tracking-widest uppercase mb-1">
            {title}
          </h2>
          {subtitle && <p className="text-slate-400 text-xs font-mono leading-tight">{subtitle}</p>}
        </div>
        <button
          data-testid="expand-modal-close"
          onClick={onClose}
          aria-label="Close"
          className="hud-btn p-2 rounded-full hover:bg-white/10 text-slate-300 transition-colors shrink-0"
        >
          <X size={20} />
        </button>
      </div>
      <div className="flex-1 min-h-0 overflow-y-auto hidden-scrollbar">{children}</div>
    </motion.div>,
    document.body,
  );
}
