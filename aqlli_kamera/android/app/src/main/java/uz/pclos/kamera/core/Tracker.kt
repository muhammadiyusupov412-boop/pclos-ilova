package uz.pclos.kamera.core

/**
 * Yengil ko'p obyektli kuzatuvchi (SORT g'oyasi asosida, Kalman o'rniga tezlik bilan bashorat).
 * Piyodalar va transport alohida guruhda moslashtiriladi.
 */
class Track(val id: Int, var box: Box, cls: Int, var lastFrame: Int) {
    var vx = 0f
    var vy = 0f
    var hits = 1
    val classVotes = HashMap<Int, Int>().apply { put(cls, 1) }
    var riderVotes = 0  // velosiped/mototsikl ustidagi odam bo'lib ko'ringan kadrlar soni
    var personVotes = 0

    /** Tashqi ko'rinish imzosi (qayta tanish uchun, [Appearance]). */
    var appearance: FloatArray? = null

    /** Ovozlar teng bo'lsa eng kichik sinf yutadi (natija HashMap tartibiga bog'liq bo'lmasin). */
    val cls: Int get() = classVotes.entries.maxWithOrNull(compareBy<Map.Entry<Int, Int>> { it.value }.thenByDescending { it.key })!!.key
    val isPerson get() = cls == Coco.PERSON
    /** Velosiped yoki mototsikl haydovchisi (piyoda hisoblanmaydi). */
    val isRider get() = isPerson && personVotes > 0 && riderVotes * 2 > personVotes
    val foot get() = Pt(box.cx, box.y2)

    fun predicted(frame: Int): Box {
        val dt = (frame - lastFrame).toFloat()
        return box.shift(vx * dt, vy * dt)
    }
}

/**
 * Kuzatuvchi. Moslashtirish: Venger usuli (optimal juftlash) + geometriya va tashqi ko'rinish
 * (rang imzosi) bali. Python nusxasida o'lchangan: olomon sahnasida trek bo'linishi ~2 barobar kam
 * (24 -> 14 trek). Imzo berilmasa faqat geometriya ishlatiladi.
 */
class Tracker(
    private val iouThreshold: Float = 0.25f,
    private val maxAgeFrames: Int = 30,
    private val minHits: Int = 3,
    private val appWeight: Float = 0.35f,
) {
    private var nextId = 1
    val tracks = ArrayList<Track>()

    /** Kadrdagi aniqlashlar bilan yangilaydi. [sigs] - har aniqlashning rang imzosi (bo'lmasa null). Qaytaradi: o'chirilgan treklar. */
    fun update(dets: List<Detection>, frame: Int, sigs: List<FloatArray?>? = null): List<Track> {
        val assign = assign(dets, frame, sigs)
        val matched = HashSet<Int>()
        for ((ti, di) in assign.withIndex()) {
            if (di < 0) continue
            matched.add(di)
            val t = tracks[ti]; val d = dets[di]
            val dt = maxOf(1, frame - t.lastFrame).toFloat()
            val nvx = (d.box.cx - t.box.cx) / dt
            val nvy = (d.box.y2 - t.box.y2) / dt
            t.vx = 0.6f * t.vx + 0.4f * nvx
            t.vy = 0.6f * t.vy + 0.4f * nvy
            t.box = d.box
            t.lastFrame = frame
            t.hits++
            t.classVotes[d.cls] = (t.classVotes[d.cls] ?: 0) + 1
            sigs?.getOrNull(di)?.let { t.appearance = Appearance.blend(t.appearance, it) }
        }
        for (di in dets.indices) {
            if (di in matched) continue
            val d = dets[di]
            tracks.add(Track(nextId++, d.box, d.cls, frame).also { it.appearance = sigs?.getOrNull(di) })
        }
        // haydovchilarni belgilash: odamning oyog'i velosiped/mototsikl qutisi ichida
        val twoWheelers = dets.filter { it.cls == Coco.BICYCLE || it.cls == Coco.MOTORCYCLE }
        for (t in tracks) {
            if (t.lastFrame != frame || !t.isPerson) continue
            t.personVotes++
            val f = t.foot
            if (twoWheelers.any { it.box.expand(0.3f).contains(f.x, f.y) || it.box.iou(t.box) > 0.2f }) t.riderVotes++
        }
        // imzo bo'lsa trek uzoqroq saqlanadi: to'silib qolgan odam qayta tanilishi uchun
        val limit = if (sigs != null) maxOf(maxAgeFrames, maxAgeFrames * 3 / 2) else maxAgeFrames
        val dead = tracks.filter { frame - it.lastFrame > limit }
        tracks.removeAll(dead.toSet())
        return dead
    }

    private fun assign(dets: List<Detection>, frame: Int, sigs: List<FloatArray?>?): IntArray {
        val out = IntArray(tracks.size) { -1 }
        if (tracks.isEmpty() || dets.isEmpty()) return out
        val w = if (sigs != null) appWeight else 0f
        val cost = Array(tracks.size) { DoubleArray(dets.size) { IMPOSSIBLE } }
        for ((ti, t) in tracks.withIndex()) {
            val p = t.predicted(frame)
            val diag = kotlin.math.sqrt(p.w * p.w + p.h * p.h)
            val missed = (frame - t.lastFrame).coerceIn(0, 8)
            val reach = diag * (0.6f + 0.25f * missed)
            for ((di, d) in dets.withIndex()) {
                if ((d.cls == Coco.PERSON) != t.isPerson) continue
                val iou = p.iou(d.box)
                val dx = p.cx - d.box.cx; val dy = p.cy - d.box.cy
                val dist = kotlin.math.sqrt(dx * dx + dy * dy)
                if (iou <= 0f && dist > reach) continue
                val geo = maxOf(iou, if (reach > 0) (1f - dist / (reach + 1e-6f)) * 0.5f else 0f)
                val sim = maxOf(0f, Appearance.similarity(t.appearance, sigs?.getOrNull(di)))
                val score = (1f - w) * geo + w * sim
                if (score >= MIN_SCORE) cost[ti][di] = 1.0 - score
            }
        }
        val a = Hungarian.solve(cost)
        for (ti in a.indices) if (a[ti] >= 0 && cost[ti][a[ti]] < 1.0 - MIN_SCORE) out[ti] = a[ti]
        return out
    }

    fun confirmed(t: Track) = t.hits >= minHits

    companion object {
        private const val MIN_SCORE = 0.02f
        private const val IMPOSSIBLE = 1_000_000.0
    }
}

/** Tashqi ko'rinish imzosi: kesma 6x9 to'rga kichraytirilib RGB vektor (162 o'lcham), L2 normallangan. */
object Appearance {
    const val GW = 6
    const val GH = 9

    /** [rgb] - GW*GH ta ARGB piksel (Android tomonda Bitmap dan olinadi). */
    fun fromPixels(rgb: IntArray): FloatArray? {
        if (rgb.size != GW * GH) return null
        val v = FloatArray(GW * GH * 3)
        for (i in rgb.indices) {
            val c = rgb[i]
            v[3 * i] = ((c shr 16) and 0xFF) / 255f
            v[3 * i + 1] = ((c shr 8) and 0xFF) / 255f
            v[3 * i + 2] = (c and 0xFF) / 255f
        }
        return normalize(v)
    }

    fun similarity(a: FloatArray?, b: FloatArray?): Float {
        if (a == null || b == null || a.size != b.size) return 0f
        var s = 0f
        for (i in a.indices) s += a[i] * b[i]
        return s
    }

    fun blend(old: FloatArray?, new: FloatArray?, alpha: Float = 0.35f): FloatArray? {
        if (new == null) return old
        if (old == null || old.size != new.size) return new.copyOf()
        return normalize(FloatArray(old.size) { (1 - alpha) * old[it] + alpha * new[it] })
    }

    private fun normalize(v: FloatArray): FloatArray? {
        var n = 0f
        for (x in v) n += x * x
        n = kotlin.math.sqrt(n)
        if (n <= 0f) return null
        for (i in v.indices) v[i] /= n
        return v
    }
}

/** Venger (Kuhn-Munkres) usuli: to'g'ri burchakli narx matritsasi, har qator uchun ustun indeksi (-1 bo'lishi mumkin). */
object Hungarian {
    fun solve(cost: Array<DoubleArray>): IntArray {
        val nr = cost.size
        if (nr == 0) return IntArray(0)
        val nc = cost[0].size
        val n = maxOf(nr, nc)
        val big = 1e9
        // kvadrat matritsa (qo'shimcha qator/ustunlar katta narx bilan)
        val a = Array(n + 1) { DoubleArray(n + 1) }
        for (i in 1..n) for (j in 1..n) a[i][j] = if (i <= nr && j <= nc) cost[i - 1][j - 1] else big
        val u = DoubleArray(n + 1); val v = DoubleArray(n + 1)
        val p = IntArray(n + 1); val way = IntArray(n + 1)
        for (i in 1..n) {
            p[0] = i
            var j0 = 0
            val minv = DoubleArray(n + 1) { Double.MAX_VALUE }
            val used = BooleanArray(n + 1)
            do {
                used[j0] = true
                val i0 = p[j0]
                var delta = Double.MAX_VALUE
                var j1 = 0
                for (j in 1..n) if (!used[j]) {
                    val cur = a[i0][j] - u[i0] - v[j]
                    if (cur < minv[j]) { minv[j] = cur; way[j] = j0 }
                    if (minv[j] < delta) { delta = minv[j]; j1 = j }
                }
                for (j in 0..n) if (used[j]) { u[p[j]] += delta; v[j] -= delta } else minv[j] -= delta
                j0 = j1
            } while (p[j0] != 0)
            do { val j1 = way[j0]; p[j0] = p[j1]; j0 = j1 } while (j0 != 0)
        }
        val res = IntArray(nr) { -1 }
        for (j in 1..n) if (p[j] in 1..nr && j <= nc) res[p[j] - 1] = j - 1
        return res
    }
}
