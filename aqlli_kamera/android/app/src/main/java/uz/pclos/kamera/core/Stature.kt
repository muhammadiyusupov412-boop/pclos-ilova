package uz.pclos.kamera.core

/**
 * Bo'y (stature) orqali yosh: modelga bog'liq emas, sahna geometriyasidan.
 *
 * Kamera qo'zg'almas va odamlar tekis yerda yursa, bo'yi H bo'lgan odamning normallangan piksel
 * balandligi oyoq qatoriga chiziqli bog'liq: h(y) = a*y + b (1.70 m kattalar uchun).
 * Chiziq kuzatilgan piyodalarning o'zidan moslanadi (kalibrlash kerak emas).
 * nisbat = kuzatilgan / kutilgan; 0.86 dan past (~1.46 m) - bola.
 *
 * Python nusxasidan (chorraha-py, stature.py) ko'chirildi, o'lchovlari o'sha yerda:
 *  - 0.86 chegarasi: aniqlik ~99 %, to'liqlik ~76 % (30 simulyatsiya);
 *  - usul B (ufq trek ichidan): kamera balandligi xatosi 0.4-0.8 % (usul A: 2.4-3.1 %).
 * Cheklov: o'smir (1.55 m dan baland) va keksa odamni bo'ydan ajratib bo'lmaydi.
 */
class StaturePrior(var childRatio: Float = CHILD_RATIO, private val minTracks: Int = MIN_TRACKS) {
    companion object {
        const val CHILD_RATIO = 0.86f
        const val TALL_RATIO = 1.18f
        const val MIN_TRACKS = 12
        const val MIN_Y_SPAN = 0.18
        const val MAX_RESIDUAL = 0.22
        const val MAX_CHILD_SHARE = 0.40
        const val MAX_TALL_SHARE = 0.25
        const val REFIT_MIN = 6
        const val SMOOTH_WIN = 9
        const val MIN_H_RATIO = 1.30
        const val MIN_HORIZON_TRACKS = 3
        const val MIN_TRACK_OBS = 6
        /** Bir trekdan saqlanadigan eng ko'p kuzatuv (xotira uchun). */
        const val MAX_OBS_PER_TRACK = 120
        /** Jami treklar soni chegarasi (eng eskilari tashlanadi). */
        const val MAX_TRACKS = 3000

        fun median(xs: List<Double>): Double {
            val s = xs.sorted(); val n = s.size
            return if (n % 2 == 1) s[n / 2] else (s[n / 2 - 1] + s[n / 2]) / 2
        }

        fun smooth(v: List<Double>, win: Int): List<Double> {
            val n = v.size
            if (n < 3 || win < 2) return v
            val k = win / 2
            return List(n) { i ->
                val lo = maxOf(0, i - k); val hi = minOf(n, i + k + 1)
                var s = 0.0; for (j in lo until hi) s += v[j]; s / (hi - lo)
            }
        }
    }

    data class Verdict(val ratio: Double, val age: String?, val reliable: Boolean, val reason: String = "")

    private val obs = LinkedHashMap<Int, ArrayList<DoubleArray>>()  // trek -> [y, h]
    var a: Double? = null; private set
    var b: Double? = null; private set
    var fitQuality = Double.NaN; private set
    var nTracks = 0; private set
    var suspect = false; private set
    var suspectReason = ""; private set
    var fitMethod = ""; private set

    /** Normallangan (0..1) oyoq y va balandlik. clipped=true - kadr chetiga tegib turibdi, ishlatilmaydi. */
    fun observe(trackId: Int, yFoot: Float, pixH: Float, clipped: Boolean) {
        if (clipped || pixH <= 0f) return
        val l = obs.getOrPut(trackId) {
            if (obs.size >= MAX_TRACKS) obs.remove(obs.keys.first())
            ArrayList()
        }
        if (l.size >= MAX_OBS_PER_TRACK) {
            // siyraklashtirish: har ikkinchisini qoldiramiz (yo'lning butun uzunligi saqlanadi)
            val keep = l.filterIndexed { i, _ -> i % 2 == 0 }
            l.clear(); l.addAll(keep)
        }
        l.add(doubleArrayOf(yFoot.toDouble(), pixH.toDouble()))
    }

    /** Moslash uchun oxirgi shuncha trek ishlatiladi (hisob tez bo'lishi uchun). */
    private fun recent() = obs.values.toList().takeLast(400)

    private fun points(): List<Pair<Double, Double>> = recent().filter { it.size >= 2 }
        .map { o -> median(o.map { it[0] }) to median(o.map { it[1] }) }

    private fun siegel(pts: List<Pair<Double, Double>>): Pair<Double, Double> {
        val slopes = ArrayList<Double>()
        for ((i, p) in pts.withIndex()) {
            val ind = pts.withIndex().filter { (j, q) -> j != i && q.first != p.first }
                .map { (_, q) -> (q.second - p.second) / (q.first - p.first) }
            if (ind.isNotEmpty()) slopes.add(median(ind))
        }
        if (slopes.isEmpty()) return 0.0 to median(pts.map { it.second })
        val a = median(slopes)
        return a to median(pts.map { it.second - a * it.first })
    }

    private fun horizonOf(o: List<DoubleArray>): Double? {
        if (o.size < MIN_TRACK_OBS) return null
        val ys = smooth(o.map { it[0] }, SMOOTH_WIN)
        val hs = smooth(o.map { it[1] }, SMOOTH_WIN)
        val sol = ArrayList<Double>()
        val n = ys.size
        // juftliklar soni ko'p bo'lsa qadam bilan (hisob tez bo'lishi uchun)
        val stride = maxOf(1, n / 40)
        var i = 0
        while (i < n) {
            var j = i + 1
            while (j < n) {
                val h1 = hs[i]; val h2 = hs[j]
                if (h1 > 0 && h2 > 0 && maxOf(h1, h2) / minOf(h1, h2) >= MIN_H_RATIO) {
                    val d = h2 - h1
                    if (kotlin.math.abs(d) > 1e-9) sol.add((ys[i] * h2 - ys[j] * h1) / d)
                }
                j += stride
            }
            i += stride
        }
        return if (sol.size >= 3) median(sol) else null
    }

    private fun fitWithin(): Pair<Double, Double>? {
        val y0s = recent().mapNotNull { horizonOf(it) }
        if (y0s.size < MIN_HORIZON_TRACKS) return null
        val y0 = median(y0s)
        val aList = ArrayList<Double>()
        for (o in recent()) {
            if (o.size < 2) continue
            val ys = smooth(o.map { it[0] }, SMOOTH_WIN)
            val hs = smooth(o.map { it[1] }, SMOOTH_WIN)
            val v = ys.indices.filter { ys[it] - y0 > 1e-6 && hs[it] > 0 }.map { hs[it] / (ys[it] - y0) }
            if (v.isNotEmpty()) aList.add(median(v))
        }
        if (aList.size < MIN_HORIZON_TRACKS) return null
        var a = median(aList)
        repeat(2) {
            val rest = aList.filter { it / a > childRatio && it / a <= TALL_RATIO }
            if (rest.size < maxOf(MIN_HORIZON_TRACKS, aList.size / 2)) return@repeat
            a = median(rest)
        }
        if (a <= 1e-9) return null
        return a to -a * y0
    }

    /** Chiziqni moslaydi. Ishonchli bo'lsa true. */
    fun fit(): Boolean {
        val pts = points()
        nTracks = pts.size
        a = null; b = null; fitQuality = Double.NaN; suspect = false; suspectReason = ""
        if (pts.size < minTracks) return false
        var aa: Double; var bb: Double
        val within = fitWithin()
        if (within != null && pts.none { within.first * it.first + within.second <= 1e-6 }) {
            aa = within.first; bb = within.second; fitMethod = "trek-ichi"
        } else {
            val ys = pts.map { it.first }
            if ((ys.maxOrNull()!! - ys.minOrNull()!!) < MIN_Y_SPAN) return false
            val s = siegel(pts); aa = s.first; bb = s.second; fitMethod = "siegel"
            if (pts.any { aa * it.first + bb <= 1e-6 }) return false
            var adults = pts
            for (k in 0 until 3) {
                val rest = adults.filter { val r = it.second / (aa * it.first + bb); r > childRatio && r <= TALL_RATIO }
                if (rest.size < maxOf(REFIT_MIN, pts.size / 2) || rest.size == adults.size) break
                val s2 = siegel(rest)
                if (pts.any { s2.first * it.first + s2.second <= 1e-6 }) break
                aa = s2.first; bb = s2.second; adults = rest
            }
        }
        fitQuality = median(pts.map { kotlin.math.abs(it.second - (aa * it.first + bb)) / (aa * it.first + bb) })
        a = aa; b = bb
        val ratios = pts.map { it.second / (aa * it.first + bb) }
        val childShare = ratios.count { it <= childRatio }.toDouble() / pts.size
        val tallShare = ratios.count { it > TALL_RATIO }.toDouble() / pts.size
        if (childShare > MAX_CHILD_SHARE) { suspect = true; suspectReason = "kuzatilganlarning ${(childShare * 100).toInt()}% i chegaradan past" }
        else if (tallShare > MAX_TALL_SHARE) { suspect = true; suspectReason = "kuzatilganlarning ${(tallShare * 100).toInt()}% i haddan baland" }
        return ready
    }

    val ready get() = a != null && b != null && !fitQuality.isNaN() && fitQuality <= MAX_RESIDUAL && !suspect

    fun expected(yFoot: Double): Double? {
        val aa = a ?: return null; val bb = b ?: return null
        val v = aa * yFoot + bb
        return if (v > 1e-6) v else null
    }

    fun verdict(yFoot: Double, pixH: Double): Verdict {
        if (!ready) return Verdict(Double.NaN, null, false, if (suspect) suspectReason else "chiziq moslanmadi (treklar=$nTracks)")
        val e = expected(yFoot) ?: return Verdict(Double.NaN, null, false, "kutilgan balandlik musbat emas")
        val r = pixH / e
        if (r > TALL_RATIO) return Verdict(r, null, false, "juda baland")
        return Verdict(r, if (r <= childRatio) "bola" else "kattalar", true)
    }

    /** Trek bo'yicha: barcha kuzatuvlarining medianasi. */
    fun verdictFor(trackId: Int): Verdict {
        val o = obs[trackId]
        if (o.isNullOrEmpty()) return Verdict(Double.NaN, null, false, "kuzatuv yo'q")
        return verdict(median(o.map { it[0] }), median(o.map { it[1] }))
    }
}
