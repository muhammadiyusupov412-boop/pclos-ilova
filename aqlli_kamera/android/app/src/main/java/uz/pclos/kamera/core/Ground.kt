package uz.pclos.kamera.core

import kotlin.math.abs
import kotlin.math.atan
import kotlin.math.hypot
import kotlin.math.sqrt
import kotlin.math.tan

/**
 * Yer tekisligi: bo'y chizig'idan (StaturePrior a, b) haqiqiy metrga o'tish.
 *
 * a = 1.70 / h_kamera  ->  kamera balandligi;  y0 = -b/a  ->  ufq qatori.
 * Yerdagi nuqta: chuqurlik R = f*h/(v-v0), yon siljish X = (u-uc)*h/(v-v0).
 * X da fokus f qisqaradi: yon tomonga masofa fokussiz ham aniq. Chuqurlik f ni talab qiladi;
 * f yerdagi bitta ma'lum masofadan, yoki piyodalar to'plamidan, bo'lmasa 65 graduslik taxmindan olinadi.
 * Python nusxasidan (chorraha-py, ground.py) ko'chirildi.
 */
class GroundPlane private constructor(
    val a: Double, val b: Double, val frameW: Int, val frameH: Int, val fPx: Double, val fSource: String,
) {
    companion object {
        const val ADULT_M = 1.70
        const val DEFAULT_FOV_DEG = 65.0
        const val MIN_V_GAP = 0.02

        fun fromLine(a: Double, b: Double, w: Int, h: Int, fovDeg: Double = DEFAULT_FOV_DEG, fPx: Double? = null, fSource: String = "fov"): GroundPlane? {
            if (a <= 1e-9 || w <= 0 || h <= 0) return null
            val f = fPx ?: ((w / 2.0) / tan(Math.toRadians(fovDeg.coerceIn(5.0, 170.0) / 2.0)))
            if (!(f > 0) || !f.isFinite()) return null
            return GroundPlane(a, b, w, h, f, fSource)
        }

        /** Yerdagi ikki nuqta (piksel) va ular orasidagi haqiqiy masofadan f ni yechadi. */
        fun focalFromKnownDistance(a: Double, b: Double, w: Int, h: Int, u1: Double, v1: Double, u2: Double, v2: Double, distM: Double): Double? {
            if (a <= 1e-9 || distM <= 0 || h <= 0) return null
            val hc = ADULT_M / a
            val v0 = (-b / a) * h
            val uc = w / 2.0
            val dv1 = v1 - v0; val dv2 = v2 - v0
            val gap = MIN_V_GAP * h
            if (dv1 <= gap || dv2 <= gap) return null
            val dX = hc * ((u2 - uc) / dv2 - (u1 - uc) / dv1)
            val drho = hc * (1.0 / dv2 - 1.0 / dv1)
            if (abs(drho) < 1e-9) return null
            val rest = distM * distM - dX * dX
            if (rest <= 0) return null
            val f = sqrt(rest) / abs(drho)
            return if (f > 0.05 * w && f < 50.0 * w) f else null
        }

        private const val MIN_STEPS = 5
        private const val SMOOTH_WIN = 5
        private const val STRIDE = 2
        private const val MIN_TRACKS_FOR_FOCAL = 8
        private const val MIN_SHARE_SPREAD = 0.25
        private const val REF_FOV = 60.0

        private class Steps(val s: List<DoubleArray>, val total: Double)  // [dX, drho, dt]

        private fun steps(a: Double, b: Double, w: Int, h: Int, pts: List<DoubleArray>): Steps? {
            if (pts.size < (MIN_STEPS + 1) * STRIDE) return null
            val hc = ADULT_M / a; val v0 = (-b / a) * h; val uc = w / 2.0
            val us = StaturePrior.smooth(pts.map { it[1] }, SMOOTH_WIN)
            val vs = StaturePrior.smooth(pts.map { it[2] }, SMOOTH_WIN)
            val out = ArrayList<DoubleArray>()
            var i = 0
            while (i < pts.size - STRIDE) {
                val j = i + STRIDE
                val dt = pts[j][0] - pts[i][0]
                val dv1 = vs[i] - v0; val dv2 = vs[j] - v0; val gap = MIN_V_GAP * h
                if (dt > 0 && dv1 > gap && dv2 > gap)
                    out.add(doubleArrayOf(hc * ((us[j] - uc) / dv2 - (us[i] - uc) / dv1), hc * (1.0 / dv2 - 1.0 / dv1), dt))
                i += STRIDE
            }
            if (out.size < MIN_STEPS) return null
            return Steps(out, out.sumOf { it[2] })
        }

        private fun speedShare(st: Steps, f: Double): Pair<Double, Double> {
            var path = 0.0; var xs = 0.0; var rs = 0.0
            for (s in st.s) { val dR = f * s[1]; path += hypot(s[0], dR); xs += abs(s[0]); rs += abs(dR) }
            return (if (st.total > 0) path / st.total else 0.0) to (if (xs + rs > 0) rs / (xs + rs) else 0.0)
        }

        private fun slope(p: List<Pair<Double, Double>>): Double? {
            if (p.size < 3) return null
            val mx = p.sumOf { it.first } / p.size; val my = p.sumOf { it.second } / p.size
            val sxx = p.sumOf { (it.first - mx) * (it.first - mx) }
            if (sxx <= 1e-12) return null
            return p.sumOf { (it.first - mx) * (it.second - my) } / sxx
        }

        /**
         * Fokusni piyodalar to'plamidan topadi: o'lchangan tezlik yurish yo'nalishiga (chuqurlik ulushiga)
         * bog'liq bo'lmaydigan f tanlanadi. [tracks] - har biri [t_s, u_px, v_px] lar ro'yxati.
         * Qaytaradi (f, fov, treklar soni) yoki null.
         */
        fun focalFromTracks(a: Double, b: Double, w: Int, h: Int, tracks: List<List<DoubleArray>>): Triple<Double, Double, Int>? {
            if (a <= 1e-9) return null
            val ready = tracks.mapNotNull { steps(a, b, w, h, it) }
            if (ready.size < MIN_TRACKS_FOR_FOCAL) return null
            val fRef = (w / 2.0) / tan(Math.toRadians(REF_FOV / 2))
            val share = ready.map { speedShare(it, fRef).second }
            if (share.maxOrNull()!! - share.minOrNull()!! < MIN_SHARE_SPREAD) return null
            fun q(f: Double) = slope(share.indices.map { share[it] to speedShare(ready[it], f).first })
            var lo = 0.15 * w; var hi = 15.0 * w
            val qLo = q(lo) ?: return null; val qHi = q(hi) ?: return null
            if (qLo > 0 || qHi < 0) return null
            repeat(50) {
                val mid = sqrt(lo * hi)
                val qm = q(mid) ?: return null
                if (qm < 0) lo = mid else hi = mid
                if (hi / lo < 1.0005) return@repeat
            }
            val f = sqrt(lo * hi)
            return Triple(f, Math.toDegrees(2 * atan((w / 2.0) / f)), ready.size)
        }
    }

    val camHeightM get() = ADULT_M / a
    val horizonY get() = -b / a
    val fovDeg get() = Math.toDegrees(2 * atan((frameW / 2.0) / fPx))

    fun expectedPx(y: Double) = (a * y + b) * frameH

    /** Odamning bo'yi, metr (f ga bog'liq emas). */
    fun heightM(yFoot: Double, pixHpx: Double): Double? {
        val e = expectedPx(yFoot)
        return if (e > 1e-6 && pixHpx > 0) ADULT_M * pixHpx / e else null
    }

    /** Piksel -> (yon X m, chuqurlik R m). */
    fun groundXY(u: Double, v: Double): DoubleArray? {
        val dv = v / frameH - horizonY
        if (dv < MIN_V_GAP) return null
        val dvPx = dv * frameH
        return doubleArrayOf((u - frameW / 2.0) * camHeightM / dvPx, fPx * camHeightM / dvPx)
    }

    /** Yer bo'ylab masofa (m) va chuqurlik ulushi (0 = butunlay yon harakat). */
    fun distanceM(u1: Double, v1: Double, u2: Double, v2: Double): Pair<Double, Double>? {
        val p1 = groundXY(u1, v1) ?: return null; val p2 = groundXY(u2, v2) ?: return null
        val dx = p2[0] - p1[0]; val dr = p2[1] - p1[1]
        val d = hypot(dx, dr)
        return if (d <= 0) 0.0 to 0.0 else d to abs(dr) / (abs(dx) + abs(dr))
    }
}
