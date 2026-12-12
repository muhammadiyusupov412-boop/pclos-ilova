package uz.pclos.kamera.core

import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Ko'pburchak zona (nisbiy koordinatalar 0..1). */
data class Zone(val name: String, var pts: List<Pt>, val kind: Kind) {
    enum class Kind { CROSSWALK, WAIT }

    val ready get() = pts.size >= 3

    fun contains(p: Pt): Boolean {
        if (!ready) return false
        var inside = false
        var j = pts.size - 1
        for (i in pts.indices) {
            val a = pts[i]; val b = pts[j]
            if ((a.y > p.y) != (b.y > p.y) && p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y + 1e-9f) + a.x) inside = !inside
            j = i
        }
        return inside
    }
}

/** Tajriba o'lchovlari uchun sozlamalar. */
data class StudySetup(
    val crosswalk: Zone? = null,
    val waits: List<Zone> = emptyList(),
    /** Transport tezligi: ikki chiziq va ular orasidagi masofa (m). */
    val speedA: CountLine? = null,
    val speedB: CountLine? = null,
    val speedDistM: Float? = null,
    /** Piyodalar o'tish joyining uzunligi (m) - piyoda tezligi uchun. */
    val crosswalkLengthM: Float? = null,
    /** PET chegarasi, soniya: shundan kichik bo'lsa xavfli holat deb yoziladi. */
    val petThresholdS: Float = 3f,
)

private const val MAX_GROUND_SAMPLES = 400_000
private const val MIN_PATH_M = 1.0
private const val MAX_WALK_MS = 4.0
private const val STANDING_MS = 0.25
private const val SLOW_WALKER_MS = 1.0

fun percentile(xs: List<Double>, p: Double): Double? {
    if (xs.isEmpty()) return null
    val s = xs.sorted()
    val r = p / 100.0 * (s.size - 1)
    val lo = kotlin.math.floor(r).toInt(); val hi = kotlin.math.ceil(r).toInt()
    return s[lo] + (s[hi] - s[lo]) * (r - lo)
}

/**
 * Piyoda kutish vaqti, o'tish vaqti va tezligi, transport tezligi va piyoda-transport
 * to'qnashuv xavfi (PET - post-encroachment time) ni o'lchaydi.
 */
class StudyMetrics(
    private val setup: StudySetup,
    private val dir: File,
    private val intervalOf: (Long) -> Long,
    private val attrOf: (Int) -> Pair<String, String>? = { null },
) {
    private class PedState {
        var waitStart: Long? = null
        var lastWait: Long = 0
        var crossEnter: Long? = null
        var crossLast: Long = 0
        var waitS: Double = 0.0
        var done = false
    }

    private val tsFmt = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US)
    private val peds = HashMap<Int, PedState>()
    private val vehInCross = HashMap<Int, Boolean>()
    private val pedInCross = HashSet<Int>()
    private val speedA = setup.speedA?.let { LineCounter(it) }
    private val speedB = setup.speedB?.let { LineCounter(it) }
    private val speedTimes = HashMap<Int, LongArray>()

    // natijalar
    val waits = ArrayList<Double>()
    val crossTimes = ArrayList<Double>()
    val walkSpeeds = ArrayList<Double>()
    val vehSpeeds = ArrayList<Double>()
    val pets = ArrayList<Double>()
    private val perInterval = java.util.TreeMap<Long, HashMap<String, MutableList<Double>>>()

    private val crossFile = File(dir, "piyoda_otish.csv")
    private val speedFile = File(dir, "transport_tezlik.csv")
    private val conflictFile = File(dir, "konfliktlar.csv")

    init {
        dir.mkdirs()
        if (setup.crosswalk?.ready == true) {
            if (!crossFile.exists()) crossFile.writeText("﻿vaqt,trek_id,yosh_guruhi,jins,kutish_s,otish_s,tezlik_m_s\n")
        }
        if (!conflictFile.exists()) conflictFile.writeText("﻿vaqt,piyoda_trek,yosh_guruhi,jins,transport_trek,transport_turi,PET_s,kim_oldin_otdi,xavf,x_nisbiy,y_nisbiy,otish_joyida\n")
        if (speedA != null && speedB != null && (setup.speedDistM ?: 0f) > 0f && !speedFile.exists()) {
            speedFile.writeText("﻿vaqt,trek_id,turi,tezlik_km_soat\n")
        }
    }

    private fun stat(t: Long, key: String, v: Double) {
        perInterval.getOrPut(intervalOf(t)) { HashMap() }.getOrPut(key) { ArrayList() }.add(v)
    }

    private fun f1(v: Double) = "%.2f".format(Locale.US, v)

    /** Kadrdagi tasdiqlangan treklar bilan yangilash (oyoq nuqtasi nisbiy koordinatada). */
    fun update(tracks: List<Track>, w: Int, h: Int, now: Long) {
        val cw = setup.crosswalk?.takeIf { it.ready }
        for (t in tracks) {
            if (t.isRider) continue
            recordPath(t, now)
            val p = Pt(t.foot.x / w, t.foot.y / h)
            if (t.isPerson) {
                if (cw != null) updatePed(t.id, p, now, cw)
            } else {
                if (cw != null) updateVeh(t, p, now, cw)
                updateSpeed(t, p, now)
            }
        }
        updateConflicts(tracks, w, h, now)
    }

    private fun updatePed(id: Int, p: Pt, now: Long, cw: Zone) {
        val s = peds.getOrPut(id) { PedState() }
        if (s.done) return
        val inWait = setup.waits.any { it.ready && it.contains(p) }
        val inCross = cw.contains(p)
        if (inWait && !inCross) {
            if (s.waitStart == null) s.waitStart = now
            s.lastWait = now
        } else if (!inCross && s.crossEnter == null && s.waitStart != null && now - s.lastWait > 1500) {
            s.waitStart = null  // kutish joyidan o'tmasdan ketdi
        }
        if (inCross) {
            if (s.crossEnter == null) {
                s.crossEnter = now
                s.waitS = s.waitStart?.let { (now - it) / 1000.0 } ?: 0.0
                pedInCross.add(id)
            }
            s.crossLast = now
        } else if (s.crossEnter != null && now - s.crossLast > 700) {
            finishCrossing(id, s)
        }
    }

    private fun finishCrossing(id: Int, s: PedState) {
        val enter = s.crossEnter ?: return
        s.done = true
        pedInCross.remove(id)
        val dur = (s.crossLast - enter) / 1000.0
        if (dur < 1.0) return  // zonani chetidan qisqa tegib o'tgan
        val (age, gender) = attrOf(id) ?: ("noaniq" to "noaniq")
        val L = setup.crosswalkLengthM
        val v = if (L != null && L > 0) L / dur else null
        waits += s.waitS; crossTimes += dur
        stat(enter, "kutish", s.waitS); stat(enter, "otish", dur)
        if (v != null && v in 0.2..4.0) { walkSpeeds += v; stat(enter, "tezlik", v) }
        crossFile.appendText(listOf(tsFmt.format(Date(enter)), id, age, gender, f1(s.waitS), f1(dur), v?.let { f1(it) } ?: "").joinToString(",") + "\n")
    }

    private fun updateVeh(t: Track, p: Pt, now: Long, cw: Zone) {
        vehInCross[t.id] = cw.contains(p)
    }


    // ---------------- Konflikt nuqtalari (trayektoriyaga asoslangan PET) ----------------
    // Piyodaning oyoq nuqtasi transportning "yer izi" (qutining pastki qismi) ichiga tushgan joy
    // konflikt nuqtasi hisoblanadi. PET = bir xil joydan birinchisi chiqib, ikkinchisi kelguncha vaqt.

    private class PMark(val t: Long, val p: Pt)
    private class VMark(val t: Long, val x1: Float, val y1: Float, val x2: Float, val y2: Float, val moving: Boolean) {
        fun contains(p: Pt) = p.x in x1..x2 && p.y in y1..y2
    }

    /** Bitta piyoda-transport juftligi uchun eng xavfli (eng kichik PET) holat. */
    class ConflictPoint(val pid: Int, val vid: Int, val cls: Int) {
        var t = 0L; var pet = Double.MAX_VALUE; var x = 0f; var y = 0f; var order = ""; var last = 0L
        var age = "noaniq"; var gender = "noaniq"; var inCrosswalk = false
        val risk get() = when { pet < 1.0 -> "yuqori"; pet < 2.0 -> "o'rta"; else -> "past" }
    }

    /** Trayektoriya (grafik uchun): nisbiy x,y juftliklari. */
    class Path(val person: Boolean, val pts: FloatArray)

    private val windowMs get() = (setup.petThresholdS * 1000).toLong()
    private val pedHist = HashMap<Int, ArrayDeque<PMark>>()
    private val vehHist = HashMap<Int, ArrayDeque<VMark>>()
    private val vehCls = HashMap<Int, Int>()
    private val activePairs = HashMap<Long, ConflictPoint>()
    val conflicts = ArrayList<ConflictPoint>()
    val paths = ArrayList<Path>()
    private val livePaths = HashMap<Int, Pair<Boolean, ArrayList<Float>>>()
    private var pathPoints = 0
    private val maxPathPoints = 400_000

    /** Transportning yerga tegib turgan qismi: qutining pastki 30 %. */
    private fun footprint(t: Track, w: Int, h: Int, now: Long, moving: Boolean): VMark {
        val b = t.box
        return VMark(now, b.x1 / w, (b.y2 - 0.3f * b.h) / h, b.x2 / w, b.y2 / h, moving)
    }

    private fun updateConflicts(tracks: List<Track>, w: Int, h: Int, now: Long) {
        val cw = setup.crosswalk?.takeIf { it.ready }
        val peds = tracks.filter { it.isPerson && !it.isRider }
        val vehs = tracks.filter { !it.isPerson }
        // 1) piyoda hozir transport avval bo'lgan joyda (transport oldin o'tgan)
        for (t in peds) {
            val p = Pt(t.foot.x / w, t.foot.y / h)
            for ((vid, hist) in vehHist) for (m in hist) {
                if (m.moving && now > m.t && m.contains(p)) touch(t.id, vid, (now - m.t) / 1000.0, p, "transport", now, cw)
            }
            pedHist.getOrPut(t.id) { ArrayDeque() }.addLast(PMark(now, p))
            addPathPoint(t.id, true, p)
        }
        // 2) transport hozir piyoda avval (yoki shu kadrda) bo'lgan joyda
        for (t in vehs) {
            vehCls[t.id] = t.cls
            val hist = vehHist.getOrPut(t.id) { ArrayDeque() }
            val prev = hist.firstOrNull { now - it.t >= 700 }
            val cx = (t.box.cx / w); val cy = t.box.y2 / h
            val moving = prev == null || kotlin.math.hypot((cx - (prev.x1 + prev.x2) / 2).toDouble(), (cy - prev.y2).toDouble()) /
                ((now - prev.t) / 1000.0) > 0.015
            val fp = footprint(t, w, h, now, moving)
            if (moving) for ((pid, ph) in pedHist) for (m in ph) {
                if (now >= m.t && fp.contains(m.p)) touch(pid, t.id, (now - m.t) / 1000.0, m.p, if (now == m.t) "bir vaqtda" else "piyoda", now, cw)
            }
            hist.addLast(fp)
            addPathPoint(t.id, false, Pt(cx, cy))
        }
        // eskilarini tozalash
        for (d in pedHist.values) while (d.isNotEmpty() && now - d.first().t > windowMs) d.removeFirst()
        for (d in vehHist.values) while (d.isNotEmpty() && now - d.first().t > windowMs + 1000) d.removeFirst()
        val stale = activePairs.filterValues { now - it.last > windowMs + 1000 }.keys
        for (k in stale) finishPair(k)
    }

    private fun touch(pid: Int, vid: Int, pet: Double, p: Pt, first: String, now: Long, cw: Zone?) {
        if (pet > setup.petThresholdS) return
        val key = (pid.toLong() shl 32) or (vid.toLong() and 0xffffffffL)
        val c = activePairs.getOrPut(key) { ConflictPoint(pid, vid, vehCls[vid] ?: Coco.CAR) }
        c.last = now
        if (pet < c.pet) {
            c.pet = pet; c.t = now; c.x = p.x; c.y = p.y; c.inCrosswalk = cw?.contains(p) ?: false
            c.order = when (first) { "transport" -> "transport oldin"; "piyoda" -> "piyoda oldin"; else -> "bir vaqtda" }
        }
    }

    private fun finishPair(key: Long) {
        val c = activePairs.remove(key) ?: return
        attrOf(c.pid)?.let { c.age = it.first; c.gender = it.second }
        conflicts += c
        pets += c.pet; stat(c.t, "pet", c.pet)
        conflictFile.appendText(listOf(tsFmt.format(Date(c.t)), c.pid, c.age, c.gender, c.vid, Coco.vehicleName(c.cls),
            f1(c.pet), c.order, c.risk, "%.4f".format(Locale.US, c.x), "%.4f".format(Locale.US, c.y),
            if (setup.crosswalk?.ready == true) (if (c.inCrosswalk) "ha" else "yo'q") else "").joinToString(",") + "\n")
    }

    private fun addPathPoint(id: Int, person: Boolean, p: Pt) {
        val lp = livePaths.getOrPut(id) { person to ArrayList() }.second
        val n = lp.size
        if (n >= 2 && kotlin.math.hypot((p.x - lp[n - 2]).toDouble(), (p.y - lp[n - 1]).toDouble()) < 0.01) return
        lp.add(p.x); lp.add(p.y)
    }

    private fun closePath(id: Int) {
        val (person, lp) = livePaths.remove(id) ?: return
        if (lp.size < 4 || pathPoints + lp.size / 2 > maxPathPoints) return
        pathPoints += lp.size / 2
        paths += Path(person, lp.toFloatArray())
    }

    private fun forgetConflicts(id: Int) {
        pedHist.remove(id); vehHist.remove(id)
        activePairs.keys.filter { (it shr 32).toInt() == id || it.toInt() == id }.forEach { finishPair(it) }
        vehCls.remove(id)
        closePath(id)
    }

    private fun updateSpeed(t: Track, p: Pt, now: Long) {
        val a = speedA ?: return; val b = speedB ?: return
        val d = setup.speedDistM ?: return
        if (d <= 0f) return
        val arr = speedTimes.getOrPut(t.id) { longArrayOf(0, 0, 0) }
        if (a.update(t.id, p) != null) arr[0] = now
        if (b.update(t.id, p) != null) arr[1] = now
        if (arr[0] > 0 && arr[1] > 0 && arr[2] == 0L) {
            arr[2] = 1
            val dt = kotlin.math.abs(arr[1] - arr[0]) / 1000.0
            if (dt <= 0.05) return
            val kmh = d / dt * 3.6
            if (kmh !in 2.0..160.0) return
            vehSpeeds += kmh; stat(now, "vtezlik", kmh)
            speedFile.appendText(listOf(tsFmt.format(Date(now)), t.id, Coco.vehicleName(t.cls), "%.1f".format(Locale.US, kmh)).joinToString(",") + "\n")
        }
    }

    // ---------------- Yer tekisligi: bo'y (m), yurish tezligi (m/s), transport tezligi ----------------
    // Piksel yo'llar saqlanadi; sessiya oxirida bo'y chizig'idan yer tekisligi quriladi va metrga o'tkaziladi.

    private val gpaths = HashMap<Int, ArrayList<DoubleArray>>()  // [t_s, u_px, v_px, h_px]
    private val gIsPerson = HashMap<Int, Boolean>()
    private var gSamples = 0
    private val countedPeds = LinkedHashMap<Int, Triple<Long, String, String>>()  // trek -> (vaqt, yosh, jins)
    private val countedVehs = LinkedHashMap<Int, Pair<Long, Int>>()                // trek -> (vaqt, sinf)
    var ground: GroundPlane? = null; private set
    var groundNote = ""
    val heightsM = ArrayList<Double>()
    val freeSpeeds = ArrayList<Double>()
    val groundVehKmh = ArrayList<Double>()
    private var slowCount = 0
    private var pedWithSpeed = 0
    private val pathsM = ArrayList<Double>()
    private val depthShares = ArrayList<Double>()

    private fun recordPath(t: Track, now: Long) {
        if (gSamples >= MAX_GROUND_SAMPLES) return
        gpaths.getOrPut(t.id) { ArrayList() }.add(doubleArrayOf(now / 1000.0, t.foot.x.toDouble(), t.foot.y.toDouble(), t.box.h.toDouble()))
        gIsPerson[t.id] = t.isPerson
        gSamples++
    }

    fun onPedestrianCounted(id: Int, t: Long, age: String, gender: String) { countedPeds[id] = Triple(t, age, gender) }
    fun onVehicleCounted(id: Int, t: Long, cls: Int) { countedVehs[id] = t to cls }

    /** Yer bo'ylab qadamlar: [dt, masofa_m, |dX|, |dR|]. */
    private fun stepsM(gp: GroundPlane, path: List<DoubleArray>): List<DoubleArray> {
        val out = ArrayList<DoubleArray>()
        var prev: DoubleArray? = null  // [t, X, R]
        for (p in path) {
            val cur = gp.groundXY(p[1], p[2])
            if (cur == null) { prev = null; continue }
            if (prev != null && p[0] > prev[0]) {
                val dx = cur[0] - prev[1]; val dr = cur[1] - prev[2]
                out.add(doubleArrayOf(p[0] - prev[0], kotlin.math.hypot(dx, dr), kotlin.math.abs(dx), kotlin.math.abs(dr)))
            }
            prev = doubleArrayOf(p[0], cur[0], cur[1])
        }
        return out
    }

    /**
     * Bo'y chizig'idan yer tekisligini quradi va sanalgan piyodalar uchun bo'y (m) va erkin yurish tezligini (m/s),
     * transport uchun tezlikni (km/soat) hisoblaydi; piyoda_yurish.csv va transport_tezlik_yer.csv ni yozadi.
     * [known] - [x1, y1, x2, y2] (0..1) va metr. Qaytaradi: trek -> (bo'y m, tezlik m/s).
     */
    fun finalizeGround(sp: StaturePrior, w: Int, h: Int, known: FloatArray?): Map<Int, Pair<Double?, Double?>> {
        val a = sp.a ?: return emptyMap(); val b = sp.b ?: return emptyMap()
        var f: Double? = null
        var source = ""
        if (known != null && known.size >= 5 && known[4] > 0f) {
            f = GroundPlane.focalFromKnownDistance(a, b, w, h, known[0].toDouble() * w, known[1].toDouble() * h,
                known[2].toDouble() * w, known[3].toDouble() * h, known[4].toDouble())
            source = if (f != null) "ma'lum masofadan" else ""
            if (f == null) groundNote = "ma'lum masofadan fokus yechilmadi (nuqtalar bir xil chuqurlikdami?); "
        }
        if (f == null) {
            val tr = gpaths.filter { gIsPerson[it.key] == true && it.value.size >= 12 }.values.map { p -> p.map { doubleArrayOf(it[0], it[1], it[2]) } }
            GroundPlane.focalFromTracks(a, b, w, h, tr)?.let { f = it.first; source = "${it.third} piyodadan yechildi" }
        }
        val gp = GroundPlane.fromLine(a, b, w, h, fPx = f, fSource = if (f != null) source else "65° taxmini") ?: run {
            groundNote += "bo'y chizig'i yaroqsiz"; return emptyMap()
        }
        ground = gp
        groundNote += "kamera ${"%.1f".format(Locale.US, gp.camHeightM)} m, ko'rish burchagi ${"%.0f".format(Locale.US, gp.fovDeg)}°, fokus: ${gp.fSource}" +
            (if (f == null) " (kameraga qarab yurishdagi tezlik xato bo'lishi mumkin)" else "")
        val res = HashMap<Int, Pair<Double?, Double?>>()
        val pf = File(dir, "piyoda_yurish.csv")
        val sb = StringBuilder("﻿vaqt,trek_id,yosh_guruhi,jins,boy_m,yurish_tezligi_m_s,ortacha_tezlik_m_s,yol_m,chuqurlik_ulushi,sekin\n")
        for ((id, info) in countedPeds) {
            val path = gpaths[id] ?: continue
            if (path.size < 3) continue
            val hs = path.mapNotNull { gp.heightM(it[2] / h, it[3]) }
            val hm = if (hs.isNotEmpty()) StaturePrior.median(hs) else null
            hm?.let { heightsM += it }
            val st = stepsM(gp, path)
            val len = st.sumOf { it[1] }; val time = st.sumOf { it[0] }
            val xs = st.sumOf { it[2] }; val rs = st.sumOf { it[3] }
            var free: Double? = null; var avgS: Double? = null; var share: Double? = null
            if (time > 0 && len >= MIN_PATH_M && len / time in 0.0..MAX_WALK_MS) {
                avgS = len / time
                share = if (xs + rs > 0) rs / (xs + rs) else 0.0
                val moving = st.filter { it[0] > 0 && it[1] / it[0] >= STANDING_MS }.map { it[1] / it[0] }
                if (moving.isNotEmpty()) free = StaturePrior.median(moving).takeIf { it < MAX_WALK_MS }
                pathsM += len; depthShares += share
            }
            free?.let { freeSpeeds += it; pedWithSpeed++; if (it < SLOW_WALKER_MS) slowCount++ }
            res[id] = hm to (free ?: avgS)
            sb.append(listOf(tsFmt.format(Date(info.first)), id, info.second, info.third, hm?.let { "%.2f".format(Locale.US, it) } ?: "",
                free?.let { "%.2f".format(Locale.US, it) } ?: "", avgS?.let { "%.2f".format(Locale.US, it) } ?: "",
                if (avgS != null) "%.1f".format(Locale.US, len) else "", share?.let { "%.2f".format(Locale.US, it) } ?: "",
                if (free != null && free < SLOW_WALKER_MS) "ha" else "").joinToString(",")).append('\n')
        }
        pf.writeText(sb.toString())
        val vb = StringBuilder("﻿vaqt,trek_id,turi,tezlik_km_soat,yol_m\n")
        for ((id, info) in countedVehs) {
            val path = gpaths[id] ?: continue
            val st = stepsM(gp, path)
            val len = st.sumOf { it[1] }; val time = st.sumOf { it[0] }
            if (time <= 0 || len < MIN_PATH_M) continue
            val kmh = len / time * 3.6
            if (kmh <= 1.0 || kmh >= 200.0) continue
            groundVehKmh += kmh
            vb.append(listOf(tsFmt.format(Date(info.first)), id, Coco.vehicleName(info.second), "%.1f".format(Locale.US, kmh), "%.1f".format(Locale.US, len)).joinToString(",")).append('\n')
        }
        File(dir, "transport_tezlik_yer.csv").writeText(vb.toString())
        return res
    }

    private fun groundSummary(): List<Pair<String, String>> {
        val out = ArrayList<Pair<String, String>>()
        val gp = ground
        if (gp != null) {
            out += "kamera_balandligi_m" to "%.1f".format(Locale.US, gp.camHeightM)
            out += "kamera_korish_burchagi_daraja" to "%.1f".format(Locale.US, gp.fovDeg)
            out += "kamera_fokus_manbasi" to gp.fSource
            out += "piyoda_boyi_ortacha_m" to avg(heightsM)
            out += "piyoda_yurish_tezligi_ortacha_m_s (yer tekisligi)" to avg(freeSpeeds)
            out += "piyoda_yurish_tezligi_15%_m_s (yer tekisligi, HCM)" to pct(freeSpeeds, 15.0)
            if (pedWithSpeed > 0) out += "sekin_yuruvchilar_ulushi (<1.0 m/s)" to "%.0f%%".format(Locale.US, 100.0 * slowCount / pedWithSpeed)
            val v15 = percentile(freeSpeeds, 15.0)
            val w85 = percentile(pathsM, 85.0)
            if (v15 != null && v15 > 0 && w85 != null) {
                out += "otish_uzunligi_85%_m (yer tekisligi)" to "%.1f".format(Locale.US, w85)
                out += "HCM_piyoda_fazasi_s (uzunlik/15%-tezlik)" to "%.1f".format(Locale.US, w85 / v15)
            }
            if (depthShares.isNotEmpty()) out += "chuqurlik_ulushi_ortacha (0 = kalibrlashsiz aniq)" to avg(depthShares)
            out += "transport_tezligi_ortacha_km_soat (yer tekisligi)" to avg(groundVehKmh)
            out += "transport_tezligi_85%_km_soat (yer tekisligi, v85)" to pct(groundVehKmh, 85.0)
        }
        if (groundNote.isNotBlank()) out += "yer_tekisligi" to groundNote
        return out
    }

    fun forget(id: Int) {
        peds[id]?.let { if (!it.done && it.crossEnter != null) finishCrossing(id, it) }
        peds.remove(id); vehInCross.remove(id); pedInCross.remove(id)
        speedA?.forget(id); speedB?.forget(id); speedTimes.remove(id)
        forgetConflicts(id)
    }

    fun flush() {
        for ((id, s) in peds) if (!s.done && s.crossEnter != null) finishCrossing(id, s)
        activePairs.keys.toList().forEach { finishPair(it) }
        livePaths.keys.toList().forEach { closePath(it) }
        writeIntervals()
    }

    private fun avg(l: List<Double>?) = if (l.isNullOrEmpty()) "" else "%.2f".format(Locale.US, l.average())
    private fun pct(l: List<Double>?, p: Double) = l?.let { percentile(it, p) }?.let { "%.2f".format(Locale.US, it) } ?: ""

    fun writeIntervals() {
        if (perInterval.isEmpty()) return
        val sb = StringBuilder("﻿interval_boshi,kutish_ortacha_s,kutish_85%_s,otish_ortacha_s,piyoda_tezligi_ortacha_m_s,piyoda_tezligi_15%_m_s,transport_tezligi_ortacha_km_soat,transport_tezligi_85%_km_soat,konfliktlar_PET<3s,konfliktlar_PET<1s\n")
        for ((t, m) in perInterval) {
            sb.append(listOf(tsFmt.format(Date(t)), avg(m["kutish"]), pct(m["kutish"], 85.0), avg(m["otish"]),
                avg(m["tezlik"]), pct(m["tezlik"], 15.0), avg(m["vtezlik"]), pct(m["vtezlik"], 85.0),
                m["pet"]?.size ?: 0, m["pet"]?.count { it < 1.0 } ?: 0).joinToString(",")).append('\n')
        }
        File(dir, "korsatkichlar.csv").writeText(sb.toString())
    }

    /** Xulosa uchun asosiy qiymatlar. */
    fun summary(): List<Pair<String, String>> = groundSummary() + listOf(
        "kuzatilgan_otishlar_soni" to crossTimes.size.toString(),
        "kutish_ortacha_s" to avg(waits),
        "kutish_85%_s" to pct(waits, 85.0),
        "kutish_maks_s" to (waits.maxOrNull()?.let { "%.1f".format(Locale.US, it) } ?: ""),
        "otish_vaqti_ortacha_s" to avg(crossTimes),
        "piyoda_tezligi_ortacha_m_s" to avg(walkSpeeds),
        "piyoda_tezligi_15%_m_s (HCM loyiha tezligi)" to pct(walkSpeeds, 15.0),
        "transport_tezligi_ortacha_km_soat" to avg(vehSpeeds),
        "transport_tezligi_85%_km_soat (v85)" to pct(vehSpeeds, 85.0),
        "konfliktlar_PET<3s" to pets.size.toString(),
        "konfliktlar_PET<2s" to pets.count { it < 2.0 }.toString(),
        "konfliktlar_PET<1s (yuqori xavf)" to pets.count { it < 1.0 }.toString(),
        "konflikt_PET_ortacha_s" to avg(pets),
        "konfliktlar_transport_oldin" to conflicts.count { it.order == "transport oldin" }.toString(),
        "konfliktlar_piyoda_oldin" to conflicts.count { it.order == "piyoda oldin" }.toString(),
        "konfliktlar_bir_vaqtda" to conflicts.count { it.order == "bir vaqtda" }.toString(),
    ) + conflicts.groupingBy { Coco.vehicleName(it.cls) }.eachCount().toSortedMap().map { "konfliktlar_transport_${it.key}" to it.value.toString() } +
        conflicts.groupingBy { it.age }.eachCount().toSortedMap().map { "konfliktlar_yosh_${it.key}" to it.value.toString() } +
        conflicts.groupingBy { it.gender }.eachCount().toSortedMap().map { "konfliktlar_jins_${it.key}" to it.value.toString() } +
        (if (setup.crosswalk?.ready == true) listOf("konfliktlar_otish_joyidan_tashqarida" to conflicts.count { !it.inCrosswalk }.toString()) else emptyList())
}
